# SPDX-License-Identifier: AGPL-3.0-or-later
"""A cycle in which the locked release called nearly every match even (METHOD.md, section 3).

Its numbers alone would then tell how the few others ended, so the report gives only counts.
"""

from collections.abc import Iterator

import pytest

from few_matches import Publisher, make_parts, part
from main_data import (
    CASES,
    INSIDE,
    MANY,
    OUTSIDE,
    ROUNDING,
    calls,
    main_cycle,
    varied,
    with_new_players,
    withheld_in_group,
)
from score_repo import ScorePlace, copy_scoring

NOT_TESTED = (
    "The locked release called nearly all of the scored matches even, so its numbers would tell "
    "how the few others ended. The candidate was not tested. It does not ship and can be tested "
    "again in a later cycle."
)
FEW_SCORED = "Fewer than 20 matches were scored"


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("even")))


@pytest.fixture(autouse=True)
def parts(monkeypatch: pytest.MonkeyPatch) -> None:
    make_parts(monkeypatch)


def candidate_chances(candidate: bool) -> list[float] | None:
    return [varied(n) for n in range(MANY)] if candidate else None


@pytest.mark.parametrize("near", [0, ROUNDING, INSIDE])
@pytest.mark.parametrize("deviation", [False, True])
@pytest.mark.parametrize("candidate", [False, True])
@pytest.mark.parametrize(("many", "shown"), CASES)
def test_a_report_needs_calls_that_are_not_as_good_as_even(
    many: int, shown: bool, candidate: bool, deviation: bool, near: float, publisher: Publisher
) -> None:
    data = main_cycle(calls(many, near), [0.8] * MANY, candidate_chances(candidate))
    found = publisher(data, deviation=deviation, ship=object())
    assert f"Scored matches: {MANY}\n" in found.text
    assert FEW_SCORED not in found.text
    if shown:
        assert {"report.md", "rows.csv", "information.csv"} < set(found.files)
        assert NOT_TESTED not in found.text
        return
    assert set(found.files) == {"report.md"}
    assert "| --- |" not in found.text and "## Criteria" not in found.text
    assert (NOT_TESTED in found.text) == (candidate and not deviation)
    if candidate and not deviation:
        assert f"**{NOT_TESTED}**" in part(found.text, "In plain language")
        decision = found.result.decision
        assert (decision.outcome, decision.criteria) == ("too_few_matches", ())


def test_calls_outside_the_limit_all_stand_out(publisher: Publisher) -> None:
    assert "rows.csv" in publisher(main_cycle(calls(5, OUTSIDE), [0.8] * MANY)).files


def test_the_exact_calls_are_tested_beside_the_close_ones(publisher: Publisher) -> None:
    # No call is outside the limit, but the accuracy counts the ten that are not exactly even.
    few = [0.5 + 1e-9 if n < 10 else 0.5 for n in range(MANY)]
    assert set(publisher(main_cycle(few, [0.8] * MANY)).files) == {"report.md"}


def test_other_results_change_no_byte(publisher: Publisher) -> None:
    first, second = (
        publisher(
            main_cycle(calls(19, 0), [0.8] * MANY, candidate_chances(True), turned=turned)
        ).files
        for turned in (False, True)
    )
    assert first == second


@pytest.mark.parametrize("near", [0, ROUNDING])
@pytest.mark.parametrize(("many", "shown"), CASES)
def test_an_experience_group_needs_them_too(
    many: int, shown: bool, near: float, publisher: Publisher
) -> None:
    ours = [varied(n) for n in range(MANY)]
    data = main_cycle(ours, [one + 0.02 for one in ours])
    found = publisher(with_new_players(data, calls(many, near)[:60], [0.8] * 60))
    sides = {side for side, _ in withheld_in_group(found, "0")}
    assert sides == (
        set()
        if shown
        else {
            "Locked release",
            "Engine defaults",
            "Elo, tuned and calibrated",
            "Engine defaults minus locked release",
            "Elo, tuned and calibrated minus locked release",
        }
    )
    assert withheld_in_group(found, "5 or more") == set()
