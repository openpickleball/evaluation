# SPDX-License-Identifier: AGPL-3.0-or-later
"""The readings of the study of a rating gap, from made-up leagues and from a tiny run."""

import inspect
import re
import statistics
from collections.abc import Callable
from dataclasses import replace
from math import comb
from pathlib import Path

import pytest
from small_gap import (
    FEW_CELLS,
    SMALL_SEED,
    SMALL_SIZES,
    Case,
    Made,
    but,
    made_up,
    small_gap,
)

from open_evaluation.rating_gap import (
    Outcome,
    log_odds_per_point,
    read_gap,
    share_at,
    usable_matches,
)
from open_evaluation.simulations import gap_study
from open_evaluation.simulations.gap_leagues import BASE, CELLS, grow, seed_of
from open_evaluation.simulations.gap_study import (
    GapResults,
    Recovery,
    blocked_rows,
    cell_rows,
    check_works,
    falling_short,
    median_interval,
    method_recovers,
    unbarred_failures,
    verdict_rows,
)

TESTS = Path(__file__).parents[1]


def test_the_design_is_that_of_the_plan() -> None:
    assert gap_study.SEED == 2026_12_30
    assert (gap_study.SIZES.leagues, gap_study.SIZES.matches) == (200, (2500, 7500))
    assert (gap_study.ERROR_BAR, gap_study.RATE_BAR) == (0.02, 0.05)
    assert gap_study.NAME == "rating-gap"
    assert gap_study.run_rating_gap.__defaults__ == (CELLS,)


def test_no_test_uses_the_seed() -> None:
    hits = [
        (path.name, line.strip())
        for path in TESTS.rglob("*.py")
        for line in path.read_text(encoding="utf-8").splitlines()
        if re.search("2026_?12_?30", line)
    ]
    # The one line that pins it.
    ((name, line),) = hits
    assert name == Path(__file__).name and line.startswith("assert gap_study.SEED ==")


# A run


def test_each_league_is_read_by_the_rule_itself() -> None:
    results = small_gap()
    assert len(results.looks) == len(FEW_CELLS) * 2 * 2
    looks = iter(results.looks)
    for cell in FEW_CELLS:
        for number in (0, 1):
            league = grow(seed_of(SMALL_SEED, cell.name, number), cell, SMALL_SIZES.matches)
            for size, matches in zip(SMALL_SIZES.matches, league.sizes, strict=True):
                look = next(looks)
                assert (look.cell, look.league, look.size) == (cell.name, number, size)
                known = (BASE.cfg, league.estimates, league.before)
                assert look.reading == read_gap(matches, *known)
                rows = usable_matches(matches, *known)
                assert look.reading.usable == len(rows) == size
                gaps = [row.estimate_gap for row in rows]
                direct = log_odds_per_point(gaps, [r.won for r in rows], [r.points for r in rows])
                assert look.direct == share_at(direct)


def test_the_version_that_counts_matches_the_same() -> None:
    seen = 0
    for look in small_gap().looks:
        cell = next(cell for cell in FEW_CELLS if cell.name == look.cell)
        league = grow(seed_of(SMALL_SEED, cell.name, look.league), cell, (look.size,))
        rows = usable_matches(league.sizes[0], BASE.cfg, league.estimates, league.before)
        # A match that counts the same whatever its length has the points of every other.
        level = [replace(row, won=row.won / row.points, points=1) for row in rows]
        gaps = [row.rating_gap for row in rows]
        slope = sum(r.estimate_gap * r.rating_gap for r in rows) / sum(gap**2 for gap in gaps)
        odds = log_odds_per_point(gaps, [r.won for r in level], [1] * len(rows))
        if slope > 0 and odds > 0:
            assert look.by_match == pytest.approx(share_at(odds / slope))
            # The smallest leagues are on 3 dates or fewer, and have no interval to compare with.
            if look.reading.main is not None:
                assert look.by_match != look.reading.main.estimate
                seen += 1
        else:
            assert look.by_match is None
    assert seen > 4


# The median and its interval


@pytest.mark.parametrize("count", [6, 7, 20, 41, 200])
def test_the_interval_of_a_median_has_the_right_ranks(count: int) -> None:
    values = [float(value) for value in range(1, count + 1)]
    found = median_interval(reversed(values))

    def missed(rank: int) -> float:
        """The chance that the true median is below the value with this rank or above its twin."""
        return 2 * sum(comb(count, k) for k in range(rank)) / 2**count

    rank = int(found.low)
    assert (found.estimate, found.high) == (statistics.median(values), count + 1 - rank)
    assert missed(rank) <= 0.05 < missed(rank + 1)


