# SPDX-License-Identifier: AGPL-3.0-or-later
"""Live against frozen in only a few matches, when another score hides that (METHOD.md, section 11).

In these tournaments nearly every live call is even, and every frozen one. The live score by match
type then leaves nothing of the difference. The difference alone still tells how the few ended.
"""

from collections.abc import Iterator
from dataclasses import replace

import pytest
from open_engine import Match, MatchType

from few_matches import Publisher, make_parts
from main_data import CASES, MANY, main_cycle, varied, with_new_players
from open_evaluation.cycle_data import CycleData
from score_repo import ScorePlace, copy_scoring
from test_live_frozen_few import LAST, NEWEST, published, withheld

TOURNAMENT = 60


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        make_parts(patch)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("alone")))


def tournaments(many: int, near: float, newer: float) -> CycleData:
    """60 tournament matches, of which so many live calls are not even, and 60 of a league.

    30 more tournament matches are of new players, and their live chances are the given one.
    """
    ours = [varied(n) if n < many or n >= TOURNAMENT else 0.5 + near for n in range(MANY)]
    data = main_cycle(ours, [0.2 + n / 1000 for n in range(MANY)])
    names = sorted(match.match_id for match in data.scored)
    data = with_new_players(data, [newer] * 30, [0.3 + n / 1000 for n in range(30)])
    league = {*names[TOURNAMENT:]}

    def typed(match: Match) -> Match:
        kind = MatchType.LEAGUE if match.match_id in league else MatchType.TOURNAMENT
        return replace(match, match_type=kind)

    return replace(
        data,
        records=tuple(replace(one, match=typed(one.match)) for one in data.records),
        scored=tuple(map(typed, data.scored)),
        eligible_window=tuple(map(typed, data.eligible_window)),
    )


@pytest.mark.parametrize("near", [0, 1e-12, 9e-7])
@pytest.mark.parametrize(("many", "shown"), CASES)
def test_a_few_live_calls_that_are_not_even_hide_the_group_and_the_total(
    many: int, shown: bool, near: float, publisher: Publisher
) -> None:
    data = tournaments(many, near, 0.5)
    found = withheld(published(publisher, dict.fromkeys(data.locked, 0.5), data))
    # Nothing differs in the matches of the new players, so the total is over the same few.
    assert found == (set() if shown else {LAST, "all"})


@pytest.mark.parametrize(("many", "shown"), CASES)
def test_another_group_goes_and_the_total_stays_when_that_is_enough(
    many: int, shown: bool, publisher: Publisher
) -> None:
    data = tournaments(many, 0, 0.7)
    found = withheld(published(publisher, dict.fromkeys(data.locked, 0.5), data))
    assert found == (set() if shown else {LAST, NEWEST})
