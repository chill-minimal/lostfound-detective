"""The single-page web client and the privacy page."""

from __future__ import annotations

from pathlib import Path
from typing import Final

from fastapi import APIRouter
from fastapi.responses import FileResponse

STATIC_DIR: Final[Path] = Path(__file__).resolve().parents[2] / "static"

router = APIRouter(include_in_schema=False)


@router.get("/")
def index() -> FileResponse:
    """The single-page web app."""
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})


@router.get("/privacy")
def privacy() -> FileResponse:
    """The privacy policy page."""
    return FileResponse(STATIC_DIR / "privacy.html", headers={"Cache-Control": "public, max-age=3600"})
