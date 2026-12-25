# SPDX-License-Identifier: AGPL-3.0-or-later
"""Show that a published engine release repeats the predictions of an evidence candidate.

METHOD.md section 9, "Evidence for an engine change": such a release can ship by a
pull request, without a new cycle.
"""

import argparse
import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import NoReturn

from open_engine import Config, ledger_order

from . import OpenEvalError
from .clock import Clock, utc_now
from .commits import CheckoutError, check_addresses, check_clean, fetch, remote_refs
from .ended import late_cycles, read_ended
from .engine_run import CANDIDATE_PREDICTIONS, Prediction, by_id, parse_predictions
from .lock import cycle_number
from .output import say
from .paths import checkout_top, git
from .predict import predict
from .publish import write_public_texts
from .records import open_records
from .release import Release, same_release
from .releases import (
    ScoredCycle,
    current_release,
    is_final,
    read_score_records,
    unmerged_ships,
)
from .retention import DAYS_AFTER_REPORT, last_report
from .score import find_public_run
from .score_export import ScoringExport, parse_export
from .score_sources import MAIN, CycleNames, read_locks, read_running
from .typed_json import JsonError, encode, load, read

ENGINE_RELEASE_FILE = "engine-release.json"
FORMAT = 1
TOLERANCE = 1e-12
_LATER = "Test the new release as the candidate of a later cycle"


class EngineReleaseError(OpenEvalError):
    """The release cannot ship this way, or the check of it cannot be made here."""


class ParityError(OpenEvalError):
    """The release does not repeat the candidate's predictions."""

    exit_code = 1


@dataclass(frozen=True)
class EngineReleaseRecord:
    """The public engine-release.json of a check that passed.

    score_commit is the commit of the cycle's score tag, and matches the number that
    both sides predicted.
    """

    format: int
    cycle: int
    release: Release
    score_commit: str
    data_version: str
    matches: int
    largest_difference: float


def parse_engine_release(data: bytes, cycle: int) -> EngineReleaseRecord:
    """The record in the engine-release.json of this cycle, once it shows a pass."""
    try:
        found = load(data)
        # Another format has other fields, so it is named before they are looked at.
        if found.get("format", FORMAT) != FORMAT:
            _refuse(f"format must be {FORMAT}")
        record = read(EngineReleaseRecord, found)
    except JsonError as error:
        raise EngineReleaseError(str(error)) from None
    if record.cycle != cycle:
        _refuse(f"cycle must be {cycle}, the number of its folder")
    if record.matches < 1:
        _refuse("matches must be 1 or more")
    if not 0 <= record.largest_difference <= TOLERANCE:
        _refuse(f"largest_difference must be from 0 to {TOLERANCE}")
    return record


def _refuse(problem: str) -> NoReturn:
    raise EngineReleaseError(problem)


def check_can_follow(release: Release, scored: ScoredCycle, current: Release) -> None:
    """Raise EngineReleaseError unless the release can still ship on this cycle's evidence.

    current is the release that main has.
    """
    record = scored.record
    if record.outcome != "evidence":
        _refuse(
            f"the outcome of cycle {record.cycle} is {record.outcome}. Only a candidate whose "
            "outcome is evidence can ship by an engine-release pull request"
        )
    if not same_release(record.locked_release, current):
        _refuse(
            f"the locked release of cycle {record.cycle} is no longer the current release. Test "
            "the new release as the candidate of a later cycle"
        )
    if same_release(release, record.locked_release):
        _refuse("the release is the one that the candidate was tested against")
    if not is_final(release.engine_version):
        _refuse("the release does not have a final version number, so it is not a published one")


@dataclass(frozen=True)
class Comparison:
    """How two sets of predictions of the same window compare.

    matches is the number that both sides predicted, differing those of them that are
    not within TOLERANCE, and unshared the matches that only one side predicted.
    """

    matches: int
    differing: int
    unshared: int
    largest_difference: float


def compare(first: Mapping[str, Prediction], second: Mapping[str, Prediction]) -> Comparison:
    both = first.keys() & second.keys()
    differences = [
        max(
            abs(first[one].expected - second[one].expected),
            abs(first[one].win_probability - second[one].win_probability),
        )
        for one in both
    ]
    return Comparison(
        matches=len(both),
        differing=sum(difference > TOLERANCE for difference in differences),
        unshared=len(first.keys() ^ second.keys()),
        largest_difference=max(differences, default=0.0),
    )