def test_of_200_leagues_the_ends_are_the_86th_and_the_115th() -> None:
    found = median_interval([float(value) for value in range(1, 201)])
    assert (found.low, found.high) == (86, 115)


def test_a_few_values_have_no_interval_of_their_median() -> None:
    assert median_interval([1.0] * 5) is None


# The readings of a cell


def only(number: int, last: bool, made: Callable[[int], Made]) -> GapResults:
    """Everything is fine but one cell at one size, which has what its league number gives."""

    def change(case: Case, usual: Made) -> Made | None:
        return made(case.league) if (case.number, case.last) == (number, last) else None

    return made_up(but(change))


def reading_of(made: Callable[[int], Made]) -> Recovery:
    results = only(2, True, made)
    (row,) = [r for r in cell_rows(results) if (r.cell, r.size) == (CELLS[1], 7500)]
    return row.recovery


@pytest.mark.parametrize(
    "made, recovery",
    [
        (lambda league: Made(0.0199), "recovers"),
        (lambda league: Made(-0.0199), "recovers"),
        (lambda league: Made(0.0201), "does not recover"),
        (lambda league: Made(-0.0201), "does not recover"),
        # The interval of the median reaches from the 86th to the 115th of 200.
        (lambda league: Made(0.03 if league < 85 else 0.0), "recovers"),
        (lambda league: Made(0.03 if league < 86 else 0.0), "not settled"),
        (lambda league: Made(0.03 if league < 114 else 0.0), "not settled"),
        (lambda league: Made(0.03 if league < 115 else 0.0), "does not recover"),
        (lambda league: Made(-0.03 if league < 100 else 0.03), "not settled"),
        # A mean would be 0.05, which a few wild leagues do not make the median.
        (lambda league: Made(0.2 if league < 50 else 0.0), "recovers"),
        (lambda league: Made(width=0.13 if league < 100 else 0.12), "recovers"),
        (lambda league: Made(width=0.13 if league < 101 else 0.12), "not precise"),
        (lambda league: Made(0.1, width=0.13), "not precise"),
        (lambda league: Made(None if league < 101 else 0.0), "not precise"),
        (lambda league: Made(None if league < 90 else 0.0), "recovers"),
    ],
)
def test_the_reading_of_a_cell(made: Callable[[int], Made], recovery: str) -> None:
    assert reading_of(made) == recovery


def test_a_row_has_the_numbers_of_its_cell() -> None:
    def made(league: int) -> Made:
        if league < 10:
            return Made(None, check=None)
        return Made(0.01 if league < 150 else 0.07, width=0.11, check=0.02)

    results = only(2, True, made)
    row = next(r for r in cell_rows(results) if (r.cell, r.size) == (CELLS[1], 7500))
    assert (row.leagues, row.results, row.narrow.count) == (200, 190, 190)
    assert row.error == pytest.approx(0.01)
    assert (row.interval.low, row.interval.high) == pytest.approx((0.01, 0.01))
    assert row.width == pytest.approx(0.11)
    # An interval of 0.055 on each side does not reach back over an error of 0.07.
    assert (row.coverage.count, row.coverage.of) == (140, 190)
    assert (row.direct, row.by_match, row.check) == pytest.approx((-0.1, 0.04, 0.02))
    assert row.outcomes[Outcome.NOT_ENOUGH].count == 10
    assert sum(rate.count for rate in row.outcomes.values()) == 200
    assert list(row.outcomes) == list(Outcome)
    assert len(cell_rows(results)) == 40


# What the study says


def far_off(league: int) -> Made:
    return Made(0.05, check=0.05)


def test_the_method_recovers_when_every_cell_is_fine() -> None:
    results = made_up()
    assert method_recovers(results) and check_works(results)
    assert falling_short(results) == []


@pytest.mark.parametrize("number", range(1, 21))
@pytest.mark.parametrize("last", [True, False])
def test_only_the_cells_of_the_condition_decide(number: int, last: bool) -> None:
    results = only(number, last, far_off)
    decides = number <= 9 if last else number <= 12
    assert method_recovers(results) is not decides
    assert [(r.cell, r.size) for r in falling_short(results)] == (
        [(CELLS[number - 1], 7500 if last else 2500)] if decides else []
    )
    # A cell without a bar is named, but the ones by own estimates belong to the check.
    named = last and number in (10, 11, 12, 15, 16, 17, 18, 19, 20)
    assert [row.cell for row in unbarred_failures(results)] == [CELLS[number - 1]] * named


