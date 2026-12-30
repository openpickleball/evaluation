# SPDX-License-Identifier: AGPL-3.0-or-later
from dataclasses import dataclass, field, replace
from datetime import date

import pytest
from open_engine import Config, GameFormat, Match, RatingFormat, ScoringType

from conftest import DAY, engine_match, match_id, player
from open_evaluation.baselines import (
    COIN_FLIP,
    DEFAULT_ELO,
    ELO_GRID,
    EloSettings,
    FittedBaseline,
    fit,
    higher_rated,
    probabilities,
    team_a_won,
)
from open_evaluation.eligibility import GROUPS, RALLY_SINGLES, SIDE_OUT_SINGLES

CFG = Config.published("v1")
LOST = ((5, 11),)
MIXED = RatingFormat.MIXED_DOUBLES
# Team A's chance after a 32-point gap: each player won 16 points and each opponent lost 16.
AFTER_A_WIN = 1 / (1 + 10 ** (-32 / 400))


@dataclass(frozen=True)
class Fixed:
    """A stand-in system that always gives the same probability, and notes its first day."""

    chance: float
    first_days: list[date] = field(default_factory=list, compare=False)

    def start(self, first_day: date) -> "Fixed":
        self.first_days.append(first_day)
        return self

    def predict_and_update(self, match: Match) -> float:
        return self.chance

    def ratings(self) -> dict[str, float]:
        return {}


def history(eligible: int, wins: int = 0, out_of: int = 1) -> list[Match]:
    """A history with that many eligible matches, where team A wins `wins` in every `out_of`."""
    burn_in = [engine_match(number) for number in range(1, 6)]
    scored = [
        engine_match(number + 6, day=1, games=((11, 5),) if number % out_of < wins else LOST)
        for number in range(eligible)
    ]
    return burn_in + scored


def test_the_winner_is_the_team_with_more_games() -> None:
    assert team_a_won(engine_match(1, games=((11, 9), (0, 11), (11, 9)), best_of=3))
    assert not team_a_won(engine_match(1, games=LOST))


def test_elo_by_hand() -> None:
    ledger = [
        engine_match(1, day=0),
        engine_match(2, day=1),
        # Each team has one player at 1516 or above and one at 1484 or below, so it is even.
        engine_match(3, day=2, a=(1, 3), b=(2, 4), games=LOST),
    ]
    found = probabilities(ledger, DEFAULT_ELO)
    assert list(found) == [match_id(1), match_id(2), match_id(3)]
    assert found[match_id(1)] == 0.5
    assert found[match_id(2)] == pytest.approx(AFTER_A_WIN)
    assert found[match_id(3)] == pytest.approx(0.5)


def test_elo_moves_the_teams_apart_by_k() -> None:
    pool = EloSettings(100).start(DAY)
    pool.predict_and_update(engine_match(1, games=LOST))
    assert pool.predict_and_update(engine_match(2)) == pytest.approx(1 / (1 + 10 ** (100 / 400)))


def test_the_ledger_is_read_in_the_order_of_play() -> None:
    ledger = [engine_match(1, day=0), engine_match(2, day=1), engine_match(3, day=2, games=LOST)]
    assert probabilities(ledger[::-1], DEFAULT_ELO) == probabilities(ledger, DEFAULT_ELO)


def test_a_category_match_also_updates_overall_doubles() -> None:
    ledger = [engine_match(1, day=0, rating_format=MIXED), engine_match(2, day=1)]
    assert probabilities(ledger, DEFAULT_ELO)[match_id(2)] == pytest.approx(AFTER_A_WIN)


def test_a_category_match_is_predicted_from_its_own_pool() -> None:
    ledger = [
        engine_match(1, day=0),
        engine_match(2, day=1, rating_format=RatingFormat.DOUBLES_MEN),
        engine_match(3, day=2, rating_format=MIXED),
        engine_match(4, day=3, rating_format=MIXED),
    ]
    found = probabilities(ledger, DEFAULT_ELO)
    assert found[match_id(2)] == found[match_id(3)] == 0.5
    assert found[match_id(4)] == pytest.approx(AFTER_A_WIN)


def test_singles_are_left_out() -> None:
    singles = engine_match(1, a=(1,), b=(3,), rating_format=RatingFormat.SINGLES)
    assert probabilities([singles, engine_match(2, day=1)], DEFAULT_ELO) == {match_id(2): 0.5}


def test_every_pool_starts_on_the_first_doubles_family_day() -> None:
    system = Fixed(0.5)
    singles = engine_match(1, a=(1,), b=(3,), rating_format=RatingFormat.SINGLES)
    ledger = [singles, engine_match(2, day=3), engine_match(3, day=9, rating_format=MIXED)]
    probabilities(ledger, system)
    assert system.first_days == [ledger[1].played_on] * 2


