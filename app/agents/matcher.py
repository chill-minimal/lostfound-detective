"""Matcher agent: scores lost reports against found reports.

Scoring is deterministic and explainable (no model call per pair), so it is
cheap to run against every open report and easy to test.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Final

from app.campus import distance_metres
from app.models import Category, Match, Report, ReportKind, ScoreBreakdown
from app.text import overlap, tokens

WEIGHTS: Final[dict[str, float]] = {
    "category": 0.30,
    "attributes": 0.20,
    "text": 0.25,
    "time": 0.15,
    "location": 0.10,
}
CLOCK_SLACK_HOURS: Final[float] = 2.0  # people misremember times a little
TIME_DECAY_HOURS: Final[float] = 72.0
DISTANCE_DECAY_METRES: Final[float] = 250.0
MAX_CANDIDATES: Final[int] = 5
MAX_SCORE: Final[float] = 0.99  # never claim certainty: verification decides
# gemini-embedding-001 cosine similarity: unrelated items sit near 0.79, the same item near 0.9.
SEMANTIC_FLOOR: Final[float] = 0.80
SEMANTIC_SPAN: Final[float] = 0.12
SEMANTIC_SHARE: Final[float] = 0.6  # weight of meaning vs exact keywords in the text signal


def _same_or_unknown(a: str, b: str) -> float:
    if not a or not b:
        return 0.5
    return 1.0 if a.lower() == b.lower() else 0.0


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a) * sum(y * y for y in b))
    return dot / norm if norm else 0.0


def semantic_score(a: list[float], b: list[float]) -> float | None:
    """Map embedding similarity to 0..1, or None when either side has no embedding."""
    if not a or not b:
        return None
    return max(0.0, min(1.0, (cosine(a, b) - SEMANTIC_FLOOR) / SEMANTIC_SPAN))


def _words(report: Report) -> set[str]:
    attrs = report.attributes
    return set(attrs.keywords) | tokens(attrs.title) | tokens(" ".join(attrs.features)) | tokens(report.description)


class MatcherAgent:
    name = "Matcher agent"

    def __init__(self, threshold: float) -> None:
        self._threshold = threshold

    def score(self, lost: Report, found: Report) -> tuple[ScoreBreakdown, list[str]] | None:
        """Score one lost/found pair, or None if they cannot be the same item."""
        cat_lost, cat_found = lost.attributes.category, found.attributes.category
        if cat_lost == cat_found:
            category = 1.0
        elif Category.OTHER in (cat_lost, cat_found):
            category = 0.3
        else:
            return None  # a wallet is never a laptop: skip early

        hours = (found.occurred_at - lost.occurred_at).total_seconds() / 3600
        if hours < -CLOCK_SLACK_HOURS:
            return None  # found before it was lost
        time_score = math.exp(-max(hours, 0.0) / TIME_DECAY_HOURS)

        metres = distance_metres(lost.zone, found.zone)
        location = math.exp(-metres / DISTANCE_DECAY_METRES)

        colour = _same_or_unknown(lost.attributes.color, found.attributes.color)
        brand = _same_or_unknown(lost.attributes.brand, found.attributes.brand)
        attributes = (colour + brand) / 2
        keyword = overlap(_words(lost), _words(found))
        semantic = semantic_score(lost.embedding, found.embedding)
        text = keyword if semantic is None else (1 - SEMANTIC_SHARE) * keyword + SEMANTIC_SHARE * semantic

        reasons: list[str] = []
        if category == 1.0:
            reasons.append(f"Same category ({cat_lost.value.replace('_', ' ')})")
        if colour == 1.0:
            reasons.append(f"Same colour ({lost.attributes.color})")
        if brand == 1.0:
            reasons.append(f"Same brand ({lost.attributes.brand})")
        if keyword >= 0.3:
            reasons.append(f"{round(keyword * 100)}% of descriptive keywords overlap")
        if semantic is not None and semantic >= 0.5:
            reasons.append(f"Descriptions mean the same thing ({round(semantic * 100)}% semantic match)")
        if metres < 1:
            reasons.append(f"Both reported at {lost.zone}")
        elif metres <= 300:
            reasons.append(f"{lost.zone} and {found.zone} are ~{round(metres)} m apart")
        if 0 <= hours <= 24:
            reasons.append("Found within a day of being lost")

        return (
            ScoreBreakdown(
                category=round(category, 3),
                attributes=round(attributes, 3),
                text=round(text, 3),
                time=round(time_score, 3),
                location=round(location, 3),
                semantic=None if semantic is None else round(semantic, 3),
            ),
            reasons,
        )

    @staticmethod
    def total(breakdown: ScoreBreakdown) -> float:
        raw = sum(getattr(breakdown, key) * w for key, w in WEIGHTS.items())
        return round(min(raw, MAX_SCORE), 3)

    def find_matches(self, report: Report, pool: Iterable[Report]) -> list[Match]:
        """Best counterpart candidates for `report` above the threshold."""
        matches: list[Match] = []
        for other in pool:
            if other.kind is not report.kind.opposite or other.id == report.id:
                continue
            lost, found = (report, other) if report.kind is ReportKind.LOST else (other, report)
            scored = self.score(lost, found)
            if scored is None:
                continue
            breakdown, reasons = scored
            total = self.total(breakdown)
            if total >= self._threshold:
                matches.append(
                    Match(
                        lost_id=lost.id,
                        found_id=found.id,
                        score=total,
                        breakdown=breakdown,
                        reasons=reasons,
                    )
                )
        matches.sort(key=lambda m: m.score, reverse=True)
        return matches[:MAX_CANDIDATES]
