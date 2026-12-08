"""Shared fixtures: an app wired to in-memory storage and a scriptable fake LLM."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.config import get_settings
from app.main import build_coordinator, create_app
from app.models import utc_now
from app.services.images import InMemoryImageStore
from app.services.memory_store import InMemoryRepository


class FakeLLM:
    """Returns canned responses per schema name and deterministic embeddings; records calls."""

    def __init__(self, responses: dict[str, BaseModel | None] | None = None, embeddings: dict | None = None) -> None:
        self.responses = responses or {}
        self.embeddings = embeddings or {}
        self.prompts: list[str] = []
        self.image_counts: list[int] = []
        self.deep_calls: list[bool] = []

    def generate(self, prompt, schema, images=(), deep=False):
        self.prompts.append(prompt)
        self.deep_calls.append(deep)
        self.image_counts.append(len(images))
        return self.responses.get(schema.__name__)

    def embed(self, text):
        for needle, vector in self.embeddings.items():
            if needle in text.lower():
                return vector
        return None


@pytest.fixture
def settings():
    return replace(
        get_settings(), seed_demo=False, use_gemini=False, storage_backend="memory", rate_limit_per_minute=1000
    )


@pytest.fixture
def coordinator(settings):
    return build_coordinator(settings, repo=InMemoryRepository(), images=InMemoryImageStore(), llm=None)


@pytest.fixture
def client(settings, coordinator):
    return TestClient(create_app(settings, coordinator))


def hours_ago(hours: float) -> str:
    return (utc_now() - timedelta(hours=hours)).isoformat()


FOUND_CHARGER = {
    "kind": "found",
    "description": "Black HP laptop charger with a braided cable found on a reading table",
    "zone": "Library",
    "location_detail": "Library front desk",
    "contact_name": "Desk staff",
    "private_details": "Yellow smiley sticker on the power brick and a red velcro tie",
}

LOST_CHARGER = {
    "kind": "lost",
    "description": "Lost my black HP laptop charger, braided cable",
    "zone": "Library",
    "contact_name": "Ravi",
}
