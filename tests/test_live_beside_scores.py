# SPDX-License-Identifier: AGPL-3.0-or-later
"""Live against frozen, beside every other score that the report has (METHOD.md, section 11).

The live score less this difference is the score of the frozen release. It calls a match of four
new players exactly even.
"""

from collections.abc import Iterator, Mapping
from dataclasses import replace

import pytest
from open_engine import Match, MatchType

from conftest import engine_match
from few_matches import Publisher, make_parts
from main_data import CASES, DEFAULTS, main_cycle, near_to, with_new_players
from open_evaluation.information import breaks_of, build_information
from open_evaluation.rows import build_table
from open_evaluation.segment_groups import segments_of
from open_evaluation.withheld import counts_only
from score_data import cycle_of
from score_repo import FEW, ScorePlace, copy_scoring
from test_every_locked_row import with_tournaments
from test_experience_few import APART, NEW, NEW_APART, OURS, THIRD
from test_live_frozen_few import (
    DATA,
    LAST,
    NEWEST,
    SOME,
    frozen,
    groups,
    hidden,
    published,
    withheld,
)


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        make_parts(patch)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("live")))


def even_but(
    apart: Mapping[str, int], near: float = 0, *, others: bool = False
) -> dict[str, float]:
    """Frozen chances that are even but for so many of a group. others are far from everything."""
    return {
        name: 0.91 - n / 1000
        if n < apart.get(group, 0) or (others and group not in apart)
        else 0.5 + near
        for group, names in groups().items()
        for n, name in enumerate(names)
    }


@pytest.mark.parametrize("near", [0, 1e-12, 9e-7])
@pytest.mark.parametrize(("many", "shown"), CASES)
def test_a_group_with_few_frozen_calls_that_are_not_even(
    many: int, shown: bool, near: float, publisher: Publisher
) -> None:
    found = withheld(published(publisher, even_but({LAST: many}, near, others=True)))
    # The total less the two others gives it back, so one of these goes too, and not the total.
    assert found in ([set()] if shown else [{LAST, NEWEST}, {LAST, SOME}])


@pytest.mark.parametrize(("many", "shown"), CASES)
def test_the_total_goes_when_nothing_else_helps(
    many: int, shown: bool, publisher: Publisher
) -> None:
    # In the two other groups every frozen call is even, which tells nothing, so they stay.
    found = withheld(published(publisher, even_but({LAST: many})))
    assert found == (set() if shown else {LAST, "all"})


@pytest.mark.parametrize(("many", "shown"), CASES)
def test_a_group_with_few_matches_outside_tournaments(
    many: int, shown: bool, publisher: Publisher
) -> None:
    data = with_new_players(main_cycle(OURS, APART), NEW, NEW_APART)
    scored = {match.match_id for match in data.scored}
    new = sorted(one.match_id for one in data.window if one.match_id not in scored)
    league = {*new[:many]}

    def typed(match: Match) -> Match:
        kind = MatchType.LEAGUE if match.match_id in league else MatchType.TOURNAMENT
        return replace(match, match_type=kind)

    data = replace(
        data,
        records=tuple(replace(one, match=typed(one.match)) for one in data.records),
        scored=tuple(map(typed, data.scored)),
        eligible_window=tuple(map(typed, data.eligible_window)),
    )
    chances = {name: 0.5 if name in new else 0.8 - n / 1000 for n, name in enumerate(data.locked)}
    # The live score of the whole group, less that of its tournaments, is on the league matches.
    found = hidden(published(publisher, chances, data))
    assert {group for group, why in found.items() if why == "withheld"} == (
        set() if shown else {NEWEST, LAST}
    )


@pytest.mark.parametrize(("many", "shown"), CASES)
def test_a_reference_for_each_month(many: int, shown: bool, publisher: Publisher) -> None:
    months = {match.match_id: match.played_on.month for match in DATA.scored}
    first = [name for name, month in sorted(months.items()) if month == min(months.values())]
    second = [name for name in sorted(months) if name not in first]
    chances = even_but({}, others=True)
    # Even in the first month, and nearly the live chances in the second one.
    chances |= dict.fromkeys(first, 0.5)
    chances |= {name: DATA.locked[name].win_probability for name in second}
    chances |= {name: 0.05 + n / 1000 for n, name in enumerate(second[:many])}
    found = withheld(published(publisher, chances))
    assert (LAST in found) is not shown
    assert "all" not in found


