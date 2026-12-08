"""Thin wrapper around Gemini on Vertex AI (google-genai SDK).

Agents depend on the small `StructuredLLM` protocol, not on the SDK, so they
can run (and be tested) with a fake model or with no model at all.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from app.config import Settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

Image = tuple[bytes, str]  # (data, mime type)
EMBEDDING_DIMENSIONS = 256


class StructuredLLM(Protocol):
    """Anything that can turn a prompt (plus images) into a typed object, and embed text."""

    def generate(self, prompt: str, schema: type[T], images: Sequence[Image] = (), deep: bool = False) -> T | None:
        """`deep=True` allows more reasoning for judgement calls; extraction stays fast."""
        ...

    def embed(self, text: str) -> list[float] | None: ...


class GeminiLLM:
    """Gemini via Vertex AI. Authenticates with Application Default Credentials."""

    def __init__(self, settings: Settings) -> None:
        from google import genai  # imported lazily: tests never need the SDK

        self._types = genai.types
        self._model = settings.gemini_model
        self._embedding_model = settings.embedding_model
        self._client = genai.Client(
            vertexai=True,
            project=settings.project_id,
            location=settings.gemini_location,
            http_options=genai.types.HttpOptions(timeout=15_000),
        )
        # Embedding models are served from regional endpoints.
        self._embed_client = genai.Client(
            vertexai=True,
            project=settings.project_id,
            location=settings.embedding_location,
            http_options=genai.types.HttpOptions(timeout=10_000),
        )

    def generate(self, prompt: str, schema: type[T], images: Sequence[Image] = (), deep: bool = False) -> T | None:
        types = self._types
        contents: list = [types.Part.from_bytes(data=data, mime_type=mime) for data, mime in images]
        contents.append(prompt)
        try:
            response = self._client.models.generate_content(
                model=self._model,
                contents=contents,
                config=types.GenerateContentConfig(
                    temperature=0.1,
                    response_mime_type="application/json",
                    response_schema=schema,
                    thinking_config=types.ThinkingConfig(
                        thinking_level=types.ThinkingLevel.LOW if deep else types.ThinkingLevel.MINIMAL
                    ),
                ),
            )
            return schema.model_validate_json(response.text or "")
        except (ValidationError, ValueError) as exc:
            logger.warning("Gemini returned unusable output: %s", exc)
        except Exception:  # network, quota, auth: degrade gracefully
            logger.exception("Gemini call failed; falling back to heuristics")
        return None

    def embed(self, text: str) -> list[float] | None:
        try:
            response = self._embed_client.models.embed_content(
                model=self._embedding_model,
                contents=[text[:2000]],
                config=self._types.EmbedContentConfig(
                    output_dimensionality=EMBEDDING_DIMENSIONS,
                    task_type="SEMANTIC_SIMILARITY",
                ),
            )
            values = response.embeddings[0].values if response.embeddings else None
            return [round(v, 6) for v in values] if values else None
        except Exception:
            logger.exception("Embedding call failed; semantic matching skipped")
            return None


def build_llm(settings: Settings) -> StructuredLLM | None:
    """Create the Gemini client when enabled, otherwise run heuristic-only."""
    if not settings.use_gemini:
        return None
    try:
        return GeminiLLM(settings)
    except Exception:
        logger.exception("Could not initialise Gemini; continuing without it")
        return None
