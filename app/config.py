"""Runtime configuration, read once from environment variables.

No secrets live here: on Cloud Run, Vertex AI, Firestore and Cloud Storage
authenticate through the service account (Application Default Credentials).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache


def _flag(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True, slots=True)
class Settings:
    """Immutable application settings."""

    project_id: str
    region: str
    gemini_location: str
    gemini_model: str
    gemini_fallback_model: str
    embedding_model: str
    embedding_location: str
    use_gemini: bool
    storage_backend: str  # "memory" | "firestore"
    bucket_name: str
    seed_demo: bool
    max_upload_bytes: int
    rate_limit_per_minute: int
    match_threshold: float
    google_client_id: str = ""
    require_sign_in: bool = False
    admin_emails: frozenset[str] = frozenset()

    @property
    def use_cloud_storage(self) -> bool:
        """Photos go to Cloud Storage only in the Firestore (production) setup."""
        return bool(self.bucket_name) and self.storage_backend == "firestore"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Build settings from the environment (cached for the process lifetime)."""
    return Settings(
        project_id=os.environ.get("GOOGLE_CLOUD_PROJECT", ""),
        region=os.environ.get("GOOGLE_CLOUD_REGION", "us-central1"),
        gemini_location=os.environ.get("GEMINI_LOCATION", "global"),
        gemini_model=os.environ.get("GEMINI_MODEL", "gemini-3.5-flash"),
        gemini_fallback_model=os.environ.get("GEMINI_FALLBACK_MODEL", "gemini-3.1-flash-lite"),
        embedding_model=os.environ.get("EMBEDDING_MODEL", "gemini-embedding-001"),
        embedding_location=os.environ.get("EMBEDDING_LOCATION", "us-central1"),
        use_gemini=_flag("USE_GEMINI", default=False),
        storage_backend=os.environ.get("STORAGE_BACKEND", "memory").lower(),
        bucket_name=os.environ.get("IMAGE_BUCKET", ""),
        seed_demo=_flag("SEED_DEMO", default=True),
        max_upload_bytes=int(os.environ.get("MAX_UPLOAD_BYTES", str(5 * 1024 * 1024))),
        rate_limit_per_minute=int(os.environ.get("RATE_LIMIT_PER_MINUTE", "30")),
        match_threshold=float(os.environ.get("MATCH_THRESHOLD", "0.55")),
        google_client_id=os.environ.get("GOOGLE_CLIENT_ID", ""),
        require_sign_in=_flag("REQUIRE_SIGN_IN", default=False),
        admin_emails=frozenset(e.strip().lower() for e in os.environ.get("ADMIN_EMAILS", "").split(",") if e.strip()),
    )
