"""Google Cloud adapters (Firestore, Cloud Storage, Sign-In) against in-process fakes.

The same repository contract runs against the in-memory store and the Firestore
adapter, so both backends are known to behave identically.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

import pytest

from app.auth import GoogleTokenVerifier
from app.colleges import DEMO_COLLEGE_ID, College, Member, Role
from app.models import (
    Category,
    ItemAttributes,
    Match,
    MatchStatus,
    Notification,
    Report,
    ReportKind,
    ReportStatus,
    ScoreBreakdown,
    utc_now,
)
from app.services.firestore_store import FirestoreRepository
from app.services.images import CloudStorageImageStore
from app.services.memory_store import InMemoryRepository

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


# ------------------------------------------------------------ fake Firestore
@dataclass
class _FieldFilter:
    field: str
    op: str
    value: Any


@dataclass
class _Snap:
    data: dict[str, Any] | None

    @property
    def exists(self) -> bool:
        return self.data is not None

    def to_dict(self) -> dict[str, Any] | None:
        return self.data


@dataclass
class _Doc:
    store: dict[str, dict[str, Any]]
    key: str

    def set(self, data: dict[str, Any]) -> None:
        self.store[self.key] = data

    def get(self) -> _Snap:
        return _Snap(self.store.get(self.key))


@dataclass
class _Query:
    store: dict[str, dict[str, Any]]
    filters: list[_FieldFilter] = field(default_factory=list)
    cap: int | None = None

    def where(self, *, filter: _FieldFilter) -> _Query:
        return _Query(self.store, [*self.filters, filter], self.cap)

    def limit(self, n: int) -> _Query:
        return _Query(self.store, self.filters, n)

    def stream(self) -> list[_Snap]:
        rows = [d for d in self.store.values() if all(d.get(f.field) == f.value for f in self.filters)]
        return [_Snap(d) for d in rows[: self.cap]]


class _Collection(_Query):
    def document(self, key: str) -> _Doc:
        return _Doc(self.store, key)


class _FakeFirestore:
    def __init__(self, project: str | None = None) -> None:
        self.project = project
        self.data: dict[str, dict[str, dict[str, Any]]] = {}

    def collection(self, name: str) -> _Collection:
        return _Collection(self.data.setdefault(name, {}))


@pytest.fixture(params=["memory", "firestore"])
def repo(request, monkeypatch):
    if request.param == "memory":
        return InMemoryRepository()
    monkeypatch.setattr("google.cloud.firestore.Client", _FakeFirestore)
    monkeypatch.setattr("google.cloud.firestore.FieldFilter", _FieldFilter)
    return FirestoreRepository("demo-project")


def _report(kind: ReportKind, college: str = DEMO_COLLEGE_ID, owner: str = "", hours: float = 1) -> Report:
    return Report(
        kind=kind,
        description=f"{kind.value} black charger",
        zone="Library",
        occurred_at=utc_now() - timedelta(hours=hours),
        contact_name="Asha",
        token_hash="hash",
        college_id=college,
        owner_sub=owner,
        attributes=ItemAttributes(category=Category.ELECTRONICS, title="Charger"),
    )


def _match(lost: Report, found: Report, score: float = 0.8) -> Match:
    breakdown = ScoreBreakdown(category=1, attributes=1, text=1, time=1, location=1)
    return Match(lost_id=lost.id, found_id=found.id, score=score, breakdown=breakdown, reasons=[])


# ---------------------------------------------------------- repository contract
def test_reports_round_trip_and_scoping(repo):
    lost, found = _report(ReportKind.LOST, owner="sub-1"), _report(ReportKind.FOUND, college="col_other")
    for report in (lost, found):
        repo.save_report(report)
    assert repo.get_report(lost.id) == lost
    assert repo.get_report("rep_missing") is None
    assert [r.id for r in repo.active_reports(ReportKind.LOST)] == [lost.id]
    assert repo.active_reports(ReportKind.FOUND, DEMO_COLLEGE_ID) == []
    assert [r.id for r in repo.all_reports("col_other")] == [found.id]
    assert len(repo.all_reports()) == 2
    assert [r.id for r in repo.reports_by_owner("sub-1")] == [lost.id]
    assert repo.reports_by_owner("") == []


def test_resolved_reports_leave_the_active_pool(repo):
    report = _report(ReportKind.FOUND)
    report.status = ReportStatus.RESOLVED
    repo.save_report(report)
    assert repo.active_reports(ReportKind.FOUND) == []


def test_matches_and_notifications(repo):
    lost, found = _report(ReportKind.LOST), _report(ReportKind.FOUND)
    weak, strong = _match(lost, found, 0.6), _match(lost, found, 0.9)
    for m in (weak, strong):
        repo.save_match(m)
    assert repo.get_match(strong.id) == strong
    assert repo.get_match("m_missing") is None
    assert [m.id for m in repo.matches_for(lost.id)] == [strong.id, weak.id]
    assert [m.id for m in repo.matches_for(found.id)] == [strong.id, weak.id]
    note = Notification(report_id=lost.id, message="Possible match")
    repo.add_notification(note)
    assert repo.notifications_for(lost.id) == [note]


def test_stats_count_per_college(repo):
    lost, found = _report(ReportKind.LOST), _report(ReportKind.FOUND)
    repo.save_report(lost)
    repo.save_report(found)
    repo.save_report(_report(ReportKind.LOST, college="col_other"))
    verified = _match(lost, found)
    verified.status = MatchStatus.VERIFIED
    repo.save_match(verified)
    stats = repo.stats(DEMO_COLLEGE_ID)
    assert (stats["lost"], stats["found"]) == (1, 1)
    assert repo.stats()["lost"] == 2


def test_colleges_and_members(repo):
    college = College(name="Test College", code="TEST1", admin_code_hash="hash-1")
    repo.save_college(college)
    assert repo.get_college(college.id) == college
    assert repo.get_college("col_missing") is None
    assert repo.college_by_code("TEST1") == college
    assert repo.college_by_admin_hash("hash-1") == college
    assert repo.college_by_code("NOPE") is None
    assert repo.list_colleges() == [college]
    member = Member(sub="sub-1", email="a@x.edu", name="A", college_id=college.id, role=Role.ADMIN)
    repo.save_member(member)
    assert repo.get_member("sub-1") == member
    assert repo.get_member("sub-2") is None


# ------------------------------------------------------------ Cloud Storage
class _Blob:
    def __init__(self, store: dict[str, tuple[bytes, str]], name: str) -> None:
        self.store, self.name = store, name

    def upload_from_string(self, data: bytes, content_type: str) -> None:
        self.store[self.name] = (data, content_type)

    def download_as_bytes(self) -> bytes:
        from google.api_core.exceptions import NotFound

        if self.name not in self.store:
            raise NotFound("missing")
        return self.store[self.name][0]


class _StorageClient:
    def __init__(self, project: str | None = None) -> None:
        self.project = project
        self.blobs: dict[str, tuple[bytes, str]] = {}

    def bucket(self, _name: str) -> _StorageClient:
        return self

    def blob(self, name: str) -> _Blob:
        return _Blob(self.blobs, name)


def test_cloud_storage_store_round_trip(monkeypatch):
    monkeypatch.setattr("google.cloud.storage.Client", _StorageClient)
    store = CloudStorageImageStore("bucket", "demo-project")
    image_id = store.put(PNG, "image/png")
    assert store.get(image_id) == (PNG, "image/png")
    assert store.get("img_missing") is None


# --------------------------------------------------------------- Google Sign-In
def test_google_verifier_accepts_verified_tokens_and_caches(monkeypatch):
    calls: list[str] = []

    def verify(token, _request, audience, clock_skew_in_seconds):
        calls.append(token)
        assert audience == "client.apps"
        assert clock_skew_in_seconds == 10
        if token == "unverified":
            return {"sub": "2", "email": "b@x.edu", "email_verified": False}
        if token == "bad":
            raise ValueError("Token expired")
        return {"sub": "1", "email": "a@x.edu", "email_verified": True, "name": "Asha", "exp": 4_102_444_800}

    monkeypatch.setattr("google.oauth2.id_token.verify_oauth2_token", verify)
    verifier = GoogleTokenVerifier("client.apps")
    user = verifier.verify("good")
    assert user is not None
    assert (user.sub, user.email, user.name) == ("1", "a@x.edu", "Asha")
    assert verifier.verify("good") == user
    assert calls == ["good"]  # second call served from the cache
    assert verifier.verify("unverified") is None
    assert verifier.verify("bad") is None
