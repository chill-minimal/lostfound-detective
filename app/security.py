"""HTTP hardening: security headers and a small per-client rate limiter."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from typing import Final, override

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response
from starlette.types import ASGIApp

MAX_TRACKED_CLIENTS: Final[int] = 10_000
GOOGLE_SIGN_IN: Final[str] = "https://accounts.google.com/gsi/"

BASE_HEADERS: Final[dict[str, str]] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(self), geolocation=(), microphone=(), payment=(), usb=()",
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains; preload",
    "Cross-Origin-Resource-Policy": "same-origin",
}


def content_security_policy(*, sign_in: bool) -> str:
    """Strict CSP: everything from our own origin only.

    Google's sign-in button is the one third party. It is allowed only when sign-in is
    switched on, and it needs inline styles, so 'unsafe-inline' styles exist only then.
    Scripts are never inline in either mode.
    """
    script, style, connect, frame = "'self'", "'self'", "'self'", "'none'"
    if sign_in:
        script += f" {GOOGLE_SIGN_IN}client"
        style += f" 'unsafe-inline' {GOOGLE_SIGN_IN}style"
        connect += f" {GOOGLE_SIGN_IN}"
        frame = GOOGLE_SIGN_IN
    return (
        f"default-src 'self'; script-src {script}; style-src {style}; connect-src {connect}; frame-src {frame}; "
        "img-src 'self' data: blob: https://*.googleusercontent.com; font-src 'self'; worker-src 'self' blob:; "
        "object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Adds the CSP and hardening headers to every response; API responses are never cached."""

    def __init__(self, app: ASGIApp, csp: str) -> None:
        super().__init__(app)
        self._headers = {
            **BASE_HEADERS,
            "Content-Security-Policy": csp,
            # Google's sign-in popup needs to message its opener; otherwise isolate fully.
            "Cross-Origin-Opener-Policy": "same-origin-allow-popups" if GOOGLE_SIGN_IN in csp else "same-origin",
        }

    @override
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        for name, value in self._headers.items():
            response.headers.setdefault(name, value)
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        elif request.url.path.startswith("/static/") and request.url.path.endswith(".js"):
            # Modules import each other by plain path: revalidate (ETag) so a deploy is picked up at once.
            response.headers.setdefault("Cache-Control", "no-cache")
        return response


def client_ip(request: Request) -> str:
    """Client address for rate limiting.

    Cloud Run's front end appends the real client address as the last X-Forwarded-For
    entry. Earlier entries come from the client and can be forged, so they are ignored.
    """
    forwarded = request.headers.get("x-forwarded-for", "")
    last = forwarded.rsplit(",", 1)[-1].strip()
    if last:
        return last
    return request.client.host if request.client else "unknown"


class RateLimiter:
    """Sliding-window limiter: at most `limit` write requests per client per minute."""

    def __init__(self, limit: int, window_seconds: float = 60.0) -> None:
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, now: float | None = None) -> bool:
        """Record a request for `key` and say whether it is within the limit."""
        now = time.monotonic() if now is None else now
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            if len(self._hits) > MAX_TRACKED_CLIENTS:  # bound memory under abuse
                self._hits.clear()
            return True


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    """Rejects requests whose declared body exceeds `max_bytes` (HTTP 413) before reading them."""

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        super().__init__(app)
        self._max = max_bytes

    @override
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        declared = request.headers.get("content-length", "0")
        if not declared.isdigit() or int(declared) > self._max:
            return JSONResponse({"detail": "The request is too large."}, status_code=413)
        return await call_next(request)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Answers 429 once a client exceeds its POST budget, so AI calls can't be farmed."""

    def __init__(self, app: ASGIApp, limiter: RateLimiter) -> None:
        super().__init__(app)
        self._limiter = limiter

    @override
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.method == "POST" and not self._limiter.allow(client_ip(request)):
            return JSONResponse(
                {"detail": "Too many requests. Please wait a minute and try again."},
                status_code=429,
                headers={"Retry-After": "60"},
            )
        return await call_next(request)
