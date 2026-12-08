"""In-memory storage for local runs and tests (thread-safe, process lifetime)."""

from __future__ import annotations

import threading
from typing import override

from app.colleges import College, Member
from app.models import Match, Notification, Report, ReportKind, ReportStatus
from app.services.repository import Repository
from app.services.store_common import ADMIN_LIMIT, POOL_LIMIT, count_stats, in_college


class InMemoryRepository(Repository):
    """Thread-safe dictionary store. Data lives for the process lifetime."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._reports: dict[str, Report] = {}
        self._matches: dict[str, Match] = {}
        self._notifications: list[Notification] = []
        self._colleges: dict[str, College] = {}
        self._members: dict[str, Member] = {}

    @override
    def save_report(self, report: Report) -> None:
        with self._lock:
            self._reports[report.id] = report.model_copy(deep=True)

    @override
    def get_report(self, report_id: str) -> Report | None:
        with self._lock:
            found = self._reports.get(report_id)
            return found.model_copy(deep=True) if found else None

    @override
    def active_reports(self, kind: ReportKind, college_id: str | None = None) -> list[Report]:
        with self._lock:
            reports = [
                r.model_copy(deep=True)
                for r in self._reports.values()
                if r.kind is kind and r.status is not ReportStatus.RESOLVED and in_college(r, college_id)
            ]
        reports.sort(key=lambda r: r.created_at, reverse=True)
        return reports[:POOL_LIMIT]

    @override
    def all_reports(self, college_id: str | None = None) -> list[Report]:
        with self._lock:
            reports = [r.model_copy(deep=True) for r in self._reports.values() if in_college(r, college_id)]
        return sorted(reports, key=lambda r: r.created_at, reverse=True)[:ADMIN_LIMIT]

    @override
    def reports_by_owner(self, owner_sub: str) -> list[Report]:
        with self._lock:
            mine = [r.model_copy(deep=True) for r in self._reports.values() if owner_sub and r.owner_sub == owner_sub]
        return sorted(mine, key=lambda r: r.created_at, reverse=True)

    @override
    def save_match(self, match: Match) -> None:
        with self._lock:
            self._matches[match.id] = match.model_copy(deep=True)

    @override
    def get_match(self, match_id: str) -> Match | None:
        with self._lock:
            found = self._matches.get(match_id)
            return found.model_copy(deep=True) if found else None

    @override
    def matches_for(self, report_id: str) -> list[Match]:
        with self._lock:
            matches = [m.model_copy(deep=True) for m in self._matches.values() if report_id in (m.lost_id, m.found_id)]
        return sorted(matches, key=lambda m: m.score, reverse=True)

    @override
    def add_notification(self, notification: Notification) -> None:
        with self._lock:
            self._notifications.append(notification)

    @override
    def notifications_for(self, report_id: str) -> list[Notification]:
        with self._lock:
            items = [n for n in self._notifications if n.report_id == report_id]
        return sorted(items, key=lambda n: n.created_at, reverse=True)

    @override
    def stats(self, college_id: str | None = None) -> dict[str, int]:
        with self._lock:
            reports = [r for r in self._reports.values() if in_college(r, college_id)]
            matches = list(self._matches.values())
        return count_stats(reports, matches)

    @override
    def save_college(self, college: College) -> None:
        with self._lock:
            self._colleges[college.id] = college.model_copy()

    @override
    def get_college(self, college_id: str) -> College | None:
        with self._lock:
            return self._colleges.get(college_id)

    @override
    def college_by_code(self, code: str) -> College | None:
        with self._lock:
            return next((c for c in self._colleges.values() if c.code == code), None)

    @override
    def college_by_admin_hash(self, admin_code_hash: str) -> College | None:
        with self._lock:
            return next((c for c in self._colleges.values() if c.admin_code_hash == admin_code_hash), None)

    @override
    def list_colleges(self) -> list[College]:
        with self._lock:
            return sorted(self._colleges.values(), key=lambda c: c.created_at)

    @override
    def save_member(self, member: Member) -> None:
        with self._lock:
            self._members[member.sub] = member.model_copy()

    @override
    def get_member(self, sub: str) -> Member | None:
        with self._lock:
            return self._members.get(sub)
