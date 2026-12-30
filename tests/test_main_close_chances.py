# SPDX-License-Identifier: AGPL-3.0-or-later
"""When a system gets counts only for its chances or its shares (METHOD.md, section 7).

The difference of two scores is over the matches in which the two systems differ. When those are
1 to 19, it tells how they ended. So do the scores of one system that called all others even.
"""

from collections.abc import Iterator, Sequence

import pytest

from few_matches import Publisher, make_parts, part
from main_data import (
    ALL_METRICS,
    CANDIDATE,
    CASES,
    DEFAULTS,
    INSIDE,
    LOCKED,
    MANY,
    OUTSIDE,
    ROUNDING,
    calls,
    empty_cells,
    lines,
    main_cycle,
    near_to,
    varied,
    with_new_players,
    withheld_in_group,
    withheld_of,
)
from open_evaluation.cycle_data import CycleData
from score_repo import ScorePlace, copy_scoring

OURS = [varied(n) for n in range(MANY)]
APART = [one + 0.02 for one in OURS]
SHARES = [0.51 + 0.003 * n for n in range(MANY)]


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("close")))


@pytest.fixture(autouse=True)
def parts(monkeypatch: pytest.MonkeyPatch) -> None:
    make_parts(monkeypatch)


def with_chances(system: str, theirs: Sequence[float], **options: bool) -> CycleData:
    if system == DEFAULTS:
        return main_cycle(OURS, theirs, **options)
    return main_cycle(OURS, APART, theirs, **options)


def with_shares(system: str, theirs: Sequence[float]) -> CycleData:
    name = "default" if system == DEFAULTS else "candidate"
    candidate = None if system == DEFAULTS else [one + 0.04 for one in OURS]
    return main_cycle(OURS, APART, candidate, shares={"locked": SHARES, name: theirs})


@pytest.mark.parametrize("near", [0, ROUNDING, INSIDE])
@pytest.mark.parametrize("system", [DEFAULTS, CANDIDATE])
@pytest.mark.parametrize(("many", "shown"), CASES)
def test_a_system_has_counts_only_when_a_few_chances_differ(
    many: int, shown: bool, system: str, near: float, publisher: Publisher
) -> None:
    found = publisher(with_chances(system, near_to(OURS, many, near)))
    assert withheld_of(found, system) == (set() if shown else ALL_METRICS)
    # It takes no match out of the other rows, and they keep their numbers.
    assert withheld_of(found, "Coin flip") == set()
    counts = {line["matches"] for line in lines(found, "rows.csv")}
    assert counts == {str(MANY)}


@pytest.mark.parametrize("near", [0, ROUNDING, INSIDE])
@pytest.mark.parametrize("system", [DEFAULTS, CANDIDATE])
@pytest.mark.parametrize(("many", "shown"), CASES)
def test_the_same_goes_for_the_expected_shares(
    many: int, shown: bool, system: str, near: float, publisher: Publisher
) -> None:
    found = publisher(with_shares(system, near_to(SHARES, many, near)))
    assert withheld_of(found, system) == (set() if shown else ALL_METRICS)


@pytest.mark.parametrize("near", [ROUNDING, INSIDE])
@pytest.mark.parametrize("system", [DEFAULTS, CANDIDATE])
@pytest.mark.parametrize(("many", "shown"), CASES)
def test_a_system_has_counts_only_when_nearly_all_its_calls_are_even(
    many: int, shown: bool, system: str, near: float, publisher: Publisher
) -> None:
    found = publisher(with_chances(system, calls(many, near)))
    assert withheld_of(found, system) == (set() if shown else ALL_METRICS)


def test_pairs_outside_the_limit_all_stand_out(publisher: Publisher) -> None:
    for system in (DEFAULTS, CANDIDATE):
        found = publisher(with_chances(system, near_to(OURS, 5, OUTSIDE)))
        assert withheld_of(found, system) == set()


@pytest.mark.parametrize("near", [0, ROUNDING])
@pytest.mark.parametrize(("many", "shown"), CASES)
def test_the_defaults_give_way_to_the_candidate(
    many: int, shown: bool, near: float, publisher: Publisher
) -> None:
    # Both are far from the locked release, and near to each other.
    found = publisher(main_cycle(OURS, APART, near_to(APART, many, near)))
    assert withheld_of(found, DEFAULTS) == (set() if shown else ALL_METRICS)
    assert withheld_of(found, CANDIDATE) == set()


@pytest.mark.parametrize(("many", "shown"), CASES)
def test_a_match_that_only_the_candidate_predicted_counts_beside_the_defaults(
    many: int, shown: bool, publisher: Publisher
) -> None:
    """The two published differences to the locked release then leave its difference there."""
    default = [None if n >= 80 else one for n, one in enumerate(APART)]
    candidate = [
        one if n < 80 else OURS[n] + (0.05 if n < 80 + many else 0) for n, one in enumerate(APART)
    ]
    found = publisher(main_cycle(OURS, default, candidate))
    assert withheld_of(found, DEFAULTS) == (set() if shown else ALL_METRICS)
    assert withheld_of(found, CANDIDATE) == set()


@pytest.mark.parametrize("system", [DEFAULTS, CANDIDATE])
@pytest.mark.parametrize(("many", "shown"), CASES)
def test_the_matches_that_are_not_even_count_apart(
    many: int, shown: bool, system: str, publisher: Publisher
) -> None:
    """A system declined enough matches, but few of them are ones that the others can tell of."""
    ours = [varied(n) if n < 60 else 0.5 for n in range(MANY)]
    gone = {*range(many), *range(60, 100)}
    theirs = [None if n in gone else varied(n) + 0.02 for n in range(MANY)]
    if system == DEFAULTS:
        data = main_cycle(ours, theirs)
    else:
        data = main_cycle(ours, APART, theirs)
    found = publisher(data)
    assert withheld_of(found, system) == (set() if shown else ALL_METRICS)


@pytest.mark.parametrize("rule", ["parameter-set", "feature"])
def test_a_candidate_with_counts_only_is_still_judged(rule: str, publisher: Publisher) -> None:
    data = main_cycle(OURS, APART, near_to(OURS, 1, 0), rule=rule)
    found = publisher(data, ship=object())
    decision = found.result.decision
    assert decision.criteria and decision.outcome in ("ships", "does_not_ship")
    criteria = part(found.text, "Criteria")
    assert all(one.sentence in criteria for one in decision.criteria)
    assert "The numbers of the candidate are withheld" in criteria


@pytest.mark.parametrize(("many", "shown"), CASES)
def test_the_experience_groups_follow_the_rule(
    many: int, shown: bool, publisher: Publisher
) -> None:
    ours = [varied(n) for n in range(60)]
    data = with_new_players(main_cycle(OURS, APART), ours, near_to(ours, many, 0))
    found = publisher(data)
    names = {side for side, _ in withheld_in_group(found, "0")}
    own = {DEFAULTS, f"{DEFAULTS} minus locked release"}
    assert names == (set() if shown else own)
    assert withheld_in_group(found, "5 or more") == set()
    assert withheld_of(found, LOCKED) == set()


def test_who_won_decides_none_of_it(publisher: Publisher) -> None:
    for system in (DEFAULTS, CANDIDATE):
        for many, _ in CASES:
            for theirs in (near_to(OURS, many, 0), calls(many, ROUNDING)):
                first, second = (
                    publisher(with_chances(system, theirs, turned=turned))
                    for turned in (False, True)
                )
                assert first.files["rows.csv"] != second.files["rows.csv"]
                assert empty_cells(first) == empty_cells(second)
