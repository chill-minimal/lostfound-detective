"""Static checks on the web client: accessibility, safe DOM use, colour contrast and asset wiring.

These run without a browser by parsing the HTML, CSS and ES modules the server ships.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from app.api.web import STATIC_DIR

ROOT = STATIC_DIR.parent
PAGES = ["index.html", "privacy.html"]
MODULES = sorted((STATIC_DIR / "js").glob("*.js"))


class _Page(HTMLParser):
    """Collects the tags and attributes the checks below need."""

    def __init__(self) -> None:
        super().__init__()
        self.tags: list[tuple[str, dict[str, str]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append((tag, {k: v or "" for k, v in attrs}))

    def find(self, tag: str) -> list[dict[str, str]]:
        return [attrs for t, attrs in self.tags if t == tag]

    def ids(self) -> set[str]:
        return {attrs["id"] for _, attrs in self.tags if "id" in attrs}


def _parse(name: str) -> _Page:
    page = _Page()
    page.feed((STATIC_DIR / name).read_text(encoding="utf-8"))
    return page


# ------------------------------------------------------------- accessibility
@pytest.mark.parametrize("name", PAGES)
def test_pages_declare_language_viewport_and_title(name):
    html = (STATIC_DIR / name).read_text(encoding="utf-8")
    page = _parse(name)
    assert page.find("html")[0].get("lang") == "en"
    assert any(m.get("name") == "viewport" for m in page.find("meta"))
    assert re.search(r"<title>[^<]+</title>", html)


def test_skip_link_targets_the_main_landmark():
    page = _parse("index.html")
    skip = [a for a in page.find("a") if "skip-link" in a.get("class", "")]
    assert skip, "missing skip link"
    target = skip[0]["href"].lstrip("#")
    assert target in page.ids()
    assert any(m.get("id") == target for m in page.find("main"))


def test_navigation_landmarks_have_unique_names():
    labels = [nav.get("aria-label", "") for nav in _parse("index.html").find("nav")]
    assert all(labels), "every <nav> needs an aria-label"
    assert len(labels) == len(set(labels))


def test_dialogs_are_labelled_by_existing_headings():
    page = _parse("index.html")
    for dialog in page.find("dialog"):
        assert dialog.get("aria-labelledby"), dialog
    # labels of dialogs filled at runtime are created by the client; static ones must exist now
    assert "verify-title" in page.ids()


def test_icons_are_hidden_from_screen_readers_and_icon_buttons_are_named():
    page = _parse("index.html")
    assert all(svg.get("aria-hidden") == "true" for svg in page.find("svg"))
    for button in page.find("button"):
        if "icon-btn" in button.get("class", ""):
            assert button.get("aria-label"), button
    for link in page.find("a"):
        if "tab-fab" in link.get("class", ""):
            assert link.get("aria-label"), link


def test_status_messages_are_announced():
    toast = next(d for d in _parse("index.html").find("div") if d.get("id") == "toast")
    assert toast.get("role") == "status"
    assert toast.get("aria-live") == "polite"


def test_reduced_motion_and_focus_styles_exist():
    css = (STATIC_DIR / "styles.css").read_text(encoding="utf-8")
    assert "prefers-reduced-motion: reduce" in css
    assert ":focus-visible" in css


# ------------------------------------------------------------------- contrast
def _tokens() -> dict[str, str]:
    css = (STATIC_DIR / "styles.css").read_text(encoding="utf-8")
    return dict(re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})", css))


def _luminance(hex_colour: str) -> float:
    def channel(c: int) -> float:
        s = c / 255
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = (int(hex_colour[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast(fg: str, bg: str) -> float:
    lighter, darker = sorted((_luminance(fg), _luminance(bg)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


@pytest.mark.parametrize("fg", ["fg", "fg-2", "muted", "faint", "gold", "green", "amber", "red", "lost"])
@pytest.mark.parametrize("bg", ["bg", "surface", "surface-2"])
def test_text_colours_meet_wcag_aa(fg, bg):
    tokens = _tokens()
    assert contrast(tokens[fg], tokens[bg]) >= 4.5, f"--{fg} on --{bg}"


def test_gold_buttons_meet_wcag_aa():
    tokens = _tokens()
    assert contrast(tokens["gold-ink"], tokens["gold"]) >= 4.5


def test_contrast_helper_matches_known_values():
    assert contrast("#000000", "#ffffff") == pytest.approx(21.0)
    assert contrast("#777777", "#777777") == pytest.approx(1.0)


# --------------------------------------------------------- safe DOM, no inline
@pytest.mark.parametrize("module", MODULES, ids=lambda p: p.name)
def test_modules_never_parse_strings_as_html_or_code(module):
    text = module.read_text(encoding="utf-8")
    source = re.sub(r"/\*.*?\*/|^\s*//.*$", "", text, flags=re.S | re.M)  # comments may mention them
    for forbidden in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
        assert forbidden not in source, f"{module.name} uses {forbidden}"


@pytest.mark.parametrize("name", PAGES)
def test_pages_have_no_inline_scripts_handlers_or_styles(name):
    page = _parse(name)
    for script in page.find("script"):
        assert script.get("src"), "inline <script> would be blocked by the CSP"
    for tag, attrs in page.tags:
        assert not [a for a in attrs if a.startswith("on")], f"inline handler on <{tag}>"
        assert "style" not in attrs, f"inline style on <{tag}>"


# --------------------------------------------------------------- asset wiring
def test_every_module_import_resolves():
    for module in MODULES:
        for target in re.findall(r'from "\./([\w-]+\.js)"', module.read_text(encoding="utf-8")):
            assert (STATIC_DIR / "js" / target).is_file(), f"{module.name} imports missing {target}"


def test_entry_assets_share_one_cache_version():
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert len(set(re.findall(r"/static/[\w/.-]+\?v=(\d+)", html))) == 1


def test_client_modules_are_revalidated_on_every_load(client):
    assert client.get("/static/js/core.js").headers["cache-control"] == "no-cache"


@pytest.mark.parametrize("name", PAGES)
def test_static_references_are_served(client, name):
    html = (STATIC_DIR / name).read_text(encoding="utf-8")
    refs = set(re.findall(r'(?:src|href)="(/static/[^"?]+)', html))
    assert refs
    for ref in refs:
        assert client.get(ref).status_code == 200, ref


def test_lazy_3d_bundle_exists_where_explore_imports_it():
    explore = (STATIC_DIR / "js" / "explore.js").read_text(encoding="utf-8")
    target = re.search(r'CAMPUS_BUNDLE = "\.\./([\w.]+)\?v=\d+"', explore)
    assert target is not None
    assert (STATIC_DIR / target.group(1)).is_file()


# ----------------------------------------------------------- repository hygiene
def test_env_example_documents_every_setting_without_secrets():
    config = (ROOT / "app" / "config.py").read_text(encoding="utf-8")
    used = set(re.findall(r'(?:environ\.get|_flag)\("([A-Z_]+)"', config))
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    documented = set(re.findall(r"^([A-Z_]+)=", example, flags=re.M))
    assert used <= documented, f"undocumented: {used - documented}"
    assert not re.search(r"(?i)(secret|password|api_key)\s*=\s*\S", example)


@pytest.mark.parametrize("requirements", ["requirements.txt", "requirements-dev.txt"])
def test_dependencies_are_pinned(requirements):
    lines = [
        line.strip()
        for line in Path(ROOT / requirements).read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith(("#", "-r"))
    ]
    assert lines
    assert all("==" in line for line in lines), lines


@pytest.mark.parametrize(("pattern", "limit"), [("app/**/*.py", 200), ("static/js/*.js", 400)])
def test_every_source_file_stays_small(pattern, limit):
    """Python modules stay under 200 lines; Prettier-formatted client modules under 400."""
    sizes = {p.name: len(p.read_text(encoding="utf-8").splitlines()) for p in ROOT.glob(pattern)}
    assert sizes
    assert max(sizes.values()) <= limit, {name: n for name, n in sizes.items() if n > limit}
