"""Read-side queries behind the HTTP API.

Pure functions over the repository, kept out of the routers so they can be
tested directly and reused (board, insights, admin listing, owner views).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import islice
from typing import Final

from app.campus import ZONES
from app.colleges import college_of
from app.models import Category, Match, MatchStatus, Report, ReportKind, ReportPublic, ReportStatus
from app.schemas import AdminReport, Insights, MatchView, ZoneActivity
from app.services.repository import Repository

BOARD_LIMIT: Final[int] = 60


def _contains(needle: str, *fields: str) -> bool:
    """Case-insensitive substring search across several text fields ('' matches everything)."""
    return not needle or needle in " ".join(fields).lower()


@dataclass(frozen=True, slots=True)
class BoardFilter:
    """Filters for the public board of open reports."""

    kind: ReportKind = ReportKind.FOUND
    category: Category | None = None
    zone: str = ""
    q: str = ""

    def accepts(self, report: Report) -> bool:
        """True when the report is open and passes every filter."""
        attrs = report.attributes
        return (
            report.status is ReportStatus.OPEN
            and (self.category is None or attrs.category is self.category)
            and (not self.zone or report.zone == self.zone)
            and _contains(self.q.strip().lower(), attrs.title, report.description, " ".join(attrs.keywords))
        )


def board(
    repo: Repository, college_id: str, flt: BoardFilter, limit: int = BOARD_LIMIT, offset: int = 0
) -> list[ReportPublic]:
    """Open reports of one kind in a college that pass the filter, without private fields."""
    items = (ReportPublic.of(r) for r in repo.active_reports(flt.kind, college_id) if flt.accepts(r))
    return list(islice(items, offset, offset + limit))


def insights(repo: Repository, college_id: str) -> Insights:
    """Where things go missing: open reports per campus zone, plus the category mix."""
    counts = {zone: Counter[ReportKind]() for zone in ZONES}
    categories: Counter[str] = Counter()
    for kind in ReportKind:
        for report in repo.active_reports(kind, college_id):
            if report.zone in counts:
                counts[report.zone][kind] += 1
            categories[report.attributes.category.value] += 1
    zones = [
        ZoneActivity(name=z, x=ZONES[z][0], y=ZONES[z][1], lost=c[ReportKind.LOST], found=c[ReportKind.FOUND])
        for z, c in counts.items()
    ]
    busiest = max(zones, key=lambda z: z.lost + z.found)
    return Insights(
        zones=zones,
        categories=dict(categories.most_common()),
        hotspot=busiest.name if busiest.lost + busiest.found else None,
    )


@dataclass(frozen=True, slots=True)
class AdminFilter:
    """Filters for the admin listing. An empty `college_id` means every college."""

    college_id: str = ""
    kind: ReportKind | None = None
    status: ReportStatus | None = None
    q: str = ""

    def accepts(self, report: Report) -> bool:
        """True when the report passes every filter."""
        return (
            (self.kind is None or report.kind is self.kind)
            and (self.status is None or report.status is self.status)
            and _contains(
                self.q.strip().lower(),
                report.attributes.title,
                report.description,
                report.contact_name,
                report.owner_email,
            )
        )


def admin_reports(repo: Repository, flt: AdminFilter) -> list[AdminReport]:
    """Every report visible to an admin, with its college name and match count."""
    names = {c.id: c.name for c in repo.list_colleges()}
    return [
        AdminReport(
            report=ReportPublic.of(report),
            college=names.get(college_of(report.college_id), "Unknown"),
            reported_by=report.contact_name,
            email=report.owner_email,
            matches=len(repo.matches_for(report.id)),
        )
        for report in repo.all_reports(flt.college_id or None)
        if flt.accepts(report)
    ]


def owner_match(viewer: Report, match: Match, other: Report) -> MatchView:
    """A match as its owner sees it: a verified owner also gets the pickup code and collection point."""
    view = MatchView.of(match, other)
    if viewer.kind is ReportKind.LOST and match.status is MatchStatus.VERIFIED:
        where = other.zone + (f" — {other.location_detail}" if other.location_detail else "")
        view = view.model_copy(update={"pickup_code": match.pickup_code, "handover_location": where})
    return view


def match_views(repo: Repository, report: Report, matches: Iterable[Match]) -> list[MatchView]:
    """Matches for a freshly filed report, each paired with the other side's public view."""
    views = []
    for match in matches:
        other_id = match.found_id if report.kind is ReportKind.LOST else match.lost_id
        other = repo.get_report(other_id)
        if other is not None:
            views.append(MatchView.of(match, other))
    return views
