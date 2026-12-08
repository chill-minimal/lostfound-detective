"""Notifier agent: writes in-app notifications to each affected report's inbox."""

from __future__ import annotations

from app.models import Match, Notification
from app.services.repository import Repository


class NotifierAgent:
    """Sends in-app notifications to the people behind each report."""

    name = "Notifier agent"

    def __init__(self, repo: Repository) -> None:
        self._repo = repo

    def notify(self, report_id: str, message: str) -> Notification:
        """Store a notification for a report and return it."""
        notification = Notification(report_id=report_id, message=message)
        self._repo.add_notification(notification)
        return notification

    def announce_match(self, match: Match) -> None:
        """Tell both sides that a candidate match was found."""
        pct = round(match.score * 100)
        self.notify(
            match.lost_id,
            f"Possible match found ({pct}% confidence). Answer the ownership questions to claim it.",
        )
        self.notify(
            match.found_id,
            f"An owner may have been found for the item you handed in ({pct}% confidence). "
            "We'll let you know once they pass verification.",
        )
