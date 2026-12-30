# SPDX-License-Identifier: AGPL-3.0-or-later
"""No sum of the published numbers gives away 1 to 19 matches, also not across the groups.

An attack: it takes the numbers of the locked release and of the engine's defaults, their
favourite-side biases among them, and the share won by the submitting team, from what a report
shows, and looks for such a sum. METHOD.md, sections 7, 11 and 13.
"""

import random
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace
from itertools import combinations

import pytest

from group_data import grouped, with_expected, with_groups
from open_evaluation.cycle_data import CycleData
from open_evaluation.eligibility import OTHER_GROUPS, RALLY_DOUBLES, SIDE_OUT_SINGLES
from open_evaluation.few_sums import gives_a_few
from open_evaluation.group_results import build_group_results
from open_evaluation.information import published_results
from open_evaluation.play_checks import SubmittingTeam, build_play_checks
from report_data import COUNTS, FEW
from segment_data import Played, cycle, many_submitters
from signed_sums import light_sum, odd_ones
from test_share_beside_tables import turned

type Signs = dict[str, int]


def team(data: CycleData) -> SubmittingTeam:
    return build_play_checks(many_submitters(data), COUNTS).submitting_team


def played(many: int, submitted: int, **changes: object) -> list[Played]:
    """Matches of which players submitted the first ones, and an app the others."""
    return [Played(submitter="A" if n < submitted else None, **changes) for n in range(many)]


@pytest.mark.parametrize("apart", [1, 19])
@pytest.mark.parametrize("among", ["doubles", "singles", "both", "singles alone"])
def test_the_share_gives_way_to_a_union_of_groups(among: str, apart: int) -> None:
    # The submitted matches are those of one or more tables, but for a few.
    doubles = {"doubles": 60 - apart, "singles": 60, "both": 60, "singles alone": 0}[among]
    singles = {"doubles": 0, "singles": 120 - apart, "both": 120, "singles alone": 120 - apart}
    rally = 120 - apart if among == "both" else 0
    data = grouped(
        {SIDE_OUT_SINGLES: played(120, singles[among]), RALLY_DOUBLES: played(120, rally)},
        played(60, doubles),
    )
    found = team(data)
    assert (found.share_won, found.withheld) == (None, "few_apart")


def test_the_share_is_there_when_no_few_matches_are_apart() -> None:
    whole = grouped({SIDE_OUT_SINGLES: played(120, 120)}, played(60, 60))
    assert team(whole) == SubmittingTeam(180, 1.0)
    enough = grouped({SIDE_OUT_SINGLES: played(120, 100)}, played(60, 60))
    assert team(enough) == SubmittingTeam(160, 1.0)


def test_a_group_without_numbers_takes_no_share_away() -> None:
    # With 99 scored matches there is no number of singles, so nothing can be subtracted.
    data = grouped({SIDE_OUT_SINGLES: played(99, 98)}, played(60, 60))
    assert team(data) == SubmittingTeam(158, 1.0)


def test_the_share_gives_way_to_the_favourites_of_a_group() -> None:
    # Team B submitted the matches in which it is the favourite, but for a few.
    singles = [
        Played(
            chance=0.3 if n % 2 else 0.7, default=None, submitter="B" if n % 2 and n > 9 else "A"
        )
        for n in range(120)
    ]
    found = team(grouped({SIDE_OUT_SINGLES: singles}, played(60, 60)))
    assert (found.matches, found.withheld) == (180, "few_together")


# The attack.


def random_group(rng: random.Random, *, by_favourites: bool) -> list[Played]:
    """by_favourites says that the favourite of the locked release submits nearly every match."""
    many = rng.choice((0, 30, 99, 100, 101, 119, 140))
    declines, others = rng.choice((0, 1, 10, 19, 20, 60)), rng.choice((0, 0.05, 0.2, 0.5))
    sent = rng.choice((("A",), ("A", "B"), ("A", None), (None,)))
    unsent = rng.choice((0, 0, 1, 10, 19, 20))
    found = []
    for n in range(many):
        chance = rng.choice((0.2, 0.4, 0.45, 0.55, 0.7, 0.9))
        default = 1 - chance if rng.random() < others else chance
        team = None if n < unsent else rng.choice(sent)
        if by_favourites:
            team = "A" if (chance > 0.5) is (n >= unsent) else "B"
        found.append(
            Played(
                chance=chance,
                default=None if n < declines else default,
                won=rng.random() < 0.6,
                submitter=team,
            )
        )
    rng.shuffle(found)
    return found