def test_a_short_history_keeps_the_defaults() -> None:
    short = fit(history(399, wins=1), CFG, ELO_GRID, DEFAULT_ELO)
    assert short == FittedBaseline(DEFAULT_ELO, a=1.0, tuned=False)
    assert fit(history(400, wins=1), CFG, ELO_GRID, DEFAULT_ELO).tuned


def test_an_elo_pool_reads_the_rating_of_every_rated_player() -> None:
    pool = DEFAULT_ELO.start(DAY)
    pool.predict_and_update(engine_match(1))
    # Even teams, so the winners take half of K = 32.
    assert pool.ratings() == {player(1): 1516, player(2): 1516, player(3): 1484, player(4): 1484}


def test_only_eligible_matches_count_toward_the_400() -> None:
    newcomers = [engine_match(500 + n, day=2, b=(3, 100 + n)) for n in range(50)]
    assert not fit(history(399) + newcomers, CFG, ELO_GRID, DEFAULT_ELO).tuned


def test_the_setting_with_the_lowest_brier_score_wins() -> None:
    grid = (Fixed(0.3), Fixed(0.6), Fixed(0.9))
    assert fit(history(400, wins=3, out_of=5), CFG, grid, Fixed(0.5)).settings == Fixed(0.6)


@pytest.mark.parametrize("grid", [(Fixed(0.25), Fixed(0.75)), (Fixed(0.75), Fixed(0.25))])
def test_a_tie_picks_the_first_setting_of_the_grid(grid: tuple[Fixed, ...]) -> None:
    assert fit(history(400, wins=1, out_of=2), CFG, grid, Fixed(0.5)).settings == grid[0]


@pytest.mark.parametrize(
    ("chance", "wins", "out_of", "a"),
    [
        # ln(3) a = ln(1.5) at a = 0.369, and 0.35 comes nearer to 0.6 than 0.40.
        (0.75, 3, 5, 0.35),
        # An even chance stays even whatever a is: the tie picks the smallest.
        (0.5, 3, 5, 0.20),
        # The best a is outside the range, so the nearest bound is kept.
        (0.9, 1, 2, 0.20),
        (0.51, 1, 1, 3.00),
    ],
)
def test_the_calibration_is_fitted(chance: float, wins: int, out_of: int, a: float) -> None:
    system = Fixed(chance)
    assert fit(history(400, wins, out_of), CFG, (system,), system) == FittedBaseline(
        system, a=a, tuned=True
    )


def test_the_elo_settings() -> None:
    assert DEFAULT_ELO == EloSettings(32)
    grid = (8, 12, 16, 20, 24, 32, 40, 48, 64, 80, 96, 128, 160)
    assert ELO_GRID == tuple(EloSettings(k) for k in grid)


def test_the_simple_rows() -> None:
    assert [higher_rated(share) for share in (0.51, 0.5, 0.49)] == [1.0, 0.5, 0.0]
    assert COIN_FLIP == 0.5


def in_singles(matches: list[Match]) -> list[Match]:
    """The same matches in singles, between the first players of the teams."""
    return [
        replace(
            match,
            team_a=match.team_a[:1],
            team_b=match.team_b[:1],
            rating_format=RatingFormat.SINGLES,
        )
        for match in matches
    ]


@pytest.mark.parametrize("scoring", ScoringType)
def test_a_group_is_tuned_from_400_matches_of_its_own_on(scoring: ScoringType) -> None:
    group = SIDE_OUT_SINGLES if scoring is ScoringType.SIDE_OUT else RALLY_SINGLES
    rules = GameFormat(scoring)
    few, enough = (
        [replace(match, game_format=rules) for match in in_singles(history(many, wins=1))]
        for many in (399, 400)
    )
    default = FittedBaseline(DEFAULT_ELO, a=1.0, tuned=False)
    assert fit(few, CFG, ELO_GRID, DEFAULT_ELO, group) == default
    assert fit(enough, CFG, ELO_GRID, DEFAULT_ELO, group).tuned
    # They count toward no other group.
    for other in GROUPS:
        if other is not group:
            assert fit(enough, CFG, ELO_GRID, DEFAULT_ELO, other) == default


def test_the_pools_of_singles_start_on_the_first_day_of_singles() -> None:
    system = Fixed(0.5)
    singles = in_singles([engine_match(3, day=9), engine_match(4, day=12)])
    found = probabilities([engine_match(1), *singles], system, SIDE_OUT_SINGLES.formats)
    assert system.first_days == [singles[0].played_on]
    assert list(found) == [match_id(3), match_id(4)]


def test_both_scorings_move_one_rating_of_a_baseline() -> None:
    rally = replace(engine_match(1), game_format=GameFormat(ScoringType.RALLY))
    found = probabilities([rally, engine_match(2, day=1)], DEFAULT_ELO)
    assert found[match_id(2)] == pytest.approx(AFTER_A_WIN)
