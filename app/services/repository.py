"""Persistence: Firestore in production, an in-memory store for local runs and tests."""

from __future__ import annotations

import threading
from collections import Counter
from typing import TYPE_CHECKING, Final, Protocol

from app.models import Match, Notification, Report, ReportKind, ReportStatus

if TYPE_CHECKING:
    from google.cloud.firestore import CollectionReference

    from app.colleges import College, Member

POOL_LIMIT: Final[int] = 500  # cap on reports scanned per match run
ADMIN_LIMIT: Final[int] = 1000


def _in_college(report: Report, college_id: str | None) -> bool:
    from app.colleges import college_of

    return college_id is None or college_of(report.college_id) == college_id


class Repository(Protocol):
    def save_report(self, report: Report) -> None: ...
    def get_report(self, report_id: str) -> Report | None: ...
    def active_reports(self, kind: ReportKind, college_id: str | None = None) -> list[Report]: ...
    def all_reports(self, college_id: str | None = None) -> list[Report]: ...
    def reports_by_owner(self, owner_sub: str) -> list[Report]: ...
    def save_match(self, match: Match) -> None: ...
    def get_match(self, match_id: str) -> Match | None: ...
    def matches_for(self, report_id: str) -> list[Match]: ...
    def add_notification(self, notification: Notification) -> None: ...
    def notifications_for(self, report_id: str) -> list[Notification]: ...
    def stats(self, college_id: str | None = None) -> dict[str, int]: ...
    def save_college(self, college: College) -> None: ...
    def get_college(self, college_id: str) -> College | None: ...
    def college_by_code(self, code: str) -> College | None: ...
    def college_by_admin_hash(self, admin_code_hash: str) -> College | None: ...
    def list_colleges(self) -> list[College]: ...
    def save_member(self, member: Member) -> None: ...
    def get_member(self, sub: str) -> Member | None: ...


def _stats(reports: list[Report], matches: list[Match]) -> dict[str, int]:
    kinds = Counter(r.kind for r in reports)
    ids = {r.id for r in reports}
    return {
        "lost": kinds[ReportKind.LOST],
        "found": kinds[ReportKind.FOUND],
        "matches": sum(1 for m in matches if m.lost_id in ids),
        "returned": sum(1 for r in reports if r.status is ReportStatus.RESOLVED) // 2,
    }


