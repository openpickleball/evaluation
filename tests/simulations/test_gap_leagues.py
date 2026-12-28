# SPDX-License-Identifier: AGPL-3.0-or-later
"""The leagues with estimates, against a second and simpler way to play them."""

import math
import random
import statistics
from dataclasses import replace

import pytest
from open_engine import Config, Match, MatchType, RatingEngine, RatingFormat

from open_evaluation.rating_gap import counted_matches, usable_matches
from open_evaluation.simulations.gap_leagues import (
    BASE,
    CELLS,
    Courts,
    GapCell,
    GapLeague,
    grow,
    seed_of,
)
from open_evaluation.simulations.league import night_date, play_game

SEED = 7
CELL = {cell.name: cell for cell in CELLS}
MIXED = "mixed, 11-4"


def test_the_cells_are_those_of_the_plan() -> None:
    mixed, level, rating = Courts.MIXED, Courts.LEVEL, Courts.RATING
    grid = [(courts, k) for courts in (mixed, level, rating, Courts.STRICT) for k in (3, 4, 5)]
    assert [(cell.courts, cell.against) for cell in CELLS] == [
        *grid,
        (Courts.OWN, 4),
        (Courts.HALF_OWN, 4),
        *[(mixed, 4), (level, 4)] * 3,
    ]
    assert [cell.stretch for cell in CELLS] == [1.0] * 14 + [0.8] * 2 + [1.0] * 4
    assert [cell.form_sd for cell in CELLS] == [0.0] * 16 + [0.5] * 2 + [0.0] * 2
    assert [cell.step_sd for cell in CELLS] == [0.0] * 18 + [0.02] * 2
    assert {(cell.players, cell.present) for cell in CELLS} == {(800, 120)}
    assert len(CELL) == 20
    assert [cell.name for cell in CELLS[::6]] == [
        "mixed, 11-3",
        "three groups by rating, 11-3",
        "three groups by own estimate, 11-4",
        "mixed, 11-4, changing level",
    ]


def test_the_engine_has_the_settings_of_the_plan() -> None:
    assert (BASE.name, BASE.cfg) == ("v1", Config.published("v1"))


def test_every_league_starts_from_a_text_of_its_own() -> None:
    names = [(name, number) for name in CELL for number in (0, 1)]
    assert len({seed_of(SEED, *one).random() for one in names}) == 40
    text = random.Random("7-rating gap, mixed, 11-4-1")
    assert seed_of(SEED, MIXED, 1).random() == text.random()


@pytest.mark.parametrize("name, against", [("mixed, 11-3", 3), (MIXED, 4), ("strict, 11-5", 5)])
def test_the_true_share_is_that_of_the_result(name: str, against: int) -> None:
    assert CELL[name].true_share == pytest.approx(11 / (11 + against), abs=1e-12)


def test_with_form_the_true_share_is_the_mean_chance() -> None:
    rng = random.Random(1)
    edge = math.log(11 / 4)
    drawn = [1 / (1 + math.exp(-edge - rng.gauss(0, 0.5))) for _ in range(200_000)]
    share = CELL["mixed, 11-4, form"].true_share
    assert share == pytest.approx(statistics.fmean(drawn), abs=0.001)
    assert 0.720 < share < 0.728


