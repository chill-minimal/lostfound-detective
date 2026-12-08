"""Shared workflow types: requests, results, errors and ownership checks used by the coordinator."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from app.models import AgentEvent, Match, MatchStatus, Notification, Report, ReportKind, ReportStatus
from app.services.repository import Repository

PICKUP_ALPHABET: Final[str] = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I confusion
PICKUP_LENGTH: Final[int] = 6


class WorkflowError(Exception):
    """A request the workflow refuses; `status_code` maps it onto HTTP."""

    status_code = 400


class NotFoundError(WorkflowError):
    """The report or match does not exist (HTTP 404)."""

    status_code = 404


class ForbiddenError(WorkflowError):
    """The caller does not own this report or match (HTTP 403)."""

    status_code = 403


class ConflictError(WorkflowError):
    """The request clashes with the current state, e.g. an already claimed item (HTTP 409)."""

    status_code = 409


@dataclass(frozen=True, slots=True)
class Access:
    """Who is asking: a holder of the tracking code, a signed-in Google user, or both."""

    token: str = ""
    user_sub: str = ""


@dataclass(slots=True)
class NewReport:
    """A validated report, ready for the agents."""

    kind: ReportKind
    description: str
    zone: str
    occurred_at: datetime
    contact_name: str
    location_detail: str = ""
    private_details: str = ""
    owner_sub: str = ""
    owner_email: str = ""
    college_id: str = ""


@dataclass(slots=True)
class SubmitResult:
    """A filed report with its one-time tracking code and candidate matches."""

    report: Report
    token: str
    matches: list[Match]


@dataclass(slots=True)
class OwnerView:
    """A report as its owner sees it: matches with their counterparts, and notifications."""

    report: Report
    matches: list[tuple[Match, Report]]
    notifications: list[Notification]


@dataclass(slots=True)
class VerifyResult:
    """Outcome of grading a claim: pass or fail, attempts left, and pickup details on success."""

    passed: bool
    confidence: float
    feedback: str
    attempts_left: int
    pickup_code: str | None
    handover_zone: str | None
    handover_detail: str | None


def elapsed_ms(started: float) -> int:
    """Milliseconds since a `time.perf_counter()` reading, for the agent trace."""
    return round((time.perf_counter() - started) * 1000)


def hash_token(token: str) -> str:
    """Tracking codes are stored only as SHA-256 hashes."""
    return hashlib.sha256(token.encode()).hexdigest()


def new_pickup_code() -> str:
    """A 6-character code that is easy to read aloud at the help desk."""
    return "".join(secrets.choice(PICKUP_ALPHABET) for _ in range(PICKUP_LENGTH))


def require_owner(report: Report, access: Access) -> None:
    """Allow the Google account that filed the report, or whoever holds its tracking code."""
    if access.user_sub and report.owner_sub and hmac.compare_digest(report.owner_sub, access.user_sub):
        return
    if access.token and hmac.compare_digest(report.token_hash, hash_token(access.token)):
        return
    raise ForbiddenError(
        "You don't have access to this report. Sign in with the account that filed it, or use its tracking code."
    )


def require_claimable(match: Match, found: Report) -> None:
    """A claim can start only on an open match whose found item is still unclaimed."""
    if match.status in (MatchStatus.LOCKED, MatchStatus.RETURNED, MatchStatus.VERIFIED):
        raise ConflictError(f"This match is already {match.status.value}.")
    if found.status is not ReportStatus.OPEN:
        raise ConflictError("This item has already been claimed by someone else.")


def append_trace(repo: Repository, report_id: str, event: AgentEvent) -> None:
    """Record an agent step on a stored report (ignored if the report is gone)."""
    report = repo.get_report(report_id)
    if report is not None:
        report.trace.append(event)
        repo.save_report(report)


def open_counterparts(repo: Repository, kind: ReportKind, college_id: str) -> list[Report]:
    """Unclaimed reports of the opposite kind in a college: the pool a new report is matched against.

    An item already verified for someone else is excluded, so it is never offered twice.
    """
    return [r for r in repo.active_reports(kind.opposite, college_id) if r.status is ReportStatus.OPEN]
