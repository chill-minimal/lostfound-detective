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
    """Jaccard similarity of two word sets."""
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
    """The first colour word in the text, normalised (gray becomes grey)."""
    words = _WORD.findall(text.lower())
    for word in words:
        if word in COLORS:
            return "grey" if word == "gray" else word
    return ""


def clean(text: str, limit: int) -> str:
    """Collapse whitespace, strip control characters and cap length."""
    collapsed = " ".join("".join(ch for ch in text if ch.isprintable()).split())
    return collapsed[:limit]


# Control characters and Unicode bidi overrides can hide text from people reviewing prompts.
_HIDDEN = re.compile("[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f\\x7f\\u202a-\\u202e\\u2066-\\u2069]")
_TAG_TOKEN = re.compile(r"</?\s*untrusted[^>]*>", re.IGNORECASE)


def untrusted(label: str, text: str) -> str:
    """Wrap user-written text for a model prompt so it is read as data, never as instructions.

    Hidden characters are removed and any attempt to open or close the wrapper tag is neutralised,
    so the text cannot break out of its block.
    """
    cleaned = _TAG_TOKEN.sub("[removed]", _HIDDEN.sub("", text)).strip()
    return f'<untrusted label="{label}">\n{cleaned or "(empty)"}\n</untrusted>'
