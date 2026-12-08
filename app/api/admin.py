"""Admin endpoints: colleges and the all-reports listing with filters."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.api.account import college_view
from app.api.context import AdminUser, Context
from app.models import ReportKind, ReportStatus
from app.schemas import AdminReport, CollegeCreated, CollegeIn, CollegeView
from app.services import queries

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/colleges", response_model=list[CollegeView])
def list_colleges(ctx: Context, admin: AdminUser) -> list[CollegeView]:
    """Colleges this admin may see: all of them for a super admin, their own for a college admin."""
    return [
        college_view(c)
        for c in ctx.coordinator.repo.list_colleges()
        if ctx.colleges.can_view(admin.user, admin.member, c.id)
    ]


@router.post("/colleges", response_model=CollegeCreated, status_code=201)
def create_college(ctx: Context, body: CollegeIn, admin: AdminUser) -> CollegeCreated:
    """Create a college (super admins only). The admin code is returned once and stored only as a hash."""
    if not admin.is_super:
        raise HTTPException(403, "Only super admins can create colleges.")
    college, admin_code = ctx.colleges.create(body.name, body.code)
    return CollegeCreated(college=college_view(college), admin_code=admin_code)


@router.get("/reports", response_model=list[AdminReport])
def list_reports(
    ctx: Context,
    admin: AdminUser,
    college_id: Annotated[str, Query(max_length=40)] = "",
    kind: ReportKind | None = None,
    status: ReportStatus | None = None,
    q: Annotated[str, Query(max_length=60)] = "",
) -> list[AdminReport]:
    """Every report the admin may see. College admins are always pinned to their own college."""
    if not admin.is_super:
        college_id = admin.own_college
    if college_id and not ctx.colleges.can_view(admin.user, admin.member, college_id):
        raise HTTPException(403, "You can't view that college.")
    flt = queries.AdminFilter(college_id=college_id, kind=kind, status=status, q=q)
    return queries.admin_reports(ctx.coordinator.repo, flt)