def by_hand(
    cell: GapCell, number: int, nights: int
) -> tuple[list[tuple], dict[str, float], list[tuple[float, ...]]]:
    """The matches of some nights, the estimates and the ratings, from the text of the plan."""
    start = random.Random(f"{SEED}-rating gap, {cell.name}-{number}")
    levels, estimating, schedule, courts, form, rallies, steps = (
        random.Random(start.getrandbits(64)) for _ in range(7)
    )
    players = [f"P{at:03d}" for at in range(1, cell.players + 1)]
    level = {p: levels.gauss(3.8, 0.6) for p in players}
    factor = 0.8 if "understated" in cell.name else 1

    def guess(rng: random.Random, p: str) -> float:
        value = 3.8 + factor * (level[p] - 3.8) + rng.gauss(0, 0.6)
        return round(min(8.0, max(2.0, value)), 2)

    estimates = {p: guess(estimating, p) for p in players if estimating.random() < 0.6}
    engine = RatingEngine(BASE.cfg)

    def rating(p: str) -> float:
        known = engine.players.get(p)
        return known.ratings[RatingFormat.DOUBLES].rating if known else 3.5

    played, before = [], []
    for night in range(nights):
        if night and "changing" in cell.name:
            for p in players:
                level[p] += steps.gauss(0, 0.02)
        here = schedule.sample(players, cell.present)
        for around in range(3):
            block = cell.present // 3
            if "level" in cell.name.split(",")[0] or "strict" in cell.name:
                key = {p: level[p] + courts.gauss(0, 0.3) for p in here}
                block = 4 if "strict" in cell.name else block
            elif "rating" in cell.name:
                key = {p: rating(p) for p in here}
            elif "own" in cell.name and ("half" not in cell.name or courts.random() < 0.5):
                key = {p: estimates[p] if p in estimates else guess(courts, p) for p in here}
            else:
                key, block = dict.fromkeys(here, 0), cell.present
            order = sorted(here, key=key.get)
            seats = [
                p
                for at in range(0, cell.present, block)
                for p in schedule.sample(order[at : at + block], block)
            ]
            for court in range(cell.present // 4):
                a, b, c, d = seats[4 * court : 4 * court + 4]
                edge = math.log(11 / cell.against) * (level[a] + level[b] - level[c] - level[d]) / 2
                if "form" in cell.name:
                    edge += form.gauss(0, 0.5)
                game = play_game(rallies, 1 / (1 + math.exp(-edge)))
                at = around * cell.present // 4 + court
                played.append(((a, b), (c, d), game, night_date(night), at))
                before.append(tuple(rating(p) for p in (a, b, c, d)))
                engine.record(
                    Match(
                        match_id=f"{night}-{at}",
                        team_a=(a, b),
                        team_b=(c, d),
                        games=(game,),
                        played_on=night_date(night),
                        rating_format=RatingFormat.DOUBLES,
                        match_type=MatchType.LEAGUE,
                        sequence=at,
                    )
                )
    return played, estimates, before


def small(name: str) -> GapCell:
    return replace(CELL[name], players=48, present=24)


@pytest.mark.parametrize("name", CELL)
def test_each_cell_is_played_as_the_plan_says(name: str) -> None:
    cell = small(name)
    played, estimates, before = by_hand(cell, 3, 16)
    league = grow(seed_of(SEED, name, 3), cell, (60,))
    (found,) = league.sizes
    assert 18 * 6 < len(found) <= len(played)
    assert [
        (one.team_a, one.team_b, one.games[0], one.played_on, one.sequence) for one in found
    ] == played[: len(found)]
    assert dict(league.estimates) == estimates
    assert [league.before[one.match_id] for one in found] == before[: len(found)]


@pytest.fixture(scope="module")
def league() -> GapLeague:
    return grow(seed_of(SEED, "x", 0), small(MIXED), (20, 90))


def test_a_size_ends_with_the_match_that_is_its_last_usable_one(league: GapLeague) -> None:
    for size, matches in zip((20, 90), league.sizes, strict=True):
        usable = usable_matches(matches, BASE.cfg, league.estimates, league.before)
        assert len(usable) == size < len(matches)
        assert usable[-1].match == matches[-1]
        assert matches == league.sizes[1][: len(matches)]
        assert counted_matches(matches, BASE.cfg, league.before) == list(matches)


def test_the_sizes_asked_for_change_no_match(league: GapLeague) -> None:
    assert grow(seed_of(SEED, "x", 0), small(MIXED), (90,)).sizes == league.sizes[1:]


def test_a_match_is_a_verified_league_match(league: GapLeague) -> None:
    assert {one.match_type for one in league.sizes[1]} == {MatchType.LEAGUE}


def test_three_equal_groups_need_full_courts() -> None:
    with pytest.raises(ValueError, match="courts"):
        replace(CELL[MIXED], players=48, present=20)
