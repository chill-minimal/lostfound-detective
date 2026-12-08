"""Security headers, rate-limit keying, the TTL cache and the read-side queries."""

from __future__ import annotations

from dataclasses import replace

from fastapi.testclient import TestClient

from app.api.context import TTLCache
from app.main import create_app
from app.models import Category, ReportKind, ReportStatus
from app.security import RateLimiter, content_security_policy
from app.services import queries
from app.text import clean
from tests.conftest import FOUND_CHARGER, LOST_CHARGER, hours_ago


def _post(client: TestClient, form: dict[str, str], hours: float = 1) -> dict:
    response = client.post("/api/reports", data={**form, "occurred_at": hours_ago(hours)})
    assert response.status_code == 201, response.text
    return response.json()


# ------------------------------------------------------------------ headers
def test_strict_csp_without_sign_in(client):
    headers = client.get("/").headers
    csp = headers["content-security-policy"]
    assert "unsafe-inline" not in csp
    assert "accounts.google.com" not in csp
    assert "frame-ancestors 'none'" in csp
    assert "object-src 'none'" in csp
    assert headers["cross-origin-opener-policy"] == "same-origin"
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert "max-age" in headers["strict-transport-security"]


def test_csp_allows_only_google_sign_in_when_enabled():
    csp = content_security_policy(sign_in=True)
    assert "script-src 'self' https://accounts.google.com/gsi/client;" in csp
    assert "'unsafe-eval'" not in csp
    assert "script-src 'self' 'unsafe-inline'" not in csp


def test_api_responses_are_never_cached(client):
    assert client.get("/api/stats").headers["cache-control"] == "no-store"


def test_openapi_docs_describe_the_report_form(client):
    assert client.get("/api/docs").status_code == 200
    schema = client.get("/openapi.json").json()
    form = schema["components"]["schemas"]["ReportForm"]["properties"]
    assert {"kind", "description", "zone", "occurred_at", "image"} <= set(form)


# --------------------------------------------------------------- rate limit
def test_rate_limit_cannot_be_dodged_with_forged_forwarded_for(settings, coordinator):
    limited = TestClient(create_app(replace(settings, rate_limit_per_minute=2), coordinator))
    codes = [
        limited.post(
            "/api/reports",
            data={**LOST_CHARGER, "occurred_at": hours_ago(1)},
            headers={"X-Forwarded-For": f"10.0.0.{i}, 203.0.113.9"},
        ).status_code
        for i in range(3)
    ]
    assert codes == [201, 201, 429]


def test_rate_limiter_window_slides():
    limiter = RateLimiter(limit=1, window_seconds=60)
    assert limiter.allow("a", now=0)
    assert not limiter.allow("a", now=30)
    assert limiter.allow("b", now=30)
    assert limiter.allow("a", now=61)


# -------------------------------------------------------------------- cache
def test_ttl_cache_rebuilds_after_expiry():
    now = [0.0]
    cache = TTLCache(ttl=10, clock=lambda: now[0])
    builds: list[int] = []

    def build() -> int:
        builds.append(1)
        return len(builds)

    assert cache.get_or_build("k", build) == 1
    now[0] = 5
    assert cache.get_or_build("k", build) == 1
    now[0] = 11
    assert cache.get_or_build("k", build) == 2
    cache.clear()
    assert cache.get_or_build("k", build) == 3


def test_stats_refresh_after_a_new_report(client):
    before = client.get("/api/stats").json()["found"]
    _post(client, FOUND_CHARGER)
    assert client.get("/api/stats").json()["found"] == before + 1


# ------------------------------------------------------------------ queries
def test_board_filters_and_limit(client, coordinator):
    _post(client, FOUND_CHARGER)
    repo = coordinator.repo
    college = "col_demo"
    assert len(queries.board(repo, college, queries.BoardFilter(q="charger"))) == 1
    assert queries.board(repo, college, queries.BoardFilter(q="umbrella")) == []
    assert queries.board(repo, college, queries.BoardFilter(zone="Canteen")) == []
    assert queries.board(repo, college, queries.BoardFilter(category=Category.WALLET)) == []
    assert queries.board(repo, college, queries.BoardFilter(kind=ReportKind.LOST)) == []
    assert len(queries.board(repo, college, queries.BoardFilter(), limit=0)) == 0


def test_insights_mark_the_busiest_zone(client, coordinator):
    empty = queries.insights(coordinator.repo, "col_demo")
    assert empty.hotspot is None
    _post(client, FOUND_CHARGER)
    _post(client, {**LOST_CHARGER, "description": "Lost a black umbrella with a wooden handle"}, hours=3)
    busy = queries.insights(coordinator.repo, "col_demo")
    assert busy.hotspot == "Library"
    library = next(z for z in busy.zones if z.name == "Library")
    assert (library.lost, library.found) == (1, 1)


def test_admin_listing_filters_by_text_kind_and_status(client, coordinator):
    _post(client, FOUND_CHARGER)
    _post(client, LOST_CHARGER, hours=2)
    repo = coordinator.repo
    everything = queries.admin_reports(repo, queries.AdminFilter())
    assert len(everything) == 2
    assert all(row.college == "Demo Campus (test college)" for row in everything)
    lost = queries.admin_reports(repo, queries.AdminFilter(kind=ReportKind.LOST))
    assert [row.reported_by for row in lost] == ["Ravi"]
    assert lost[0].matches == 1
    assert len(queries.admin_reports(repo, queries.AdminFilter(q="desk staff"))) == 1
    assert queries.admin_reports(repo, queries.AdminFilter(status=ReportStatus.RESOLVED)) == []
    assert queries.admin_reports(repo, queries.AdminFilter(college_id="col_other")) == []


def test_clean_strips_control_characters_and_caps_length():
    assert clean("  hello\x00\x07   world \n", 100) == "hello world"
    assert clean("abcdef", 3) == "abc"


def test_oversized_requests_are_rejected_before_reading(client):
    response = client.post(
        "/api/reports", content=b"x", headers={"Content-Length": str(50 * 1024 * 1024), "Content-Type": "text/plain"}
    )
    assert response.status_code == 413
    assert "content-security-policy" in response.headers


def test_malformed_content_length_is_rejected(client):
    response = client.post("/api/reports", content=b"x", headers={"Content-Length": "abc"})
    assert response.status_code in {400, 413}


def test_board_supports_limit_and_offset(client):
    for i in range(3):
        _post(client, {**FOUND_CHARGER, "description": f"Black HP laptop charger number {i} on a table"}, hours=i + 1)
    everything = client.get("/api/board").json()
    first = client.get("/api/board?limit=2").json()
    rest = client.get("/api/board?limit=2&offset=2").json()
    assert len(everything) == 3
    assert [r["id"] for r in first + rest] == [r["id"] for r in everything]
    assert client.get("/api/board?limit=0").status_code == 422
    assert client.get("/api/board?offset=-1").status_code == 422


def test_items_already_verified_for_someone_else_are_not_offered_again(client):
    _post(client, FOUND_CHARGER)
    first = _post(client, LOST_CHARGER, hours=2)
    match_id, headers = first["matches"][0]["id"], {"X-Tracking-Code": first["tracking_code"]}
    client.post(f"/api/matches/{match_id}/claim", headers=headers)
    answers = {"answers": ["yellow smiley sticker", "red velcro tie"]}
    assert client.post(f"/api/matches/{match_id}/verify", headers=headers, json=answers).json()["passed"]
    second = _post(client, {**LOST_CHARGER, "contact_name": "Asha"}, hours=2)
    assert second["matches"] == []
