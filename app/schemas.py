"""Request and response shapes for the HTTP API."""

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
    report: ReportPublic
    tracking_code: str = Field(description="Shown once. Needed to view or claim matches.")
    matches: list[MatchView]
    trace: list[AgentEvent]


class OwnerReport(BaseModel):
    report: ReportPublic
    contact_name: str
    matches: list[MatchView]
    notifications: list[Notification]
    trace: list[AgentEvent]


class ClaimStarted(BaseModel):
    match_id: str
    questions: list[str]


class AnswersIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answers: list[str] = Field(min_length=1, max_length=3)

    def cleaned(self) -> list[str]:
        return [a.strip()[:300] for a in self.answers]


class VerificationOut(BaseModel):
    passed: bool
    confidence: float
    feedback: str
    attempts_left: int
    pickup_code: str | None
    handover_zone: str | None
    handover_detail: str | None


class HandoverIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pickup_code: str = Field(min_length=6, max_length=6, pattern=r"^[A-Za-z0-9]{6}$")


class ZoneActivity(BaseModel):
    name: str
    x: float
    y: float
    lost: int
    found: int


class Insights(BaseModel):
    zones: list[ZoneActivity]
    categories: dict[str, int]
    hotspot: str | None


class Meta(BaseModel):
    zones: list[str]
    categories: list[str]
    ai_enabled: bool
    google_client_id: str = ""
    sign_in_required: bool = False


class CollegeView(BaseModel):
    id: str
    name: str
    code: str


class Me(BaseModel):
    email: str
    name: str
    picture: str
    college: CollegeView | None
    role: str | None
    super_admin: bool


class JoinIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=4, max_length=40)


class CollegeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=80)
    code: str = Field(min_length=4, max_length=20, pattern=r"^[A-Za-z0-9-]+$")


class CollegeCreated(BaseModel):
    college: CollegeView
    admin_code: str = Field(description="Shown once. Share it with the college's admins.")


class AdminReport(BaseModel):
    report: ReportPublic
    college: str
    reported_by: str
    email: str
    matches: int


class MyReport(BaseModel):
    report: ReportPublic
    matches: int
    verified: bool
    returned: bool


class Stats(BaseModel):
    lost: int
    found: int
    matches: int
    returned: int


class Health(BaseModel):
    status: str
    time: datetime
