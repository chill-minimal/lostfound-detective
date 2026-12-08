"""Coordinator agent: runs the end-to-end recovery workflow.

    report -> Intake -> Matcher -> Notifier -> (claim) Verifier -> handover

Every step is recorded in the report's agent trace, which the UI shows so
users can see what the agents did and why.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass
from datetime import datetime

from app.agents.detective import DetectiveAgent
from app.agents.intake import IntakeAgent
from app.agents.matcher import MatcherAgent
from app.agents.notifier import NotifierAgent
from app.agents.verifier import MAX_ATTEMPTS, VerifierAgent
from app.colleges import college_of
from app.models import (
    AgentEvent,
    ItemAttributes,
    Match,
    MatchStatus,
    Notification,
    Report,
    ReportKind,
    ReportStatus,
)
from app.services.images import ImageStore
from app.services.llm import Image
from app.services.repository import Repository

PICKUP_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I confusion


class WorkflowError(Exception):
    status_code = 400


class NotFoundError(WorkflowError):
    status_code = 404


class ForbiddenError(WorkflowError):
    status_code = 403


class ConflictError(WorkflowError):
    status_code = 409


def _elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class Access:
    """Who is asking: a holder of the tracking code, a signed-in Google user, or both."""

    token: str = ""
    user_sub: str = ""


@dataclass(slots=True)
class NewReport:
    kind: ReportKind
    description: str
    zone: str
    occurred_at: datetime
    contact_name: str
    location_detail: str = ""
    private_details: str = ""
    owner_sub: str = ""
    owner_email: str = ""
    college_id: str = ""


@dataclass(slots=True)
class SubmitResult:
    report: Report
    token: str
    matches: list[Match]


@dataclass(slots=True)
class OwnerView:
    report: Report
    matches: list[tuple[Match, Report]]
    notifications: list[Notification]


@dataclass(slots=True)
class VerifyResult:
    passed: bool
    confidence: float
    feedback: str
    attempts_left: int
    pickup_code: str | None
    handover_zone: str | None
    handover_detail: str | None


class Coordinator:
    name = "Coordinator agent"

    def __init__(
        self,
        repo: Repository,
        images: ImageStore,
        intake: IntakeAgent,
        matcher: MatcherAgent,
        verifier: VerifierAgent,
        notifier: NotifierAgent,
        detective: DetectiveAgent,
    ) -> None:
        self.repo = repo
        self.images = images
        self.intake = intake
        self.matcher = matcher
        self.verifier = verifier
        self.notifier = notifier
        self.detective = detective

    # ----------------------------------------------------------------- reports
    def submit_report(
        self,
        new: NewReport,
        image: bytes | None = None,
        mime_type: str | None = None,
        attributes: ItemAttributes | None = None,
    ) -> SubmitResult:
        token = secrets.token_urlsafe(24)
        trace: list[AgentEvent] = [
            AgentEvent(agent=self.name, action="Received report", detail=f"New {new.kind.value} item at {new.zone}.")
        ]

        # 1. Intake: understand the item.
        started = time.perf_counter()
        embedding: list[float] | None = None
        if attributes is None:
            outcome = self.intake.analyse(new.kind, new.description, image, mime_type)
            attributes, embedding, note = outcome.attributes, outcome.embedding, outcome.note
        else:
            note = "Attributes supplied by the data import."
            embedding = self.intake.embed(attributes, new.description)
        semantic = " Built a semantic fingerprint for meaning-based matching." if embedding else ""
        trace.append(
            AgentEvent(
                agent=self.intake.name,
                action=f"Identified: {attributes.title}",
                detail=f"{note} Category: {attributes.category.value.replace('_', ' ')}.{semantic}",
                duration_ms=_elapsed_ms(started),
            )
        )

        image_id = self.images.put(image, mime_type) if image and mime_type else None
        report = Report(
            kind=new.kind,
            description=new.description,
            zone=new.zone,
            location_detail=new.location_detail,
            occurred_at=new.occurred_at,
            contact_name=new.contact_name,
            private_details=new.private_details,
            attributes=attributes,
            image_id=image_id,
            embedding=embedding or [],
            token_hash=hash_token(token),
            owner_sub=new.owner_sub,
            owner_email=new.owner_email,
            college_id=new.college_id,
            trace=trace,
        )

        # 2. Matcher: score every open counterpart report.
        started = time.perf_counter()
        pool = self.repo.active_reports(new.kind.opposite, college_of(new.college_id))
        matches = self.matcher.find_matches(report, pool)
        report.trace.append(
            AgentEvent(
                agent=self.matcher.name,
                action=f"Compared against {len(pool)} {new.kind.opposite.value} reports",
                detail=(
                    f"{len(matches)} candidate(s); best {round(matches[0].score * 100)}%."
                    if matches
                    else "No strong candidates yet. I'll keep watching new reports."
                ),
                duration_ms=_elapsed_ms(started),
            )
        )

        # 3. Detective: side-by-side second opinion on the best candidates.
        if matches and self.detective.enabled:
            started = time.perf_counter()
            by_id = {r.id: r for r in pool} | {report.id: report}
            own_image = (image, mime_type) if image and mime_type else None
            before = len(matches)
            matches = self.detective.review(
                matches, by_id, lambda r: own_image if r.id == report.id else self._image_of(r)
            )
            examined = sum(1 for m in matches if m.detective)
            vetoed = before - len(matches)
            report.trace.append(
                AgentEvent(
                    agent=self.detective.name,
                    action=f"Examined {examined} candidate(s) side by side",
                    detail=(
                        (f"Ruled out {vetoed} look-alike(s). " if vetoed else "")
                        + (f"Top verdict: {matches[0].detective.rationale}" if matches and matches[0].detective else "")
                    ).strip()
                    or "No candidates survived close inspection.",
                    duration_ms=_elapsed_ms(started),
                )
            )
        self.repo.save_report(report)

        # 4. Notifier: tell both sides.
        for match in matches:
            self.repo.save_match(match)
            self.notifier.announce_match(match)
            counterpart_id = match.found_id if report.kind is ReportKind.LOST else match.lost_id
            self._log(
                counterpart_id,
                AgentEvent(
                    agent=self.matcher.name,
                    action="New candidate match",
                    detail=f"A new {new.kind.value} report scored {round(match.score * 100)}%.",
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

        return SubmitResult(report=report, token=token, matches=matches)

    def owner_view(self, report_id: str, access: Access) -> OwnerView:
        report = self._authorised_report(report_id, access)
        pairs: list[tuple[Match, Report]] = []
        for match in self.repo.matches_for(report.id):
            other_id = match.found_id if report.kind is ReportKind.LOST else match.lost_id
            other = self.repo.get_report(other_id)
            if other is not None:
                pairs.append((match, other))
        return OwnerView(report=report, matches=pairs, notifications=self.repo.notifications_for(report.id))

    # ------------------------------------------------------------ verification
    def start_claim(self, match_id: str, access: Access) -> list[str]:
        match, lost, found = self._match_parts(match_id)
        self._require_owner(lost, access)
        self._require_claimable(match, found)

        if not match.questions:
            match.questions = self.verifier.questions_for(found)
        match.status = MatchStatus.VERIFYING
        self.repo.save_match(match)
        self._log(
            lost.id,
            AgentEvent(
                agent=self.verifier.name,
                action="Asked ownership questions",
                detail=f"{len(match.questions)} questions based on the finder's private notes.",
            ),
        )
        return match.questions

    def verify_claim(self, match_id: str, access: Access, answers: list[str]) -> VerifyResult:
        match, lost, found = self._match_parts(match_id)
        self._require_owner(lost, access)
        self._require_claimable(match, found)
        if not match.questions:
            raise ConflictError("Start the claim to receive questions first.")

        passed, confidence, feedback = self.verifier.grade(found, match.questions, answers)
        match.attempts += 1
        attempts_left = max(0, MAX_ATTEMPTS - match.attempts)

        if passed:
            match.status = MatchStatus.VERIFIED
            match.pickup_code = "".join(secrets.choice(PICKUP_ALPHABET) for _ in range(6))
            lost.status = found.status = ReportStatus.MATCHED
            self.repo.save_report(lost)
            self.repo.save_report(found)
            self.notifier.notify(
                lost.id,
                f"Verified! Collect your item at {found.zone}"
                f"{' (' + found.location_detail + ')' if found.location_detail else ''}. "
                f"Show pickup code {match.pickup_code}.",
            )
            self.notifier.notify(
                found.id,
                "The owner passed verification. Hand the item over when they show their pickup code.",
            )
        elif attempts_left == 0:
            match.status = MatchStatus.LOCKED
            feedback = "Too many unsuccessful attempts. This claim is locked for safety."
        self.repo.save_match(match)

        self._log(
            lost.id,
            AgentEvent(
                agent=self.verifier.name,
                action="Ownership verified" if passed else "Verification failed",
                detail=f"Confidence {round(confidence * 100)}%. Attempts used: {match.attempts}/{MAX_ATTEMPTS}.",
            ),
        )
        return VerifyResult(
            passed=passed,
            confidence=confidence,
            feedback=feedback,
            attempts_left=attempts_left,
            pickup_code=match.pickup_code if passed else None,
            handover_zone=found.zone if passed else None,
            handover_detail=found.location_detail if passed else None,
        )

    def confirm_handover(self, match_id: str, access: Access, pickup_code: str) -> None:
        match, lost, found = self._match_parts(match_id)
        self._require_owner(found, access)
        if match.status is not MatchStatus.VERIFIED or not match.pickup_code:
            raise ConflictError("This match has not been verified yet.")
        if not hmac.compare_digest(match.pickup_code, pickup_code.strip().upper()):
            raise ForbiddenError("That pickup code is not correct.")

        match.status = MatchStatus.RETURNED
        lost.status = found.status = ReportStatus.RESOLVED
        self.repo.save_match(match)
        for report in (lost, found):
            report.trace.append(
                AgentEvent(agent=self.name, action="Item returned", detail="Handover confirmed with pickup code.")
            )
            self.repo.save_report(report)
        self.notifier.notify(lost.id, "Handover confirmed. Enjoy having your item back!")
        self.notifier.notify(found.id, "Handover confirmed. Thank you for returning it!")

    # ----------------------------------------------------------------- helpers
    def _authorised_report(self, report_id: str, access: Access) -> Report:
        report = self.repo.get_report(report_id)
        if report is None:
            raise NotFoundError("Report not found.")
        self._require_owner(report, access)
        return report

    @staticmethod
    def _require_owner(report: Report, access: Access) -> None:
        if access.user_sub and report.owner_sub and hmac.compare_digest(report.owner_sub, access.user_sub):
            return
        if access.token and hmac.compare_digest(report.token_hash, hash_token(access.token)):
            return
        raise ForbiddenError(
            "You don't have access to this report. Sign in with the account that filed it, or use its tracking code."
        )

    def reports_of(self, user_sub: str) -> list[tuple[Report, list[Match]]]:
        """Every report filed by a signed-in user, newest first, with its matches."""
        return [(r, self.repo.matches_for(r.id)) for r in self.repo.reports_by_owner(user_sub)]

    @staticmethod
    def _require_claimable(match: Match, found: Report) -> None:
        if match.status in (MatchStatus.LOCKED, MatchStatus.RETURNED, MatchStatus.VERIFIED):
            raise ConflictError(f"This match is already {match.status.value}.")
        if found.status is not ReportStatus.OPEN:
            raise ConflictError("This item has already been claimed by someone else.")

    def _match_parts(self, match_id: str) -> tuple[Match, Report, Report]:
        match = self.repo.get_match(match_id)
        if match is None:
            raise NotFoundError("Match not found.")
        lost = self.repo.get_report(match.lost_id)
        found = self.repo.get_report(match.found_id)
        if lost is None or found is None:
            raise NotFoundError("A report in this match no longer exists.")
        return match, lost, found

    def _image_of(self, report: Report) -> Image | None:
        return self.images.get(report.image_id) if report.image_id else None

    def _log(self, report_id: str, event: AgentEvent) -> None:
        report = self.repo.get_report(report_id)
        if report is not None:
            report.trace.append(event)
            self.repo.save_report(report)