@pytest.mark.parametrize(
    "made", [lambda league: Made(width=0.13), lambda league: Made(0.03 if league < 100 else 0.0)]
)
def test_only_the_largest_size_has_to_be_precise_and_settled(made: Callable[[int], Made]) -> None:
    assert not method_recovers(only(5, True, made))
    assert method_recovers(only(5, False, made))


def verdicts(above: int, below: int) -> Callable[[int], Made]:
    """So many verdicts on each side. In every other league the check blocks."""

    def made(league: int) -> Made:
        if league < above:
            return Made(0.2, check=0.2)
        if league < above + below:
            return Made(-0.2, check=-0.2)
        return Made(0.2)

    return made


@pytest.mark.parametrize("number", [13, 14])
@pytest.mark.parametrize("last", [True, False])
@pytest.mark.parametrize(
    "above, below, works", [(16, 0, True), (17, 0, False), (0, 17, False), (9, 8, False)]
)
def test_courts_by_own_estimates_may_rarely_give_a_verdict(
    number: int, last: bool, above: int, below: int, works: bool
) -> None:
    results = only(number, last, verdicts(above, below))
    assert check_works(results) is works
    assert method_recovers(results)
    rows = {(row.cell, row.size): row for row in verdict_rows(results)}
    assert len(rows) == 4
    row = rows[CELLS[number - 1], 7500 if last else 2500]
    assert (row.rate.count, row.rate.of, row.fails) == (above + below, 200, not works)


def blocking(blocked: int, last: bool, ready: int = 1800) -> GapResults:
    """The check blocks so many leagues over cells 1 to 9 at one size."""

    def change(case: Case, usual: Made) -> Made | None:
        if case.number > 9 or case.last is not last:
            return None
        at = 200 * (case.number - 1) + case.league
        if at >= ready:
            return Made(width=0.13)
        return Made(check=0.09) if at < blocked else None

    return made_up(but(change))


@pytest.mark.parametrize("last", [True, False])
@pytest.mark.parametrize("blocked, works", [(108, True), (109, False)])
def test_the_check_may_rarely_block_a_sound_league(blocked: int, last: bool, works: bool) -> None:
    results = blocking(blocked, last)
    assert check_works(results) is works
    row = blocked_rows(results)[last]
    assert (row.rate.count, row.rate.of, row.fails) == (blocked, 1800, not works)


def test_only_the_leagues_that_are_otherwise_ready_count() -> None:
    (row, _) = blocked_rows(blocking(17, last=False, ready=200))
    assert (row.rate.count, row.rate.of, row.fails) == (17, 200, True)


@pytest.mark.parametrize("last", [True, False])
def test_a_check_that_was_never_needed_is_not_shown_to_work(last: bool) -> None:
    results = blocking(0, last, ready=0)
    assert blocked_rows(results)[last].rate.of == 0
    assert check_works(results) is not last


def ready_in(number: int, last: bool, ready: int) -> GapResults:
    """So many leagues of one cell are ready for a verdict at one size, and all others are."""
    return only(number, last, lambda league: Made(0.2, width=0.1 if league < ready else 0.2))


@pytest.mark.parametrize("ready, works", [(0, False), (99, False), (100, True), (200, True)])
def test_half_of_the_leagues_by_own_estimates_have_to_try_the_check(
    ready: int, works: bool
) -> None:
    results = ready_in(13, True, ready)
    assert check_works(results) is works
    assert method_recovers(results)
    row = next(r for r in verdict_rows(results) if (r.cell, r.size) == (CELLS[12], 7500))
    assert (row.ready, row.rate.of, row.fails) == (ready, 200, False)


@pytest.mark.parametrize("number, last", [(13, False), (14, False), (14, True)])
def test_the_check_need_not_be_tried_elsewhere(number: int, last: bool) -> None:
    assert check_works(ready_in(number, last, 0))


def test_a_check_that_no_league_by_own_estimates_tried_is_not_shown_to_work() -> None:
    def wide(case: Case, usual: Made) -> Made | None:
        return Made(0.2, width=0.2) if case.number in (13, 14) else None

    assert not check_works(made_up(but(wide)))


def test_a_check_that_ends_in_no_result_blocks() -> None:
    def change(case: Case, usual: Made) -> Made | None:
        return Made(check=None) if case.number <= 9 else None

    assert not check_works(made_up(but(change)))


def test_the_sizes_and_cells_can_be_smaller_for_a_test_only() -> None:
    assert list(inspect.signature(gap_study.run_rating_gap).parameters) == [
        "seed",
        "sizes",
        "jobs",
        "cells",
    ]
