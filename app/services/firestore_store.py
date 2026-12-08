"""Firestore storage (Native mode) for production."""

from __future__ import annotations

from typing import TYPE_CHECKING, override

from app.colleges import College, Member
from app.models import Match, Notification, Report, ReportKind, ReportStatus
from app.services.repository import Repository
from app.services.store_common import ADMIN_LIMIT, POOL_LIMIT, count_stats, in_college

if TYPE_CHECKING:
    from google.cloud.firestore import CollectionReference


class FirestoreRepository(Repository):
    """Firestore-backed store (Native mode).

    Collections: reports, matches, notifications, colleges, members.
    """

    def __init__(self, project_id: str) -> None:
        from google.cloud import firestore  # lazy: not needed for tests

        self._db = firestore.Client(project=project_id or None)
        self._filter = firestore.FieldFilter

    def _col(self, name: str) -> CollectionReference:
        return self._db.collection(name)

    @override
    def save_report(self, report: Report) -> None:
        self._col("reports").document(report.id).set(report.model_dump(mode="json"))

    @override
    def get_report(self, report_id: str) -> Report | None:
        snap = self._col("reports").document(report_id).get()
        return Report.model_validate(snap.to_dict()) if snap.exists else None

    @override
    def active_reports(self, kind: ReportKind, college_id: str | None = None) -> list[Report]:
        query = self._col("reports").where(filter=self._filter("kind", "==", kind.value)).limit(POOL_LIMIT * 2)
        reports = [Report.model_validate(s.to_dict()) for s in query.stream()]
        active = [r for r in reports if r.status is not ReportStatus.RESOLVED and in_college(r, college_id)]
        return sorted(active, key=lambda r: r.created_at, reverse=True)[:POOL_LIMIT]

    @override
    def all_reports(self, college_id: str | None = None) -> list[Report]:
        reports = [Report.model_validate(s.to_dict()) for s in self._col("reports").limit(ADMIN_LIMIT * 2).stream()]
        scoped = [r for r in reports if in_college(r, college_id)]
        return sorted(scoped, key=lambda r: r.created_at, reverse=True)[:ADMIN_LIMIT]

    @override
    def reports_by_owner(self, owner_sub: str) -> list[Report]:
        if not owner_sub:
            return []
        query = self._col("reports").where(filter=self._filter("owner_sub", "==", owner_sub)).limit(100)
        mine = [Report.model_validate(s.to_dict()) for s in query.stream()]
        return sorted(mine, key=lambda r: r.created_at, reverse=True)

    @override
    def save_match(self, match: Match) -> None:
        self._col("matches").document(match.id).set(match.model_dump(mode="json"))

    @override
    def get_match(self, match_id: str) -> Match | None:
        snap = self._col("matches").document(match_id).get()
        return Match.model_validate(snap.to_dict()) if snap.exists else None

    @override
    def matches_for(self, report_id: str) -> list[Match]:
        found: dict[str, Match] = {}
        for field in ("lost_id", "found_id"):
            query = self._col("matches").where(filter=self._filter(field, "==", report_id))
            for snap in query.stream():
                match = Match.model_validate(snap.to_dict())
                found[match.id] = match
        return sorted(found.values(), key=lambda m: m.score, reverse=True)

    @override
    def add_notification(self, notification: Notification) -> None:
        self._col("notifications").document(notification.id).set(notification.model_dump(mode="json"))

    @override
    def notifications_for(self, report_id: str) -> list[Notification]:
        query = self._col("notifications").where(filter=self._filter("report_id", "==", report_id))
        items = [Notification.model_validate(s.to_dict()) for s in query.stream()]
        return sorted(items, key=lambda n: n.created_at, reverse=True)

    @override
    def stats(self, college_id: str | None = None) -> dict[str, int]:
        reports = [Report.model_validate(s.to_dict()) for s in self._col("reports").limit(POOL_LIMIT * 2).stream()]
        matches = [Match.model_validate(s.to_dict()) for s in self._col("matches").limit(POOL_LIMIT * 2).stream()]
        return count_stats([r for r in reports if in_college(r, college_id)], matches)

    @override
    def save_college(self, college: College) -> None:
        self._col("colleges").document(college.id).set(college.model_dump(mode="json"))

    @override
    def get_college(self, college_id: str) -> College | None:
        snap = self._col("colleges").document(college_id).get()
        return College.model_validate(snap.to_dict()) if snap.exists else None

    def _college_where(self, field: str, value: str) -> College | None:
        snaps = list(self._col("colleges").where(filter=self._filter(field, "==", value)).limit(1).stream())
        return College.model_validate(snaps[0].to_dict()) if snaps else None

    @override
    def college_by_code(self, code: str) -> College | None:
        return self._college_where("code", code)

    @override
    def college_by_admin_hash(self, admin_code_hash: str) -> College | None:
        return self._college_where("admin_code_hash", admin_code_hash)

    @override
    def list_colleges(self) -> list[College]:
        colleges = [College.model_validate(s.to_dict()) for s in self._col("colleges").limit(500).stream()]
        return sorted(colleges, key=lambda c: c.created_at)

    @override
    def save_member(self, member: Member) -> None:
        self._col("members").document(member.sub).set(member.model_dump(mode="json"))

    @override
    def get_member(self, sub: str) -> Member | None:
        snap = self._col("members").document(sub).get()
        return Member.model_validate(snap.to_dict()) if snap.exists else None
