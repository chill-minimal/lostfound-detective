"""Shared application state and the request dependencies the routers use.

`create_app` builds one `AppContext` and stores it on `app.state`. Routers never
reach for globals: they declare what they need (`Context`, `CurrentUser`,
`OwnerAccess`, `AdminUser`) and FastAPI injects it.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Annotated, Final, TypeVar, cast

from fastapi import Depends, Header, HTTPException, Request

from app.agents.coordinator import Coordinator
from app.agents.workflow import Access
from app.auth import TokenVerifier, User
from app.colleges import DEMO_COLLEGE_ID, CollegeService, Member, Role
from app.config import Settings

T = TypeVar("T")

CACHE_TTL_SECONDS: Final[float] = 15.0


class TTLCache:
    """Small thread-safe memo for summaries that may be a few seconds stale (stats, insights)."""

    def __init__(self, ttl: float = CACHE_TTL_SECONDS, clock: Callable[[], float] = time.monotonic) -> None:
        self._ttl = ttl
        self._clock = clock
        self._items: dict[str, tuple[float, object]] = {}
        self._lock = threading.Lock()

    def get_or_build(self, key: str, build: Callable[[], T]) -> T:
        """Return the cached value for `key`, rebuilding it once it is older than the TTL."""
        now = self._clock()
        with self._lock:
            hit = self._items.get(key)
        if hit and now - hit[0] < self._ttl:
            return cast("T", hit[1])
        value = build()
        with self._lock:
            self._items[key] = (now, value)
        return value

    def clear(self) -> None:
        """Drop every cached value (called after each write)."""
        with self._lock:
            self._items.clear()


@dataclass(slots=True)
class AppContext:
    """Everything a request handler needs, built once per application."""

    settings: Settings
    coordinator: Coordinator
    colleges: CollegeService
    verifier: TokenVerifier | None
    cache: TTLCache = field(default_factory=TTLCache)

    @property
    def sign_in_enabled(self) -> bool:
        """True when Google Sign-In is configured."""
        return self.verifier is not None

    @property
    def sign_in_required(self) -> bool:
        """True when filing a report requires a signed-in account."""
        return self.sign_in_enabled and self.settings.require_sign_in

    def scope_of(self, user: User | None) -> str:
        """Which college's data a request sees: the user's own college, else the demo campus."""
        member = self.colleges.membership(user)
        return member.college_id if member else DEMO_COLLEGE_ID


def get_context(request: Request) -> AppContext:
    """The application's shared context, injected into handlers."""
    return cast("AppContext", request.app.state.context)


Context = Annotated[AppContext, Depends(get_context)]
BearerHeader = Annotated[str | None, Header(alias="Authorization", max_length=4096)]
TrackingCode = Annotated[str | None, Header(alias="X-Tracking-Code", max_length=64)]


def current_user(ctx: Context, authorization: BearerHeader = None) -> User | None:
    """The signed-in Google user, or None when anonymous. A bad or expired token is a 401."""
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip() or ctx.verifier is None:
        raise HTTPException(401, "Sign in again to continue.")
    user = ctx.verifier.verify(token.strip())
    if user is None:
        raise HTTPException(401, "Your sign-in has expired. Please sign in again.")
    return user


CurrentUser = Annotated[User | None, Depends(current_user)]


def signed_in_user(user: CurrentUser) -> User:
    """Like `current_user`, but anonymous requests are rejected."""
    if user is None:
        raise HTTPException(401, "Sign in with Google to continue.")
    return user


SignedInUser = Annotated[User, Depends(signed_in_user)]


def owner_access(user: CurrentUser, tracking_code: TrackingCode = None) -> Access:
    """Proof of ownership for a report: its tracking code, or the Google account that filed it."""
    return Access(token=tracking_code or "", user_sub=user.sub if user else "")


OwnerAccess = Annotated[Access, Depends(owner_access)]


@dataclass(frozen=True, slots=True)
class AdminScope:
    """An admin request: who is asking and which colleges they may see."""

    user: User
    member: Member | None
    is_super: bool

    @property
    def own_college(self) -> str:
        """The admin's own college, or an empty string for a super admin without one."""
        return self.member.college_id if self.member else ""


def admin_user(ctx: Context, user: SignedInUser) -> AdminScope:
    """Super admins and college admins only."""
    member = ctx.colleges.membership(user)
    is_super = ctx.colleges.is_super(user)
    if not is_super and not (member and member.role is Role.ADMIN):
        raise HTTPException(403, "Admins only.")
    return AdminScope(user=user, member=member, is_super=is_super)


AdminUser = Annotated[AdminScope, Depends(admin_user)]