def check_engine_release(
    repo: Path, records: Path, cycle: int, clock: Clock = utc_now
) -> EngineReleaseRecord:
    """Write the cycle's engine-release.json if the release of this checkout may ship on it.

    That is when the installed engine, which must be that release, predicts the window of
    the cycle as the candidate did. Otherwise nothing is written. No such check
    is made later than 90 days after the last report on main, although the export can be
    held for longer.
    """
    today = _utc_day(clock())
    store = open_records(records)
    top = checkout_top(repo)
    _check_checkout(top)
    names = CycleNames(cycle)
    refs = remote_refs(top, MAIN, "refs/tags/cycle-*")
    scored, current = _read_origin(top, refs, cycle)
    running = read_running(top, git(top, "rev-parse", "HEAD").decode().strip())
    release = running.engine.release
    check_can_follow(release, scored, current)
    name = f"{names.folder}/{ENGINE_RELEASE_FILE}"
    if (top / name).exists():
        _refuse(f"{name} is there already. Delete it in a commit, then run this again")

    found = find_public_run(top, store, names, scored.commit)
    if found is None:
        _refuse(f"{store.root} does not have the run that gave the result of cycle {cycle}")
    number, run = found
    if run.matches_sha256 != scored.record.matches_sha256:
        _refuse(f"run {number} of cycle {cycle} names another export than its public result does")
    _check_in_time(last_report(top, refs[MAIN], cycle), cycle, today)
    if (gone := store.deleted(run.data_version)) is not None:
        _refuse(f"{gone}. {_LATER}")
    predictions = store.run_file(cycle, number, CANDIDATE_PREDICTIONS)
    # Before anything is read from it, because a message about a row could repeat a code.
    if hashlib.sha256(predictions).hexdigest() != scored.record.candidate_predictions_sha256:
        _refuse(
            f"{CANDIDATE_PREDICTIONS} of run {number} changed after the run: these are "
            f"not the predictions that the public result names for cycle {cycle}"
        )
    candidate = parse_predictions(predictions)
    export = parse_export(run.kept_export(store))
    late = late_cycles(read_ended(top, refs[MAIN], refs, store))
    locks = read_locks(top, refs, store, cycle, late)
    window_start, stop = locks.lock.window_start, locks.stopped.played_on

    result = compare(candidate, _predict_window(export, release, window_start, stop))
    if result.differing or result.unshared:
        raise ParityError(
            f"the release does not repeat the candidate of cycle {cycle}: "
            f"{result.differing + result.unshared} of the {result.matches + result.unshared} "
            f"matches differ, of which only one side predicted {result.unshared}. The largest "
            f"difference is {result.largest_difference}, and {TOLERANCE} is allowed. Nothing was "
            "written. Test this release as the candidate of a later cycle"
        )
    record = EngineReleaseRecord(
        format=FORMAT,
        cycle=cycle,
        release=release,
        score_commit=scored.commit,
        data_version=scored.record.data_version,
        matches=result.matches,
        largest_difference=result.largest_difference,
    )
    data = encode(record)
    # CI reads the file the same way. A comparison of no match shows nothing.
    parse_engine_release(data, cycle)
    write_public_texts(top, {name: data.decode()}, codes=export.codes, hashes=running.hashes)
    return record


def _utc_day(now: datetime) -> date:
    if now.utcoffset() is None:
        _refuse("the clock gives no time zone")
    return now.astimezone(UTC).date()


def _check_in_time(reported: date | None, cycle: int, today: date) -> None:
    """Refuse a check after the days of METHOD.md section 9. They start with the last report.

    A run after that report changes nothing here, although its export is held for longer.
    """
    if reported is None or today <= reported + timedelta(days=DAYS_AFTER_REPORT):
        return
    _refuse(
        f"the last report of cycle {cycle} came onto main on {reported}, and the check is made "
        f"within {DAYS_AFTER_REPORT} days of it. {_LATER}"
    )


def _check_checkout(top: Path) -> None:
    try:
        check_clean(top)
        check_addresses(top)
    except CheckoutError as error:
        raise EngineReleaseError(str(error)) from None


def _read_origin(top: Path, refs: Mapping[str, str], cycle: int) -> tuple[ScoredCycle, Release]:
    """The public score of the cycle and the current release, once no ship waits for its pin."""
    if MAIN not in refs:
        _refuse("the remote origin has no branch main")
    fetch(top, MAIN)
    scored = read_score_records(top, refs)
    if cycle not in scored:
        _refuse(f"cycle {cycle} has no result on origin")
    waiting = unmerged_ships(top, refs[MAIN], scored)
    if waiting:
        _refuse(
            f"the ship that cycle {waiting[0]} decided is not merged, and no engine release can "
            "come before it"
        )
    return scored[cycle], current_release(top, refs[MAIN])


def _predict_window(
    export: ScoringExport, release: Release, window_start: date, stop: date
) -> dict[str, Prediction]:
    """What the installed engine predicts, as a score run has its candidate predict."""
    ledger = sorted(
        (one.match for one in export.records if one.match.played_on <= stop), key=ledger_order
    )
    return by_id(predict(ledger, Config.published(release.parameter_set), window_start))


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    parser = commands.add_parser(
        "check-engine-release",
        help="check that a new engine release repeats the candidate of a cycle, so that it can "
        "ship without a new cycle",
    )
    parser.add_argument(
        "--repo",
        type=Path,
        required=True,
        help="a clean checkout of the pull request that moves the pin and release.json",
    )
    parser.add_argument("--records", type=Path, required=True, help="the private records folder")
    parser.add_argument(
        "--cycle", type=cycle_number, required=True, help="the cycle that tested the candidate"
    )
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> int:
    record = check_engine_release(args.repo, args.records, args.cycle)
    say(
        f"Engine {record.release.engine_version} repeats the candidate of cycle {record.cycle} on "
        f"{record.matches} matches."
    )
    say(f"largest difference: {record.largest_difference}")
    folder = CycleNames(record.cycle).folder
    say(f"The record is in {folder}/{ENGINE_RELEASE_FILE}. Commit it in this pull request.")
    say(
        f"The report of cycle {record.cycle} has to be on main before, or in the same pull request."
    )
    return 0
