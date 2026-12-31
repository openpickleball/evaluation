# SPDX-License-Identifier: AGPL-3.0-or-later
"""The rating gap comparison of one cycle, and which reports in a row reopen the decision."""

from collections.abc import Collection, Mapping
from dataclasses import replace

import pytest

from open_evaluation import gap_comparison, intervals, rating_gap
from open_evaluation.cycle_data import CycleData
from open_evaluation.gap_comparison import (
    GapComparison,
    GapPair,
    GapSeries,
    compare_gap,
    gap_series,
)
from open_evaluation.predict import rate
from open_evaluation.published_sets import recorded_sets
from open_evaluation.rating_gap import LEAST_MATCHES, Outcome, counted_matches, read_gap
from open_evaluation.segment_groups import player_ratings_before
from report_data import deviation, result_of
from score_data import cycle_of, small_ledger, wide_ledger

ABOVE, BELOW, NONE = Outcome.ABOVE, Outcome.BELOW, Outcome.NO_LARGE_MISS


@pytest.fixture(scope="module")
def data() -> CycleData:
    """Five groups of four players. The release declined a match of each group."""
    return cycle_of(wide_ledger())


@pytest.fixture(scope="module")
def estimates(data: CycleData) -> dict[str, float]:
    """An estimate of all players but one."""
    players = sorted({code for one in data.ledger for code in one.team_a + one.team_b})
    return {code: 3.0 + number / 10 for number, code in enumerate(players[1:])}


def lower_limits(monkeypatch: pytest.MonkeyPatch, outcome: Outcome | None = None) -> None:
    """Let few players and matches do, and have the rule give this outcome."""
    for module in (rating_gap, gap_comparison):
        monkeypatch.setattr(module, "LEAST_PLAYERS", 1)
    if outcome is not None:
        monkeypatch.setattr(rating_gap, "read_rule", lambda *args: outcome)


def test_it_reads_the_matches_that_the_release_predicted(
    data: CycleData, estimates: dict[str, float]
) -> None:
    before = player_ratings_before(data)
    declined = before.keys() - data.locked.keys()
    assert len(declined) == 5
    kept = {name: ratings for name, ratings in before.items() if name in data.locked}
    found = compare_gap(data, estimates).reading
    assert found == read_gap(data.ledger, data.cfg, estimates, kept)
    assert found.usable < read_gap(data.ledger, data.cfg, estimates, before).usable
    assert (found.players, found.outcome) == (len(estimates), Outcome.NOT_ENOUGH)


def test_the_averages_are_over_the_players_that_the_reading_counts(
    data: CycleData, estimates: dict[str, float], monkeypatch: pytest.MonkeyPatch
) -> None:
    lower_limits(monkeypatch)
    before = {name: one for name, one in player_ratings_before(data).items() if name in data.locked}
    counted = counted_matches(data.ledger, data.cfg, before)
    # Without two of its matches one player has too few, and its estimate would stand out.
    lonely = counted[0].team_a[0]
    some = {**estimates, lonely: 8.0}
    gone = {one.match_id for one in counted if lonely in one.team_a + one.team_b}
    left = set(sorted(gone)[: len(gone) - LEAST_MATCHES + 1])
    monkeypatch.setattr(
        gap_comparison,
        "player_ratings_before",
        lambda data: {name: one for name, one in before.items() if name not in left},
    )
    found = compare_gap(data, some)
    # The others of its group play the same matches.
    group = {code for one in counted if one.match_id in left for code in one.team_a + one.team_b}
    players = some.keys() - group
    assert found.reading.players == len(players) > 0
    ratings = rate(data.ledger, data.cfg, data.stop)["doubles"]
    assert found.average_estimate == pytest.approx(sum(map(some.get, players)) / len(players))
    assert found.average_rating == pytest.approx(sum(map(ratings.get, players)) / len(players))


def test_too_few_players_have_no_average(data: CycleData, estimates: dict[str, float]) -> None:
    found = compare_gap(data, estimates)
    assert (found.average_estimate, found.average_rating) == (None, None)


def test_no_estimates_at_all_are_not_enough_data(data: CycleData) -> None:
    reading = compare_gap(data, {}).reading
    assert (reading.players, reading.usable, reading.outcome) == (0, 0, Outcome.NOT_ENOUGH)


