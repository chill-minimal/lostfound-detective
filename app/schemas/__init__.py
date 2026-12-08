"""Request and response shapes for the HTTP API, grouped by area."""

from app.schemas.accounts import AdminReport, CollegeCreated, CollegeIn, CollegeView, JoinIn, Me, MyReport
from app.schemas.campus import Health, Insights, Meta, Stats, ZoneActivity
from app.schemas.reports import (
    AnswersIn,
    ClaimStarted,
    HandoverIn,
    MatchView,
    OwnerReport,
    ReportCreated,
    ReportForm,
    VerificationOut,
)

__all__ = [
    "AdminReport",
    "AnswersIn",
    "ClaimStarted",
    "CollegeCreated",
    "CollegeIn",
    "CollegeView",
    "HandoverIn",
    "Health",
    "Insights",
    "JoinIn",
    "MatchView",
    "Me",
    "Meta",
    "MyReport",
    "OwnerReport",
    "ReportCreated",
    "ReportForm",
    "Stats",
    "VerificationOut",
    "ZoneActivity",
]
