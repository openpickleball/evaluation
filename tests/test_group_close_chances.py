# SPDX-License-Identifier: AGPL-3.0-or-later
"""Chances within one millionth count as equal, and then a few matches must not stand out.

The scores use the chances themselves. So when nearly all calls are as good as even, or two systems
give nearly all matches the same chance, the scores tell how the few others ended. METHOD.md,
sections 3 and 7.
"""

from collections.abc import Sequence

import pytest

from group_data import grouped, with_expected
from open_evaluation.cycle_data import CycleData
from open_evaluation.eligibility import RALLY_DOUBLES
from open_evaluation.group_results import build_group_results, shown_matches
from open_evaluation.information import published_results
from open_evaluation.rows import Table
from open_evaluation.withheld import DEFAULTS
from report_data import FEW, result_of
from segment_data import Played
from test_cycle_report import part, report

MANY = 120
TITLE = "Singles and rally matches"
# How many matches stand out, and whether there are numbers then.
CASES = [(0, True), (1, False), (19, False), (20, True)]
# A rounding error, and a gap just inside and just outside the limit.
ROUNDING, INSIDE, OUTSIDE = 1e-12, 9e-7, 1.1e-6


def varied(number: int) -> float:
    return 0.55 + 0.003 * number


def cycle_with(
    locked: Sequence[float],
    default: Sequence[float],
    *,
    locked_share: Sequence[float] | None = None,
    default_share: Sequence[float] | None = None,
    turned: bool = False,
) -> CycleData:
    """Rally doubles with these chances. Without shares, those of the two systems all differ."""
    played = [
        Played(chance=ours, default=theirs, won=(n % 3 > 0) is not turned)
        for n, (ours, theirs) in enumerate(zip(locked, default, strict=True))
    ]
    return with_expected(
        grouped({RALLY_DOUBLES: played}),
        RALLY_DOUBLES,
        locked=locked_share or [0.6] * len(played),
        default=default_share or [0.65] * len(played),
    )


def table_of(data: CycleData) -> Table | None:
    return next(one.table for one in build_group_results(data, FEW) if one.group is RALLY_DOUBLES)


def defaults_shown(data: CycleData) -> bool:
    """Whether the row of the defaults has numbers. It has all of them or none here."""
    row = next(row for row in table_of(data).rows if row.name == DEFAULTS)
    [hidden] = {one.withheld for one in (*row.metrics.values(), *row.differences.values())}
    return not hidden


def told(data: CycleData) -> str:
    text = part(report(result_of(data)), TITLE)
    return next(line for line in text.splitlines() if line.startswith("Matches: "))


# One system alone.


def calls(many: int, near: float) -> list[float]:
    """Chances of which this many stand out. The others are this near to an even call."""
    return [varied(n) if n < many else 0.5 + near * (-1) ** n for n in range(MANY)]


@pytest.mark.parametrize("near", [0, ROUNDING, INSIDE])
@pytest.mark.parametrize(("many", "shown"), CASES)
def test_a_group_needs_calls_that_are_not_as_good_as_even(
    many: int, shown: bool, near: float
) -> None:
    data = cycle_with(calls(many, near), [0.8] * MANY)
    assert (table_of(data) is not None) is shown
    assert bool(shown_matches(data)) is shown
    # The published wins follow, so the share of the submitting team does too.
    assert (len(published_results(data)) > len(published_results(grouped({})))) is shown


@pytest.mark.parametrize("near", [ROUNDING, INSIDE])
@pytest.mark.parametrize(("many", "shown"), CASES)
def test_the_defaults_need_them_too(many: int, shown: bool, near: float) -> None:
    data = cycle_with([0.8] * MANY, calls(many, near))
    assert defaults_shown(data) is shown
    if not shown:
        assert "they called nearly all of these even" in told(data)


def test_calls_outside_the_limit_all_stand_out() -> None:
    assert table_of(cycle_with(calls(5, OUTSIDE), [0.8] * MANY)) is not None
    assert defaults_shown(cycle_with([0.8] * MANY, calls(5, OUTSIDE)))


def test_the_exact_calls_are_tested_beside_the_close_ones() -> None:
    # No call is outside the limit, but the accuracy counts the ten that are not exactly even.
    few = [0.5 + 1e-9 if n < 10 else 0.5 for n in range(MANY)]
    assert table_of(cycle_with(few, [0.8] * MANY)) is None
    assert not defaults_shown(cycle_with([0.8] * MANY, few))


# The two systems together.


def pair(many: int, near: float, apart: float = 0.05) -> tuple[list[float], list[float]]:
    """Two lists that are this near to each other, but for so many of their places."""
    ours = [varied(n) for n in range(MANY)]
    return ours, [one + (apart if n < many else near) for n, one in enumerate(ours)]


@pytest.mark.parametrize("near", [0, ROUNDING, INSIDE])
@pytest.mark.parametrize(("many", "shown"), CASES)
def test_the_defaults_have_counts_only_when_a_few_chances_differ(
    many: int, shown: bool, near: float
) -> None:
    data = cycle_with(*pair(many, near))
    assert defaults_shown(data) is shown
    assert len(table_of(data).common) == MANY
    if not shown:
        assert "nearly all of these the same chance as the locked release" in told(data)


@pytest.mark.parametrize("near", [0, ROUNDING, INSIDE])
@pytest.mark.parametrize(("many", "shown"), CASES)
def test_the_same_goes_for_the_expected_shares(many: int, shown: bool, near: float) -> None:
    ours, theirs = pair(many, near)
    data = cycle_with([0.7] * MANY, [0.8] * MANY, locked_share=ours, default_share=theirs)
    assert defaults_shown(data) is shown
    if not shown:
        assert "nearly all of these the same share of the points as the locked" in told(data)


def test_pairs_outside_the_limit_all_stand_out() -> None:
    assert defaults_shown(cycle_with(*pair(5, OUTSIDE)))


def test_the_exact_pairs_are_tested_beside_the_close_ones() -> None:
    # The pairs are all within the limit, and the difference is over one match.
    assert not defaults_shown(cycle_with(*pair(1, 0, apart=1e-7)))
    ours, theirs = pair(1, 0, apart=1e-7)
    shares = {"locked_share": ours, "default_share": theirs}
    assert not defaults_shown(cycle_with([0.7] * MANY, [0.8] * MANY, **shares))


def test_who_won_decides_none_of_it() -> None:
    for many, shown in CASES:
        alone, both = calls(many, INSIDE), pair(many, INSIDE)
        assert (table_of(cycle_with(alone, [0.8] * MANY, turned=True)) is not None) is shown
        assert defaults_shown(cycle_with(*both, turned=True)) is shown


def test_the_report_says_what_an_even_call_is() -> None:
    text = part(report(result_of(cycle_with(calls(1, ROUNDING), [0.8] * MANY))), TITLE)
    assert "the locked release called nearly all of its matches even" in text
    assert "within one millionth of 50%" in text
