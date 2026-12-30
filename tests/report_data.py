# SPDX-License-Identifier: AGPL-3.0-or-later
"""Invented results for the tests of a report."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

from open_evaluation.criteria import decide
from open_evaluation.cycle_data import CycleData
from open_evaluation.cycle_plan import CyclePlan, ParametersCandidate, Rule
from open_evaluation.cycle_result import CycleResult
from open_evaluation.deviations import find_deviations
from open_evaluation.export_day import export_time
from open_evaluation.group_results import build_group_results
from open_evaluation.information import build_information
from open_evaluation.intervals import Interval
from open_evaluation.lock_record import EngineLock, History, LockRecord
from open_evaluation.play_checks import build_play_checks
from open_evaluation.rows import Comparison, Estimate, build_table
from open_evaluation.window import Stop
from open_evaluation.window_counts import (
    DisputedChains,
    UnconfirmedChains,
    WindowCounts,
    WithheldChains,
)
from score_data import LOCK, RELEASE, STOP, cycle_of, wide_ledger

FEW = 20  # resamples
WINDOW_START = LOCK + timedelta(days=1)
DUE = export_time(STOP, STOP + timedelta(days=4))
STOPPED = Stop(STOP, True, STOP + timedelta(days=2), "e" * 12)
RUN_DATE = DUE.date() + timedelta(days=1)

LOCK_RECORD = LockRecord(
    cycle=1,
    rule="none",
    standard_plan_reason=None,
    commit="4" * 40,
    locked_at=datetime(LOCK.year, LOCK.month, LOCK.day, 9, 30, tzinfo=UTC),
    lock_date=LOCK,
    window_start=WINDOW_START,
    twelve_month_date=date(2028, 3, 12),
    method_sha256="5" * 64,
    plan_sha256="6" * 64,
    cycle_json_sha256="7" * 64,
    release_json_sha256="8" * 64,
    package_sha256="9" * 64,
    locked_release=EngineLock(
        kind="release",
        version=RELEASE.engine_version,
        wheel_sha256=RELEASE.wheel_sha256,
        package_sha256=None,
        installed_files_sha256="2" * 64,
        parameter_set=RELEASE.parameter_set,
        parameter_fingerprint=RELEASE.parameter_fingerprint,
    ),
    candidate=None,
    data_version="a" * 12,
    matches_sha256="a" * 64,
    history=History(6, date(2027, 3, 2), date(2027, 3, 7), "c" * 64),
    rows_after_lock_date=0,
    previous=None,
    late_reason=None,
)
COUNTS = WindowCounts(
    format=1,
    exported_at=DUE,
    matches_sha256="d" * 64,
    withheld_sha256=None,
    window_start=WINDOW_START,
    stopping_date=STOP,
    unconfirmed_window_matches=(
        UnconfirmedChains("pending", "user", False, 31),
        UnconfirmedChains("disputed", "app", True, 32),
    ),
    corrected_window_chains=33,
    disputed_window_chains=(DisputedChains("disputed", 29),),
    withheld_window_chains=(WithheldChains("moderator_voided", 1),),
    expiry_runs=(DUE - timedelta(hours=32, minutes=30), DUE - timedelta(hours=8, minutes=30)),
    overdue_window_matches=0,
)


def result_of(data: CycleData | None = None, **changes: object) -> CycleResult:
    """A locked run of a cycle with no candidate, with everything computed from the data."""
    data = cycle_of(wide_ledger()) if data is None else data
    table = build_table(data, FEW)
    result = CycleResult(
        kind="locked",
        deviation_number=None,
        deviation_reason=None,
        differences=(),
        locked_result_exists=False,
        lock=LOCK_RECORD,
        previous_lock=None,
        changes=(),
        release=RELEASE,
        data=data,
        table=table,
        comparison=None,
        decision=None,
        sections=(),
        missing=(),
        information=build_information(data, table, FEW),
        checks=build_play_checks(data, COUNTS),
        groups=build_group_results(data, FEW),
        submitter_check="nothing-found",
        stopped=STOPPED,
        export_due=DUE,
        deviations=find_deviations(
            lock=LOCK_RECORD,
            counts=COUNTS,
            export_due=DUE,
            missed_mondays=(),
            history_added=0,
            history_removed=0,
            previous_window=None,
            other_runs=(),
        ),
        run_date=RUN_DATE,
    )
    return replace(result, **changes)


def deviation(result: CycleResult, **changes: object) -> CycleResult:
    """The result as a deviation run gives it."""
    fields = {
        "kind": "deviation",
        "deviation_number": 1,
        "deviation_reason": "The locked code failed on the export.",
        "differences": ("The package source is not the locked one",),
        "decision": None,
    } | changes
    return replace(result, **fields)


def with_candidate(
    result: CycleResult,
    rule: Rule = "parameter-set",
    *,
    brier: tuple[float, float, float] = (0.004, 0.001, 0.007),
    log_loss: tuple[float, float, float] = (0.01, -0.002, 0.02),
    caps: str | None = "within",
    reason: str | None = None,
    ships_directly: bool = True,
    still_current: bool = True,
) -> CycleResult:
    """The result with a candidate whose differences are given as estimate, low and high."""
    candidate = ParametersCandidate(
        "parameters", RELEASE.parameter_set, {"k_min": 0.02}, "3" * 16, RELEASE
    )
    plan = CyclePlan(1, rule, candidate, None, False, None, reason)
    data = replace(result.data, plan=plan, candidate=result.data.default)
    differences = {"brier": Interval(*brier), "log_loss": Interval(*log_loss)}
    metrics = result.table.rows[0].metrics
    return replace(
        result,
        data=data,
        comparison=Comparison(
            common=data.scored,
            locked=metrics,
            candidate=metrics,
            differences={
                name: Estimate(len(data.scored), one.estimate, one, one)
                for name, one in differences.items()
            },
            candidate_declined=21,
            locked_declined=22,
        ),
        decision=decide(
            rule=rule,
            brier=differences["brier"],
            log_loss=differences["log_loss"],
            caps=caps if rule == "parameter-set" else None,
            reason=reason,
            ships_directly=ships_directly,
            still_current=still_current,
        ),
    )
