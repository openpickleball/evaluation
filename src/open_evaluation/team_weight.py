# SPDX-License-Identifier: AGPL-3.0-or-later
"""The candidate team-weight: how much the weaker player of a doubles team counts.

The engine takes the mean of the two ratings for a team. Here a team's rating is
w * weaker + (1 - w) * stronger, so that 0.5 repeats the engine. This changes the expected point
share of a doubles match, and with it the win probability and the surprise that moves its four
players. Everything else stays the engine's own, and singles never change.

The candidate is on hold, so no plan can use it now. candidate.py has the reason.
"""

import math
from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from typing import Any

import open_engine
from open_engine import (
    Config,
    EvaluationError,
    Match,
    PrequentialPrediction,
    RatingEngine,
    RatingState,
    ScoringType,
    calibrate_win_probability,
    expected_point_share,
    ledger_order,
    match_win_probability,
)

from . import OpenEvalError
from .cycle_plan import CyclePlanError
from .eligibility import DOUBLES_FAMILY
from .predict import RATED_FORMATS, Ratings

NO_CHANGE = 0.5
# The engine versions whose update step was compared with what _WeightedEngine assumes of it.
KNOWN_ENGINES = frozenset({"1.1.0", "1.2.0"})
_TOLERANCE = 1e-12


class TeamWeightError(OpenEvalError):
    """The engine does not work as this candidate needs. No message names a match or a player."""


def check_team_weight(setting: Mapping[str, Any]) -> None:
    """Raise CyclePlanError unless the setting is one that a cycle can test."""
    w = setting.get("w")
    number = isinstance(w, int | float) and not isinstance(w, bool)
    if setting.keys() != {"w"} or not number or not NO_CHANGE < w < 1:
        raise CyclePlanError(
            "candidate.setting of team-weight must hold only w, the weight of the weaker player: "
            "a number above 0.5 and below 1. At 0.5 it repeats the release"
        )


def check_known_engine() -> None:
    """Raise TeamWeightError unless this code was compared with the engine that is installed."""
    if open_engine.__version__ not in KNOWN_ENGINES:
        raise TeamWeightError(
            f"the candidate team-weight does not know engine {open_engine.__version__}. Compare "
            "the update step of that engine with what src/open_evaluation/team_weight.py assumes, "
            'and then add the version to KNOWN_ENGINES there. "After a ship" in RUNBOOK.md has '
            "the step"
        )


class _WeightedEngine(RatingEngine):
    """The engine with another rating for a doubles team.

    It overrides one private step, which gets the surprise against the mean of each team and
    moves the players by it. The MatchResult of a match still holds the expected share and the
    surprise of the mean, so nothing here returns or reads them.
    """

    def __init__(self, cfg: Config, w: float) -> None:
        check_known_engine()
        super().__init__(cfg)
        self._team_weight = w
        self._weighted_updates = 0

    def expected(self, match: Match) -> float:
        """Team A's expected point share at the weight, from the ratings before the match."""
        ratings = {
            name: self.state(name, match.rating_format).rating
            if name in self.players
            else self.cfg.default_rating
            for name in match.team_a + match.team_b
        }
        return self._share(match, ratings, self._team_weight)

    def play(self, match: Match, as_of: date | None = None) -> bool:
        """Record a match, and return whether it counted."""
        before = self._weighted_updates
        result = self.record(match, as_of=as_of)
        counted = sum(one is not None and one.counted for one in (result, result.parent))
        if self._weighted_updates - before != counted:
            raise TeamWeightError(
                "the engine moved ratings without the team weight, so its update step is not the "
                "one that team_weight.py assumes"
            )
        return result.counted

    def _share(self, match: Match, ratings: Mapping[str, float], w: float) -> float:
        team_a, team_b = (
            _team_rating([ratings[name] for name in team], w)
            for team in (match.team_a, match.team_b)
        )
        scale = self.cfg.scale_by_scoring[match.game_format.scoring]
        return expected_point_share(team_a, team_b, scale)

    def _update_players(
        self,
        match: Match,
        work: dict[str, RatingState],
        frozen: set[str],
        effective_weight: float,
        surprise: float,
    ) -> tuple[dict[str, float], dict[str, float], list[str]]:
        ratings = {name: state.rating for name, state in work.items()}
        of_mean = self._share(match, ratings, NO_CHANGE)
        points, won = _result(match)
        performance = (1 - self.cfg.win_weight) * points + self.cfg.win_weight * won
        if abs(surprise - (performance - of_mean)) > _TOLERANCE:
            raise TeamWeightError(
                "the engine's surprise is not the one against the mean rating of each team, which "
                "team_weight.py assumes"
            )
        self._weighted_updates += 1
        surprise += of_mean - self._share(match, ratings, self._team_weight)
        return super()._update_players(match, work, frozen, effective_weight, surprise)


def _team_rating(ratings: Sequence[float], w: float) -> float:
    """The rating of a team. At 0.5 it is the engine's mean to the last bit."""
    if len(ratings) == 1:
        return ratings[0]
    return math.fsum((w * min(ratings), (1 - w) * max(ratings)))


def _result(match: Match) -> tuple[float, bool]:
    """Team A's share of the points, and whether it won."""
    points_a, points_b = (sum(points) for points in zip(*match.games, strict=True))
    won = sum(a > b for a, b in match.games) * 2 > len(match.games)
    return points_a / (points_a + points_b), won


def predict_weighted(
    ledger: Iterable[Match], cfg: Config, setting: Mapping[str, Any]
) -> list[PrequentialPrediction]:
    """Predict every side-out doubles match before it is rated, as predict.predict does."""
    engine = _WeightedEngine(cfg, setting["w"])
    predictions = []
    for match in sorted(ledger, key=ledger_order):
        expected = engine.expected(match)
        if (
            engine.play(match)
            and match.rating_format in DOUBLES_FAMILY
            and match.game_format.scoring is ScoringType.SIDE_OUT
        ):
            predictions.append(_prediction(match, expected, cfg))
    return predictions


def _prediction(match: Match, expected: float, cfg: Config) -> PrequentialPrediction:
    try:
        raw = match_win_probability(expected, match.game_format, match.best_of)
        calibration = cfg.win_calibration_by_scoring[match.game_format.scoring]
        calibrated = calibrate_win_probability(raw, calibration)
    except EvaluationError:  # the engine has no win chance for these rules either
        raw = calibrated = math.nan
    actual, won = _result(match)
    return PrequentialPrediction(
        match_id=match.match_id,
        played_on=match.played_on,
        players=match.team_a + match.team_b,
        expected=expected,
        actual=actual,
        team_a_won=won,
        win_probability_raw=raw,
        win_probability=calibrated,
    )


def rate_weighted(
    ledger: Iterable[Match], cfg: Config, setting: Mapping[str, Any], stop: date
) -> Ratings:
    """The ratings through the stop and as of it, as predict.rate gives those of the release."""
    engine = _WeightedEngine(cfg, setting["w"])
    for match in sorted(ledger, key=ledger_order):
        if match.played_on <= stop:
            engine.play(match, as_of=stop)
    return {
        form.value: {
            name: one.ratings[form].rating
            for name, one in engine.players.items()
            if form in one.ratings
        }
        for form in RATED_FORMATS
    }
