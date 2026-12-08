"""Request guards: cross-site write protection, request IDs and leak-free error responses."""

from __future__ import annotations

import logging
import re
import uuid
from typing import Final, override
from urllib.parse import urlsplit

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

logger = logging.getLogger("lostfound.guards")

UNSAFE_METHODS: Final[frozenset[str]] = frozenset({"POST", "PUT", "PATCH", "DELETE"})
REQUEST_ID_HEADER: Final[str] = "X-Request-ID"
_SAFE_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")


def is_same_origin(origin: str | None, host: str | None) -> bool:
    """True when a browser's Origin matches the Host it is writing to.

    Requests without an Origin (curl, server-to-server, same-origin GETs) are allowed;
    a browser always sends Origin on cross-site writes, so those are refused.
    """
    if not origin:
        return True
    if not host or origin == "null":
        return False
    return urlsplit(origin).netloc.lower() == host.lower()


class SameOriginMiddleware(BaseHTTPMiddleware):
    """Rejects cross-site writes (CSRF) with 403 before they reach a handler."""

    @override
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.method in UNSAFE_METHODS and not is_same_origin(
            request.headers.get("origin"), request.headers.get("host")
        ):
            return JSONResponse({"detail": "Cross-site requests are not allowed."}, status_code=403)
        return await call_next(request)


def request_id_of(request: Request) -> str:
    """The caller's request ID when it is well formed, else a fresh one."""
    supplied = request.headers.get(REQUEST_ID_HEADER, "")
    return supplied if _SAFE_ID.match(supplied) else uuid.uuid4().hex


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Tags every request and response with an ID that also appears in logs and error bodies."""

    @override
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request.state.request_id = request_id_of(request)
        response = await call_next(request)
        response.headers[REQUEST_ID_HEADER] = request.state.request_id
        return response


async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    """Last-resort handler: log the details, return only a generic message and the request ID."""
    request_id = getattr(request.state, "request_id", None) or uuid.uuid4().hex
    logger.error("Unhandled %s on %s [%s]", type(exc).__name__, request.url.path, request_id, exc_info=exc)
    return JSONResponse(
        {"detail": "Something went wrong. Please try again.", "request_id": request_id},
        status_code=500,
        headers={REQUEST_ID_HEADER: request_id},
    )
