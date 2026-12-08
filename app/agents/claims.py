"""Claim desk: ownership questions, answer grading, pickup codes and the handover.

claim -> Verifier asks questions -> verify (3 attempts) -> pickup code -> handover
"""

from __future__ import annotations

import hmac
from dataclasses import dataclass

from app.agents.notifier import NotifierAgent
from app.agents.verifier import MAX_ATTEMPTS, VerifierAgent
from app.agents.workflow import (
    Access,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    VerifyResult,
    append_trace,
    new_pickup_code,
    require_claimable,
    require_owner,
)
from app.models import AgentEvent, Match, MatchStatus, Report, ReportStatus
from app.services.repository import Repository


@dataclass(slots=True)
class ClaimDesk:
    """Runs the second half of the workflow, after a match has been found."""

    repo: Repository
    verifier: VerifierAgent
    notifier: NotifierAgent
    coordinator_name: str

    def start_claim(self, match_id: str, access: Access) -> list[str]:
        """The lost item's owner asks to claim a candidate; returns the ownership questions."""
        match, lost, found = self.match_parts(match_id)
        require_owner(lost, access)
        require_claimable(match, found)
        if not match.questions:
            match.questions = self.verifier.questions_for(found)
        match.status = MatchStatus.VERIFYING
        self.repo.save_match(match)
        append_trace(
            self.repo,
            lost.id,
            AgentEvent(
                agent=self.verifier.name,
                action="Asked ownership questions",
                detail=f"{len(match.questions)} questions based on the finder's private notes.",
            ),
        )
        return match.questions

    def verify_claim(self, match_id: str, access: Access, answers: list[str]) -> VerifyResult:
        """Grade the answers. Success issues a pickup code; the third failure locks the claim."""
        match, lost, found = self.match_parts(match_id)
        require_owner(lost, access)
        require_claimable(match, found)
        if not match.questions:
            raise ConflictError("Start the claim to receive questions first.")

        passed, confidence, feedback = self.verifier.grade(found, match.questions, answers)
        match.attempts += 1
        attempts_left = max(0, MAX_ATTEMPTS - match.attempts)
        if passed:
            self._approve(match, lost, found)
        elif attempts_left == 0:
            match.status = MatchStatus.LOCKED
            feedback = "Too many unsuccessful attempts. This claim is locked for safety."
        self.repo.save_match(match)
        append_trace(
            self.repo,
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
        """The finder enters the owner's pickup code; both reports close."""
        match, lost, found = self.match_parts(match_id)
        require_owner(found, access)
        if match.status is not MatchStatus.VERIFIED or not match.pickup_code:
            raise ConflictError("This match has not been verified yet.")
        if not hmac.compare_digest(match.pickup_code, pickup_code.strip().upper()):
            raise ForbiddenError("That pickup code is not correct.")

        match.status = MatchStatus.RETURNED
        lost.status = found.status = ReportStatus.RESOLVED
        self.repo.save_match(match)
        for report in (lost, found):
            report.trace.append(
                AgentEvent(
                    agent=self.coordinator_name, action="Item returned", detail="Handover confirmed with pickup code."
                )
            )
            self.repo.save_report(report)
        self.notifier.notify(lost.id, "Handover confirmed. Enjoy having your item back!")
        self.notifier.notify(found.id, "Handover confirmed. Thank you for returning it!")

    def match_parts(self, match_id: str) -> tuple[Match, Report, Report]:
        """A match with both of its reports, or 404."""
        match = self.repo.get_match(match_id)
        if match is None:
            raise NotFoundError("Match not found.")
        lost = self.repo.get_report(match.lost_id)
        found = self.repo.get_report(match.found_id)
        if lost is None or found is None:
            raise NotFoundError("A report in this match no longer exists.")
        return match, lost, found

    def _approve(self, match: Match, lost: Report, found: Report) -> None:
        match.status = MatchStatus.VERIFIED
        match.pickup_code = new_pickup_code()
        lost.status = found.status = ReportStatus.MATCHED
        self.repo.save_report(lost)
        self.repo.save_report(found)
        where = found.zone + (f" ({found.location_detail})" if found.location_detail else "")
        self.notifier.notify(lost.id, f"Verified! Collect your item at {where}. Show pickup code {match.pickup_code}.")
        self.notifier.notify(
            found.id, "The owner passed verification. Hand the item over when they show their pickup code."
        )
