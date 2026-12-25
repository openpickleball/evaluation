# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a cycle is scored on: its ledger, its scored set and every engine's predictions.

METHOD.md sections 3 and 4.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from open_engine import Config, Match, ledger_order

from .cycle_plan import CyclePlan, ParametersCandidate
from .dataset import MatchRecord
from .eligibility import eligible
from .engine_run import Prediction, by_id, parameters_config, predict_candidate
from .predict import predict

# The value of a small group, next to its matches' predictions, points at single matches.
MIN_MATCHES = 20


@dataclass(frozen=True)
class CycleData:
    """A cycle's matches and predictions. Nothing dated after the stop is here but a count.

    locked holds every match of the ledger that the locked release predicted, with no
    burn-in, because some results need the history. default, for the engine's own
    defaults, and candidate start with the window.

    candidate_cfg is what a builder in candidate_sections can replay the candidate with:
    - parameters: the candidate's settings, for the installed engine.
    - engine: None, because this engine may not know the settings of the wheel's.
    - in_repository: None, because the candidate's code is not a setting of any engine.
    - no candidate: None.
    So an engine or code of its own gives its predictions here and no ratings. #15
    must extend engine_run for ratings, and never take cfg instead: that is the locked
    release, so every rating would seem to stay as it was.
    """

    records: tuple[MatchRecord, ...]
    rows_after_stop: int
    lock_date: date
    window_start: date
    stop: date
    cfg: Config
    plan: CyclePlan
    locked: Mapping[str, Prediction]
    default: Mapping[str, Prediction]
    candidate: Mapping[str, Prediction] | None
    candidate_cfg: Config | None
    history_eligible: int
    eligible_window: tuple[Match, ...]
    scored: tuple[Match, ...]

    @property
    def ledger(self) -> tuple[Match, ...]:
        return tuple(record.match for record in self.records)

    @property
    def window(self) -> tuple[Match, ...]:
        """Every match of the window, of any kind."""
        return tuple(match for match in self.ledger if match.played_on >= self.window_start)

    @property
    def too_few(self) -> bool:
        """Whether so few matches were scored that the report gives no result (section 3)."""
        return len(self.scored) < MIN_MATCHES

    @property
    def untested(self) -> bool:
        """Whether there is a candidate, and both sides predicted too few matches for a test."""
        if self.candidate is None:
            return False
        return sum(match.match_id in self.candidate for match in self.scored) < MIN_MATCHES

    @property
    def disagreements(self) -> int:
        """The eligible matches of the window that the locked release declined."""
        return len(self.eligible_window) - len(self.scored)


def build_cycle_data(
    records: Iterable[MatchRecord],
    *,
    lock_date: date,
    stop: date,
    cfg: Config,
    plan: CyclePlan,
    wheel: Path | None,
) -> CycleData:
    """Predict the cycle's matches. cfg is the locked release's, and wheel its candidate's."""
    rows = sorted(records, key=lambda record: ledger_order(record.match))
    kept = tuple(record for record in rows if record.match.played_on <= stop)
    ledger = [record.match for record in kept]
    window_start = lock_date + timedelta(days=1)
    counted = eligible(ledger, cfg)
    in_window = tuple(match for match in counted if match.played_on >= window_start)
    locked = by_id(predict(ledger, cfg))
    candidate = plan.candidate
    return CycleData(
        records=kept,
        rows_after_stop=len(rows) - len(kept),
        lock_date=lock_date,
        window_start=window_start,
        stop=stop,
        cfg=cfg,
        plan=plan,
        locked=locked,
        default=by_id(predict(ledger, Config(), window_start)),
        candidate=None
        if candidate is None
        else predict_candidate(candidate, kept, cfg, wheel, window_start),
        candidate_cfg=parameters_config(candidate)
        if isinstance(candidate, ParametersCandidate)
        else None,
        history_eligible=len(counted) - len(in_window),
        eligible_window=in_window,
        scored=tuple(match for match in in_window if match.match_id in locked),
    )
