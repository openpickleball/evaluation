# SPDX-License-Identifier: AGPL-3.0-or-later
"""The predictions of a cycle's candidate, which can need an engine of its own.

Every candidate follows the protocol of predict: METHOD.md sections 4 and 9.
"""

import csv
import io
import json
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Protocol

from open_engine import Config, ConfigError, Match, ScoringType

from . import OpenEvalError
from .candidate import ENGINE_SCRIPT, check_labels, registered, unpack_engine
from .codes import hide_codes
from .cycle_plan import (
    Candidate,
    EngineCandidate,
    InRepositoryCandidate,
    ParametersCandidate,
)
from .dataset import MATCHES_FILE, CellError, MatchRecord, parse_rows, write_matches
from .eligibility import DOUBLES_FAMILY
from .predict import predict

CANDIDATE_PREDICTIONS = "predictions-candidate.csv"
_COLUMNS = ("match_id", "expected", "win_probability")
# This package's own modules get the wheel's engine here, because it is imported already.
_PREDICT_SCRIPT = f"""\
{ENGINE_SCRIPT}
from datetime import date
from open_evaluation.dataset import read_matches
from open_evaluation.predict import predict
found = cfg.parameter_fingerprint()
if found != sys.argv[4]:
    sys.exit(f"the parameters have the fingerprint {{found}}, not {{sys.argv[4]}} as in the plan")
ledger = [record.match for record in read_matches(Path(sys.argv[5]))]
predictions = predict(ledger, cfg, date.fromisoformat(sys.argv[6]))
print(json.dumps([[p.match_id, p.expected, p.win_probability] for p in predictions]))
"""


class PredictionError(OpenEvalError):
    """A candidate gave no predictions, or some that cannot be used."""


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
            return _run_wheel(candidate, records, wheel, score_from)
        case ParametersCandidate():
            return by_id(predict(ledger, parameters_config(candidate), score_from))
        case InRepositoryCandidate():
            wanted = {match.match_id for match in ledger if _is_predicted(match, score_from)}
            found = registered(candidate).predict(ledger, cfg, candidate.setting)
            return by_id(one for one in found if one.match_id in wanted)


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
    candidate: EngineCandidate, records: Sequence[MatchRecord], wheel: Path | None, score_from: date
) -> dict[str, Prediction]:
    """Predict in a process of its own, so that two engines never mix in this one."""
    # Only this user can read the folder, and it is gone afterwards.
    with tempfile.TemporaryDirectory() as name:
        engine, matches = Path(name) / "engine", Path(name) / MATCHES_FILE
        unpack_engine(candidate, wheel, engine)
        write_matches(matches, records)
        # -I keeps the current folder and the environment out, and -B writes nothing.
        command = [sys.executable, "-I", "-B", "-c", _PREDICT_SCRIPT]
        arguments = [
            str(engine),
            candidate.parameter_set,
            json.dumps(candidate.parameters or {}),
            candidate.parameter_fingerprint,
            str(matches),
            score_from.isoformat(),
        ]
        result = subprocess.run([*command, *arguments], capture_output=True, text=True)
    if result.returncode != 0:
        last = (result.stderr.strip().splitlines() or ["no message"])[-1]
        raise PredictionError(f"the candidate's engine failed: {hide_codes(last)}")
    try:
        rows = [Prediction(*row) for row in json.loads(result.stdout)]
    except (ValueError, TypeError, RecursionError):
        raise PredictionError(
            "the candidate's engine printed something other than its predictions"
        ) from None
    return by_id(rows)
