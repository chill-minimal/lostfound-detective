"""Shapes for signed-in users, colleges and the admin listing."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.models import (
    ReportPublic,
)


class CollegeView(BaseModel):
    """Public fields of a college."""

    id: str
    name: str
    code: str


class Me(BaseModel):
    """The signed-in user, their college and role."""

    email: str
    name: str
    picture: str
    college: CollegeView | None
    role: str | None
    super_admin: bool


class JoinIn(BaseModel):
    """A college code to join with."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=4, max_length=40)


class CollegeIn(BaseModel):
    """A new college, created by a super admin."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=80)
    code: str = Field(min_length=4, max_length=20, pattern=r"^[A-Za-z0-9-]+$")


class CollegeCreated(BaseModel):
    """A created college and its admin code (shown once)."""

    college: CollegeView
    admin_code: str = Field(description="Shown once. Share it with the college's admins.")


class AdminReport(BaseModel):
    """One row of the admin listing."""

    report: ReportPublic
    college: str
    reported_by: str
    email: str
    matches: int


class MyReport(BaseModel):
    """One of the signed-in user's own reports."""

    report: ReportPublic
    matches: int
    verified: bool
    returned: bool
