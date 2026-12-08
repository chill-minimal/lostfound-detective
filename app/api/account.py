"""The signed-in user's profile, college membership and own reports."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.context import AppContext, Context, SignedInUser
from app.auth import User
from app.colleges import College
from app.models import MatchStatus, ReportPublic, ReportStatus
from app.schemas import CollegeView, JoinIn, Me, MyReport

router = APIRouter(prefix="/api/me", tags=["account"])


def college_view(college: College) -> CollegeView:
    """Public fields of a college."""
    return CollegeView(id=college.id, name=college.name, code=college.code)


def profile(ctx: AppContext, user: User) -> Me:
    """The signed-in user's profile with their college and role."""
    member = ctx.colleges.membership(user)
    college = ctx.coordinator.repo.get_college(member.college_id) if member else None
    return Me(
        email=user.email,
        name=user.name,
        picture=user.picture,
        college=college_view(college) if college else None,
        role=member.role.value if member else None,
        super_admin=ctx.colleges.is_super(user),
    )


@router.get("", response_model=Me)
def me(ctx: Context, user: SignedInUser) -> Me:
    """Who is signed in, their college and their role."""
    return profile(ctx, user)


@router.post("/college", response_model=Me)
def join_college(ctx: Context, body: JoinIn, user: SignedInUser) -> Me:
    """Join a college with its student code, or its admin code to become a college admin."""
    ctx.colleges.join(user, body.code)
    ctx.cache.clear()
    return profile(ctx, user)


@router.get("/reports", response_model=list[MyReport])
def my_reports(ctx: Context, user: SignedInUser) -> list[MyReport]:
    """Reports filed from this Google account, on any device."""
    return [
        MyReport(
            report=ReportPublic.of(report),
            matches=len(matches),
            verified=any(m.status is MatchStatus.VERIFIED for m in matches),
            returned=report.status is ReportStatus.RESOLVED,
        )
        for report, matches in ctx.coordinator.reports_of(user.sub)
    ]
