"""Google Sign-In: verifies Google ID tokens sent as `Authorization: Bearer <token>`.

The browser gets the ID token from Google Identity Services; the server checks its
signature, audience (our OAuth client ID), issuer, expiry and that the email is
verified. Verified tokens are cached until they expire, so each token costs one check.
"""

from __future__ import annotations

import hashlib
import logging
import threading
import time
from dataclasses import dataclass
from typing import Protocol

logger = logging.getLogger(__name__)

MAX_CACHE = 2_000


@dataclass(frozen=True, slots=True)
class User:
    """A Google account, as proven by a verified ID token."""

    sub: str
    email: str
    name: str
    picture: str = ""


class TokenVerifier(Protocol):
    """Anything that turns a bearer token into a user (Google in production, a fake in tests)."""

    def verify(self, token: str) -> User | None:
        """The user the token belongs to, or None when it is invalid or expired."""


class GoogleTokenVerifier:
    """Verifies Google ID tokens and caches each valid one until it expires."""

    def __init__(self, client_id: str) -> None:
        from google.auth.transport import requests as google_requests  # lazy: tests use a fake

        self._client_id = client_id
        self._request = google_requests.Request()
        self._cache: dict[str, tuple[User, float]] = {}
        self._lock = threading.Lock()

    def verify(self, token: str) -> User | None:
        """The verified Google user for a token, or None."""
        from google.auth.exceptions import GoogleAuthError
        from google.oauth2 import id_token

        key = hashlib.sha256(token.encode()).hexdigest()
        now = time.time()
        with self._lock:
            cached = self._cache.get(key)
        if cached and cached[1] > now:
            return cached[0]
        try:
            info = id_token.verify_oauth2_token(  # type: ignore[no-untyped-call]
                token, self._request, self._client_id, clock_skew_in_seconds=10
            )
        except (ValueError, GoogleAuthError) as exc:  # bad signature, audience, expiry, or network
            logger.info("Rejected Google ID token: %s", type(exc).__name__)
            return None
        if not info.get("email_verified"):
            return None
        user = User(
            sub=str(info["sub"]),
            email=str(info.get("email", "")),
            name=str(info.get("name") or info.get("email", "")),
            picture=str(info.get("picture", "")),
        )
        with self._lock:
            if len(self._cache) >= MAX_CACHE:
                self._cache = {k: v for k, v in self._cache.items() if v[1] > now}
            self._cache[key] = (user, float(info.get("exp", now)))
        return user
