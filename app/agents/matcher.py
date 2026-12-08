"""Matcher agent: scores lost reports against found reports.

Scoring is deterministic and explainable (no model call per pair), so it is
cheap to run against every open report and easy to test.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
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
KEYWORD_REASON: Final[float] = 0.3  # keyword overlap worth mentioning to the user
SEMANTIC_REASON: Final[float] = 0.5
NEARBY_METRES: Final[float] = 300.0


def _same_or_unknown(a: str, b: str) -> float:
    if not a or not b:
        return 0.5
    return 1.0 if a.lower() == b.lower() else 0.0


def cosine(a: list[float], b: list[float]) -> float:
    """Cosine similarity of two vectors; 0 when either is empty or the sizes differ."""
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


def category_score(a: Category, b: Category) -> float | None:
    """1 for the same category, 0.3 when one side is unsure ("other"), None when they clash."""
    if a == b:
        return 1.0
    if Category.OTHER in (a, b):
        return 0.3
    return None


@dataclass(frozen=True, slots=True)
class _Signals:
    """Raw evidence for one pair, turned into a score breakdown and human-readable reasons."""

    category: float
    colour: float
    brand: float
    keyword: float
    semantic: float | None
    hours: float
    metres: float

    def breakdown(self) -> ScoreBreakdown:
        s = self.semantic
        text = self.keyword if s is None else (1 - SEMANTIC_SHARE) * self.keyword + SEMANTIC_SHARE * s
        return ScoreBreakdown(
            category=round(self.category, 3),
            attributes=round((self.colour + self.brand) / 2, 3),
            text=round(text, 3),
            time=round(math.exp(-max(self.hours, 0.0) / TIME_DECAY_HOURS), 3),
            location=round(math.exp(-self.metres / DISTANCE_DECAY_METRES), 3),
            semantic=None if s is None else round(s, 3),
        )

    def reasons(self, lost: Report, found: Report) -> list[str]:
        attrs = lost.attributes
        checks = [
            (self.category == 1.0, f"Same category ({attrs.category.value.replace('_', ' ')})"),
            (self.colour == 1.0, f"Same colour ({attrs.color})"),
            (self.brand == 1.0, f"Same brand ({attrs.brand})"),
            (self.keyword >= KEYWORD_REASON, f"{round(self.keyword * 100)}% of descriptive keywords overlap"),
            (
                self.semantic is not None and self.semantic >= SEMANTIC_REASON,
                f"Descriptions mean the same thing ({round((self.semantic or 0) * 100)}% semantic match)",
            ),
            (self.metres < 1, f"Both reported at {lost.zone}"),
            (
                1 <= self.metres <= NEARBY_METRES,
                f"{lost.zone} and {found.zone} are ~{round(self.metres)} m apart",
            ),
            (0 <= self.hours <= 24, "Found within a day of being lost"),
        ]
        return [text for ok, text in checks if ok]


class MatcherAgent:
    """Deterministic, explainable scoring of lost reports against found reports."""

    name = "Matcher agent"

    def __init__(self, threshold: float) -> None:
        self._threshold = threshold

    def score(self, lost: Report, found: Report) -> tuple[ScoreBreakdown, list[str]] | None:
        """Score one lost/found pair, or None if they cannot be the same item."""
        category = category_score(lost.attributes.category, found.attributes.category)
        if category is None:
            return None  # a wallet is never a laptop: skip early
        hours = (found.occurred_at - lost.occurred_at).total_seconds() / 3600
        if hours < -CLOCK_SLACK_HOURS:
            return None  # found before it was lost
        signals = _Signals(
            category=category,
            colour=_same_or_unknown(lost.attributes.color, found.attributes.color),
            brand=_same_or_unknown(lost.attributes.brand, found.attributes.brand),
            keyword=overlap(_words(lost), _words(found)),
            semantic=semantic_score(lost.embedding, found.embedding),
            hours=hours,
            metres=distance_metres(lost.zone, found.zone),
        )
        return signals.breakdown(), signals.reasons(lost, found)

    @staticmethod
    def total(breakdown: ScoreBreakdown) -> float:
        """Weighted total of a breakdown, capped below 1 because verification decides."""
        raw = sum(float(getattr(breakdown, key)) * w for key, w in WEIGHTS.items())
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
