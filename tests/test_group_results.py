# SPDX-License-Identifier: AGPL-3.0-or-later
"""The results of singles and of rally matches, each group by itself."""

import math
from dataclasses import replace

import pytest

from group_data import grouped, with_groups
from mixed_data import LOCK, STOP, mixed_records
from open_evaluation.baselines import DEFAULT_ELO, ELO_GRID, fit, probabilities
from open_evaluation.cycle_data import MIN_GROUP_MATCHES, CycleData, build_cycle_data
from open_evaluation.eligibility import (
    OTHER_GROUPS,
    RALLY_DOUBLES,
    RALLY_SINGLES,
    SIDE_OUT_SINGLES,
    Group,
)
from open_evaluation.glicko2 import DEFAULT_GLICKO2, GLICKO2_GRID
from open_evaluation.group_results import GroupResult, build_group_results
from open_evaluation.information import published_results
from open_evaluation.published_sets import recorded_sets
from open_evaluation.rows import build_table
from open_evaluation.withheld import DEFAULTS
from report_data import FEW
from score_data import CFG, NO_CANDIDATE
from segment_data import Played, cycle

# A quarter of the favourites of each side lose, and the two sides differ on many of them.
MIXED = [
    Played(chance=0.7 if n % 4 else 0.3, default=0.6 if n % 3 else 0.4, won=n % 5 > 0)
    for n in range(300)
]


def results(data: CycleData) -> dict[Group, GroupResult]:
    return {one.group: one for one in build_group_results(data, FEW)}


def test_a_group_has_numbers_from_100_scored_matches_on() -> None:
    assert MIN_GROUP_MATCHES == 100
    data = grouped({SIDE_OUT_SINGLES: MIXED[:99], RALLY_DOUBLES: MIXED[:100]})
    found = results(data)
    assert [*found] == [*OTHER_GROUPS]
    assert found[SIDE_OUT_SINGLES] == GroupResult(SIDE_OUT_SINGLES, None, None)
    assert found[RALLY_SINGLES] == GroupResult(RALLY_SINGLES, None, None)
    assert len(found[RALLY_DOUBLES].table.common) == 100


def test_each_group_has_the_rows_of_its_own_matches() -> None:
    data = grouped(dict.fromkeys(OTHER_GROUPS, MIXED[:120]))
    main = build_table(data, FEW)
    for number, group in enumerate(OTHER_GROUPS):
        table = results(data)[group].table
        assert table.common == data.groups[number].scored
        assert [row.name for row in table.rows] == [row.name for row in main.rows]
        for row, same in zip(table.rows, main.rows, strict=True):
            assert row.metrics.keys() == same.metrics.keys()
            assert row.differences.keys() == same.differences.keys()
            assert {one.matches for one in row.metrics.values()} == {120}
        locked = table.rows[0].metrics
        wins = [one.won is (one.chance > 0.5) for one in MIXED[:120]]
        assert locked["accuracy"].value == pytest.approx(sum(wins) / 120)
        errors = [(one.chance - one.won) ** 2 for one in MIXED[:120]]
        assert locked["brier"].value == pytest.approx(math.fsum(errors) / 120)
        # They are on 30 dates, and singles have two players in each match.
        assert locked["brier"].two_way.low < locked["brier"].value < locked["brier"].two_way.high


def test_the_mean_chance_of_the_favourite_is_beside_how_often_it_won() -> None:
    chances = [0.8, 0.3, 0.6, 0.5] * 30
    data = grouped({RALLY_SINGLES: [Played(chance=one, default=one) for one in chances]})
    assert results(data)[RALLY_SINGLES].favourite_chance == pytest.approx(
        (0.8 + 0.7 + 0.6 + 0.5) / 4
    )


def test_a_cycle_without_a_result_has_none_for_a_group_either() -> None:
    data = grouped({SIDE_OUT_SINGLES: MIXED[:200]}, [Played()] * 19)
    assert build_group_results(data, FEW) == ()
    assert published_results(data) == []


