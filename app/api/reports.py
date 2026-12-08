"""Filing reports and the claim -> verify -> handover workflow."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated, Final

from fastapi import APIRouter, Form, HTTPException, Response, UploadFile

from app.agents.workflow import NewReport
from app.api.context import AppContext, Context, CurrentUser, OwnerAccess
from app.auth import User
from app.campus import is_known_zone
from app.colleges import DEMO_COLLEGE_ID
from app.models import ReportKind, ReportPublic, utc_now
from app.schemas import (
    AnswersIn,
    ClaimStarted,
    HandoverIn,
    OwnerReport,
    ReportCreated,
    ReportForm,
    VerificationOut,
)
from app.services import queries
from app.services.images import ImageRejectedError, detect_image_type
from app.text import clean

router = APIRouter(prefix="/api", tags=["reports"])

MAX_REPORT_AGE: Final[timedelta] = timedelta(days=60)
FUTURE_SLACK: Final[timedelta] = timedelta(hours=1)
MIN_SECRET_LENGTH: Final[int] = 8


def _report_time(occurred_at: datetime) -> datetime:
    """Normalise to UTC and reject dates in the future or older than 60 days."""
    when = occurred_at if occurred_at.tzinfo else occurred_at.replace(tzinfo=UTC)
    now = utc_now()
    if when > now + FUTURE_SLACK or when < now - MAX_REPORT_AGE:
        raise HTTPException(422, "The date must be within the last 60 days.")
    return when


def _new_report(ctx: AppContext, form: ReportForm, user: User | None) -> NewReport:
    """Check who may file and what they sent, and turn the form into a clean `NewReport`."""
    if ctx.sign_in_required and user is None:
        raise HTTPException(401, "Sign in with Google to file a report.")
    member = ctx.colleges.membership(user)
    if ctx.sign_in_required and member is None:
        raise HTTPException(403, "Enter your college code before filing a report.")
    if not is_known_zone(form.zone):
        raise HTTPException(422, "Please choose a campus location from the list.")
    secret = clean(form.private_details, 500)
    if form.kind is ReportKind.FOUND and len(secret) < MIN_SECRET_LENGTH:
        raise HTTPException(422, "Add a hidden detail only the owner would know (at least 8 characters).")
    return NewReport(
        kind=form.kind,
        description=clean(form.description, 1000),
        zone=form.zone,
        occurred_at=_report_time(form.occurred_at),
        contact_name=clean(form.contact_name, 60),
        location_detail=clean(form.location_detail, 120),
        private_details=secret,
        owner_sub=user.sub if user else "",
        owner_email=user.email if user else "",
        college_id=member.college_id if member else DEMO_COLLEGE_ID,
    )


async def _read_image(upload: UploadFile | None, max_bytes: int) -> tuple[bytes, str] | None:
    """Read an optional photo, trusting its magic bytes rather than the browser's content type."""
    if upload is None or not upload.filename:
        return None
    data = await upload.read(max_bytes + 1)
    try:
        return data, detect_image_type(data, max_bytes)
    except ImageRejectedError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/reports", response_model=ReportCreated, status_code=201)
async def create_report(
    ctx: Context,
    form: Annotated[ReportForm, Form()],
    user: CurrentUser,
) -> ReportCreated:
    """File a lost or found report. The agents extract attributes, match, and notify in one pass."""
    new = _new_report(ctx, form, user)
    photo = await _read_image(form.image, ctx.settings.max_upload_bytes)
    data, mime = photo if photo else (None, None)
    result = ctx.coordinator.submit_report(new, image=data, mime_type=mime)
    ctx.cache.clear()
    return ReportCreated(
        report=ReportPublic.of(result.report),
        tracking_code=result.token,
        matches=queries.match_views(ctx.coordinator.repo, result.report, result.matches),
        trace=result.report.trace,
    )


@router.get("/reports/{report_id}", response_model=OwnerReport)
def owner_report(ctx: Context, report_id: str, access: OwnerAccess) -> OwnerReport:
    """A report with its matches, notifications and agent trace. Owner only."""
    view = ctx.coordinator.owner_view(report_id, access)
    return OwnerReport(
        report=ReportPublic.of(view.report),
        contact_name=view.report.contact_name,
        matches=[queries.owner_match(view.report, m, other) for m, other in view.matches],
        notifications=view.notifications,
        trace=view.report.trace,
    )


@router.post("/matches/{match_id}/claim", response_model=ClaimStarted)
def start_claim(ctx: Context, match_id: str, access: OwnerAccess) -> ClaimStarted:
    """The owner of the lost report asks for ownership questions about a candidate."""
    questions = ctx.coordinator.claims.start_claim(match_id, access)
    return ClaimStarted(match_id=match_id, questions=questions)


@router.post("/matches/{match_id}/verify", response_model=VerificationOut)
def verify_claim(ctx: Context, match_id: str, body: AnswersIn, access: OwnerAccess) -> VerificationOut:
    """Grade the owner's answers against the finder's hidden detail. Three attempts, then the claim locks."""
    result = ctx.coordinator.claims.verify_claim(match_id, access, body.cleaned())
    ctx.cache.clear()
    return VerificationOut(
        passed=result.passed,
        confidence=result.confidence,
        feedback=result.feedback,
        attempts_left=result.attempts_left,
        pickup_code=result.pickup_code,
        handover_zone=result.handover_zone,
        handover_detail=result.handover_detail,
    )


@router.post("/matches/{match_id}/handover", status_code=204)
def handover(ctx: Context, match_id: str, body: HandoverIn, access: OwnerAccess) -> Response:
    """The finder confirms the item went back, using the owner's pickup code."""
    ctx.coordinator.claims.confirm_handover(match_id, access, body.pickup_code)
    ctx.cache.clear()
    return Response(status_code=204)
