# SPDX-License-Identifier: AGPL-3.0-or-later
"""The result with no burn-in, beside every score that the experience groups have.

METHOD.md, section 11.
"""

from collections.abc import Iterator, Sequence

import pytest

from few_matches import Publisher, make_parts
from main_data import CASES, lines, main_cycle, near_to, with_new_players
from open_evaluation.cycle_data import CycleData
from score_repo import ScorePlace, copy_scoring
from test_experience_few import (
    APART,
    NEW,
    NEW_APART,
    OURS,
    THIRD,
    with_candidate_chances,
    with_earlier,
)

NEARS = [0, 1e-12, 9e-7]


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        make_parts(patch)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("rows")))


def hidden(publisher: Publisher, data: CycleData) -> set[str]:
    return {
        line["hidden"]
        for line in lines(publisher(data), "information.csv")
        if line["table"] == "no_burn_in" and line["side"]
    }


def newer(theirs: Sequence[float]) -> CycleData:
    data = with_new_players(main_cycle(OURS, APART, THIRD), NEW, NEW_APART)
    return with_candidate_chances(data, theirs)


@pytest.mark.parametrize("near", NEARS)
@pytest.mark.parametrize(("many", "shown"), CASES)
def test_it_gives_way_when_the_candidate_is_near_the_defaults(
    many: int, shown: bool, near: float, publisher: Publisher
) -> None:
    data = newer(near_to(NEW_APART, many, near))
    assert hidden(publisher, data) == ({""} if shown else {"withheld"})


@pytest.mark.parametrize("order", [("default", "locked"), ("locked", "even"), ("even", "default")])
@pytest.mark.parametrize("near", NEARS)
@pytest.mark.parametrize(("many", "shown"), CASES)
def test_each_group_can_have_a_reference_of_its_own(
    many: int, shown: bool, near: float, order: tuple[str, str], publisher: Publisher
) -> None:
    chances = {"locked": NEW, "default": NEW_APART, "even": [0.5] * 60}
    first, second = (chances[one] for one in order)
    # The first thirty stay new, and the players of the others met once before.
    theirs = [one + near for one in (*first[:30], *second[30:])]
    apart = [*range(10), *range(30, 40)][:many] if many > 1 else [31][:many]
    for number in apart:
        theirs[number] = 0.9 + number / 1000
    data = with_earlier(newer(theirs), range(30, 60))
    assert hidden(publisher, data) == ({""} if shown else {"withheld"})