def test_every_group_names_its_matches_among_the_published_sets() -> None:
    data = grouped({SIDE_OUT_SINGLES: MIXED[:120], RALLY_DOUBLES: MIXED[:99]})
    with recorded_sets() as sets:
        build_group_results(data, FEW)
    assert sets == {frozenset(one.match_id for one in data.groups[0].scored)}


# What the engine's defaults decline, and where their favourites are others.


def declined(many: int, scored: int = 120) -> CycleData:
    played = [replace(one, default=None) if n < many else one for n, one in enumerate(MIXED)]
    return grouped({SIDE_OUT_SINGLES: played[:scored]})


@pytest.mark.parametrize(
    ("many", "common", "hidden"),
    [(0, 120, False), (1, 120, True), (19, 120, True), (20, 100, False), (101, 120, True)],
)
def test_the_defaults_have_counts_only_when_their_numbers_give_a_few_matches(
    many: int, common: int, hidden: bool
) -> None:
    table = results(declined(many))[SIDE_OUT_SINGLES].table
    row = next(row for row in table.rows if row.name == DEFAULTS)
    assert len(table.common) == common
    assert {one.withheld for one in row.metrics.values()} == {hidden}
    assert {one.matches for one in row.metrics.values()} == {120 - many}


@pytest.mark.parametrize(
    ("apart", "hidden"), [(0, False), (1, True), (19, True), (20, False), (101, True), (120, False)]
)
def test_the_accuracy_of_the_defaults_gives_way_to_that_of_the_locked_release(
    apart: int, hidden: bool
) -> None:
    # With another favourite in a few matches, two accuracies give how those few ended.
    played = [
        Played(chance=0.7, default=0.4 if n < apart else 0.6, won=n % 3 > 0) for n in range(120)
    ]
    data = grouped({RALLY_DOUBLES: played})
    row = next(one for one in results(data)[RALLY_DOUBLES].table.rows if one.name == DEFAULTS)
    assert row.metrics["accuracy"].withheld is row.differences["accuracy"].withheld is hidden
    assert not row.metrics["brier"].withheld
    assert ("favourite-side bias are withheld" in row.note) is hidden
    assert len(published_results(data)) - len(published_results(grouped({}))) == 2 - hidden


def test_a_group_with_400_matches_in_its_history_is_tuned_on_them() -> None:
    data = build_cycle_data(
        mixed_records(singles=30, rally_doubles=0),
        lock_date=LOCK,
        stop=STOP,
        cfg=CFG,
        plan=NO_CANDIDATE,
        wheel=None,
    )
    assert data.groups[0].history_eligible >= 400
    table = results(data)[SIDE_OUT_SINGLES].table
    history = [match for match in data.ledger if match.played_on <= LOCK]
    for name, grid, default in (
        ("Elo", ELO_GRID, DEFAULT_ELO),
        ("Glicko-2", GLICKO2_GRID, DEFAULT_GLICKO2),
    ):
        expected = fit(history, CFG, grid, default, SIDE_OUT_SINGLES)
        assert expected.tuned
        assert table.tuned[name].fitted == expected
        found = probabilities(data.ledger, expected.settings, SIDE_OUT_SINGLES.formats)
        assert table.tuned[name].uncalibrated == found


def test_a_group_with_a_short_history_says_that_its_baselines_are_not_tuned() -> None:
    table = results(grouped({SIDE_OUT_SINGLES: MIXED[:120]}))[SIDE_OUT_SINGLES].table
    for name, one in table.tuned.items():
        assert (one.fitted.tuned, one.fitted.a) == (False, 1.0)
        note = next(row.note for row in table.rows if row.name == f"{name}, tuned and calibrated")
        assert "holds 0 of the 400 eligible matches" in note


def test_a_candidate_changes_no_group() -> None:
    chosen = {SIDE_OUT_SINGLES: MIXED[:120]}
    with_candidate = with_groups(cycle([Played()] * 40), chosen)
    assert with_candidate.candidate is not None
    assert build_group_results(with_candidate, FEW) == build_group_results(grouped(chosen), FEW)
