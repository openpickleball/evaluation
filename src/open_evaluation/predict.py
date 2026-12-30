# SPDX-License-Identifier: AGPL-3.0-or-later
"""The engine's predictions and ratings under the replay protocol of METHOD.md section 4."""

from collections.abc import Iterable, Mapping
from datetime import date

from open_engine import (
    Config,
    Match,
    PrequentialPrediction,
    RatingFormat,
    ScoringType,
    prequential_predictions,
    replay,
)

from .eligibility import DOUBLES_FAMILY, SIDE_OUT_DOUBLES

# The formats whose ratings a report shows. The export has no other (METHOD.md section 2).
RATED_FORMATS = (RatingFormat.DOUBLES, RatingFormat.SINGLES)

# The rating of each player by code, for each format by its name.
type Ratings = Mapping[str, Mapping[str, float]]


def predict(
    ledger: Iterable[Match], cfg: Config, score_from: date | None = None
) -> list[PrequentialPrediction]:
    """Predict every side-out doubles match from score_from on, each before it is rated.

    There is no burn-in here. eligible holds the one rule for every row of a report,
    and the caller keeps the matches it returns.
    """
    matches = list(ledger)
    doubles = {match.match_id for match in matches if match.rating_format in DOUBLES_FAMILY}
    predictions = prequential_predictions(
        matches,
        cfg=cfg,
        scoring=ScoringType.SIDE_OUT,
        burn_in_matches=0,
        mode="scheduled",
        score_from=score_from,
    )
    return [prediction for prediction in predictions if prediction.match_id in doubles]


def predict_other_groups(
    ledger: Iterable[Match], cfg: Config, score_from: date | None = None
) -> list[PrequentialPrediction]:
    """The same for every match from score_from on that is not side-out doubles.

    One pass over the ledger predicts all of these groups. The engine calibrates each match with
    the value that the settings declare for its scoring.
    """
    matches = list(ledger)
    others = {match.match_id for match in matches if not SIDE_OUT_DOUBLES.has(match)}
    if not others:
        return []
    predictions = prequential_predictions(
        matches,
        cfg=cfg,
        scoring=None,
        burn_in_matches=0,
        mode="scheduled",
        score_from=score_from,
    )
    return [prediction for prediction in predictions if prediction.match_id in others]


def rate(ledger: Iterable[Match], cfg: Config, stop: date) -> Ratings:
    """The ratings that a full replay through the stop, and as of it, stores for each player.

    Nothing is rounded. A player without a rating in a format is not there. A match after the
    stop is left out here, so no caller can let one of the next window in.
    """
    engine = replay([match for match in ledger if match.played_on <= stop], cfg=cfg, as_of=stop)
    return {
        form.value: {
            name: one.ratings[form].rating
            for name, one in engine.players.items()
            if form in one.ratings
        }
        for form in RATED_FORMATS
    }
