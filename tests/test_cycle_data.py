# SPDX-License-Identifier: AGPL-3.0-or-later
from collections.abc import Iterable
from dataclasses import replace

import pytest
from open_engine import Config, RatingFormat

from conftest import engine_match, match_id
from open_evaluation.candidate import IN_REPOSITORY, InRepository
from open_evaluation.cycle_data import CycleData, build_cycle_data
from open_evaluation.cycle_plan import InRepositoryCandidate, ParametersCandidate
from open_evaluation.engine_run import by_id
from open_evaluation.predict import predict
from score_data import (
    CFG,
    LOCK,
    NO_CANDIDATE,
    RELEASE,
    STOP,
    cycle_of,
    plan_with,
    records_of,
    small_ledger,
)
from test_candidate import engine_candidate, make_wheel

CHANGED = replace(CFG, params_version=None, rd_shrink_per_match=0.5)
PARAMETERS = ParametersCandidate(
    "parameters",
    RELEASE.parameter_set,
    {"rd_shrink_per_match": 0.5},
    CHANGED.parameter_fingerprint(),
    RELEASE,
)


def ids(matches: Iterable[object]) -> list[str]:
    return [match.match_id for match in matches]


def numbered(*numbers: int) -> list[str]:
    return [match_id(number) for number in numbers]


def test_a_match_that_the_locked_release_declined_is_eligible_and_not_scored() -> None:
    data = cycle_of(small_ledger())
    assert ids(data.eligible_window) == numbered(7, 8, 9, 10, 11, 12, 13)
    assert ids(data.scored) == numbered(7, 8, 9, 10, 12, 13)
    assert data.disagreements == 1


def test_the_window_runs_from_the_day_after_the_lock_through_the_stop() -> None:
    # Day 10 is the lock date, day 11 the first day of the window and day 40 the last.
    edges = [engine_match(20, day=10), engine_match(21, day=11), engine_match(22, day=41)]
    data = cycle_of([*small_ledger(), *edges])
    assert ids(data.window) == numbered(21, 7, 8, 9, 10, 11, 12, 13)
    assert (data.window_start - LOCK).days == 1
    # Matches 6 and 20.
    assert data.history_eligible == 2


def test_a_match_after_the_stop_changes_only_its_own_count() -> None:
    late = [
        engine_match(30, day=41, games=((0, 11),)),
        engine_match(31, day=60, a=(1, 7), rating_format=RatingFormat.MIXED_DOUBLES),
    ]
    without, with_late = cycle_of(small_ledger()), cycle_of([*late, *small_ledger()])
    assert (without.rows_after_stop, with_late.rows_after_stop) == (0, 2)
    assert replace(with_late, rows_after_stop=0) == without


def test_eligibility_counts_the_whole_ledger() -> None:
    history = small_ledger()
    # Without the first match of the history, match 6 has too few earlier ones.
    assert cycle_of(history).history_eligible == 1
    assert cycle_of(history[1:]).history_eligible == 0
    assert ids(cycle_of(history[6:]).eligible_window) == numbered(12, 13)


def test_the_locked_release_predicts_the_whole_ledger_and_the_others_the_window() -> None:
    ledger = small_ledger()
    singles = engine_match(40, day=0, a=(1,), b=(3,), rating_format=RatingFormat.SINGLES)
    data = cycle_of([singles, *ledger], plan_with(PARAMETERS))
    assert data.locked == by_id(predict(data.ledger, CFG))
    assert list(data.locked) == numbered(*range(1, 11), 12, 13)
    assert data.default == by_id(predict(data.ledger, Config(), data.window_start))
    assert data.candidate == by_id(predict(data.ledger, CHANGED, data.window_start))
    assert list(data.candidate) == numbered(7, 8, 9, 10, 12, 13)
    assert data.candidate_cfg.parameter_fingerprint() == CHANGED.parameter_fingerprint()


def test_a_cycle_without_a_candidate_has_no_predictions_of_one() -> None:
    data = cycle_of(small_ledger())
    assert (data.candidate, data.candidate_cfg) == (None, None)
    assert data.plan == NO_CANDIDATE


def test_code_in_this_package_runs_with_the_locked_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entry = InRepository(lambda ledger, cfg, setting: predict(ledger, cfg), {"w": 0.5}, False)
    monkeypatch.setitem(IN_REPOSITORY, "test", entry)
    candidate = InRepositoryCandidate(
        "in_repository", "test", {"w": 0.4}, "0.1.0", "6" * 64, RELEASE
    )
    data = cycle_of(small_ledger(), plan_with(candidate))
    # Its code can rate in its own way, so no settings of an engine stand for it.
    assert data.candidate_cfg is None
    assert data.candidate == by_id(predict(data.ledger, CFG, data.window_start))


def test_an_engine_of_its_own_gives_predictions_and_no_settings(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    wheel = make_wheel(tmp_path_factory.mktemp("wheel") / "engine.whl")
    data = build_cycle_data(
        records_of(small_ledger()),
        lock_date=LOCK,
        stop=STOP,
        cfg=CFG,
        plan=plan_with(engine_candidate(wheel)),
        wheel=wheel,
    )
    assert data.candidate == by_id(predict(data.ledger, CFG, data.window_start))
    assert data.candidate_cfg is None


def test_an_empty_ledger_has_nothing_to_score() -> None:
    data: CycleData = cycle_of([])
    assert (data.ledger, data.scored, data.disagreements) == ((), (), 0)
