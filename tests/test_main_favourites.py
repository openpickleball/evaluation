# SPDX-License-Identifier: AGPL-3.0-or-later
"""When the favourites of two systems would tell how a few matches ended (METHOD.md, section 7).

The accuracies of two systems together count the matches in which they have another favourite, and
those in which they have the same one. Their favourite-side biases do so with the points.
"""

from collections.abc import Iterator, Sequence

import pytest

from few_matches import Publisher, make_parts
from main_data import (
    BY_FAVOURITE,
    CANDIDATE,
    CASES,
    DEFAULTS,
    LOCKED,
    MANY,
    empty_cells,
    main_cycle,
    turned_in,
    varied,
    with_new_players,
    withheld_in_group,
    withheld_of,
)
from open_evaluation.cycle_data import CycleData
from score_repo import ScorePlace, copy_scoring

OURS = [varied(n) for n in range(MANY)]
SAME_SIDE = [one + 0.02 for one in OURS]


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("favourites")))


@pytest.fixture(autouse=True)
def parts(monkeypatch: pytest.MonkeyPatch) -> None:
    make_parts(monkeypatch)


def beside_locked(system: str, theirs: Sequence[float], by: str, **options: bool) -> CycleData:
    """A cycle in which one system has these chances, or these shares, beside those of OURS.

    The other system has the favourites of the locked release.
    """
    sides = {DEFAULTS: SAME_SIDE, CANDIDATE: [one + 0.01 for one in OURS]}
    shares = {}
    if by == "chances":
        sides[system] = theirs
    else:
        name = "default" if system == DEFAULTS else "candidate"
        shares = {"locked": [0.6] * MANY, name: theirs}
    # Without a candidate the table is that of an ordinary cycle.
    candidate = sides[CANDIDATE] if system == CANDIDATE else None
    return main_cycle(OURS, sides[DEFAULTS], candidate, shares=shares, **options)


def other_favourites(many: int, by: str) -> list[float]:
    return turned_in(OURS if by == "chances" else [0.6] * MANY, many)


@pytest.mark.parametrize("by", ["chances", "shares"])
@pytest.mark.parametrize("alike", [False, True])
@pytest.mark.parametrize("system", [DEFAULTS, CANDIDATE])
@pytest.mark.parametrize(("many", "shown"), CASES)
def test_the_numbers_by_favourite_give_way(
    many: int, shown: bool, system: str, alike: bool, by: str, publisher: Publisher
) -> None:
    """alike says that the few matches are those with the same favourite."""
    theirs = other_favourites(MANY - many if alike else many, by)
    found = publisher(beside_locked(system, theirs, by))
    assert withheld_of(found, system) == (set() if shown else BY_FAVOURITE)
    assert withheld_of(found, LOCKED) == set()


@pytest.mark.parametrize("system", [DEFAULTS, CANDIDATE])
@pytest.mark.parametrize("even", ["locked", "other"])
@pytest.mark.parametrize(("many", "shown"), [(0, True), (1, False), (2, True)])
def test_one_match_that_only_one_system_calls_even(
    many: int, shown: bool, even: str, system: str, publisher: Publisher
) -> None:
    """Whether the wins of both together are odd or even tells who won that match."""
    ours, theirs = list(OURS), turned_in(OURS, 40)
    for n in range(50, 50 + many):
        (ours if even == "locked" else theirs)[n] = 0.5
    candidate = theirs if system == CANDIDATE else None
    default = theirs if system == DEFAULTS else SAME_SIDE
    if system == CANDIDATE and even == "locked":
        # The defaults have the even calls of the locked release, so only the candidate is apart.
        default = [0.5 if one == 0.5 else one + 0.02 for one in ours]
    found = publisher(main_cycle(ours, default, candidate))
    assert withheld_of(found, system) == (set() if shown else BY_FAVOURITE)


@pytest.mark.parametrize(("many", "shown"), CASES)
def test_the_defaults_give_way_to_the_candidate(
    many: int, shown: bool, publisher: Publisher
) -> None:
    # Each is far enough from the locked release, and the two are only so many matches apart.
    default = turned_in(OURS, 40)
    candidate = [one + 0.005 for one in turned_in(OURS, 40 + many)]
    found = publisher(main_cycle(OURS, default, candidate))
    assert withheld_of(found, DEFAULTS) == (set() if shown else BY_FAVOURITE)
    assert withheld_of(found, CANDIDATE) == set()


def test_the_defaults_do_not_give_way_to_a_number_that_is_not_there(publisher: Publisher) -> None:
    # The candidate is 10 matches from the locked release, and the defaults are 25. They are 15
    # from the candidate.
    default = turned_in(OURS, 25)
    candidate = [one + 0.005 for one in turned_in(OURS, 10)]
    found = publisher(main_cycle(OURS, default, candidate))
    assert withheld_of(found, CANDIDATE) == BY_FAVOURITE
    assert withheld_of(found, DEFAULTS) == set()


@pytest.mark.parametrize(("many", "shown"), CASES)
def test_the_experience_groups_follow_the_rule(
    many: int, shown: bool, publisher: Publisher
) -> None:
    accuracy = {(DEFAULTS, "accuracy")}
    ours = [varied(n) for n in range(60)]
    # The group of the scored matches repeats the main table.
    main = with_new_players(
        main_cycle(OURS, turned_in(OURS, many)), ours, [one + 0.02 for one in ours]
    )
    found = publisher(main)
    assert withheld_in_group(found, "5 or more") == (set() if shown else accuracy)
    assert withheld_in_group(found, "0") == set()
    # A group of its own.
    newer = with_new_players(main_cycle(OURS, SAME_SIDE), ours, turned_in(ours, many))
    found = publisher(newer)
    assert withheld_in_group(found, "0") == (set() if shown else accuracy)
    assert withheld_in_group(found, "5 or more") == set()
    assert withheld_of(found, DEFAULTS) == set()


def test_who_won_decides_none_of_it(publisher: Publisher) -> None:
    for system in (DEFAULTS, CANDIDATE):
        for by in ("chances", "shares"):
            for many, _ in CASES:
                theirs = other_favourites(many, by)
                first, second = (
                    publisher(beside_locked(system, theirs, by, turned=turned))
                    for turned in (False, True)
                )
                assert first.files["rows.csv"] != second.files["rows.csv"]
                assert empty_cells(first) == empty_cells(second)
