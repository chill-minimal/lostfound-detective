"""Shapes for filing reports and the claim -> verify -> handover workflow."""

from __future__ import annotations

from datetime import datetime

from fastapi import UploadFile
from pydantic import BaseModel, ConfigDict, Field

from app.agents.verifier import MAX_ATTEMPTS
from app.models import (
    AgentEvent,
    DetectiveNote,
    Match,
    MatchStatus,
    Notification,
    Report,
    ReportKind,
    ReportPublic,
    ScoreBreakdown,
)


class MatchView(BaseModel):
    """A candidate match as returned to a report's owner."""

    id: str
    score: float
    breakdown: ScoreBreakdown
    reasons: list[str]
    detective: DetectiveNote | None
    status: MatchStatus
    attempts_left: int
    counterpart: ReportPublic
    pickup_code: str | None = None
    handover_location: str | None = None

    @classmethod
    def of(cls, match: Match, counterpart: Report) -> MatchView:
        """Build the view of a match from the other side's report."""
        return cls(
            id=match.id,
            score=match.score,
            breakdown=match.breakdown,
            reasons=match.reasons,
            detective=match.detective,
            status=match.status,
            attempts_left=max(0, MAX_ATTEMPTS - match.attempts),
            counterpart=ReportPublic.of(counterpart),
        )


class ReportForm(BaseModel):
    """The multipart form a lost or found report is filed with (the photo travels alongside it)."""

    kind: ReportKind
    description: str = Field(min_length=10, max_length=1000)
    zone: str = Field(max_length=40, description="One of the campus zones from /api/meta.")
    occurred_at: datetime = Field(description="When it was lost or found; within the last 60 days.")
    contact_name: str = Field(min_length=2, max_length=60)
    location_detail: str = Field(default="", max_length=120)
    private_details: str = Field(
        default="", max_length=500, description="Found items: a detail only the owner would know. Never shown."
    )
    image: UploadFile | None = Field(default=None, description="Optional JPEG, PNG or WebP photo, up to 5 MB.")


class ReportCreated(BaseModel):
    """Response to filing a report. The tracking code is shown only once."""

    report: ReportPublic
    tracking_code: str = Field(description="Shown once. Needed to view or claim matches.")
    matches: list[MatchView]
    trace: list[AgentEvent]


class OwnerReport(BaseModel):
    """A report with its matches, notifications and agent trace, for its owner."""

    report: ReportPublic
    contact_name: str
    matches: list[MatchView]
    notifications: list[Notification]
    trace: list[AgentEvent]


class ClaimStarted(BaseModel):
    """Ownership questions for a claim."""

    match_id: str
    questions: list[str]


class AnswersIn(BaseModel):
    """A claimant's answers to the ownership questions."""

    model_config = ConfigDict(extra="forbid")

    answers: list[str] = Field(min_length=1, max_length=3)

    def cleaned(self) -> list[str]:
        """Answers trimmed and capped at 300 characters each."""
        return [a.strip()[:300] for a in self.answers]


class VerificationOut(BaseModel):
    """Result of grading a claim."""

    passed: bool
    confidence: float
    feedback: str
    attempts_left: int
    pickup_code: str | None
    handover_zone: str | None
    handover_detail: str | None


class HandoverIn(BaseModel):
    """The pickup code the finder enters to confirm the handover."""

    model_config = ConfigDict(extra="forbid")

    pickup_code: str = Field(min_length=6, max_length=6, pattern=r"^[A-Za-z0-9]{6}$")
