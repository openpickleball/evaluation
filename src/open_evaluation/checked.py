# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a candidate gives, once a score can use it.

The lock asks the same of code in this repository, because nothing can be changed after it.
"""

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Protocol

from open_engine import Match

from . import OpenEvalError
from .predict import RATED_FORMATS, Ratings


class PredictionError(OpenEvalError):
    """A candidate gave no predictions or ratings, or some that cannot be used."""


class Predicted(Protocol):
    """What a score needs of a prediction. The engine's own predictions have it."""

    @property
    def match_id(self) -> str: ...
    @property
    def expected(self) -> float: ...
    @property
    def win_probability(self) -> float: ...


@dataclass(frozen=True)
class Prediction:
    """Team A's expected point share and calibrated win probability, before the match."""

    match_id: str
    expected: float
    win_probability: float


def by_id(predictions: Iterable[Predicted]) -> dict[str, Prediction]:
    """The predictions by match id, in the order given."""
    found: dict[str, Prediction] = {}
    for one in predictions:
        if not isinstance(one.match_id, str):
            raise PredictionError("every predicted match id must be text")
        if one.match_id in found:
            raise PredictionError("a match was predicted twice")
        if not (_is_share(one.expected) and _is_share(one.win_probability)):
            raise PredictionError("every predicted share and probability must be from 0 to 1")
        found[one.match_id] = Prediction(
            one.match_id, float(one.expected), float(one.win_probability)
        )
    return found


def _is_share(value: object) -> bool:
    # A bool is an int to isinstance. A NaN is in no range.
    return type(value) in (int, float) and 0 <= value <= 1


def checked_ratings(found: object, ledger: Iterable[Match]) -> Ratings:
    """The ratings in the formats that a report shows, once each can be used.

    No message names a player.
    """
    players = {player for match in ledger for player in (*match.team_a, *match.team_b)}
    checked: dict[str, dict[str, float]] = {}
    for form in RATED_FORMATS:
        ratings = found.get(form.value) if isinstance(found, Mapping) else None
        if not isinstance(ratings, Mapping):
            raise PredictionError(f"the candidate gave no ratings for {form.value}")
        if not all(isinstance(name, str) and name in players for name in ratings):
            raise PredictionError("the candidate rated a player who is not in the ledger")
        if not all(map(_is_finite, ratings.values())):
            raise PredictionError("every rating of the candidate must be a finite number")
        checked[form.value] = {name: float(rating) for name, rating in ratings.items()}
    return checked


def _is_finite(value: object) -> bool:
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:  # a whole number that no float can hold
        return False
