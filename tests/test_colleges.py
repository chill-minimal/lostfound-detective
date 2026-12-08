"""Colleges: join codes, data isolation between colleges, and the admin views."""

from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.auth import User
from app.colleges import DEMO_ADMIN_CODE, DEMO_STUDENT_CODE
from app.main import create_app
from tests.conftest import FOUND_CHARGER, LOST_CHARGER, hours_ago

USERS = {
    "boss": User(sub="g-boss", email="boss@example.edu", name="Boss"),
    "asha": User(sub="g-asha", email="asha@example.edu", name="Asha"),
    "ravi": User(sub="g-ravi", email="ravi@example.edu", name="Ravi"),
    "dean": User(sub="g-dean", email="dean@example.edu", name="Dean"),
}


class Verifier:
    def verify(self, token: str) -> User | None:
        return USERS.get(token)


def auth(who: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {who}"}


@pytest.fixture
def app_client(settings, coordinator):
    cfg = replace(settings, google_client_id="cid", require_sign_in=True, admin_emails=frozenset({"boss@example.edu"}))
    return TestClient(create_app(cfg, coordinator, verifier=Verifier()))


def file(client, data, who, hours=2.0):
    return client.post("/api/reports", data={**data, "occurred_at": hours_ago(hours)}, headers=auth(who))


def new_college(client, name="North Campus", code="NORTH1"):
    response = client.post("/api/admin/colleges", headers=auth("boss"), json={"name": name, "code": code})
    assert response.status_code == 201
    return response.json()


def test_must_join_a_college_before_filing(app_client):
    assert file(app_client, LOST_CHARGER, "asha").status_code == 403
    me = app_client.post("/api/me/college", headers=auth("asha"), json={"code": DEMO_STUDENT_CODE.lower()}).json()
    assert me["college"]["code"] == DEMO_STUDENT_CODE
    assert me["role"] == "member"
    assert file(app_client, LOST_CHARGER, "asha").status_code == 201


def test_unknown_code_is_rejected(app_client):
    response = app_client.post("/api/me/college", headers=auth("asha"), json={"code": "NOPE-0000"})
    assert response.status_code == 422


def test_colleges_never_see_or_match_each_others_reports(app_client):
    north = new_college(app_client)
    app_client.post("/api/me/college", headers=auth("asha"), json={"code": "NORTH1"})
    app_client.post("/api/me/college", headers=auth("ravi"), json={"code": DEMO_STUDENT_CODE})
    assert file(app_client, FOUND_CHARGER, "ravi", hours=1).status_code == 201
    lost = file(app_client, LOST_CHARGER, "asha").json()
    assert lost["matches"] == []  # same item, different college: no match
    assert app_client.get("/api/board", headers=auth("asha")).json() == []
    assert len(app_client.get("/api/board", headers=auth("ravi")).json()) == 1
    assert north["admin_code"].startswith("NORTH1-ADM-")


def test_only_super_admins_create_colleges(app_client):
    app_client.post("/api/me/college", headers=auth("dean"), json={"code": DEMO_ADMIN_CODE})
    response = app_client.post("/api/admin/colleges", headers=auth("dean"), json={"name": "Xavier", "code": "XCOL"})
    assert response.status_code == 403
    assert new_college(app_client, "East", "EAST22")["college"]["code"] == "EAST22"
    duplicate = app_client.post("/api/admin/colleges", headers=auth("boss"), json={"name": "Dup", "code": "EAST22"})
    assert duplicate.status_code == 422


def test_admin_codes_grant_college_admin_scoped_to_that_college(app_client):
    north = new_college(app_client)
    app_client.post("/api/me/college", headers=auth("dean"), json={"code": north["admin_code"]})
    app_client.post("/api/me/college", headers=auth("asha"), json={"code": "NORTH1"})
    app_client.post("/api/me/college", headers=auth("ravi"), json={"code": DEMO_STUDENT_CODE})
    file(app_client, LOST_CHARGER, "asha")
    file(app_client, FOUND_CHARGER, "ravi", hours=1)

    me = app_client.get("/api/me", headers=auth("dean")).json()
    assert me["role"] == "admin"
    assert me["super_admin"] is False
    rows = app_client.get("/api/admin/reports", headers=auth("dean")).json()
    assert [r["college"] for r in rows] == ["North Campus"]
    assert rows[0]["email"] == "asha@example.edu"
    # asking for another college is ignored: a college admin is pinned to their own
    pinned = app_client.get("/api/admin/reports", headers=auth("dean"), params={"college_id": "col_demo"}).json()
    assert {r["college"] for r in pinned} == {"North Campus"}
    assert [c["code"] for c in app_client.get("/api/admin/colleges", headers=auth("dean")).json()] == ["NORTH1"]


def test_super_admin_sees_everything_with_filters(app_client):
    new_college(app_client)
    app_client.post("/api/me/college", headers=auth("asha"), json={"code": "NORTH1"})
    app_client.post("/api/me/college", headers=auth("ravi"), json={"code": DEMO_STUDENT_CODE})
    file(app_client, LOST_CHARGER, "asha")
    file(app_client, FOUND_CHARGER, "ravi", hours=1)
    everything = app_client.get("/api/admin/reports", headers=auth("boss")).json()
    assert {r["college"] for r in everything} >= {"North Campus", "Demo Campus (test college)"}
    lost_only = app_client.get("/api/admin/reports", headers=auth("boss"), params={"kind": "lost"}).json()
    assert {r["report"]["kind"] for r in lost_only} == {"lost"}
    searched = app_client.get("/api/admin/reports", headers=auth("boss"), params={"q": "ravi@example"}).json()
    assert len(searched) == 1


def test_students_cannot_open_admin_views(app_client):
    app_client.post("/api/me/college", headers=auth("asha"), json={"code": DEMO_STUDENT_CODE})
    assert app_client.get("/api/admin/reports", headers=auth("asha")).status_code == 403
    assert app_client.get("/api/admin/reports").status_code == 401