@pytest.mark.parametrize(("many", "shown"), CASES)
def test_the_defaults_can_be_the_reference(many: int, shown: bool, publisher: Publisher) -> None:
    ours = {match.match_id: DATA.default[match.match_id].win_probability for match in DATA.scored}
    chances = even_but({}, others=True) | ours
    chances |= {name: 0.05 + n / 1000 for n, name in enumerate(sorted(ours)[:many])}
    assert (LAST in withheld(published(publisher, chances))) is not shown


def test_nothing_is_withheld_when_nothing_stands_out(publisher: Publisher) -> None:
    assert withheld(published(publisher, frozen({LAST: 100, NEWEST: 25, SOME: 30}))) == set()
    assert withheld(published(publisher, even_but({LAST: 60, NEWEST: 30, SOME: 0}))) == set()


def test_a_tournament_day_of_the_real_engine() -> None:
    """Eighty new players with seven matches each, and six matches of players with a rating."""
    turn, ledger = 0, []

    def add(day: int, players: tuple[int, ...], won: bool, kind: MatchType) -> None:
        nonlocal turn
        turn += 1
        games = ((11, 4),) if won else ((6, 11),)
        a, b = players[:2], players[2:]
        ledger.append(engine_match(turn, day=day, a=a, b=b, games=games, match_type=kind))

    for four in (100, 104):
        for n in range(8):
            players = (four, four + 1, four + 2, four + 3)
            add(1 + n, players, (n + four) % 3 > 0, MatchType.LEAGUE)
    for n in range(7):
        for four in range(1, 81, 4):
            order = [(0, 1, 2, 3), (0, 2, 1, 3), (0, 3, 1, 2)][n % 3]
            players = tuple(four + one for one in order)
            add(20, players, (n + four) % 3 > 0, MatchType.TOURNAMENT)
    for four in (100, 104):
        for _ in range(3):
            add(20, (four, four + 1, four + 2, four + 3), True, MatchType.TOURNAMENT)
    data = cycle_of(ledger)
    measures = build_information(data, build_table(data, FEW), FEW).measures
    live = {one.group: one for one in measures if one.table == "live_frozen"}
    assert live[LAST].estimate.matches == 46
    # Six of the frozen calls are not even.
    assert live[LAST].withheld


# The scores of the systems, beside a split of those of the locked release.


@pytest.mark.parametrize(("many", "shown"), CASES)
def test_the_defaults_with_a_reference_for_each_break_group(many: int, shown: bool) -> None:
    # The group "0 to 7" is shown. The 29 others follow from the total.
    base = main_cycle(OURS, APART)
    own = {match.match_id for match in breaks_of(base).groups["0 to 7"]}
    rest = sorted(match.match_id for match in base.scored if match.match_id not in own)
    assert len(rest) == 29
    default = dict(base.default)
    for match in base.scored:
        name = match.match_id
        chance = base.locked[name].win_probability if name in own else 0.5
        if name in rest[:many]:
            chance = 0.05 + rest.index(name) / 1000
        default[name] = replace(default[name], win_probability=chance)
    # The running totals would give a hidden group back, so the defaults give way.
    found = counts_only(replace(base, default=default))
    assert found == (frozenset() if shown else {DEFAULTS})


@pytest.mark.parametrize(("many", "shown"), CASES)
def test_a_month_gives_way_to_the_defaults(many: int, shown: bool, publisher: Publisher) -> None:
    base = main_cycle(OURS, APART)
    last = max(match.played_on.month for match in base.scored)
    names = sorted(match.match_id for match in base.scored if match.played_on.month == last)
    default = dict(base.default)
    for match in base.scored:
        name = match.match_id
        chance = 0.5 if name in names else base.locked[name].win_probability
        if name in names[:many]:
            chance = 0.05 + names.index(name) / 1000
        default[name] = replace(default[name], win_probability=chance)
    data = replace(base, default=default)
    assert counts_only(data) == frozenset()
    files = publisher(data).files["information.csv"].splitlines()
    months = [line for line in files if line.startswith("locked,month,") and ",brier," in line]
    assert len(months) == 2
    assert any(line.endswith("withheld") for line in months) is not shown


@pytest.mark.parametrize(("many", "shown"), CASES)
def test_a_segment_gives_way_to_the_defaults(many: int, shown: bool) -> None:
    # The locked release in the league matches, and the candidate in nearly all tournaments.
    own = [*OURS[:60], *near_to(THIRD[60:], many, 0, 0.0333)]
    data = with_tournaments(main_cycle(OURS, own, THIRD), range(60, 120))
    assert counts_only(data) == frozenset()
    hidden = {
        one.name: one.hidden
        for one in segments_of(data).segments
        if one.kind == "match_type" and one.matches
    }
    assert ("withheld" in hidden.values()) is not shown
