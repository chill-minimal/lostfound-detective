"""Intake agent: turns a photo + free-text description into structured attributes."""

from __future__ import annotations

from typing import Final

from pydantic import BaseModel, Field

from app.models import Category, ItemAttributes, ReportKind
from app.services.llm import StructuredLLM
from app.text import clean, find_color, tokens

CATEGORY_HINTS: Final[dict[Category, frozenset[str]]] = {
    Category.ELECTRONICS: frozenset(
        "phone mobile iphone samsung laptop macbook charger earphones earbuds airpods "
        "headphones calculator tablet ipad powerbank pendrive usb smartwatch watch mouse".split()
    ),
    Category.ID_CARD: frozenset("id card identity aadhaar license licence badge pass".split()),
    Category.WALLET: frozenset("wallet purse cardholder pouch money".split()),
    Category.KEYS: frozenset("key keys keychain keyring bike scooter locker".split()),
    Category.BAG: frozenset("bag backpack handbag tote sling satchel luggage".split()),
    Category.BOOKS: frozenset("book books notebook textbook diary record novel notes".split()),
    Category.CLOTHING: frozenset("jacket hoodie sweater shirt cap hat scarf shoe shoes umbrella".split()),
    Category.ACCESSORIES: frozenset("spectacles glasses sunglasses ring bracelet chain earring".split()),
    Category.BOTTLE: frozenset("bottle flask tumbler sipper lunchbox tiffin".split()),
}

KNOWN_BRANDS: Final[frozenset[str]] = frozenset(
    "apple samsung oneplus xiaomi redmi realme vivo oppo hp dell lenovo asus acer boat "
    "jbl sony casio titan fastrack milton cello wildcraft skybags nike adidas puma "
    "rayban noise".split()
)


class IntakeResult(BaseModel):
    """Schema Gemini fills in. Kept flat and simple for reliable JSON output."""

    category: Category
    title: str = Field(description="Short name, e.g. 'Black HP laptop charger'")
    color: str = Field(description="Dominant colour, lower case, or empty")
    brand: str = Field(description="Brand if visible or stated, else empty")
    features: list[str] = Field(description="Up to 6 distinguishing visible features")
    keywords: list[str] = Field(description="Up to 12 lower-case search keywords")


PROMPT: Final[str] = """You are the Intake agent of a campus Lost & Found service.
A user has reported a {kind} item. Using the photo (if any) and the description,
extract structured attributes that will help match it with the counterpart report.
Only state what is visible or written. Do not invent serial numbers or names.
Never copy personal data (phone numbers, ID numbers, names) into the output.

Description: \"\"\"{description}\"\"\"
"""


class IntakeAgent:
    name = "Intake agent"

    def __init__(self, llm: StructuredLLM | None) -> None:
        self._llm = llm

    @property
    def uses_ai(self) -> bool:
        return self._llm is not None

    def analyse(
        self,
        kind: ReportKind,
        description: str,
        image: bytes | None = None,
        mime_type: str | None = None,
    ) -> tuple[ItemAttributes, str]:
        """Return attributes and a short note on how they were produced."""
        heuristic = self._heuristic(description)
        if self._llm is None:
            return heuristic, "Extracted attributes with on-device rules."

        result = self._llm.generate(
            PROMPT.format(kind=kind.value, description=description),
            IntakeResult,
            image=image,
            mime_type=mime_type,
        )
        if result is None:
            return heuristic, "Gemini unavailable, used rule-based extraction."

        merged_keywords = list(
            dict.fromkeys([k.lower() for k in result.keywords] + heuristic.keywords)
        )[:16]
        attributes = ItemAttributes(
            category=result.category,
            title=clean(result.title, 80) or heuristic.title,
            color=clean(result.color.lower(), 40) or heuristic.color,
            brand=clean(result.brand.lower(), 40) or heuristic.brand,
            features=[clean(f, 60) for f in result.features if f.strip()][:8],
            keywords=merged_keywords,
        )
        source = "photo and description" if image else "description"
        return attributes, f"Gemini analysed the {source}."

    @staticmethod
    def _heuristic(description: str) -> ItemAttributes:
        words = tokens(description)
        best, best_hits = Category.OTHER, 0
        for category, hints in CATEGORY_HINTS.items():
            hits = len(words & hints)
            if hits > best_hits:
                best, best_hits = category, hits
        brand = next((w for w in sorted(words) if w in KNOWN_BRANDS), "")
        title = clean(description, 80).split(".")[0][:60] or "Unlabelled item"
        return ItemAttributes(
            category=best,
            title=title,
            color=find_color(description),
            brand=brand,
            features=[],
            keywords=sorted(words)[:16],
        )
