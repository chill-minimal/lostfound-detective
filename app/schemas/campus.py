"""Shapes for campus-wide read endpoints: metadata, statistics, insights and health."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class ZoneActivity(BaseModel):
    """Open lost and found counts for one campus zone, with its map position."""

    name: str
    x: float
    y: float
    lost: int
    found: int


class Insights(BaseModel):
    """Where things go missing on campus, for the map."""

    zones: list[ZoneActivity]
    categories: dict[str, int]
    hotspot: str | None


class Meta(BaseModel):
    """Campus zones, categories and which optional features are on."""

    zones: list[str]
    categories: list[str]
    ai_enabled: bool
    google_client_id: str = ""
    sign_in_required: bool = False


class Stats(BaseModel):
    """Lost, found, matched and returned counts."""

    lost: int
    found: int
    matches: int
    returned: int


class Health(BaseModel):
    """Health check response."""

    status: str
    time: datetime
