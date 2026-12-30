# SPDX-License-Identifier: AGPL-3.0-or-later
"""A system beside every row of the locked release that a main table has.

METHOD.md, section 7. The table of the baselines has the locked release on the matches that the
engine's defaults predicted, and a part of the report can have it on one match type.
"""

from collections.abc import Collection, Iterator, Sequence
from dataclasses import replace

import pytest
from open_engine import Match, MatchType

from few_matches import Publisher, make_parts, part
from main_data import (
    BY_FAVOURITE,
    CANDIDATE,
    CASES,
    DEFAULTS,
    MANY,
    main_cycle,
    varied,
    withheld_of,
)
from open_evaluation.cycle_data import CycleData
from open_evaluation.withheld import counts_only, favourites_hidden
from score_repo import ScorePlace, copy_scoring

OURS = [varied(n) for n in range(MANY)]
APART = [one + 0.02 for one in OURS]
DECLINED = 40


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        make_parts(patch)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("rows")))


def with_shares(data: CycleData, side: str, turned: Collection[int]) -> CycleData:
    """The cycle in which this side expects team B to win more points in these matches."""
    own = dict(getattr(data, side))
    for number, name in enumerate(sorted(match.match_id for match in data.scored)):
        own[name] = replace(own[name], expected=0.3 if number in turned else 0.7)
    return replace(data, **{side: own})


def beside_the_declined(turned: Sequence[int], what: str) -> CycleData:
    """The defaults decline the first 40, and the candidate has another favourite in these."""
    chances = [
        0.99 - one if n in turned and what == "chances" else one + 0.01
        for n, one in enumerate(OURS)
    ]
    data = main_cycle(OURS, [None] * DECLINED + APART[DECLINED:], chances)
    return with_shares(data, "candidate", turned if what == "shares" else ())


@pytest.mark.parametrize("what", ["chances", "shares"])
@pytest.mark.parametrize(("many", "shown"), CASES)
def test_the_defaults_give_way_when_only_their_row_of_the_locked_release_tells(
    many: int, shown: bool, what: str, publisher: Publisher
) -> None:
    # locked, all + candidate, all - 2 * locked, on those of the defaults, leaves so many.
    data = beside_the_declined(range(many, DECLINED), what)
    found = publisher(data)
    assert counts_only(data) == (frozenset() if shown else {DEFAULTS})
    assert favourites_hidden(data) == frozenset()
    assert withheld_of(found, CANDIDATE) == set()
    text = part(found.text, "The locked release against the baselines")
    assert (f"Matches: {MANY}, all the scored matches." in text) is not shown
    why = (
        "because the accuracy or the favourite-side bias of the locked release on just the "
        "matches that it predicted would, beside those of the candidate, tell how a few ended"
    )
    assert (why in text) is not shown


@pytest.mark.parametrize("what", ["chances", "shares"])
def test_the_other_half_of_the_sum_counts_too(what: str) -> None:
    # Five of the declined ones have the same favourite, and five others have another one.
    assert counts_only(beside_the_declined(range(5, 45), what)) == {DEFAULTS}


@pytest.mark.parametrize("what", ["chances", "shares"])
def test_a_candidate_that_tells_anyway_loses_its_own_two_numbers(
    what: str, publisher: Publisher
) -> None:
    data = beside_the_declined(range(5), what)
    assert counts_only(data) == frozenset()
    assert favourites_hidden(data) == {CANDIDATE}
    assert withheld_of(publisher(data), CANDIDATE) == BY_FAVOURITE


# The Brier score, with another reference in each part of the matches.


def with_tournaments(data: CycleData, numbers: Collection[int]) -> CycleData:
    names = sorted(match.match_id for match in data.scored)
    chosen = {names[number] for number in numbers}

    def typed(match: Match) -> Match:
        kind = MatchType.TOURNAMENT if match.match_id in chosen else match.match_type
        return replace(match, match_type=kind)

    return replace(
        data,
        records=tuple(replace(one, match=typed(one.match)) for one in data.records),
        scored=tuple(map(typed, data.scored)),
        eligible_window=tuple(map(typed, data.eligible_window)),
    )


@pytest.mark.parametrize("side", [DEFAULTS, CANDIDATE])
@pytest.mark.parametrize("near", [0, 1e-12])
@pytest.mark.parametrize(("many", "shown"), CASES)
def test_a_system_that_is_the_locked_release_in_one_match_type_and_even_in_the_other(
    many: int, shown: bool, near: float, side: str
) -> None:
    # Less the row of the locked release on the league matches, only these are left.
    own = [
        one + 0.05 if n < many else one + near if n < 60 else 0.5 + near
        for n, one in enumerate(OURS)
    ]
    other = [one + 0.02 + n / 1000 for n, one in enumerate(OURS)]
    data = main_cycle(OURS, own) if side == DEFAULTS else main_cycle(OURS, other, own)
    data = with_tournaments(data, range(60, MANY))
    assert (side in counts_only(data)) is not shown


@pytest.mark.parametrize(("many", "shown"), CASES)
def test_the_defaults_beside_the_row_on_the_matches_of_the_candidate(
    many: int, shown: bool, publisher: Publisher
) -> None:
    # They are even where the candidate declined, and else have the chance of the locked release.
    own = [
        0.5 if n < DECLINED else one + 0.05 if n < DECLINED + many else one
        for n, one in enumerate(OURS)
    ]
    candidate = [None if n < DECLINED else 0.9 - n / 1000 for n in range(MANY)]
    data = main_cycle(OURS, own, candidate)
    assert counts_only(data) == (frozenset() if shown else {DEFAULTS})
    text = part(publisher(data).text, "The locked release against the baselines")
    why = "because sums of its scores and those of the other systems would be over only a few"
    assert (why in text) is not shown