class InMemoryRepository:
    """Thread-safe dictionary store. Data lives for the process lifetime."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._reports: dict[str, Report] = {}
        self._matches: dict[str, Match] = {}
        self._notifications: list[Notification] = []
        self._colleges: dict[str, College] = {}
        self._members: dict[str, Member] = {}

    def save_report(self, report: Report) -> None:
        with self._lock:
            self._reports[report.id] = report.model_copy(deep=True)

    def get_report(self, report_id: str) -> Report | None:
        with self._lock:
            found = self._reports.get(report_id)
            return found.model_copy(deep=True) if found else None

    def active_reports(self, kind: ReportKind, college_id: str | None = None) -> list[Report]:
        with self._lock:
            reports = [
                r.model_copy(deep=True)
                for r in self._reports.values()
                if r.kind is kind and r.status is not ReportStatus.RESOLVED and _in_college(r, college_id)
            ]
        reports.sort(key=lambda r: r.created_at, reverse=True)
        return reports[:POOL_LIMIT]

    def all_reports(self, college_id: str | None = None) -> list[Report]:
        with self._lock:
            reports = [r.model_copy(deep=True) for r in self._reports.values() if _in_college(r, college_id)]
        return sorted(reports, key=lambda r: r.created_at, reverse=True)[:ADMIN_LIMIT]

    def reports_by_owner(self, owner_sub: str) -> list[Report]:
        with self._lock:
            mine = [r.model_copy(deep=True) for r in self._reports.values() if owner_sub and r.owner_sub == owner_sub]
        return sorted(mine, key=lambda r: r.created_at, reverse=True)

    def save_match(self, match: Match) -> None:
        with self._lock:
            self._matches[match.id] = match.model_copy(deep=True)

    def get_match(self, match_id: str) -> Match | None:
        with self._lock:
            found = self._matches.get(match_id)
            return found.model_copy(deep=True) if found else None

    def matches_for(self, report_id: str) -> list[Match]:
        with self._lock:
            matches = [m.model_copy(deep=True) for m in self._matches.values() if report_id in (m.lost_id, m.found_id)]
        return sorted(matches, key=lambda m: m.score, reverse=True)

    def add_notification(self, notification: Notification) -> None:
        with self._lock:
            self._notifications.append(notification)

    def notifications_for(self, report_id: str) -> list[Notification]:
        with self._lock:
            items = [n for n in self._notifications if n.report_id == report_id]
        return sorted(items, key=lambda n: n.created_at, reverse=True)

    def stats(self, college_id: str | None = None) -> dict[str, int]:
        with self._lock:
            reports = [r for r in self._reports.values() if _in_college(r, college_id)]
            matches = list(self._matches.values())
        return _stats(reports, matches)

    def save_college(self, college: College) -> None:
        with self._lock:
            self._colleges[college.id] = college.model_copy()

    def get_college(self, college_id: str) -> College | None:
        with self._lock:
            return self._colleges.get(college_id)

    def college_by_code(self, code: str) -> College | None:
        with self._lock:
            return next((c for c in self._colleges.values() if c.code == code), None)

    def college_by_admin_hash(self, admin_code_hash: str) -> College | None:
        with self._lock:
            return next((c for c in self._colleges.values() if c.admin_code_hash == admin_code_hash), None)

    def list_colleges(self) -> list[College]:
        with self._lock:
            return sorted(self._colleges.values(), key=lambda c: c.created_at)

    def save_member(self, member: Member) -> None:
        with self._lock:
            self._members[member.sub] = member.model_copy()

    def get_member(self, sub: str) -> Member | None:
        with self._lock:
            return self._members.get(sub)


class FirestoreRepository:
    """Firestore-backed store (Native mode).

    Collections: reports, matches, notifications, colleges, members.
    """

    def __init__(self, project_id: str) -> None:
        from google.cloud import firestore  # lazy: not needed for tests

        self._db = firestore.Client(project=project_id or None)
        self._filter = firestore.FieldFilter

    def _col(self, name: str) -> CollectionReference:
        return self._db.collection(name)

    def save_report(self, report: Report) -> None:
        self._col("reports").document(report.id).set(report.model_dump(mode="json"))

    def get_report(self, report_id: str) -> Report | None:
        snap = self._col("reports").document(report_id).get()
        return Report.model_validate(snap.to_dict()) if snap.exists else None

    def active_reports(self, kind: ReportKind, college_id: str | None = None) -> list[Report]:
        query = self._col("reports").where(filter=self._filter("kind", "==", kind.value)).limit(POOL_LIMIT * 2)
        reports = [Report.model_validate(s.to_dict()) for s in query.stream()]
        active = [r for r in reports if r.status is not ReportStatus.RESOLVED and _in_college(r, college_id)]
        return sorted(active, key=lambda r: r.created_at, reverse=True)[:POOL_LIMIT]

    def all_reports(self, college_id: str | None = None) -> list[Report]:
        reports = [Report.model_validate(s.to_dict()) for s in self._col("reports").limit(ADMIN_LIMIT * 2).stream()]
        scoped = [r for r in reports if _in_college(r, college_id)]
        return sorted(scoped, key=lambda r: r.created_at, reverse=True)[:ADMIN_LIMIT]

    def reports_by_owner(self, owner_sub: str) -> list[Report]:
        if not owner_sub:
            return []
        query = self._col("reports").where(filter=self._filter("owner_sub", "==", owner_sub)).limit(100)
        mine = [Report.model_validate(s.to_dict()) for s in query.stream()]
        return sorted(mine, key=lambda r: r.created_at, reverse=True)

    def save_match(self, match: Match) -> None:
        self._col("matches").document(match.id).set(match.model_dump(mode="json"))

    def get_match(self, match_id: str) -> Match | None:
        snap = self._col("matches").document(match_id).get()
        return Match.model_validate(snap.to_dict()) if snap.exists else None

    def matches_for(self, report_id: str) -> list[Match]:
        found: dict[str, Match] = {}
        for field in ("lost_id", "found_id"):
            query = self._col("matches").where(filter=self._filter(field, "==", report_id))
            for snap in query.stream():
                match = Match.model_validate(snap.to_dict())
                found[match.id] = match
        return sorted(found.values(), key=lambda m: m.score, reverse=True)

    def add_notification(self, notification: Notification) -> None:
        self._col("notifications").document(notification.id).set(notification.model_dump(mode="json"))

    def notifications_for(self, report_id: str) -> list[Notification]:
        query = self._col("notifications").where(filter=self._filter("report_id", "==", report_id))
        items = [Notification.model_validate(s.to_dict()) for s in query.stream()]
        return sorted(items, key=lambda n: n.created_at, reverse=True)

    def stats(self, college_id: str | None = None) -> dict[str, int]:
        reports = [Report.model_validate(s.to_dict()) for s in self._col("reports").limit(POOL_LIMIT * 2).stream()]
        matches = [Match.model_validate(s.to_dict()) for s in self._col("matches").limit(POOL_LIMIT * 2).stream()]
        return _stats([r for r in reports if _in_college(r, college_id)], matches)

    def save_college(self, college: College) -> None:
        self._col("colleges").document(college.id).set(college.model_dump(mode="json"))

    def get_college(self, college_id: str) -> College | None:
        from app.colleges import College

        snap = self._col("colleges").document(college_id).get()
        return College.model_validate(snap.to_dict()) if snap.exists else None

    def _college_where(self, field: str, value: str) -> College | None:
        from app.colleges import College

        snaps = list(self._col("colleges").where(filter=self._filter(field, "==", value)).limit(1).stream())
        return College.model_validate(snaps[0].to_dict()) if snaps else None

    def college_by_code(self, code: str) -> College | None:
        return self._college_where("code", code)

    def college_by_admin_hash(self, admin_code_hash: str) -> College | None:
        return self._college_where("admin_code_hash", admin_code_hash)

    def list_colleges(self) -> list[College]:
        from app.colleges import College

        colleges = [College.model_validate(s.to_dict()) for s in self._col("colleges").limit(500).stream()]
        return sorted(colleges, key=lambda c: c.created_at)

    def save_member(self, member: Member) -> None:
        self._col("members").document(member.sub).set(member.model_dump(mode="json"))

    def get_member(self, sub: str) -> Member | None:
        from app.colleges import Member

        snap = self._col("members").document(sub).get()
        return Member.model_validate(snap.to_dict()) if snap.exists else None
