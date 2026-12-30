# SPDX-License-Identifier: AGPL-3.0-or-later
"""open-eval exports: which exports are kept, and which records still name them."""

import json
import os
from collections.abc import Callable
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from conftest import csv_bytes, git, match_row
from lock_repo import at
from open_evaluation.cli import main
from open_evaluation.count import CountRun, GroupCounts
from open_evaluation.cycle_plan import CyclePlanError, standard_plan
from open_evaluation.held_exports import Held, read_held
from open_evaluation.paths import PrivatePathError
from open_evaluation.records import Export, Records, RecordsError
from open_evaluation.run_record import RunRecord
from open_evaluation.typed_json import encode
from score_repo import ScorePlace
from test_cycle_plan import PARAMETERS
from test_lock_record import FIRST as LOCK
from test_run_record import RUN

FIT, WEEKLY, SCORING = (Export(csv_bytes(match_row(number))) for number in (1, 2, 3))
FINAL = replace(SCORING, counts=b"{}\n")
MONDAY = date(2027, 3, 8)
type Out = Callable[..., tuple[int, list[str]]]


@pytest.fixture
def records(tmp_path: Path) -> Records:
    folder = tmp_path / "records"
    folder.mkdir()
    return Records(folder)


@pytest.fixture
def out(records: Records, capsys: pytest.CaptureFixture[str]) -> Out:
    def run(*options: str) -> tuple[int, list[str]]:
        code = main(["exports", "--records", str(records.root), *options])
        return code, capsys.readouterr().out.splitlines()

    return run


def hashes(export: Export) -> dict[str, str | None]:
    names = ("data_version", "matches_sha256")
    return {name: getattr(export, name) for name in names}


def add_count(records: Records, export: Export, day: date = MONDAY, cycle: int = 1) -> None:
    run = CountRun(
        cycle=cycle,
        run_at=at(day, hour=8),
        **hashes(export),
        rows_after_run_date=0,
        eligible_in_window=400,
        eligible_by_group=GroupCounts(400, 0, 0, 0),
        missed_mondays=(),
        stop=None,
    )
    records.write_count(cycle, day, encode(run))


def add_lock(records: Records, export: Export, cycle: int = 1) -> None:
    lock = replace(LOCK, cycle=cycle, **hashes(export))
    records.write_pending(cycle, "4" * 40, encode(lock), b"history")


def add_run(records: Records, export: Export, **changes: object) -> None:
    run: RunRecord = replace(RUN, **hashes(export), counts_sha256=export.counts_sha256, **changes)
    records.add_run(1, encode(run))


def tag_plan(repo: Path, cycle: int, fitted_on: str | None) -> None:
    """A lock tag whose plan has a candidate with a value that was fitted on this export."""
    fitted = {"name": "k_min", "value": 0.05, "data_version": fitted_on, "cutoff": "2027-02-22"}
    plan = {
        "cycle": cycle,
        "rule": "parameter-set",
        "candidate": PARAMETERS,
        "fitted_value": fitted,
        "standard_plan": False,
        "standard_plan_reason": None,
        "reason": None,
    }
    text = json.dumps(plan) if fitted_on else standard_plan(cycle, "no_plan_merged")[1]
    path = repo / f"cycles/{cycle:02d}/cycle.json"
    path.parent.mkdir(parents=True)
    path.write_text(text)
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "Lock")
    git(repo, "tag", f"cycle-{cycle:02d}-lock")


def test_every_record_that_names_an_export_is_listed(records: Records) -> None:
    for export in (FIT, WEEKLY, FINAL):
        records.keep_export(export)
    add_lock(records, WEEKLY)
    records.finish(1, "4" * 40)
    add_lock(records, WEEKLY, cycle=2)
    add_count(records, WEEKLY)
    add_count(records, WEEKLY, date(2027, 3, 15), cycle=2)
    add_run(records, FINAL)
    add_run(records, FINAL, kind="locked")
    held = read_held(records)
    assert held == Held(
        exports={
            FIT.data_version: (),
            WEEKLY.data_version: (
                "the count of cycle 1 on 2027-03-08",
                "the lock of cycle 1",
                "the count of cycle 2 on 2027-03-15",
                "an unfinished lock of cycle 2",
            ),
            FINAL.data_version: (
                "run 1 of cycle 1 (submitters), 2027-04-13",
                "run 2 of cycle 1 (locked), 2027-04-13",
            ),
        },
        missing=(),
    )
    assert list(held.exports) == sorted(held.exports)


def test_every_unfinished_lock_counts(records: Records) -> None:
    for commit, export in (("4" * 40, FIT), ("5" * 40, WEEKLY)):
        records.keep_export(export)
        lock = replace(LOCK, **hashes(export))
        records.write_pending(1, commit, encode(lock), b"history")
    # A lock that stopped before its record was written names no export.
    (records.root / f"locks/cycle-01.pending-{'6' * 40}").mkdir()
    held = read_held(records)
    assert set(held.exports.values()) == {("an unfinished lock of cycle 1",)}
    assert held.missing == ()


