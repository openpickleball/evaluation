# SPDX-License-Identifier: AGPL-3.0-or-later
from dataclasses import replace
from datetime import date

from open_engine import Config, RatingEngine, RatingFormat
from small import SMALL_GAMING

from open_evaluation.simulations.gaming import closed_groups, run_padding
from open_evaluation.simulations.league import League, night_date
from open_evaluation.simulations.rating import Variant, readings_by_night

CAP = 30.0
CAPPED = Variant("capped", replace(Config(), connectivity_reliability_cap=CAP))


def engine_after(league: League, nights: int) -> RatingEngine:
    engine = RatingEngine(CAPPED.cfg)
    for night in league.nights[:nights]:
        for match in night:
            engine.record(match)
    return engine


def shown(engine: RatingEngine, player: str, day: date) -> float:
    return engine.player_summary(player, RatingFormat.DOUBLES, as_of=day).reliability


def test_the_reliability_is_the_one_the_engine_shows() -> None:
    league, group = closed_groups(0, 0, SMALL_GAMING)[4]
    live = CAPPED.start()
    for night in league.nights:
        for match in night:
            live.record(match)
    engine = engine_after(league, len(league.nights))
    for player in league.skill:
        expected = shown(engine, player, league.last_day)
        assert live.reliability(player, league.last_day) == expected
    assert live.reliability(group[0], league.last_day) == CAP
    assert live.reliability("nobody", league.last_day) == 0.0


def test_the_readings_apply_the_cap_after_every_night() -> None:
    league, group = closed_groups(0, 0, SMALL_GAMING)[4]
    for number, readings in enumerate(readings_by_night(league, CAPPED)):
        engine = engine_after(league, number + 1)
        for reading in readings:
            assert reading.reliability == shown(engine, reading.player, night_date(number))
    assert {r.reliability for r in readings if r.player in group} == {CAP}


def test_a_closed_group_cannot_pass_the_cap() -> None:
    for row in run_padding(0, 1, SMALL_GAMING, (CAPPED,)).closed:
        assert row.established_share == 0
        assert row.reliability.median == CAP