def test_the_ends_are_shown_from_enough_dates_on(
    data: CycleData, estimates: dict[str, float], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert not compare_gap(data, estimates).shows_ends
    monkeypatch.setattr(intervals, "LEAST_SHOWN_DATES", 3)
    assert compare_gap(data, estimates).shows_ends


def test_a_shown_share_names_its_matches(
    data: CycleData, estimates: dict[str, float], monkeypatch: pytest.MonkeyPatch
) -> None:
    with recorded_sets() as sets:
        compare_gap(data, estimates)
    assert sets == set()
    lower_limits(monkeypatch, NONE)
    with recorded_sets() as sets:
        found = compare_gap(data, estimates)
    assert {found.reading.usable, len(data.locked)} == {len(one) for one in sets}
    assert set(data.locked) in sets


def test_a_comparison_has_a_reading_or_the_reason_for_none(
    data: CycleData, estimates: dict[str, float]
) -> None:
    reading = compare_gap(data, estimates).reading
    for fields in ({}, {"reading": reading, "why_none": "failed"}):
        with pytest.raises(ValueError, match="either"):
            GapComparison(**fields)


# Two reports in a row


@pytest.mark.parametrize(
    ("results", "ended", "reopened", "waiting"),
    [
        ({}, (), [], []),
        ({1: ABOVE}, (), [], []),
        ({1: ABOVE, 2: ABOVE}, (), [GapPair(1, 2, ABOVE)], []),
        ({1: BELOW, 2: BELOW}, (), [GapPair(1, 2, BELOW)], []),
        ({1: ABOVE, 2: BELOW}, (), [], []),
        ({1: NONE, 2: NONE}, (), [], []),
        # Any other result in between starts the count again, also a report without one.
        *(
            ({1: ABOVE, 2: between, 3: ABOVE}, (), [], [])
            for between in (NONE, BELOW, Outcome.NOT_ENOUGH, Outcome.DISAGREE, None)
        ),
        # A cycle that ended is skipped, and one that is not settled is waited for.
        ({1: ABOVE, 3: ABOVE}, (2,), [GapPair(1, 3, ABOVE)], []),
        ({1: ABOVE, 3: ABOVE}, (), [], [GapPair(1, 3, ABOVE, (2,))]),
        ({1: ABOVE, 5: ABOVE}, (3,), [], [GapPair(1, 5, ABOVE, (2, 4))]),
        ({1: ABOVE, 3: BELOW}, (), [], []),
        # The report in between settles both sides, whatever else is open.
        ({1: ABOVE, 3: None, 5: ABOVE}, (), [], []),
        # It never waits for a cycle with a lower number than both, or a higher one.
        ({2: ABOVE, 3: ABOVE}, (), [GapPair(2, 3, ABOVE)], []),
        ({3: ABOVE, 4: ABOVE}, (5,), [GapPair(3, 4, ABOVE)], []),
        (
            {1: ABOVE, 2: ABOVE, 3: ABOVE, 5: ABOVE},
            (),
            [GapPair(1, 2, ABOVE), GapPair(2, 3, ABOVE)],
            [GapPair(3, 5, ABOVE, (4,))],
        ),
    ],
)
def test_the_pairs_that_reopen_the_decision(
    results: Mapping[int, Outcome | None],
    ended: Collection[int],
    reopened: list[GapPair],
    waiting: list[GapPair],
) -> None:
    # The order in which the cycles were scored changes nothing.
    for given in (results, dict(reversed(results.items()))):
        found = gap_series(given, ended)
        assert list(found.reopened) == reopened
        assert list(found.waiting) == waiting


def test_the_words_of_score_json_are_enough() -> None:
    found = gap_series({1: "above the range", 2: "above the range"}, ())
    assert found.reopened == (GapPair(1, 2, ABOVE),)


# What a report can hold


def test_a_cycle_without_a_result_has_no_reading(
    data: CycleData, estimates: dict[str, float]
) -> None:
    found = compare_gap(data, estimates)
    result = result_of(data, gap=found)
    few = cycle_of(small_ledger())
    fields = {"table": None, "information": None, "groups": ()}
    replace(result, data=few, gap=GapComparison(why_none="no_result"), **fields)
    with pytest.raises(ValueError, match="gives no results"):
        replace(result, data=few, **fields)


def test_a_deviation_has_no_series(data: CycleData) -> None:
    result = result_of(data, gap_series=GapSeries())
    deviation(result, gap_series=None)
    with pytest.raises(ValueError, match="only the locked run"):
        deviation(result)
