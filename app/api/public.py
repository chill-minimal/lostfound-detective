"""Read-only endpoints anyone can call: health, metadata, stats, insights and the board."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.api.context import Context, CurrentUser
from app.campus import ZONES
from app.models import Category, ReportKind, ReportPublic, utc_now
from app.schemas import Health, Insights, Meta, Stats
from app.services import queries

router = APIRouter(prefix="/api", tags=["public"])

ShortText = Annotated[str, Query(max_length=60)]
ZoneName = Annotated[str, Query(max_length=40)]


@router.get("/health", response_model=Health, include_in_schema=False)
def health() -> Health:
    """Liveness check for Cloud Run and uptime monitors."""
    return Health(status="ok", time=utc_now())


@router.get("/meta", response_model=Meta)
def meta(ctx: Context) -> Meta:
    """Campus zones, item categories and which optional features are switched on."""
    return Meta(
        zones=list(ZONES),
        categories=[c.value for c in Category],
        ai_enabled=ctx.coordinator.intake.uses_ai,
        google_client_id=ctx.settings.google_client_id if ctx.sign_in_enabled else "",
        sign_in_required=ctx.sign_in_required,
    )


@router.get("/stats", response_model=Stats)
def stats(ctx: Context, user: CurrentUser) -> Stats:
    """Counts of lost, found, matched and returned items for the caller's college."""
    college_id = ctx.scope_of(user)
    return ctx.cache.get_or_build(f"stats:{college_id}", lambda: Stats(**ctx.coordinator.repo.stats(college_id)))


@router.get("/insights", response_model=Insights)
def insights(ctx: Context, user: CurrentUser) -> Insights:
    """Open reports per campus zone and the category mix, for the campus map."""
    college_id = ctx.scope_of(user)
    return ctx.cache.get_or_build(f"insights:{college_id}", lambda: queries.insights(ctx.coordinator.repo, college_id))


@dataclass(frozen=True, slots=True)
class BoardQuery:
    """Board filters and paging, read from the query string."""

    kind: ReportKind = ReportKind.FOUND
    category: Category | None = None
    zone: ZoneName = ""
    q: ShortText = ""
    limit: Annotated[int, Query(ge=1, le=queries.BOARD_LIMIT)] = queries.BOARD_LIMIT
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0


@router.get("/board", response_model=list[ReportPublic])
def board(ctx: Context, user: CurrentUser, query: Annotated[BoardQuery, Depends()]) -> list[ReportPublic]:
    """Open reports, filterable by kind, category, zone and free text, with limit/offset paging.

    Private details are never included.
    """
    flt = queries.BoardFilter(kind=query.kind, category=query.category, zone=query.zone, q=query.q)
    return queries.board(ctx.coordinator.repo, ctx.scope_of(user), flt, limit=query.limit, offset=query.offset)


@router.get("/reports/{report_id}/image", include_in_schema=False)
def report_image(ctx: Context, report_id: str) -> Response:
    """An item photo, streamed from private storage."""
    report = ctx.coordinator.repo.get_report(report_id)
    stored = ctx.coordinator.images.get(report.image_id) if report and report.image_id else None
    if stored is None:
        raise HTTPException(404, "Image not found.")
    data, mime = stored
    return Response(data, media_type=mime, headers={"Cache-Control": "private, max-age=3600"})
