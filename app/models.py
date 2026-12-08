"""Domain models shared by the agents, the storage layer and the API."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    """The current time in UTC."""
    return datetime.now(UTC)


def new_id(prefix: str) -> str:
    """A short random ID with a readable prefix, e.g. rep_x8Kp2."""
    return f"{prefix}_{secrets.token_urlsafe(9)}"


class ReportKind(StrEnum):
    """Whether a report is about a lost item or a found one."""

    LOST = "lost"
    FOUND = "found"

    @property
    def opposite(self) -> ReportKind:
        """The kind a report is matched against."""
        return ReportKind.FOUND if self is ReportKind.LOST else ReportKind.LOST


class Category(StrEnum):
    """Item categories the Intake agent can assign."""

    ELECTRONICS = "electronics"
    ID_CARD = "id_card"
    WALLET = "wallet"
    KEYS = "keys"
    BAG = "bag"
    BOOKS = "books"
    CLOTHING = "clothing"
    ACCESSORIES = "accessories"
    BOTTLE = "bottle"
    OTHER = "other"


class ReportStatus(StrEnum):
    """Where a report is in its life: open, matched to a verified owner, or resolved."""

    OPEN = "open"
    MATCHED = "matched"
    RESOLVED = "resolved"


class MatchStatus(StrEnum):
    """Where a candidate match is in the claim workflow."""

    PROPOSED = "proposed"
    VERIFYING = "verifying"
    VERIFIED = "verified"
    LOCKED = "locked"
    RETURNED = "returned"


class ItemAttributes(BaseModel):
    """Structured description of an item, produced by the Intake agent."""

    category: Category = Category.OTHER
    title: str = Field(default="Unlabelled item", max_length=80)
    color: str = Field(default="", max_length=40)
    brand: str = Field(default="", max_length=40)
    features: list[str] = Field(default_factory=list, max_length=8)
    keywords: list[str] = Field(default_factory=list, max_length=16)


class AgentEvent(BaseModel):
    """One step in the visible agent trace."""

    agent: str
    action: str
    detail: str = ""
    duration_ms: int | None = None
    at: datetime = Field(default_factory=utc_now)


class Report(BaseModel):
    """A lost or found report as stored. Never returned to clients directly."""

    id: str = Field(default_factory=lambda: new_id("rep"))
    kind: ReportKind
    status: ReportStatus = ReportStatus.OPEN
    description: str
    zone: str
    location_detail: str = ""
    occurred_at: datetime
    created_at: datetime = Field(default_factory=utc_now)
    contact_name: str
    private_details: str = ""
    attributes: ItemAttributes = Field(default_factory=ItemAttributes)
    image_id: str | None = None
    embedding: list[float] = Field(default_factory=list)
    token_hash: str
    owner_sub: str = ""
    owner_email: str = ""
    college_id: str = ""
    trace: list[AgentEvent] = Field(default_factory=list)


class ReportPublic(BaseModel):
    """Safe view of a report: no contact details, token or private details."""

    id: str
    kind: ReportKind
    status: ReportStatus
    description: str
    zone: str
    location_detail: str
    occurred_at: datetime
    created_at: datetime
    attributes: ItemAttributes
    has_image: bool

    @classmethod
    def of(cls, report: Report) -> ReportPublic:
        """The public view of a report, without private details or owner data."""
        return cls(
            id=report.id,
            kind=report.kind,
            status=report.status,
            description=report.description,
            zone=report.zone,
            location_detail=report.location_detail,
            occurred_at=report.occurred_at,
            created_at=report.created_at,
            attributes=report.attributes,
            has_image=report.image_id is not None,
        )


class ScoreBreakdown(BaseModel):
    """Each matching signal scored from 0 to 1."""

    category: float
    attributes: float
    text: float
    time: float
    location: float
    semantic: float | None = None


class Verdict(StrEnum):
    """The Detective's verdict on a candidate pair."""

    SAME = "same"
    POSSIBLY_SAME = "possibly_same"
    DIFFERENT = "different"


class DetectiveNote(BaseModel):
    """The Detective agent's side-by-side judgement of a candidate pair."""

    verdict: Verdict
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = Field(max_length=400)
    compared_photos: bool = False


class Match(BaseModel):
    """A candidate pairing between a lost report and a found report."""

    id: str = Field(default_factory=lambda: new_id("mat"))
    lost_id: str
    found_id: str
    score: float
    breakdown: ScoreBreakdown
    reasons: list[str] = Field(default_factory=list)
    detective: DetectiveNote | None = None
    status: MatchStatus = MatchStatus.PROPOSED
    questions: list[str] = Field(default_factory=list)
    attempts: int = 0
    pickup_code: str | None = None
    created_at: datetime = Field(default_factory=utc_now)


class Notification(BaseModel):
    """An in-app message for the person behind a report."""

    id: str = Field(default_factory=lambda: new_id("ntf"))
    report_id: str
    message: str
    created_at: datetime = Field(default_factory=utc_now)
