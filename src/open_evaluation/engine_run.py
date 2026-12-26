# SPDX-License-Identifier: AGPL-3.0-or-later
"""The predictions and ratings of a cycle's candidate, which can need an engine of its own.

Every candidate follows the protocol of predict: METHOD.md sections 4 and 9.
"""

import csv
import io
import json
import math
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import NoReturn, Protocol

from open_engine import Config, ConfigError, Match, ScoringType

from . import OpenEvalError
from .candidate import ENGINE_SCRIPT, check_labels, registered, unpack_engine
from .codes import hide_codes, looks_like_code
from .cycle_plan import (
    Candidate,
    EngineCandidate,
    InRepositoryCandidate,
    ParametersCandidate,
)
from .dataset import MATCHES_FILE, CellError, MatchRecord, parse_rows, write_matches
from .eligibility import DOUBLES_FAMILY
from .predict import RATED_FORMATS, Ratings, predict, rate

CANDIDATE_PREDICTIONS = "predictions-candidate.csv"
_COLUMNS = ("match_id", "expected", "win_probability")
# This package's own modules get the wheel's engine here, because it is imported already.
_LEDGER_SCRIPT = f"""\
{ENGINE_SCRIPT}
from datetime import date
from open_evaluation.dataset import read_matches
from open_evaluation.predict import predict, rate
found = cfg.parameter_fingerprint()
if found != sys.argv[4]:
    sys.exit(f"the parameters have the fingerprint {{found}}, not {{sys.argv[4]}} as in the plan")
ledger = [record.match for record in read_matches(Path(sys.argv[5]))]
day = date.fromisoformat(sys.argv[6])
"""
_PREDICT_SCRIPT = f"""\
{_LEDGER_SCRIPT}
predictions = predict(ledger, cfg, day)
print(json.dumps([[p.match_id, p.expected, p.win_probability] for p in predictions]))
"""
_RATE_SCRIPT = f"""\
{_LEDGER_SCRIPT}
print(json.dumps(rate(ledger, cfg, day)))
"""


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


def predictions_csv(predictions: Mapping[str, Prediction]) -> bytes:
    """A private file with every digit, so that a later run can compare within 1e-12."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(_COLUMNS)
    for one in predictions.values():
        writer.writerow((one.match_id, repr(one.expected), repr(one.win_probability)))
    return out.getvalue().encode()


def parse_predictions(data: bytes) -> dict[str, Prediction]:
    """The candidate's predictions, from the file of them that predictions_csv wrote."""
    if not data.startswith(",".join(_COLUMNS).encode() + b"\n"):
        raise PredictionError(
            f"{CANDIDATE_PREDICTIONS} must have the columns {', '.join(_COLUMNS)}"
        )
    return by_id(parse_rows(data, CANDIDATE_PREDICTIONS, _COLUMNS, _parse_prediction))


def _parse_prediction(row: Mapping[str, str]) -> Prediction:
    return Prediction(
        row["match_id"], _parse_share(row, "expected"), _parse_share(row, "win_probability")
    )


def _parse_share(row: Mapping[str, str], column: str) -> float:
    try:
        value = float(row[column])
        # Only the text that predictions_csv writes, so that no digit was lost since.
        if 0 <= value <= 1 and repr(value) == row[column]:
            return value
    except ValueError:
        pass
    raise CellError(f"{column} must be a number from 0 to 1, with every digit")


def predict_candidate(
    candidate: Candidate,
    records: Sequence[MatchRecord],
    cfg: Config,
    wheel: Path | None,
    score_from: date,
) -> dict[str, Prediction]:
    """The candidate's predictions of the side-out doubles matches from score_from on.

    records is the whole ledger, and cfg is the locked release's. wheel is only
    needed for a candidate with its own engine.
    """
    ledger = [record.match for record in records]
    match candidate:
        case EngineCandidate():
            printed = _run_wheel(_PREDICT_SCRIPT, candidate, records, wheel, score_from)
            try:
                rows = [Prediction(*row) for row in json.loads(printed)]
            except (ValueError, TypeError, RecursionError):
                _refuse_print("predictions")
            return by_id(rows)
        case ParametersCandidate():
            return by_id(predict(ledger, parameters_config(candidate), score_from))
        case InRepositoryCandidate():
            wanted = {match.match_id for match in ledger if _is_predicted(match, score_from)}
            code = registered(candidate).predict
            found = _run_code(lambda: list(code(ledger, cfg, candidate.setting)))
            return by_id(one for one in found if one.match_id in wanted)