def random_cycle(rng: random.Random) -> CycleData:
    by_favourites = rng.random() < 0.3
    doubles, *others = (random_group(rng, by_favourites=by_favourites) for _ in range(4))
    data = cycle([replace(one, default=0.6) for one in doubles or [Played()] * 40], "none")
    data = with_groups(data, dict(zip(OTHER_GROUPS, others, strict=True)))
    for group, own in zip(OTHER_GROUPS, others, strict=True):
        # The expected shares have favourites of their own, and sometimes an even call.
        locked = [rng.choice((0.4, 0.5, 0.6)) for _ in own]
        apart = rng.choice((0, 0.05, 0.5))
        default = [1.01 - share if rng.random() < apart else share for share in locked]
        data = with_expected(data, group, locked=locked, default=default)
    return data


def group_signs(data: CycleData) -> list[list[Signs]]:
    """The factors of the matches in each count of wins of a group, read from what it shows."""
    found = []
    for group, result in zip(data.groups, build_group_results(data, FEW), strict=True):
        rows = []
        if result.table is not None:
            locked, default, *_ = result.table.rows
            for row, side in ((locked, group.locked), (default, group.default)):
                if row.metrics["accuracy"].value is not None:
                    names = [match.match_id for match in result.table.common]
                    rows.append({n: 1 if side[n].win_probability > 0.5 else -1 for n in names})
        found.append(rows)
    return found


def bias_signs(data: CycleData) -> list[list[Signs]]:
    """The factors of the shares of the points in each bias of a group that it shows.

    The bias takes the side with an expected share of 0.5 or more, so an even call is team A's.
    """
    found = []
    for group, result in zip(data.groups, build_group_results(data, FEW), strict=True):
        rows = []
        if result.table is not None:
            locked, default, *_ = result.table.rows
            for row, side in ((locked, group.locked), (default, group.default)):
                if row.metrics["favourite_bias"].value is not None:
                    names = [match.match_id for match in result.table.common]
                    rows.append({n: 1 if side[n].expected >= 0.5 else -1 for n in names})
        found.append(rows)
    return found


def share_signs(data: CycleData) -> Signs:
    return {
        one.match.match_id: 1 if one.submitter_team == "A" else -1
        for one in data.records
        if one.match.played_on >= data.window_start and one.submitter_team is not None
    }


def as_rows(signs: Sequence[Signs]) -> list[tuple[int, ...]]:
    names = sorted(set().union(*signs))
    return [tuple(one.get(name, 0) for name in names) for one in signs]


def test_no_sum_leaves_a_few_matches() -> None:
    rng, seen = random.Random(30), Counter()
    for _ in range(200):
        data = random_cycle(rng)
        groups = group_signs(data)
        for rows in groups:
            for place, row in enumerate(rows):
                assert not gives_a_few(row, rows[:place], wins=True)
            seen["group"] += bool(rows)
            seen["both"] += len(rows) == 2
        for rows in bias_signs(data):
            for place, row in enumerate(rows):
                assert not gives_a_few(row, rows[:place])
            seen["both biases"] += len(rows) == 2
        share = team(data)
        seen[share.withheld] += 1
        if share.share_won is None:
            continue
        # The results of side-out doubles are the package's own list, which has its own tests.
        others = [row for rows in groups for row in rows]
        doubles = published_results(replace(data, groups=()))
        new = share_signs(data)
        given = [dict(one) for one in (*doubles, *others)]
        assert not gives_a_few(new, given, wins=True)
        table = as_rows([new, *given])
        assert light_sum(table[:1], table[1:], rng, tries=5) is None
        assert odd_ones(table[:1], table[1:]) == set()
        seen["shown"] += 1
        own = [
            frozenset(one.match_id for one in data.scored),
            *(frozenset(r[0]) for r in groups if r),
        ]
        for many in range(1, len(own) + 1):
            for some in combinations(own, many):
                assert not 0 < len(new.keys() ^ set().union(*some)) < 20
    assert (
        min(
            seen[one]
            for one in ("group", "both", "both biases", "shown", "few_apart", "few_together")
        )
        > 4
    ), seen


def test_the_factors_are_those_of_the_numbers_that_a_group_shows() -> None:
    rng = random.Random(7)
    for _ in range(20):
        data = random_cycle(rng)
        shown = [row for rows in group_signs(data) for row in rows]
        without = len(published_results(replace(data, groups=())))
        assert [dict(one) for one in published_results(data)[without:]] == shown


def test_who_won_decides_nothing_that_is_left_out() -> None:
    rng = random.Random(9)
    for _ in range(20):
        data = random_cycle(rng)
        groups = tuple(
            replace(one, scored=turned(replace(data, scored=one.scored)).scored)
            for one in data.groups
        )
        other = replace(turned(data), groups=groups)
        assert team(other).withheld == team(data).withheld
        assert group_signs(other) == group_signs(data)
        assert bias_signs(other) == bias_signs(data)
