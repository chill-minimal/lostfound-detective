"""GeminiLLM fails over to the lighter model when the primary one errors."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

from app.agents.verifier import QuestionSet
from app.services.llm import GeminiLLM, build_llm


class _Models:
    def __init__(self, fail_for: set[str]) -> None:
        self.fail_for = fail_for
        self.calls: list[str] = []

    def generate_content(self, model, contents, config):
        self.calls.append(model)
        if model in self.fail_for:
            raise TimeoutError("deadline exceeded")
        return SimpleNamespace(text='{"questions": ["What is on the lid?"]}')


def _llm(settings, fail_for):
    llm = GeminiLLM(replace(settings, project_id="test-project", gemini_model="primary", gemini_fallback_model="lite"))
    models = _Models(fail_for)
    llm._client = SimpleNamespace(models=models)
    return llm, models


def test_primary_model_used_when_healthy(settings):
    llm, models = _llm(settings, fail_for=set())
    assert llm.generate("q", QuestionSet).questions == ["What is on the lid?"]
    assert models.calls == ["primary"]


def test_fails_over_to_lighter_model(settings):
    llm, models = _llm(settings, fail_for={"primary"})
    assert llm.generate("q", QuestionSet) is not None
    assert models.calls == ["primary", "lite"]


def test_returns_none_when_every_model_fails(settings):
    llm, models = _llm(settings, fail_for={"primary", "lite"})
    assert llm.generate("q", QuestionSet) is None
    assert models.calls == ["primary", "lite"]


def test_unusable_output_fails_over(settings):
    llm, models = _llm(settings, fail_for=set())
    replies = iter(["not json", '{"questions": ["Which sticker?"]}'])

    def generate_content(model, contents, config):
        models.calls.append(model)
        return SimpleNamespace(text=next(replies))

    models.generate_content = generate_content
    assert llm.generate("q", QuestionSet, images=[(b"img", "image/png")], deep=True).questions == ["Which sticker?"]
    assert models.calls == ["primary", "lite"]


def test_embeddings_are_rounded_and_failures_are_soft(settings):
    llm, _ = _llm(settings, fail_for=set())
    vector = SimpleNamespace(embeddings=[SimpleNamespace(values=[0.12345678, -0.5])])
    llm._embed_client = SimpleNamespace(models=SimpleNamespace(embed_content=lambda **_: vector))
    assert llm.embed("black charger") == [0.123457, -0.5]

    def broken(**_):
        raise TimeoutError("deadline exceeded")

    llm._embed_client = SimpleNamespace(models=SimpleNamespace(embed_content=broken))
    assert llm.embed("black charger") is None


def test_gemini_disabled_means_heuristic_mode(settings):
    assert build_llm(replace(settings, use_gemini=False)) is None
