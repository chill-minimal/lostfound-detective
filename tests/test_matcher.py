from datetime import timedelta

from app.agents.matcher import MAX_SCORE, MatcherAgent
from app.models import Category, ItemAttributes, Report, ReportKind, utc_now


def make(kind, category, zone="Library", hours_ago=1.0, color="black", brand="hp", words=("charger", "laptop")):
    return Report(
        kind=kind,
        description=" ".join(words),
        zone=zone,
        occurred_at=utc_now() - timedelta(hours=hours_ago),
        contact_name="x",
        token_hash="h",
        attributes=ItemAttributes(
            category=category, title=" ".join(words), color=color, brand=brand, keywords=list(words)
        ),
    )


def test_identical_items_score_high_but_never_certain():
    lost = make(ReportKind.LOST, Category.ELECTRONICS, hours_ago=3)
    found = make(ReportKind.FOUND, Category.ELECTRONICS, hours_ago=2)
    [match] = MatcherAgent(0.55).find_matches(lost, [found])
    assert 0.9 <= match.score <= MAX_SCORE
    assert any("Same brand" in r for r in match.reasons)


def test_different_categories_are_never_matched():
    lost = make(ReportKind.LOST, Category.WALLET)
    found = make(ReportKind.FOUND, Category.ELECTRONICS)
    assert MatcherAgent(0.0).score(lost, found) is None


def test_item_found_long_before_it_was_lost_is_rejected():
    lost = make(ReportKind.LOST, Category.ELECTRONICS, hours_ago=1)
    found = make(ReportKind.FOUND, Category.ELECTRONICS, hours_ago=30)
    assert MatcherAgent(0.0).score(lost, found) is None


def test_distance_lowers_the_score():
    matcher = MatcherAgent(0.0)
    lost = make(ReportKind.LOST, Category.ELECTRONICS, zone="Library", hours_ago=3)
    near = make(ReportKind.FOUND, Category.ELECTRONICS, zone="Library", hours_ago=2)
    far = make(ReportKind.FOUND, Category.ELECTRONICS, zone="Girls Hostel", hours_ago=2)
    assert matcher.total(matcher.score(lost, near)[0]) > matcher.total(matcher.score(lost, far)[0])


def test_threshold_filters_weak_candidates_and_same_kind_is_ignored():
    lost = make(ReportKind.LOST, Category.ELECTRONICS, color="white", brand="boat", words=("earbuds",), hours_ago=3)
    weak = make(ReportKind.FOUND, Category.ELECTRONICS, zone="Sports Ground", hours_ago=2)
    other_lost = make(ReportKind.LOST, Category.ELECTRONICS, hours_ago=2)
    assert MatcherAgent(0.55).find_matches(lost, [weak, other_lost]) == []


def test_found_report_matches_against_lost_pool():
    found = make(ReportKind.FOUND, Category.ELECTRONICS, hours_ago=1)
    lost = make(ReportKind.LOST, Category.ELECTRONICS, hours_ago=2)
    [match] = MatcherAgent(0.55).find_matches(found, [lost])
    assert (match.lost_id, match.found_id) == (lost.id, found.id)
