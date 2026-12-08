"""End-to-end API tests: the full recovery workflow plus security behaviour."""

from __future__ import annotations

from dataclasses import replace

from fastapi.testclient import TestClient

from app.main import create_app
from app.security import RateLimiter
from tests.conftest import FOUND_CHARGER, LOST_CHARGER, hours_ago

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def post_report(client, data, hours=2.0, files=None):
    return client.post("/api/reports", data={**data, "occurred_at": hours_ago(hours)}, files=files)


def lost_with_match(client):
    assert post_report(client, FOUND_CHARGER, hours=1).status_code == 201
    created = post_report(client, LOST_CHARGER, hours=2).json()
    return created, created["tracking_code"], created["matches"][0]["id"]


def test_meta_stats_and_health(client):
    assert client.get("/api/health").json()["status"] == "ok"
    meta = client.get("/api/meta").json()
    assert "Library" in meta["zones"]
    assert "wallet" in meta["categories"]
    assert client.get("/api/stats").json() == {"lost": 0, "found": 0, "matches": 0, "returned": 0}


def test_full_recovery_workflow(client):
    found = post_report(client, FOUND_CHARGER, hours=1).json()
    created = post_report(client, LOST_CHARGER, hours=2).json()
    code, match_id = created["tracking_code"], created["matches"][0]["id"]
    assert created["matches"][0]["score"] >= 0.9
    assert [e["agent"] for e in created["trace"]][:3] == ["Coordinator agent", "Intake agent", "Matcher agent"]

    questions = client.post(f"/api/matches/{match_id}/claim", headers={"X-Tracking-Code": code}).json()["questions"]
    assert len(questions) == 2

    verdict = client.post(
        f"/api/matches/{match_id}/verify",
        headers={"X-Tracking-Code": code},
        json={"answers": ["a yellow smiley sticker on the brick", "red velcro tie"]},
    ).json()
    assert verdict["passed"]
    assert len(verdict["pickup_code"]) == 6
    assert verdict["handover_zone"] == "Library"
    pending = client.get(f"/api/reports/{created['report']['id']}", headers={"X-Tracking-Code": code}).json()
    assert pending["matches"][0]["pickup_code"] == verdict["pickup_code"]
    assert pending["matches"][0]["handover_location"].startswith("Library")

    # The finder confirms the handover with the owner's pickup code.
    finder_code = found["tracking_code"]
    finder_match = client.get(f"/api/reports/{found['report']['id']}", headers={"X-Tracking-Code": finder_code}).json()
    finder_match_id = next(m["id"] for m in finder_match["matches"] if m["status"] == "verified")
    wrong = client.post(
        f"/api/matches/{finder_match_id}/handover",
        headers={"X-Tracking-Code": finder_code},
        json={"pickup_code": "ZZZZZZ"},
    )
    assert wrong.status_code == 403
    ok = client.post(
        f"/api/matches/{finder_match_id}/handover",
        headers={"X-Tracking-Code": finder_code},
        json={"pickup_code": verdict["pickup_code"].lower()},
    )
    assert ok.status_code == 204

    owner = client.get(f"/api/reports/{created['report']['id']}", headers={"X-Tracking-Code": code}).json()
    assert owner["report"]["status"] == "resolved"
    assert owner["matches"][0]["pickup_code"] is None  # only shown while awaiting collection
    assert any("Handover confirmed" in n["message"] for n in owner["notifications"])
    assert client.get("/api/stats").json()["returned"] >= 1


def test_private_details_and_tokens_never_leak(client):
    created = post_report(client, FOUND_CHARGER, hours=1).json()
    board = client.get("/api/board").text
    owner = client.get(
        f"/api/reports/{created['report']['id']}", headers={"X-Tracking-Code": created["tracking_code"]}
    ).text
    for body in (board, owner, str(created)):
        assert "smiley" not in body
        assert "token_hash" not in body


def test_wrong_tracking_code_is_forbidden(client):
    _, _, match_id = lost_with_match(client)
    created = post_report(client, LOST_CHARGER).json()
    bad = {"X-Tracking-Code": "x" * 32}
    assert client.get(f"/api/reports/{created['report']['id']}", headers=bad).status_code == 403
    assert client.post(f"/api/matches/{match_id}/claim", headers=bad).status_code == 403
    assert client.get("/api/reports/rep_missing", headers=bad).status_code == 404


