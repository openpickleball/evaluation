# SPDX-License-Identifier: AGPL-3.0-or-later
"""The four groups of matches: who is in each, and what the locked release predicts of them."""

from collections.abc import Mapping
from dataclasses import replace

import pytest
from open_engine import (
    Config,
    GameFormat,
    Match,
    RatingFormat,
    ScoringType,
    calibrate_win_probability,
    prequential_predictions,
)

from conftest import engine_match, match_id
from open_evaluation.eligibility import (
    GROUPS,
    OTHER_GROUPS,
    RALLY_DOUBLES,
    RALLY_SINGLES,
    SIDE_OUT_DOUBLES,
    SIDE_OUT_SINGLES,
    Group,
    eligible,
    group_of,
)
from open_evaluation.predict import predict, predict_other_groups
from score_data import CFG, STOP_DAY, cycle_of, small_ledger

RALLY = GameFormat(ScoringType.RALLY, 21)
SINGLES = {"a": (1,), "b": (3,), "rating_format": RatingFormat.SINGLES}
CHANGES: Mapping[Group, dict[str, object]] = {
    SIDE_OUT_DOUBLES: {},
    SIDE_OUT_SINGLES: SINGLES,
    RALLY_DOUBLES: {"game_format": RALLY, "games": ((21, 15),)},
    RALLY_SINGLES: SINGLES | {"game_format": RALLY, "games": ((21, 15),)},
}


def mixed(days: int = 8) -> list[Match]:
    """A match of each group on each day, with the same four players."""
    return [
        engine_match(10 * day + place, day=day, sequence=place, **CHANGES[group])
        for day in range(days)
        for place, group in enumerate(GROUPS)
    ]


def test_the_groups_are_these_four() -> None:
    assert [one.name for one in GROUPS] == [
        "side-out doubles",
        "side-out singles",
        "rally doubles",
        "rally singles",
    ]
    assert (SIDE_OUT_DOUBLES, *OTHER_GROUPS) == GROUPS


@pytest.mark.parametrize("kind", RatingFormat)
@pytest.mark.parametrize("scoring", ScoringType)
def test_every_match_is_in_one_group(kind: RatingFormat, scoring: ScoringType) -> None:
    team = {"a": (1,), "b": (3,)} if kind is RatingFormat.SINGLES else {}
    match = engine_match(1, rating_format=kind, game_format=GameFormat(scoring), **team)
    found = group_of(match)
    assert [one for one in GROUPS if one.has(match)] == [found]
    assert found.name.startswith("rally") is (scoring is ScoringType.RALLY)
    assert found.name.endswith("singles") is (kind is RatingFormat.SINGLES)


@pytest.mark.parametrize("group", GROUPS)
def test_each_group_has_its_own_eligible_matches(group: Group) -> None:
    # Two matches a day move one rating, under either scoring. So 5 earlier ones are there on
    # the third day after two days and one match.
    found = eligible(mixed(), CFG, group=group)
    assert {group_of(match) for match in found} == {group}
    first = 3 if group in (SIDE_OUT_DOUBLES, SIDE_OUT_SINGLES) else 2
    assert [match.match_id for match in found] == [
        match_id(10 * day + GROUPS.index(group)) for day in range(first, 8)
    ]


def test_the_group_is_side_out_doubles_when_none_is_named() -> None:
    assert eligible(mixed(), CFG) == eligible(mixed(), CFG, group=SIDE_OUT_DOUBLES)


@pytest.mark.parametrize("group", OTHER_GROUPS)
def test_the_eligible_matches_of_a_group_never_depend_on_a_score(group: Group) -> None:
    without = [replace(match, games=()) for match in mixed()]
    assert len(eligible(without, CFG, group=group)) == len(eligible(mixed(), CFG, group=group)) > 0


def test_the_other_groups_are_predicted_as_the_engine_predicts_them() -> None:
    ledger = mixed()
    every = prequential_predictions(
        ledger, cfg=CFG, scoring=None, burn_in_matches=0, mode="scheduled"
    )
    found = predict_other_groups(ledger, CFG)
    doubles = {one.match_id for one in predict(ledger, CFG)}
    assert doubles == {one.match_id for one in ledger if group_of(one) is SIDE_OUT_DOUBLES}
    assert found == [one for one in every if one.match_id not in doubles]
    start = ledger[12].played_on
    assert predict_other_groups(ledger, CFG, start) == [
        one for one in found if one.played_on >= start
    ]


def test_each_scoring_has_the_calibration_that_the_settings_declare() -> None:
    cfg = Config.published("v2")
    assert (declared := cfg.win_calibration_by_scoring)[ScoringType.SIDE_OUT] == 0.476
    assert declared[ScoringType.RALLY] == 1.0
    plain = replace(cfg, params_version=None, win_calibration_by_scoring=dict.fromkeys(declared, 1))
    ledger = {match.match_id: match for match in mixed()}
    pairs = zip(
        predict_other_groups(ledger.values(), cfg),
        predict_other_groups(ledger.values(), plain),
        strict=True,
    )
    for one, raw in pairs:
        a = declared[ledger[one.match_id].game_format.scoring]
        expected = calibrate_win_probability(raw.win_probability, a)
        assert one.win_probability == pytest.approx(expected)


def test_a_cycle_has_the_matches_of_each_other_group() -> None:
    ledger = [*mixed(STOP_DAY), engine_match(9000, day=STOP_DAY + 1, **SINGLES)]
    data = cycle_of(ledger)
    assert [one.group for one in data.groups] == [*OTHER_GROUPS]
    for one in data.groups:
        own = [match for match in ledger if group_of(match) is one.group]
        window = [match for match in own if data.window_start <= match.played_on <= data.stop]
        assert [*one.window] == [*one.eligible] == [*one.scored] == window
        counted = eligible(data.ledger, CFG, group=one.group)
        assert one.history_eligible == len(counted) - len(window) > 0
        assert one.locked.keys() == one.default.keys() == {match.match_id for match in window}
    # The two sides have different settings.
    assert data.groups[0].locked != data.groups[0].default


def test_a_match_that_the_locked_release_declined_is_not_scored() -> None:
    def in_singles(match: Match) -> Match:
        return replace(
            match,
            team_a=match.team_a[:1],
            team_b=match.team_b[:1],
            rating_format=RatingFormat.SINGLES,
        )

    data = cycle_of([in_singles(match) for match in small_ledger()])
    singles = data.groups[0]
    assert len(singles.eligible) - len(singles.scored) == 1
    assert match_id(11) not in {match.match_id for match in singles.scored}


def test_singles_and_rally_matches_change_no_side_out_doubles() -> None:
    ledger = mixed(20)
    first = engine_match(9001, day=-3, **SINGLES)
    alone = cycle_of([match for match in ledger if not group_of(match).name.endswith("singles")])
    both = cycle_of([first, *ledger])
    assert (both.scored, both.locked) == (alone.scored, alone.locked)
