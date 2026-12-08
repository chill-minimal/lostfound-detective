from datetime import timedelta

from app.agents.intake import IntakeAgent, IntakeResult
from app.agents.verifier import FALLBACK_QUESTIONS, Grade, QuestionSet, VerifierAgent
from app.models import Category, Report, ReportKind, utc_now
from tests.conftest import FakeLLM


def found_report(secret="Yellow smiley sticker on the brick and a red velcro tie"):
    return Report(
        kind=ReportKind.FOUND,
        description="Black HP laptop charger",
        zone="Library",
        occurred_at=utc_now() - timedelta(hours=1),
        contact_name="desk",
        private_details=secret,
        token_hash="h",
    )


def test_intake_rules_extract_category_colour_and_brand():
    outcome = IntakeAgent(None).analyse(ReportKind.LOST, "Lost my blue Milton steel water bottle")
    attrs, note = outcome.attributes, outcome.note
    assert outcome.embedding is None
    assert attrs.category is Category.BOTTLE
    assert (attrs.color, attrs.brand) == ("blue", "milton")
    assert "rules" in note


def test_intake_uses_gemini_output_translates_and_embeds():
    llm = FakeLLM(
        {
            "IntakeResult": IntakeResult(
                category=Category.ELECTRONICS,
                title="HP charger",
                color="Black",
                brand="HP",
                features=["braided cable"],
                keywords=["adapter"],
                language="Telugu",
            )
        },
        embeddings={"charger": [1.0, 0.0]},
    )
    outcome = IntakeAgent(llm).analyse(ReportKind.FOUND, "black hp charger", image=b"x", mime_type="image/png")
    attrs = outcome.attributes
    assert attrs.title == "HP charger"
    assert attrs.brand == "hp"
    assert attrs.color == "black"
    assert "adapter" in attrs.keywords
    assert "charger" in attrs.keywords
    assert outcome.embedding == [1.0, 0.0]
    assert llm.image_counts == [1]
    assert "photo" in outcome.note
    assert "Translated from Telugu" in outcome.note


def test_intake_falls_back_when_gemini_fails():
    outcome = IntakeAgent(FakeLLM()).analyse(ReportKind.LOST, "lost my wallet")
    attrs, note = outcome.attributes, outcome.note
    assert attrs.category is Category.WALLET
    assert "unavailable" in note


def test_verifier_fallback_questions_and_keyword_grading():
    verifier = VerifierAgent(None)
    report = found_report()
    assert verifier.questions_for(report) == FALLBACK_QUESTIONS
    passed, confidence, _ = verifier.grade(report, FALLBACK_QUESTIONS, ["yellow smiley sticker", "red velcro tie"])
    assert passed
    assert confidence >= 0.7
    failed, low, _ = verifier.grade(report, FALLBACK_QUESTIONS, ["it is black", "made by hp"])
    assert not failed
    assert low < 0.7


def test_verifier_accepts_non_english_answers_for_ai_grading():
    llm = FakeLLM({"Grade": Grade(confidence=0.9, rationale="ok")})
    passed, _, _ = VerifierAgent(llm).grade(found_report(), ["q1", "q2"], ["పసుపు స్మైలీ స్టిక్కర్", "ఎరుపు వెల్క్రో"])
    assert passed


def test_verifier_rejects_empty_answers():
    passed, confidence, feedback = VerifierAgent(None).grade(found_report(), ["q"], ["  "])
    assert not passed
    assert confidence == 0
    assert "empty" in feedback


def test_verifier_uses_gemini_questions_and_grade_without_leaking_secret():
    llm = FakeLLM(
        {
            "QuestionSet": QuestionSet(questions=["What is stuck on the brick?", "How is the cable tied?"]),
            "Grade": Grade(confidence=0.92, rationale="matches"),
        }
    )
    verifier = VerifierAgent(llm)
    report = found_report()
    questions = verifier.questions_for(report)
    assert questions[0] == "What is stuck on the brick?"
    passed, confidence, feedback = verifier.grade(report, questions, ["a smiley", "velcro"])
    assert passed
    assert confidence == 0.92
    assert "smiley" not in feedback


def test_verifier_clamps_out_of_range_confidence():
    llm = FakeLLM({"Grade": Grade(confidence=7.0, rationale="")})
    _, confidence, _ = VerifierAgent(llm).grade(found_report(), ["q"], ["answer"])
    assert confidence == 1.0
