# SPDX-License-Identifier: AGPL-3.0-or-later
import re
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest
from open_engine import GameFormat, Match, MatchType, RatingFormat, ScoringType

from conftest import DAY, engine_match, match_id, player
from open_evaluation.cycle_data import CycleData
from open_evaluation.dataset import MatchRecord, SubmittedVia
from open_evaluation.play_checks import (
    Connectivity,
    PlayChecks,
    SubmitterSpread,
    SubmittingTeam,
    build_play_checks,
    submitter_counts,
    submitters_csv,
)
from open_evaluation.quartiles import Quartiles
from open_evaluation.window_counts import DisputedChains, UnconfirmedChains, WindowCounts
from open_evaluation.withheld import ChainState, WithheldMatch
from score_data import LOCK, STOP, cycle_of, records_of

COUNTS = WindowCounts(
    format=1,
    exported_at=datetime(2027, 5, 12, 12, tzinfo=UTC),
    matches_sha256="1" * 64,
    withheld_sha256="2" * 64,
    window_start=LOCK + timedelta(days=1),
    stopping_date=STOP,
    unconfirmed_window_matches=(UnconfirmedChains("pending", "user", False, 3),),
    corrected_window_chains=2,
    disputed_window_chains=(DisputedChains("pending", 1),),
    expiry_runs=(),
    overdue_window_matches=0,
)


def checks(
    ledger: Sequence[Match],
    records: Sequence[MatchRecord] | None = None,
    withheld: Sequence[WithheldMatch] = (),
) -> PlayChecks:
    data: CycleData = cycle_of(ledger)
    if records is not None:
        data = replace(data, records=tuple(records))
    return build_play_checks(data, withheld, COUNTS)


def held(number: int, chain: int, day: int, state: ChainState) -> WithheldMatch:
    return WithheldMatch(match_id(number), DAY + timedelta(days=day), match_id(chain), state)


def test_every_match_of_the_window_is_in_the_mix_whatever_its_format() -> None:
    rally = GameFormat(scoring=ScoringType.RALLY)
    ledger = [
        engine_match(1, day=10, match_type=MatchType.TOURNAMENT),
        engine_match(2, day=11, a=(1,), b=(3,), rating_format=RatingFormat.SINGLES),
        engine_match(3, day=12, game_format=rally, match_type=MatchType.REC_VERIFIED),
        engine_match(4, day=40),
        engine_match(5, day=41),
    ]
    assert checks(ledger).match_types == {
        "tournament": 0,
        "league": 2,
        "rec_verified": 1,
        "self_reported": 0,
    }


def submitted(count: int, wins: int) -> list[MatchRecord]:
    """Matches of the window that team A won, each submitted by a winner or a loser of its own."""
    records = records_of(
        engine_match(n, day=11 + n % 20, a=(4 * n + 1, 4 * n + 2), b=(4 * n + 3, 4 * n + 4))
        for n in range(count)
    )
    return [
        record
        if number < wins
        else replace(record, submitter=record.match.team_b[0], submitter_team="B")
        for number, record in enumerate(records)
    ]


def test_the_share_won_by_the_submitting_team_by_hand() -> None:
    records = submitted(20, wins=13)
    app = replace(
        submitted(1, 1)[0],
        submitted_via=SubmittedVia.APP,
        submitter="S-testapp",
        submitter_team=None,
    )
    bystander = replace(app, submitted_via=SubmittedVia.USER, submitter="S-testdesk")
    before = records_of([engine_match(90, day=10)])
    found = checks([], [*before, *records, app, bystander])
    assert found.submitting_team == SubmittingTeam(matches=20, share_won=0.65)


def test_fewer_than_20_submitted_matches_have_a_count_and_no_share() -> None:
    assert checks([], submitted(19, wins=13)).submitting_team == SubmittingTeam(19, None)
    assert checks([]).submitting_team == SubmittingTeam(0, None)


def by_submitters(counts: Sequence[int]) -> list[MatchRecord]:
    """Records of the window where submitter n has the count at place n."""
    submitters = [f"S-test{number}" for number, count in enumerate(counts) for _ in range(count)]
    records = records_of(engine_match(number, day=20) for number in range(len(submitters)))
    return [
        replace(record, submitter=name, submitter_team=None)
        for record, name in zip(records, submitters, strict=True)
    ]


def test_the_spread_of_matches_over_submitters_by_hand() -> None:
    # Twenty submitters with 1 to 20 matches each, 210 in all.
    found = checks([], by_submitters(range(1, 21))).submitters
    assert found is not None
    assert found.matches == Quartiles(20, 5.75, 10.5, 15.25)
    assert found.share.members == 20
    assert found.share.median == pytest.approx(10.5 / 210)
    assert found.share.q3 == pytest.approx(15.25 / 210)


