"""Colleges (tenants) and memberships.

Every report belongs to one college. A signed-in user joins a college with its
student code, or with its admin code to become that college's admin. Super admins
(configured by email) create colleges and can see every college.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Final

from pydantic import BaseModel, Field

from app.auth import User
from app.models import new_id, utc_now

if TYPE_CHECKING:
    from app.services.repository import Repository

DEMO_COLLEGE_ID: Final[str] = "col_demo"
DEMO_STUDENT_CODE: Final[str] = "DEMO2026"
DEMO_ADMIN_CODE: Final[str] = "DEMOADMIN"  # published on the site so validators can try the admin view
CODE_PATTERN = re.compile(r"^[A-Z0-9-]{4,20}$")


class Role(StrEnum):
    """A user's role in their college."""

    MEMBER = "member"
    ADMIN = "admin"


class College(BaseModel):
    """A tenant: every report belongs to exactly one college."""

    id: str = Field(default_factory=lambda: new_id("col"))
    name: str = Field(min_length=2, max_length=80)
    code: str
    admin_code_hash: str
    created_at: datetime = Field(default_factory=utc_now)


class Member(BaseModel):
    """A Google account's membership in a college."""

    sub: str
    email: str
    name: str
    college_id: str
    role: Role = Role.MEMBER
    joined_at: datetime = Field(default_factory=utc_now)


class CollegeError(ValueError):
    """Raised for an unknown, malformed or duplicate college code."""


def normalise_code(code: str) -> str:
    """Codes are compared upper-case without spaces."""
    return code.strip().upper().replace(" ", "")


def hash_code(code: str) -> str:
    """SHA-256 of a normalised code; admin codes are stored only this way."""
    return hashlib.sha256(normalise_code(code).encode()).hexdigest()


def college_of(report_college_id: str) -> str:
    """Reports filed before colleges existed belong to the demo college."""
    return report_college_id or DEMO_COLLEGE_ID


class CollegeService:
    """Creates colleges, handles joining with a code, and answers who may see what."""

    def __init__(self, repo: Repository, super_admins: frozenset[str]) -> None:
        self.repo = repo
        self.super_admins = super_admins

    def is_super(self, user: User | None) -> bool:
        """True for accounts listed in ADMIN_EMAILS."""
        return bool(user and user.email.lower() in self.super_admins)

    def ensure_demo(self) -> College:
        """Create the public test college on first start and return it."""
        demo = self.repo.get_college(DEMO_COLLEGE_ID)
        if demo is None:
            demo = College(
                id=DEMO_COLLEGE_ID,
                name="Demo Campus (test college)",
                code=DEMO_STUDENT_CODE,
                admin_code_hash=hash_code(DEMO_ADMIN_CODE),
            )
            self.repo.save_college(demo)
        return demo

    def create(self, name: str, code: str) -> tuple[College, str]:
        """Create a college; returns it with its admin code (shown only once)."""
        code = normalise_code(code)
        if not CODE_PATTERN.match(code):
            raise CollegeError("Codes use 4-20 letters, digits or dashes.")
        if self.repo.college_by_code(code) is not None:
            raise CollegeError("That college code is already taken.")
        admin_code = f"{code[:8]}-ADM-{secrets.token_hex(3).upper()}"
        college = College(name=name.strip(), code=code, admin_code_hash=hash_code(admin_code))
        self.repo.save_college(college)
        return college, admin_code

    def join(self, user: User, code: str) -> Member:
        """Join a college with its student code, or its admin code to become an admin."""
        code = normalise_code(code)
        college = self.repo.college_by_code(code)
        role = Role.MEMBER
        if college is None:
            college = self.repo.college_by_admin_hash(hash_code(code))
            role = Role.ADMIN
        if college is None:
            raise CollegeError("That code doesn't match any college. Check with your college admin.")
        member = Member(sub=user.sub, email=user.email, name=user.name, college_id=college.id, role=role)
        self.repo.save_member(member)
        return member

    def membership(self, user: User | None) -> Member | None:
        """The user's college membership, or None."""
        return self.repo.get_member(user.sub) if user else None

    def can_view(self, user: User | None, member: Member | None, college_id: str) -> bool:
        """True for super admins, and for admins of that college."""
        if self.is_super(user):
            return True
        return bool(member and member.role is Role.ADMIN and hmac.compare_digest(member.college_id, college_id))
