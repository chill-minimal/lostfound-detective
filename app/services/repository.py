"""Persistence contract. Firestore in production, an in-memory store for local runs and tests."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from app.models import Match, Notification, Report, ReportKind

if TYPE_CHECKING:
    from app.colleges import College, Member


class Repository(Protocol):
    """Storage contract shared by the in-memory and Firestore backends."""

    def save_report(self, report: Report) -> None:
        """Insert or replace a report."""

    def get_report(self, report_id: str) -> Report | None:
        """The report with this ID, or None."""

    def active_reports(self, kind: ReportKind, college_id: str | None = None) -> list[Report]:
        """Reports of one kind that are not yet resolved, newest first, optionally in one college."""

    def all_reports(self, college_id: str | None = None) -> list[Report]:
        """Every report, newest first, optionally in one college (admin listing)."""

    def reports_by_owner(self, owner_sub: str) -> list[Report]:
        """Reports filed by one signed-in Google account, newest first."""

    def save_match(self, match: Match) -> None:
        """Insert or replace a match."""

    def get_match(self, match_id: str) -> Match | None:
        """The match with this ID, or None."""

    def matches_for(self, report_id: str) -> list[Match]:
        """Matches involving a report on either side, best score first."""

    def add_notification(self, notification: Notification) -> None:
        """Store an in-app notification."""

    def notifications_for(self, report_id: str) -> list[Notification]:
        """Notifications for a report, newest first."""

    def stats(self, college_id: str | None = None) -> dict[str, int]:
        """Lost, found, matched and returned counts, optionally for one college."""

    def save_college(self, college: College) -> None:
        """Insert or replace a college."""

    def get_college(self, college_id: str) -> College | None:
        """The college with this ID, or None."""

    def college_by_code(self, code: str) -> College | None:
        """The college whose student code this is, or None."""

    def college_by_admin_hash(self, admin_code_hash: str) -> College | None:
        """The college whose hashed admin code this is, or None."""

    def list_colleges(self) -> list[College]:
        """All colleges, oldest first."""

    def save_member(self, member: Member) -> None:
        """Insert or replace a user's college membership."""

    def get_member(self, sub: str) -> Member | None:
        """The membership of a Google account, or None."""