def test_finder_cannot_claim_as_owner(client):
    found = post_report(client, FOUND_CHARGER, hours=1).json()
    created = post_report(client, LOST_CHARGER, hours=2).json()
    match_id = created["matches"][0]["id"]
    response = client.post(f"/api/matches/{match_id}/claim", headers={"X-Tracking-Code": found["tracking_code"]})
    assert response.status_code == 403


def test_claim_locks_after_three_wrong_answers(client):
    _, code, match_id = lost_with_match(client)
    headers = {"X-Tracking-Code": code}
    client.post(f"/api/matches/{match_id}/claim", headers=headers)
    for expected_left in (2, 1, 0):
        verdict = client.post(
            f"/api/matches/{match_id}/verify", headers=headers, json={"answers": ["no idea", "black"]}
        ).json()
        assert not verdict["passed"]
        assert verdict["attempts_left"] == expected_left
    again = client.post(f"/api/matches/{match_id}/verify", headers=headers, json={"answers": ["sticker", "velcro"]})
    assert again.status_code == 409


def test_verify_requires_questions_first(client):
    _, code, match_id = lost_with_match(client)
    response = client.post(
        f"/api/matches/{match_id}/verify", headers={"X-Tracking-Code": code}, json={"answers": ["x"]}
    )
    assert response.status_code == 409


def test_input_validation(client):
    assert post_report(client, {**LOST_CHARGER, "zone": "Mars"}).status_code == 422
    assert post_report(client, {**FOUND_CHARGER, "private_details": ""}).status_code == 422
    assert post_report(client, {**LOST_CHARGER, "description": "short"}).status_code == 422
    assert post_report(client, LOST_CHARGER, hours=24 * 90).status_code == 422
    assert post_report(client, LOST_CHARGER, hours=-5).status_code == 422


def test_image_upload_checks_content_not_filename(client):
    fake = post_report(client, LOST_CHARGER, files={"image": ("photo.png", b"<script>alert(1)</script>", "image/png")})
    assert fake.status_code == 422
    real = post_report(client, FOUND_CHARGER, files={"image": ("p.png", PNG, "image/png")}).json()
    assert real["report"]["has_image"]
    image = client.get(f"/api/reports/{real['report']['id']}/image")
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"


def test_board_filters_by_search_and_category(client):
    post_report(client, FOUND_CHARGER, hours=1)
    assert len(client.get("/api/board", params={"q": "charger"}).json()) == 1
    assert client.get("/api/board", params={"q": "umbrella"}).json() == []
    assert client.get("/api/board", params={"category": "wallet"}).json() == []


def test_security_headers_present(client):
    response = client.get("/")
    assert response.status_code == 200
    csp = response.headers["content-security-policy"]
    assert "default-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp
    assert response.headers["x-content-type-options"] == "nosniff"
    assert client.get("/api/stats").headers["cache-control"] == "no-store"


def test_rate_limit_returns_429(settings, coordinator):
    limited = TestClient(create_app(replace(settings, rate_limit_per_minute=2), coordinator))
    codes = [post_report(limited, LOST_CHARGER).status_code for _ in range(3)]
    assert codes[-1] == 429


def test_rate_limiter_window_expires():
    limiter = RateLimiter(limit=1, window_seconds=60)
    assert limiter.allow("ip", now=0)
    assert not limiter.allow("ip", now=30)
    assert limiter.allow("ip", now=61)


def test_demo_seed_populates_board(settings, coordinator):
    seeded = TestClient(create_app(replace(settings, seed_demo=True), coordinator, background_startup=False))
    assert len(seeded.get("/api/board").json()) == 6


def test_insights_counts_open_reports_per_zone(client):
    post_report(client, FOUND_CHARGER, hours=1)
    post_report(client, {**LOST_CHARGER, "zone": "Canteen"}, hours=2)
    data = client.get("/api/insights").json()
    by_zone = {z["name"]: z for z in data["zones"]}
    assert by_zone["Library"]["found"] == 1
    assert by_zone["Canteen"]["lost"] == 1
    assert data["categories"]["electronics"] == 2
    assert data["hotspot"] in {"Library", "Canteen"}
