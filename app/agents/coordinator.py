"""Coordinator agent: runs the end-to-end recovery workflow.

    report -> Intake -> Matcher -> Detective -> Notifier -> (claim desk) Verifier -> handover

Every step is recorded in the report's agent trace, which the UI shows to users.
"""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field
from typing import ClassVar

from app.agents.claims import ClaimDesk
from app.agents.detective import DetectiveAgent
from app.agents.intake import IntakeAgent
from app.agents.matcher import MatcherAgent
from app.agents.notifier import NotifierAgent
from app.agents.verifier import VerifierAgent
from app.agents.workflow import (
    Access,
    NewReport,
    NotFoundError,
    OwnerView,
    SubmitResult,
    VerifyResult,
    append_trace,
    elapsed_ms,
    hash_token,
    require_owner,
)
from app.colleges import college_of
from app.models import AgentEvent, ItemAttributes, Match, Report, ReportKind
from app.services.images import ImageStore
from app.services.llm import Image
from app.services.repository import Repository


@dataclass(slots=True)
class Coordinator:
    """Owns the workflow and the agents; the HTTP layer only ever talks to this class."""

    name: ClassVar[str] = "Coordinator agent"

    repo: Repository
    images: ImageStore
    intake: IntakeAgent
    matcher: MatcherAgent
    verifier: VerifierAgent
    notifier: NotifierAgent
    detective: DetectiveAgent
    claims: ClaimDesk = field(init=False)

    def __post_init__(self) -> None:
        self.claims = ClaimDesk(self.repo, self.verifier, self.notifier, self.name)

    def submit_report(
        self,
        new: NewReport,
        image: bytes | None = None,
        mime_type: str | None = None,
        attributes: ItemAttributes | None = None,
    ) -> SubmitResult:
        """Intake -> Matcher -> Detective -> Notifier. Returns the report, its tracking code and matches."""
        token = secrets.token_urlsafe(24)
        photo: Image | None = (image, mime_type) if image and mime_type else None
        report = self._intake(new, token, photo, attributes)
        pool = self.repo.active_reports(new.kind.opposite, college_of(new.college_id))
        matches = self._match(report, pool)
        if matches and self.detective.enabled:
            matches = self._review(report, pool, matches, photo)
        self.repo.save_report(report)
        self._notify(report, matches)
        return SubmitResult(report=report, token=token, matches=matches)

    def _intake(self, new: NewReport, token: str, photo: Image | None, attributes: ItemAttributes | None) -> Report:
        trace = [
            AgentEvent(agent=self.name, action="Received report", detail=f"New {new.kind.value} item at {new.zone}.")
        ]
        started = time.perf_counter()
        if attributes is None:
            image, mime = photo if photo else (None, None)
            outcome = self.intake.analyse(new.kind, new.description, image, mime)
            attributes, embedding, note = outcome.attributes, outcome.embedding, outcome.note
        else:
            note, embedding = "Attributes supplied by the data import.", self.intake.embed(attributes, new.description)
        semantic = " Built a semantic fingerprint for meaning-based matching." if embedding else ""
        trace.append(
            AgentEvent(
                agent=self.intake.name,
                action=f"Identified: {attributes.title}",
                detail=f"{note} Category: {attributes.category.value.replace('_', ' ')}.{semantic}",
                duration_ms=elapsed_ms(started),
            )
        )
        return Report(
            kind=new.kind,
            description=new.description,
            zone=new.zone,
            location_detail=new.location_detail,
            occurred_at=new.occurred_at,
            contact_name=new.contact_name,
            private_details=new.private_details,
            attributes=attributes,
            image_id=self.images.put(*photo) if photo else None,
            embedding=embedding or [],
            token_hash=hash_token(token),
            owner_sub=new.owner_sub,
            owner_email=new.owner_email,
            college_id=new.college_id,
            trace=trace,
        )

    def _match(self, report: Report, pool: list[Report]) -> list[Match]:
        started = time.perf_counter()
        matches = self.matcher.find_matches(report, pool)
        best = f"{len(matches)} candidate(s); best {round(matches[0].score * 100)}%." if matches else ""
        report.trace.append(
            AgentEvent(
                agent=self.matcher.name,
                action=f"Compared against {len(pool)} {report.kind.opposite.value} reports",
                detail=best or "No strong candidates yet. I'll keep watching new reports.",
                duration_ms=elapsed_ms(started),
            )
        )
        return matches

    def _review(self, report: Report, pool: list[Report], matches: list[Match], photo: Image | None) -> list[Match]:
        """Detective: a side-by-side second opinion on the best candidates (may veto look-alikes)."""
        started = time.perf_counter()
        by_id = {r.id: r for r in pool} | {report.id: report}
        reviewed = self.detective.review(matches, by_id, lambda r: photo if r.id == report.id else self._image_of(r))
        vetoed = len(matches) - len(reviewed)
        top = reviewed[0].detective if reviewed else None
        detail = (f"Ruled out {vetoed} look-alike(s). " if vetoed else "") + (
            f"Top verdict: {top.rationale}" if top else ""
        )
        report.trace.append(
            AgentEvent(
                agent=self.detective.name,
                action=f"Examined {sum(1 for m in reviewed if m.detective)} candidate(s) side by side",
                detail=detail.strip() or "No candidates survived close inspection.",
                duration_ms=elapsed_ms(started),
            )
        )
        return reviewed

    def _notify(self, report: Report, matches: list[Match]) -> None:
        for match in matches:
            self.repo.save_match(match)
            self.notifier.announce_match(match)
            counterpart_id = match.found_id if report.kind is ReportKind.LOST else match.lost_id
            append_trace(
                self.repo,
                counterpart_id,
                AgentEvent(
                    agent=self.matcher.name,
                    action="New candidate match",
                    detail=f"A new {report.kind.value} report scored {round(match.score * 100)}%.",
                ),
            )
        if matches:
            report.trace.append(
                AgentEvent(
                    agent=self.notifier.name,
                    action="Notified both parties",
                    detail=f"Sent {len(matches) * 2} in-app notifications.",
                )
            )
            self.repo.save_report(report)

    def owner_view(self, report_id: str, access: Access) -> OwnerView:
        """A report with its matches and notifications, for its owner only."""
        report = self.repo.get_report(report_id)
        if report is None:
            raise NotFoundError("Report not found.")
        require_owner(report, access)
        pairs: list[tuple[Match, Report]] = []
        for match in self.repo.matches_for(report.id):
            other = self.repo.get_report(match.found_id if report.kind is ReportKind.LOST else match.lost_id)
            if other is not None:
                pairs.append((match, other))
        return OwnerView(report=report, matches=pairs, notifications=self.repo.notifications_for(report.id))

    def reports_of(self, user_sub: str) -> list[tuple[Report, list[Match]]]:
        """Every report filed by a signed-in user, newest first, with its matches."""
        return [(r, self.repo.matches_for(r.id)) for r in self.repo.reports_by_owner(user_sub)]

    def start_claim(self, match_id: str, access: Access) -> list[str]:
        return self.claims.start_claim(match_id, access)

    def verify_claim(self, match_id: str, access: Access, answers: list[str]) -> VerifyResult:
        return self.claims.verify_claim(match_id, access, answers)

    def confirm_handover(self, match_id: str, access: Access, pickup_code: str) -> None:
        self.claims.confirm_handover(match_id, access, pickup_code)

    def _image_of(self, report: Report) -> Image | None:
        return self.images.get(report.image_id) if report.image_id else None