def rate_release(ledger: Iterable[Match], cfg: Config, stop: date) -> Ratings:
    """The rating of each player under the release with this Config, as of the stopping date."""
    return rate(ledger, cfg, stop)


def rate_candidate(
    candidate: Candidate,
    records: Sequence[MatchRecord],
    cfg: Config,
    wheel: Path | None,
    stop: date,
) -> Ratings | None:
    """The candidate's ratings as rate_release gives those of the release, whose Config is cfg.

    None means that code in this repository gives none. That is never the same as ratings that
    did not move. No candidate gets a match after the stop.
    """
    records = [record for record in records if record.match.played_on <= stop]
    ledger = [record.match for record in records]
    match candidate:
        case EngineCandidate():
            printed = _run_wheel(_RATE_SCRIPT, candidate, records, wheel, stop)
            try:
                found = json.loads(printed)
            except (ValueError, RecursionError):
                _refuse_print("ratings")
        case ParametersCandidate():
            found = rate(ledger, parameters_config(candidate), stop)
        case InRepositoryCandidate():
            code = registered(candidate).ratings
            if code is None:
                return None
            found = _run_code(lambda: code(ledger, cfg, candidate.setting, stop))
    return _checked_ratings(found, ledger)


def _checked_ratings(found: object, ledger: Iterable[Match]) -> Ratings:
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


def _run_code[T](run: Callable[[], T]) -> T:
    """What code in this repository gives. Its own error can hold the code of a player."""
    try:
        return run()
    except Exception as error:
        kind = type(error).__name__
        raise PredictionError(
            f"the candidate's code failed: {kind}: {_without_codes(str(error))}"
        ) from None


def _without_codes(message: str) -> str:
    """The message of a candidate, or a note in its place when a code can still be read in it."""
    hidden = hide_codes(message)
    return "(its message can hold a code)" if looks_like_code(hidden) else hidden


def _refuse_print(wanted: str) -> NoReturn:
    raise PredictionError(
        f"the candidate's engine printed something other than its {wanted}"
    ) from None


def parameters_config(candidate: ParametersCandidate) -> Config:
    """The settings of a candidate that runs on the installed engine."""
    check_labels(candidate.parameters or {})
    try:
        cfg = Config.published(candidate.parameter_set)
        if candidate.parameters:
            changed = {**cfg.to_dict(), "params_version": None, **candidate.parameters}
            cfg = Config.from_dict(changed)
    except ConfigError as error:
        raise PredictionError(
            f"the engine does not accept the plan's parameters: {error}"
        ) from None
    found = cfg.parameter_fingerprint()
    if found != candidate.parameter_fingerprint:
        raise PredictionError(
            f"the plan's parameters have the fingerprint {found}, "
            f"not {candidate.parameter_fingerprint}"
        )
    return cfg


def _is_predicted(match: Match, score_from: date) -> bool:
    return (
        match.rating_format in DOUBLES_FAMILY
        and match.game_format.scoring is ScoringType.SIDE_OUT
        and match.played_on >= score_from
    )


def _run_wheel(
    script: str,
    candidate: EngineCandidate,
    records: Sequence[MatchRecord],
    wheel: Path | None,
    day: date,
) -> str:
    """What the script prints in a process of its own, so that two engines never mix in this one.

    The script gets the matches of the records and the day.
    """
    # Only this user can read the folder, and it is gone afterwards.
    with tempfile.TemporaryDirectory() as name:
        engine, matches = Path(name) / "engine", Path(name) / MATCHES_FILE
        unpack_engine(candidate, wheel, engine)
        write_matches(matches, records)
        # -I keeps the current folder and the environment out, and -B writes nothing.
        command = [sys.executable, "-I", "-B", "-c", script]
        arguments = [
            str(engine),
            candidate.parameter_set,
            json.dumps(candidate.parameters or {}),
            candidate.parameter_fingerprint,
            str(matches),
            day.isoformat(),
        ]
        result = subprocess.run([*command, *arguments], capture_output=True, text=True)
    if result.returncode != 0:
        last = (result.stderr.strip().splitlines() or ["no message"])[-1]
        raise PredictionError(f"the candidate's engine failed: {_without_codes(last)}")
    return result.stdout