def test_the_spread_over_fewer_than_20_submitters_is_not_given() -> None:
    assert checks([], by_submitters([5] * 19)).submitters is None


def test_only_the_window_has_submitters() -> None:
    early = replace(records_of([engine_match(500, day=10)])[0], submitter="S-testearly")
    assert checks([], [early, *by_submitters([5] * 19)]).submitters is None
    assert isinstance(checks([], by_submitters([5] * 20)).submitters, SubmitterSpread)


def test_players_are_connected_by_any_match_of_the_ledger() -> None:
    singles = {"rating_format": RatingFormat.SINGLES}
    ledger = [
        engine_match(1, day=1, a=(1, 2), b=(3, 4)),
        engine_match(2, day=2, a=(5, 6), b=(7, 8)),
        engine_match(3, day=20, a=(20, 21), b=(22, 23)),
        engine_match(4, day=30, a=(30,), b=(31,), **singles),
        # Joins the first two groups, in another format and long after.
        engine_match(5, day=35, a=(8,), b=(1,), **singles),
        # After the stop.
        engine_match(6, day=41, a=(20, 30), b=(1, 5)),
    ]
    assert checks(ledger).connectivity == Connectivity(players=14, groups=3, outside_largest=6)


def test_a_long_chain_of_players_is_one_group() -> None:
    ledger = [
        engine_match(n, day=1, a=(n,), b=(n + 1,), rating_format=RatingFormat.SINGLES)
        for n in range(1, 3000, 2)
    ] + [
        engine_match(4000 + n, day=2, a=(n + 1,), b=(n,), rating_format=RatingFormat.SINGLES)
        for n in range(2998, 0, -2)
    ]
    data = replace(cycle_of([]), records=tuple(records_of(ledger)))
    found = build_play_checks(data, (), COUNTS).connectivity
    assert found == Connectivity(players=3000, groups=1, outside_largest=0)


def test_a_ledger_without_matches_has_no_group() -> None:
    assert checks([]).connectivity == Connectivity(players=0, groups=0, outside_largest=0)


def test_a_withheld_chain_counts_once_when_any_of_its_matches_is_in_the_window() -> None:
    disputed, voided, pending = (
        ChainState.DISPUTED,
        ChainState.MODERATOR_VOIDED,
        ChainState.PENDING,
    )
    withheld = [
        # Two matches in the window.
        held(1, 1, 11, disputed),
        held(2, 1, 40, disputed),
        # The first match is before the window and the last one after it.
        held(3, 3, 10, voided),
        held(4, 3, 20, voided),
        held(5, 3, 41, voided),
        # No match in the window: before, after, and on both sides of it.
        held(6, 6, 10, pending),
        held(7, 7, 41, pending),
        held(8, 8, 10, pending),
        held(9, 8, 41, pending),
        held(10, 10, 12, disputed),
    ]
    found = checks([], withheld=withheld).withheld_chains
    assert found == {state.value: 0 for state in ChainState} | {
        "disputed": 2,
        "moderator_voided": 1,
    }


def test_the_counts_of_the_export_are_passed_on() -> None:
    assert checks([]).counts is COUNTS


def test_the_private_list_has_the_most_active_submitter_first() -> None:
    records = [*by_submitters([1, 3, 1]), *records_of([engine_match(50)])]
    assert list(submitter_counts(records).items()) == [
        ("S-test1", 3),
        (player(1), 1),
        ("S-test0", 1),
        ("S-test2", 1),
    ]
    assert submitters_csv(records).decode().splitlines() == [
        "submitter,matches,share",
        "S-test1,3,0.5000",
        f"{player(1)},1,0.1667",
        "S-test0,1,0.1667",
        "S-test2,1,0.1667",
    ]
    assert submitters_csv([]) == b"submitter,matches,share\n"


def test_the_private_list_does_not_depend_on_any_result() -> None:
    records = submitted(20, wins=13)
    turned = [
        replace(record, match=replace(record.match, games=((5, 11),), played_on=date(2027, 3, 30)))
        for record in records
    ]
    assert submitters_csv(records) == submitters_csv(turned)


def test_no_code_is_in_the_result() -> None:
    records = [
        replace(record, event="E-TEST-0001", club="C-TEST-0001")
        for record in [*submitted(30, 20), *by_submitters([2] * 25)]
    ]
    withheld = [held(900, 900, 20, ChainState.DISPUTED)]
    codes = r"\b[A-Z]-[A-Za-z0-9-]+"
    assert len(re.findall(codes, repr(records[0]) + repr(withheld))) > 8
    found = checks([], records, withheld)
    assert found.submitters is not None
    assert re.findall(codes, repr(found)) == []
