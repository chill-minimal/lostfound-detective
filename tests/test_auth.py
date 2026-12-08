"""Google Sign-In: who can file, see and act on reports."""

from __future__ import annotations

from dataclasses import replace
from typing import ClassVar

import pytest
from fastapi.testclient import TestClient

from app.auth import User
from app.main import create_app
from tests.conftest import FOUND_CHARGER, LOST_CHARGER, hours_ago

ASHA = User(sub="google-asha", email="asha@example.edu", name="Asha", picture="")
RAVI = User(sub="google-ravi", email="ravi@example.edu", name="Ravi", picture="")


class FakeVerifier:
    tokens: ClassVar[dict[str, User]] = {"token-asha": ASHA, "token-ravi": RAVI}

    def verify(self, token: str) -> User | None:
        return self.tokens.get(token)


def bearer(name: str) -> dict[str, str]:
    return {"Authorization": f"Bearer token-{name}"}


@pytest.fixture
def secured(settings, coordinator):
    enabled = replace(settings, google_client_id="client.apps", require_sign_in=True)
    client = TestClient(create_app(enabled, coordinator, verifier=FakeVerifier()))
    for who in ("asha", "ravi"):
        assert client.post("/api/me/college", headers=bearer(who), json={"code": "DEMO2026"}).status_code == 200
    return client


def file(client, data, who=None, hours=2.0):
    return client.post(
        "/api/reports", data={**data, "occurred_at": hours_ago(hours)}, headers=bearer(who) if who else {}
    )


def test_meta_advertises_sign_in(secured):
    meta = secured.get("/api/meta").json()
    assert meta["sign_in_required"] is True
    assert meta["google_client_id"] == "client.apps"


def test_filing_requires_sign_in_when_enabled(secured):
    assert file(secured, LOST_CHARGER).status_code == 401
    assert file(secured, LOST_CHARGER, who="asha").status_code == 201


def test_owner_opens_case_without_tracking_code_others_cannot(secured):
    created = file(secured, LOST_CHARGER, who="asha").json()
    url = f"/api/reports/{created['report']['id']}"
    assert secured.get(url, headers=bearer("asha")).status_code == 200
    assert secured.get(url, headers=bearer("ravi")).status_code == 403
    assert secured.get(url).status_code == 403
    assert secured.get(url, headers={"X-Tracking-Code": created["tracking_code"]}).status_code == 200


def test_my_reports_lists_only_my_reports(secured):
    file(secured, FOUND_CHARGER, who="ravi", hours=1)
    mine = file(secured, LOST_CHARGER, who="asha").json()
    listed = secured.get("/api/me/reports", headers=bearer("asha")).json()
    assert [r["report"]["id"] for r in listed] == [mine["report"]["id"]]
    assert listed[0]["matches"] == 1
    assert secured.get("/api/me/reports").status_code == 401
    assert "owner_sub" not in secured.get("/api/board").text


def test_signed_in_owner_can_claim_and_verify(secured):
    file(secured, FOUND_CHARGER, who="ravi", hours=1)
    lost = file(secured, LOST_CHARGER, who="asha").json()
    match_id = lost["matches"][0]["id"]
    assert secured.post(f"/api/matches/{match_id}/claim", headers=bearer("ravi")).status_code == 403
    assert secured.post(f"/api/matches/{match_id}/claim", headers=bearer("asha")).status_code == 200
    verdict = secured.post(
        f"/api/matches/{match_id}/verify",
        headers=bearer("asha"),
        json={"answers": ["yellow smiley sticker", "red velcro tie"]},
    ).json()
    assert verdict["passed"]


def test_bad_or_malformed_tokens_are_rejected(secured):
    assert secured.get("/api/me", headers={"Authorization": "Bearer forged"}).status_code == 401
    assert secured.get("/api/me", headers={"Authorization": "Basic abc"}).status_code == 401
    assert secured.get("/api/me", headers=bearer("asha")).json()["email"] == "asha@example.edu"


def test_anonymous_filing_still_works_when_sign_in_is_off(client):
    assert file(client, LOST_CHARGER).status_code == 201


def test_optional_sign_in_links_reports_but_allows_anonymous(settings, coordinator):
    optional = TestClient(
        create_app(replace(settings, google_client_id="client.apps"), coordinator, verifier=FakeVerifier())
    )
    meta = optional.get("/api/meta").json()
    assert meta["google_client_id"] == "client.apps"
    assert meta["sign_in_required"] is False
    assert file(optional, LOST_CHARGER).status_code == 201
    mine = file(optional, LOST_CHARGER, who="asha").json()
    assert optional.get(f"/api/reports/{mine['report']['id']}", headers=bearer("asha")).status_code == 200


def test_privacy_page_is_served(client):
    response = client.get("/privacy")
    assert response.status_code == 200
    assert "Privacy policy" in response.text
