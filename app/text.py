"""Small, dependency-free text helpers used by the agents."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Final

STOPWORDS: Final[frozenset[str]] = frozenset(
    """a an and are as at be by for from has have i in is it its my of on or our
    the this to was with near left lost found someone some there they near
    around inside outside today yesterday morning evening afternoon""".split()
)

COLORS: Final[tuple[str, ...]] = (
    "black",
    "white",
    "grey",
    "gray",
    "silver",
    "gold",
    "red",
    "maroon",
    "pink",
    "orange",
    "yellow",
    "green",
    "olive",
    "teal",
    "blue",
    "navy",
    "purple",
    "violet",
    "brown",
    "beige",
    "cream",
    "transparent",
)

_WORD = re.compile(r"[a-z0-9]+")


def tokens(text: str) -> set[str]:
    """Lower-cased content words of length >= 2, minus stopwords."""
    return {w for w in _WORD.findall(text.lower()) if len(w) >= 2 and w not in STOPWORDS}


def jaccard(a: Iterable[str], b: Iterable[str]) -> float:
    set_a, set_b = set(a), set(b)
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / len(set_a | set_b)


def overlap(a: Iterable[str], b: Iterable[str]) -> float:
    """Share of the smaller set that appears in the larger (robust to length gaps)."""
    set_a, set_b = set(a), set(b)
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / min(len(set_a), len(set_b))


def find_color(text: str) -> str:
    words = _WORD.findall(text.lower())
    for word in words:
        if word in COLORS:
            return "grey" if word == "gray" else word
    return ""


def clean(text: str, limit: int) -> str:
    """Collapse whitespace, strip control characters and cap length."""
    collapsed = " ".join("".join(ch for ch in text if ch.isprintable()).split())
    return collapsed[:limit]
