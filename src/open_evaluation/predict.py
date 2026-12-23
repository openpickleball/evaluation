# SPDX-License-Identifier: AGPL-3.0-or-later
"""The engine's predictions under the replay protocol of METHOD.md section 4."""

from collections.abc import Iterable
from datetime import date

from open_engine import (
    Config,
    Match,
    PrequentialPrediction,
    ScoringType,
    prequential_predictions,
)

from .eligibility import DOUBLES_FAMILY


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
