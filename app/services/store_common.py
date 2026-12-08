"""Helpers shared by the storage backends."""

from __future__ import annotations

from collections import Counter
from typing import Final

from app.colleges import college_of
from app.models import Match, Report, ReportKind, ReportStatus

POOL_LIMIT: Final[int] = 500  # cap on reports scanned per match run
ADMIN_LIMIT: Final[int] = 1000


def in_college(report: Report, college_id: str | None) -> bool:
    """None means every college; reports filed before colleges existed belong to the demo college."""
    return college_id is None or college_of(report.college_id) == college_id


def count_stats(reports: list[Report], matches: list[Match]) -> dict[str, int]:
    """Lost, found, matched and returned counts for a set of reports."""
    kinds = Counter(r.kind for r in reports)
    ids = {r.id for r in reports}
    return {
        "lost": kinds[ReportKind.LOST],
        "found": kinds[ReportKind.FOUND],
        "matches": sum(1 for m in matches if m.lost_id in ids),
        "returned": sum(1 for r in reports if r.status is ReportStatus.RESOLVED) // 2,
    }
