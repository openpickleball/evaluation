# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a cycle is scored on: its ledger, its scored set and every engine's predictions.

METHOD.md sections 3 and 4.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Literal

from open_engine import Config, Match, ledger_order

from .candidate import engine_settings, registered, start_settings, without_labels
from .cycle_plan import CyclePlan, EngineCandidate, InRepositoryCandidate, ParametersCandidate
from .dataset import MatchRecord
from .eligibility import OTHER_GROUPS, Group, eligible
from .engine_run import (
    Prediction,
    by_id,
    parameters_config,
    predict_candidate,
    rate_candidate,
    rate_release,
)
from .predict import Ratings, predict, predict_other_groups
from .release import Release
from .stand_outs import MIN_MATCHES, nearly_all_even

# With fewer scored matches of singles or of rally play, their metrics say almost nothing.
MIN_GROUP_MATCHES = 100
# And with fewer different players, they say more about a few of them than about the engine.
MIN_GROUP_PLAYERS = 20

# Why a report gives no result (METHOD.md section 3).
type NoResult = Literal["too_few", "nearly_all_even"]


@dataclass(frozen=True)
class GroupMatches:
    """The matches of a group other than side-out doubles, and what is predicted of them.

    window has every one of them in the window. locked and default start with the window, and
    default is for the engine's own defaults.
    """

    group: Group
    window: tuple[Match, ...]
    eligible: tuple[Match, ...]
    scored: tuple[Match, ...]
    history_eligible: int
    locked: Mapping[str, Prediction]
    default: Mapping[str, Prediction]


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
    So a builder that needs more of another candidate than its predictions and its ratings has
    to refuse, and never take cfg instead: that is the locked release, so the candidate would
    seem to change nothing.

    locked_ratings and candidate_ratings are what a full replay through the stop stores for each
    player under the release that runs and under the candidate. Both are None without a
    candidate, and in a cycle without a result, whose report has no part that needs them: then
    nothing of the candidate is replayed for its ratings, so one that fails there keeps its outcome.
    candidate_ratings is also None for code in this repository that gives none, and that never
    means that its ratings stay as they were.

    candidate_settings are the candidate's settings by their names in Config.to_dict(), without
    its two labels. Only the check of the change caps reads them, so only a candidate under the
    rule parameter-set has them:
    - parameters: those of candidate_cfg.
    - engine: those that the wheel's own engine gives, also ones that this engine does not know.
    - in_repository: the locked release's, with those of the candidate's code in their place or
      beside them. One that the code has at no change, and that the plan leaves out, is not there.

    locked_version is the engine version in the cycle's lock. A deviation can run on another
    release, and cfg is then that one's. runs_instead is that release, and None when the one in
    the lock runs.

    groups are the matches that are not side-out doubles. history_eligible, eligible_window, scored
    and the predictions are of side-out doubles alone. records, the ratings and what is made from
    them have every match, singles too.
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
    locked_version: str | None = None
    runs_instead: Release | None = None
    candidate_settings: Mapping[str, Any] | None = None
    locked_ratings: Ratings | None = None
    candidate_ratings: Ratings | None = None
    groups: tuple[GroupMatches, ...] = ()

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
    def nearly_all_even(self) -> bool:
        """Whether the locked release called all but 1 to 19 of the scored matches even."""
        return nearly_all_even(self.scored, self.locked)

    @property
    def no_result(self) -> NoResult | None:
        """Why the report gives counts and no result, or None when it gives one."""
        if self.too_few:
            return "too_few"
        return "nearly_all_even" if self.nearly_all_even else None

    @property
    def untested(self) -> bool:
        """Whether there is a candidate and no test of it.

        That is so without any result, and when both sides predicted too few matches for a test.
        """
        if self.candidate is None:
            return False
        if self.no_result is not None:
            return True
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
    locked_version: str | None = None,
    runs_instead: Release | None = None,
) -> CycleData:
    """Predict the cycle's matches. cfg is the locked release's, and wheel its candidate's."""
    rows = sorted(records, key=lambda record: ledger_order(record.match))
    kept = tuple(record for record in rows if record.match.played_on <= stop)
    ledger = [record.match for record in kept]
    window_start = lock_date + timedelta(days=1)
    counted = eligible(ledger, cfg)
    in_window = tuple(match for match in counted if match.played_on >= window_start)
    locked = by_id(predict(ledger, cfg))
    scored = tuple(match for match in in_window if match.match_id in locked)
    candidate = plan.candidate
    rated = (
        candidate is not None and len(scored) >= MIN_MATCHES and not nearly_all_even(scored, locked)
    )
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
        locked_version=locked_version,
        runs_instead=runs_instead,
        candidate_settings=candidate_settings(plan, cfg, wheel),
        locked_ratings=rate_release(ledger, cfg, stop) if rated else None,
        candidate_ratings=rate_candidate(candidate, kept, cfg, wheel, stop) if rated else None,
        history_eligible=len(counted) - len(in_window),
        eligible_window=in_window,
        scored=scored,
        groups=_other_groups(ledger, cfg, window_start),
    )


def _other_groups(ledger: list[Match], cfg: Config, start: date) -> tuple[GroupMatches, ...]:
    """The groups in their order, each with its own matches alone."""
    locked, default = (
        by_id(predict_other_groups(ledger, settings, start)) for settings in (cfg, Config())
    )
    found = []
    for group in OTHER_GROUPS:
        window = tuple(one for one in ledger if group.has(one) and one.played_on >= start)
        own = {match.match_id for match in window}
        counted = eligible(ledger, cfg, group=group)
        in_window = tuple(match for match in counted if match.played_on >= start)
        found.append(
            GroupMatches(
                group=group,
                window=window,
                eligible=in_window,
                scored=tuple(match for match in in_window if match.match_id in locked),
                history_eligible=len(counted) - len(in_window),
                locked={name: one for name, one in locked.items() if name in own},
                default={name: one for name, one in default.items() if name in own},
            )
        )
    return tuple(found)


def candidate_settings(plan: CyclePlan, cfg: Config, wheel: Path | None) -> dict[str, Any] | None:
    """The candidate_settings of CycleData. cfg is the locked release's."""
    candidate = plan.candidate
    if plan.rule != "parameter-set":
        return None
    match candidate:
        case ParametersCandidate():
            return without_labels(parameters_config(candidate).to_dict())
        case EngineCandidate():
            return engine_settings(candidate, wheel)
        case InRepositoryCandidate():
            no_change = registered(candidate).no_change
            start = start_settings(candidate, cfg)
            kept = {name: value for name, value in start.items() if name not in no_change}
            return kept | candidate.setting
    return None