def test_a_named_export_that_is_gone_is_missing(records: Records) -> None:
    # Without any export, the disk of the folder could be away.
    records.keep_export(FIT)
    add_count(records, WEEKLY)
    assert read_held(records).missing == (
        f"export {WEEKLY.data_version} is named by the count of cycle 1 on 2027-03-08, and it is "
        "not here",
    )


def test_an_export_without_one_of_its_files_is_not_whole(records: Records) -> None:
    records.keep_export(FINAL)
    add_run(records, FINAL)
    folder = records.root / "exports" / FINAL.data_version
    for pattern in ("window_counts-*.json", "matches.csv"):
        [path] = folder.glob(pattern)
        data = path.read_bytes()
        path.unlink()
        [problem] = read_held(records).missing
        assert path.name in problem and "run 1 of cycle 1" in problem
        path.write_bytes(data)
    assert read_held(records).missing == ()


def test_the_export_of_a_fitted_value_comes_from_the_lock_tags(
    records: Records, repo: Path
) -> None:
    records.keep_export(FIT)
    tag_plan(repo, 1, None)
    tag_plan(repo, 2, FIT.data_version)
    tag_plan(repo, 3, "0" * 12)
    held = read_held(records, repo)
    assert held.exports == {FIT.data_version: ("the fitted value in the plan of cycle 2",)}
    assert held.missing == (
        f"export {'0' * 12} is named by the fitted value in the plan of cycle 3, and it is not "
        "here",
    )
    # A plan that no tag holds is not locked.
    git(repo, "tag", "-d", "cycle-03-lock")
    assert read_held(records, repo).missing == ()


def test_a_lock_whose_tag_is_not_in_the_checkout_is_named(records: Records, repo: Path) -> None:
    git(repo, "commit", "-q", "--allow-empty", "-m", "Start")
    records.keep_export(WEEKLY)
    add_lock(records, WEEKLY)
    records.finish(1, "4" * 40)
    assert read_held(records, repo).unread == (1,)
    assert read_held(records).unread == ()


def test_a_plan_that_cannot_be_read_is_an_error(records: Records, repo: Path) -> None:
    tag_plan(repo, 1, "not a version")
    with pytest.raises(CyclePlanError):
        read_held(records, repo)


def test_the_command_prints_the_list_and_deletes_nothing(records: Records, out: Out) -> None:
    records.keep_export(FIT)
    records.keep_export(WEEKLY)
    add_count(records, WEEKLY)
    add_count(records, FINAL, date(2027, 3, 15))
    before = {path: path.stat().st_mtime_ns for path in records.root.rglob("*")}
    code, lines = out()
    assert code == 0
    shown = "\n".join(lines)
    assert f"export {WEEKLY.data_version}:\n- the count of cycle 1 on 2027-03-08" in shown
    assert f"export {FIT.data_version}:\n- no record here names it" in shown
    assert f"missing: export {FINAL.data_version} is named by" in shown
    assert "does not say which export can be deleted" in lines[-1]
    # Without the repository, a plan could still name one.
    assert "No plan was read" in shown and "--repo" in shown
    assert {path: path.stat().st_mtime_ns for path in records.root.rglob("*")} == before


def test_the_command_names_the_plans_that_it_could_not_read(
    records: Records, repo: Path, out: Out
) -> None:
    tag_plan(repo, 2, FIT.data_version)
    records.keep_export(WEEKLY)
    add_lock(records, WEEKLY)
    records.finish(1, "4" * 40)
    code, lines = out("--repo", str(repo))
    assert code == 0
    shown = "\n".join(lines)
    assert "No plan was read" not in shown
    assert f"missing: export {FIT.data_version} is named by the fitted value" in shown
    assert "no tag cycle-01-lock" in shown and "git fetch --tags" in shown


def test_no_records_folder_is_an_error_and_not_an_empty_list(tmp_path: Path) -> None:
    assert main(["exports", "--records", str(tmp_path / "gone")]) == 2
    with pytest.raises(RecordsError, match="is not a folder"):
        read_held(Records(tmp_path / "gone"))


def test_records_in_a_checkout_are_refused(repo: Path) -> None:
    (repo / "records").mkdir()
    assert main(["exports", "--records", str(repo / "records")]) == 2


def test_a_folder_of_the_exports_that_leads_into_a_checkout_is_refused(
    records: Records, repo: Path
) -> None:
    os.symlink(repo, records.root / "exports")
    with pytest.raises(PrivatePathError):
        read_held(records)


def test_the_records_of_two_real_locks_are_read(scoring_template: ScorePlace) -> None:
    held = read_held(Records(scoring_template.records), scoring_template.repo)
    assert (held.missing, held.unread) == ((), ())
    named = [name for names in held.exports.values() for name in names]
    assert sorted(named) == [
        "the count of cycle 1 on 2027-03-15",
        "the lock of cycle 1",
        "the lock of cycle 2",
    ]
