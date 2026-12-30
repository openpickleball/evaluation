# SPDX-License-Identifier: AGPL-3.0-or-later
"""Live against frozen, when the two differ in only a few matches (METHOD.md, section 11)."""

import random
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace
from itertools import product

import pytest
from open_engine import Match, MatchType

from few_matches import Published, Publisher, make_parts, part
from main_data import CASES, lines, main_cycle, with_new_players
from open_evaluation import information
from open_evaluation.cycle_data import CycleData
from score_repo import ScorePlace, copy_scoring
from test_experience_few import APART, NEW, NEW_APART, OURS, with_earlier
from test_share_beside_tables import turned

LAST, NEWEST, SOME = "5 or more", "0", "1 to 4"


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        make_parts(patch)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("rows")))


def tournaments() -> CycleData:
    """The cycle of 120, 30 and 30 tournament matches in the three experience groups."""
    data = with_new_players(main_cycle(OURS, APART), NEW, NEW_APART)
    data = with_earlier(data, range(30, 60))

    def played(match: Match) -> Match:
        return replace(match, match_type=MatchType.TOURNAMENT)

    return replace(
        data,
        records=tuple(replace(one, match=played(one.match)) for one in data.records),
        scored=tuple(map(played, data.scored)),
        eligible_window=tuple(map(played, data.eligible_window)),
    )


DATA = tournaments()


def groups() -> dict[str, list[str]]:
    scored = {match.match_id for match in DATA.scored}
    new = sorted(one.match_id for one in DATA.window if one.match_id not in scored)
    return {LAST: sorted(scored), NEWEST: new[:30], SOME: new[30:]}


def frozen(apart: Mapping[str, int], near: float = 0) -> dict[str, float]:
    """The frozen chances, which are the live ones but for so many matches of each group."""
    return {
        name: DATA.locked[name].win_probability + (0.03 if n < apart.get(group, 0) else near)
        for group, names in groups().items()
        for n, name in enumerate(names)
    }


def published(
    publisher: Publisher, chances: Mapping[str, float], data: CycleData = DATA
) -> Published:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(information, "frozen_chances", lambda *_: chances)
        return publisher(data)


def hidden(found: Published) -> dict[str, str]:
    return {
        line["group"]: line["hidden"]
        for line in lines(found, "information.csv")
        if line["table"] == "live_frozen"
    }


def withheld(found: Published) -> set[str]:
    assert set(hidden(found).values()) <= {"", "withheld"}
    return {group for group, why in hidden(found).items() if why}


@pytest.mark.parametrize("near", [0, 1e-12, 9e-7])
@pytest.mark.parametrize(("many", "shown"), CASES)
def test_a_group_and_the_smallest_other_give_way(
    many: int, shown: bool, near: float, publisher: Publisher
) -> None:
    found = published(publisher, frozen({LAST: 100, NEWEST: 25, SOME: many}, near))
    # The total less the two others gives the group, so the one with 25 goes too.
    assert withheld(found) == (set() if shown else {SOME, NEWEST})


@pytest.mark.parametrize(("many", "shown"), CASES)
def test_the_total_gives_way(many: int, shown: bool, publisher: Publisher) -> None:
    found = published(publisher, frozen({LAST: many}))
    # The groups in which nothing differs stay.
    assert withheld(found) == (set() if shown else {LAST, "all"})


def test_few_in_each_group_need_no_other_when_they_are_enough_together(
    publisher: Publisher,
) -> None:
    found = published(publisher, frozen({LAST: 100, NEWEST: 10, SOME: 10}))
    assert withheld(found) == {NEWEST, SOME}
    found = published(publisher, frozen({LAST: 100, NEWEST: 10, SOME: 9}))
    assert withheld(found) == {NEWEST, SOME, LAST}


def test_the_report_says_why(publisher: Publisher) -> None:
    def text(found: Published) -> str:
        whole = part(found.text, "For information only")
        return whole.split("\n### Live against frozen on tournament days\n")[1].split("\n### ")[0]

    why = (
        "Withheld means that the live and the frozen chances differ in only a few matches of a "
        "group, or that the total less the other groups would give the result of a small group or "
        "of such a few matches."
    )
    few, enough = frozen({LAST: 100, NEWEST: 25, SOME: 3}), frozen({LAST: 100})
    assert why in text(published(publisher, few))
    assert "ithheld" not in text(published(publisher, enough))


def test_no_sum_of_the_table_leaves_a_few_matches(publisher: Publisher) -> None:
    rng, seen = random.Random(690), Counter()
    sets = groups()
    for _ in range(80):
        apart = {
            group: rng.choice((0, 0, 1, 10, 19, 20, 25, 30, 60 if group == LAST else 5))
            for group in sets
        }
        chances = frozen(apart, rng.choice((0, 0, 1e-12)))
        found = published(publisher, chances)
        other = published(publisher, chances, turned(DATA))
        assert hidden(found) == hidden(other)
        gaps = {name: abs(chances[name] - DATA.locked[name].win_probability) for name in chances}
        rows: Sequence[set[str]] = [
            set(chances) if group == "all" else set(sets[group])
            for group in hidden(found)
            if group not in withheld(found)
        ]
        for factors in product((-1, 0, 1), repeat=len(rows)):
            for limit in (0, 1e-6):
                left = sum(
                    gap > limit
                    and sum(one for one, row in zip(factors, rows, strict=True) if name in row) != 0
                    for name, gap in gaps.items()
                )
                assert not 0 < left < 20, (apart, hidden(found))
        seen[len(rows)] += 1
    assert min(seen[2], seen[4]) >= 3, seen
