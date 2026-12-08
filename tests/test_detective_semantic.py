"""Semantic matching and the Detective agent's re-ranking and veto."""

from __future__ import annotations

from app.agents.coordinator import NewReport
from app.agents.detective import DetectiveAgent, DetectiveResult
from app.agents.matcher import MatcherAgent, cosine, semantic_score
from app.main import build_coordinator
from app.models import Category, ItemAttributes, ReportKind, Verdict
from app.services.images import InMemoryImageStore
from app.services.repository import InMemoryRepository
from tests.conftest import FakeLLM
from tests.test_matcher import make

SAME = [1.0, 0.0, 0.0]
NEAR = [0.95, 0.31, 0.0]  # cosine ~0.95
FAR = [0.0, 0.0, 1.0]


def test_cosine_and_semantic_mapping():
    assert cosine(SAME, SAME) == 1.0
    assert cosine([], SAME) == 0.0
    assert semantic_score([], SAME) is None
    assert semantic_score(SAME, NEAR) > 0.9
    assert semantic_score(SAME, FAR) == 0.0


def test_semantic_similarity_matches_reports_with_no_shared_keywords():
    """e.g. a Telugu lost report vs an English found report: zero keyword overlap."""
    lost = make(ReportKind.LOST, Category.ELECTRONICS, words=("telugu", "words"), hours_ago=3)
    found = make(ReportKind.FOUND, Category.ELECTRONICS, words=("charger", "adapter"), hours_ago=2)
    plain = MatcherAgent(0.0).find_matches(lost, [found])[0]
    lost.embedding, found.embedding = SAME, NEAR
    semantic = MatcherAgent(0.0).find_matches(lost, [found])[0]
    assert semantic.score > plain.score
    assert semantic.breakdown.semantic
    assert semantic.breakdown.semantic > 0.9
    assert any("mean the same thing" in r for r in semantic.reasons)


def _pair():
    lost = make(ReportKind.LOST, Category.ELECTRONICS, hours_ago=3)
    found = make(ReportKind.FOUND, Category.ELECTRONICS, hours_ago=2)
    match = MatcherAgent(0.0).find_matches(lost, [found])[0]
    return lost, found, match


def test_detective_veto_removes_confident_mismatch():
    lost, found, match = _pair()
    llm = FakeLLM({"DetectiveResult": DetectiveResult(verdict=Verdict.DIFFERENT, confidence=0.95, rationale="x")})
    assert DetectiveAgent(llm).review([match], {lost.id: lost, found.id: found}, lambda r: None) == []


def test_detective_confirmation_is_recorded_and_sees_both_photos():
    lost, found, match = _pair()
    llm = FakeLLM(
        {"DetectiveResult": DetectiveResult(verdict=Verdict.SAME, confidence=0.9, rationale="Same black HP brick.")}
    )
    photo = (b"\x89PNG", "image/png")
    [reviewed] = DetectiveAgent(llm).review([match], {lost.id: lost, found.id: found}, lambda r: photo)
    assert reviewed.detective
    assert reviewed.detective.compared_photos
    assert reviewed.detective.rationale == "Same black HP brick."
    assert llm.image_counts == [2]
    assert llm.deep_calls == [True]  # judgement calls get extra reasoning
    assert "first: lost item" in llm.prompts[0]


def test_detective_uncertain_lowers_score_and_never_sees_secrets():
    lost, found, match = _pair()
    found.private_details = "TOP-SECRET sticker"
    llm = FakeLLM({"DetectiveResult": DetectiveResult(verdict=Verdict.POSSIBLY_SAME, confidence=0.5, rationale="?")})
    [reviewed] = DetectiveAgent(llm).review([match], {lost.id: lost, found.id: found}, lambda r: None)
    assert reviewed.score < match.score
    assert "TOP-SECRET" not in llm.prompts[0]


def test_detective_failure_keeps_matcher_result():
    lost, found, match = _pair()
    [kept] = DetectiveAgent(FakeLLM()).review([match], {lost.id: lost, found.id: found}, lambda r: None)
    assert kept == match
    assert DetectiveAgent(None).review([match], {}, lambda r: None) == [match]


def test_coordinator_records_every_agent_with_timings(settings):
    llm = FakeLLM(
        {"DetectiveResult": DetectiveResult(verdict=Verdict.SAME, confidence=0.9, rationale="Same item.")},
        embeddings={"charger": SAME},
    )
    coordinator = build_coordinator(settings, repo=InMemoryRepository(), images=InMemoryImageStore(), llm=llm)
    attrs = ItemAttributes(category=Category.ELECTRONICS, title="HP charger", color="black", brand="hp")
    found = NewReport(
        ReportKind.FOUND,
        "black hp charger",
        "Library",
        make(ReportKind.FOUND, Category.OTHER).occurred_at,
        "desk",
        private_details="yellow sticker",
    )
    coordinator.submit_report(found, attributes=attrs)
    lost = NewReport(
        ReportKind.LOST,
        "black hp laptop charger",
        "Library",
        make(ReportKind.LOST, Category.OTHER, hours_ago=3).occurred_at,
        "Ravi",
    )
    result = coordinator.submit_report(lost)
    agents = [e.agent for e in result.report.trace]
    assert agents == ["Coordinator agent", "Intake agent", "Matcher agent", "Detective agent", "Notifier agent"]
    assert all(e.duration_ms is not None for e in result.report.trace[1:4])
    assert result.matches[0].detective
    assert result.matches[0].detective.verdict is Verdict.SAME


def test_backfill_adds_embeddings_to_older_reports(settings):
    from app.seed import backfill_embeddings, seed_demo

    plain = build_coordinator(settings, repo=InMemoryRepository(), images=InMemoryImageStore(), llm=None)
    seed_demo(plain)
    assert backfill_embeddings(plain) == 0  # no AI, nothing to do
    smart = build_coordinator(settings, repo=plain.repo, images=plain.images, llm=FakeLLM(embeddings={"": SAME}))
    assert backfill_embeddings(smart) == 6
    assert all(r.embedding for r in smart.repo.active_reports(ReportKind.FOUND))
