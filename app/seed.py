"""Demo data so the board is useful on first visit. Uses no AI calls."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from app.agents.coordinator import Coordinator
from app.agents.workflow import NewReport
from app.colleges import DEMO_COLLEGE_ID
from app.models import Category, ItemAttributes, Report, ReportKind, utc_now

_FOUND_ITEMS: tuple[tuple[NewReport, ItemAttributes, float], ...] = (
    (
        NewReport(
            kind=ReportKind.FOUND,
            description="Black HP laptop charger with a braided cable, left on a reading table.",
            zone="Library",
            location_detail="Handed to the library front desk",
            occurred_at=utc_now(),
            contact_name="Library desk",
            private_details="There is a yellow smiley sticker on the power brick and the cable has a red velcro tie.",
        ),
        ItemAttributes(
            category=Category.ELECTRONICS,
            title="Black HP laptop charger",
            color="black",
            brand="hp",
            features=["braided cable", "65W brick"],
            keywords=["charger", "laptop", "hp", "adapter", "cable", "black"],
        ),
        5,
    ),
    (
        NewReport(
            kind=ReportKind.FOUND,
            description="Blue Milton steel water bottle found under a bench.",
            zone="Sports Ground",
            location_detail="Kept at the sports room",
            occurred_at=utc_now(),
            contact_name="Sports office",
            private_details="Name initials R.K. scratched near the bottom and a dent on the cap.",
        ),
        ItemAttributes(
            category=Category.BOTTLE,
            title="Blue Milton steel bottle",
            color="blue",
            brand="milton",
            features=["steel", "dented cap"],
            keywords=["bottle", "water", "steel", "milton", "blue", "flask"],
        ),
        20,
    ),
    (
        NewReport(
            kind=ReportKind.FOUND,
            description="Brown leather wallet found near the billing counter.",
            zone="Canteen",
            location_detail="Deposited at the Admin Block security desk",
            occurred_at=utc_now(),
            contact_name="Canteen staff",
            private_details="Contains a metro card, a photo of a golden retriever and two 100 rupee notes.",
        ),
        ItemAttributes(
            category=Category.WALLET,
            title="Brown leather wallet",
            color="brown",
            brand="",
            features=["leather", "bi-fold"],
            keywords=["wallet", "leather", "brown", "purse", "cards"],
        ),
        3,
    ),
    (
        NewReport(
            kind=ReportKind.FOUND,
            description="Set of two keys on a Royal Enfield keychain.",
            zone="Parking",
            location_detail="With the parking security guard",
            occurred_at=utc_now(),
            contact_name="Security",
            private_details="One small silver key for a locker and a black rubber bottle opener attached.",
        ),
        ItemAttributes(
            category=Category.KEYS,
            title="Bike keys on Royal Enfield keychain",
            color="silver",
            brand="",
            features=["two keys", "metal keychain"],
            keywords=["keys", "bike", "keychain", "royal", "enfield", "motorcycle"],
        ),
        30,
    ),
    (
        NewReport(
            kind=ReportKind.FOUND,
            description="White boAt wireless earbuds case found on a lab bench.",
            zone="Labs Block",
            location_detail="Lab assistant's cabin, room L-204",
            occurred_at=utc_now(),
            contact_name="Lab assistant",
            private_details="Only the left earbud is inside the case and it has a small crack on the lid.",
        ),
        ItemAttributes(
            category=Category.ELECTRONICS,
            title="White boAt earbuds case",
            color="white",
            brand="boat",
            features=["charging case", "cracked lid"],
            keywords=["earbuds", "earphones", "boat", "wireless", "case", "white", "airdopes"],
        ),
        8,
    ),
    (
        NewReport(
            kind=ReportKind.FOUND,
            description="College ID card in a red lanyard found on the auditorium seats.",
            zone="Auditorium",
            location_detail="Admin Block reception",
            occurred_at=utc_now(),
            contact_name="Event volunteer",
            private_details="Second-year CSE student, the lanyard has a small metal star charm.",
        ),
        ItemAttributes(
            category=Category.ID_CARD,
            title="College ID card with red lanyard",
            color="red",
            brand="",
            features=["red lanyard", "photo ID"],
            keywords=["id", "card", "identity", "lanyard", "college", "red"],
        ),
        2,
    ),
)


def seed_demo(coordinator: Coordinator) -> int:
    """Insert demo found items if the store is empty. Returns how many were added."""
    stats = coordinator.repo.stats(DEMO_COLLEGE_ID)
    if stats["lost"] or stats["found"]:
        return 0
    for report, attributes, hours_ago in _FOUND_ITEMS:
        report.occurred_at = utc_now() - timedelta(hours=hours_ago)
        report.college_id = DEMO_COLLEGE_ID
        coordinator.submit_report(report, attributes=attributes)
    return len(_FOUND_ITEMS)


def backfill_embeddings(coordinator: Coordinator, limit: int = 60) -> int:
    """Give older open reports a semantic embedding (runs once per instance start)."""
    if not coordinator.intake.uses_ai:
        return 0
    missing = [
        report for kind in ReportKind for report in coordinator.repo.active_reports(kind) if not report.embedding
    ][:limit]

    def fill(report: Report) -> bool:
        embedding = coordinator.intake.embed(report.attributes, report.description)
        if not embedding:
            return False
        report.embedding = embedding
        coordinator.repo.save_report(report)
        return True

    with ThreadPoolExecutor(max_workers=6) as pool:
        return sum(pool.map(fill, missing))
