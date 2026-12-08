"""Thin wrapper around Gemini on Vertex AI (google-genai SDK).

Agents depend on the small `StructuredLLM` protocol, not on the SDK, so they
can run (and be tested) with a fake model or with no model at all.
"""

from __future__ import annotations

import logging
from typing import Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from app.config import Settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class StructuredLLM(Protocol):
    """Anything that can turn a prompt (and optional image) into a typed object."""

    def generate(
        self,
        prompt: str,
        schema: type[T],
        image: bytes | None = None,
        mime_type: str | None = None,
    ) -> T | None: ...


class GeminiLLM:
    """Gemini via Vertex AI. Authenticates with Application Default Credentials."""

    def __init__(self, settings: Settings) -> None:
        from google import genai  # imported lazily: tests never need the SDK

        self._types = genai.types
        self._model = settings.gemini_model
        self._client = genai.Client(
            vertexai=True,
            project=settings.project_id,
            location=settings.gemini_location,
            http_options=genai.types.HttpOptions(timeout=20_000),
        )

    def generate(
        self,
        prompt: str,
        schema: type[T],
        image: bytes | None = None,
        mime_type: str | None = None,
    ) -> T | None:
        types = self._types
        contents: list = []
        if image is not None and mime_type:
            contents.append(types.Part.from_bytes(data=image, mime_type=mime_type))
        contents.append(prompt)
        try:
            response = self._client.models.generate_content(
                model=self._model,
                contents=contents,
                config=types.GenerateContentConfig(
                    temperature=0.1,
                    response_mime_type="application/json",
                    response_schema=schema,
                ),
            )
            return schema.model_validate_json(response.text or "")
        except (ValidationError, ValueError) as exc:
            logger.warning("Gemini returned unusable output: %s", exc)
        except Exception:  # network, quota, auth: degrade gracefully
            logger.exception("Gemini call failed; falling back to heuristics")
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
