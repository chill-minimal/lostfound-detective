"""Persistence: Firestore in production, an in-memory store for local runs and tests."""

from __future__ import annotations

import threading
from collections import Counter
from typing import Final, Protocol

from app.models import Match, Notification, Report, ReportKind, ReportStatus

POOL_LIMIT: Final[int] = 500  # cap on reports scanned per match run


class Repository(Protocol):
    def save_report(self, report: Report) -> None: ...
    def get_report(self, report_id: str) -> Report | None: ...
    def active_reports(self, kind: ReportKind) -> list[Report]: ...
    def reports_by_owner(self, owner_sub: str) -> list[Report]: ...
    def save_match(self, match: Match) -> None: ...
    def get_match(self, match_id: str) -> Match | None: ...
    def matches_for(self, report_id: str) -> list[Match]: ...
    def add_notification(self, notification: Notification) -> None: ...
    def notifications_for(self, report_id: str) -> list[Notification]: ...
    def stats(self) -> dict[str, int]: ...


class InMemoryRepository:
    """Thread-safe dictionary store. Data lives for the process lifetime."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._reports: dict[str, Report] = {}
        self._matches: dict[str, Match] = {}
        self._notifications: list[Notification] = []

    def save_report(self, report: Report) -> None:
        with self._lock:
            self._reports[report.id] = report.model_copy(deep=True)

    def get_report(self, report_id: str) -> Report | None:
        with self._lock:
            found = self._reports.get(report_id)
            return found.model_copy(deep=True) if found else None

    def active_reports(self, kind: ReportKind) -> list[Report]:
        with self._lock:
            reports = [
                r.model_copy(deep=True)
                for r in self._reports.values()
                if r.kind is kind and r.status is not ReportStatus.RESOLVED
            ]
        reports.sort(key=lambda r: r.created_at, reverse=True)
        return reports[:POOL_LIMIT]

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

    def stats(self) -> dict[str, int]:
        with self._lock:
            reports = list(self._reports.values())
            matches = list(self._matches.values())
        return _stats(reports, matches)


def _stats(reports: list[Report], matches: list[Match]) -> dict[str, int]:
    kinds = Counter(r.kind for r in reports)
    return {
        "lost": kinds[ReportKind.LOST],
        "found": kinds[ReportKind.FOUND],
        "matches": len(matches),
        "returned": sum(1 for r in reports if r.status is ReportStatus.RESOLVED) // 2,
    }


class FirestoreRepository:
    """Firestore-backed store (Native mode). Collections: reports, matches, notifications."""

    def __init__(self, project_id: str) -> None:
        from google.cloud import firestore  # lazy: not needed for tests

        self._db = firestore.Client(project=project_id or None)
        self._filter = firestore.FieldFilter

    def _col(self, name: str):
        return self._db.collection(name)

    def save_report(self, report: Report) -> None:
        self._col("reports").document(report.id).set(report.model_dump(mode="json"))

    def get_report(self, report_id: str) -> Report | None:
        snap = self._col("reports").document(report_id).get()
        return Report.model_validate(snap.to_dict()) if snap.exists else None

    def active_reports(self, kind: ReportKind) -> list[Report]:
        query = self._col("reports").where(filter=self._filter("kind", "==", kind.value)).limit(POOL_LIMIT)
        reports = [Report.model_validate(s.to_dict()) for s in query.stream()]
        active = [r for r in reports if r.status is not ReportStatus.RESOLVED]
        return sorted(active, key=lambda r: r.created_at, reverse=True)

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

    def stats(self) -> dict[str, int]:
        reports = [Report.model_validate(s.to_dict()) for s in self._col("reports").limit(POOL_LIMIT * 2).stream()]
        matches = [Match.model_validate(s.to_dict()) for s in self._col("matches").limit(POOL_LIMIT * 2).stream()]
        return _stats(reports, matches)
