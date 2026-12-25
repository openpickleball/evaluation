# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which exports are due and which stay. Each reason to keep one is here as the only one."""

import json
import os
import shutil
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from conftest import git
from open_evaluation import OpenEvalError, retention
from open_evaluation.cli import main
from open_evaluation.records import DeletedExportError, Export
from open_evaluation.retention import RetentionError, month_limit, read_retention
from retention_repo import (
    AT_FIRST_LOCK,
    AT_SECOND_LOCK,
    EARLY,
    FIRST_LOCK,
    LAST,
    LATER,
    NEWEST,
    REPORTED,
    SCORED,
    SCORING,
    WEEKLY,
    Kept,
    an_export,
    build,
    plan,
)

# The last day on which the report of cycle 1 holds an export.
HELD_UNTIL = REPORTED + timedelta(days=90)
OTHER = an_export(9)


@pytest.fixture(scope="session")
def kept_template(tmp_path_factory: pytest.TempPathFactory) -> Kept:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        return build(tmp_path_factory.mktemp("kept"))


@pytest.fixture
def kept(kept_template: Kept, tmp_path: Path, no_flush: None) -> Kept:
    shutil.copytree(kept_template.folder, tmp_path, dirs_exist_ok=True)
    place = Kept(tmp_path)
    git(place.repo, "remote", "set-url", "origin", str(place.origin))
    return place


def rules(place: Kept, today: date, *keep: str) -> dict[str, str]:
    return {one.data_version: one.rule for one in place.read(today, *keep).due}


def reason(place: Kept, export: Export, today: date = LATER, *keep: str) -> str:
    """Why an export stays, once it does."""
    found = place.read(today, *keep)
    assert export.data_version not in {one.data_version for one in found.due}
    [why] = [one.reason for one in found.kept if one.data_version == export.data_version]
    return why


def is_due(place: Kept, export: Export, today: date = LATER, *keep: str) -> bool:
    return export.data_version in rules(place, today, *keep)


def cycle_two_is_over(place: Kept) -> None:
    """Score and report cycle 2 too, and lock cycle 3 on an export of its own."""
    place.count(2, an_export(20), date(2027, 3, 29), stop=True)
    place.lock(3, an_export(20), date(2027, 3, 29))
    place.count(3, an_export(21), date(2027, 4, 5))
    place.run(2, an_export(22), date(2027, 4, 27))
    place.report(2, REPORTED + timedelta(days=1))


# What is due.


def test_each_export_is_due_by_the_rule_that_holds_it(kept: Kept) -> None:
    found = kept.read(LATER)
    assert rules(kept, LATER) == {
        AT_FIRST_LOCK.data_version: "after-report",
        WEEKLY.data_version: "next-count",
    }
    [first] = [one for one in found.due if one.data_version == AT_FIRST_LOCK.data_version]
    assert first.first_day == FIRST_LOCK
    assert first.deleted_on == LATER
    assert first.matches_sha256 == AT_FIRST_LOCK.matches_sha256
    assert first.files == (
        "locks/cycle-01/history.csv",
        f"exports/{AT_FIRST_LOCK.data_version}/matches.csv",
    )
    assert {one.data_version: one.reason for one in found.kept} == {
        AT_SECOND_LOCK.data_version: "cycle 2 uses it and has no report on main",
        SCORING.data_version: "cycle 2 uses it and has no report on main",
        NEWEST.data_version: "the last count read it",
    }


def test_everything_made_from_a_scored_export_goes_with_it(kept: Kept) -> None:
    cycle_two_is_over(kept)
    [one] = [d for d in kept.read(LATER).due if d.data_version == SCORING.data_version]
    run, export = "scores/cycle-01/run-1", f"exports/{SCORING.data_version}"
    assert one.rule == "after-report"
    assert one.files == (
        f"{run}/predictions-locked.csv",
        f"{run}/published-sets.json",
        f"{run}/submitters.csv",
        f"{export}/window_counts-{SCORING.counts_sha256[:12]}.json",
        f"{export}/matches.csv",
    )
    # exported_at is a day before the run.
    assert one.first_day == SCORED - timedelta(days=1)


def test_a_weekly_export_is_due_on_the_day_of_the_next_count(kept: Kept) -> None:
    day = date(2027, 4, 19)
    assert not is_due(kept, NEWEST, day)
    kept.count(2, OTHER, day)
    assert rules(kept, day) == {
        WEEKLY.data_version: "next-count",
        NEWEST.data_version: "next-count",
    }


# Each reason to keep one, alone.


def test_the_export_of_the_last_count_stays(kept: Kept) -> None:
    assert reason(kept, NEWEST) == "the last count read it"
    kept.count(2, OTHER, date(2027, 3, 29))
    assert rules(kept, LATER)[NEWEST.data_version] == "next-count"
    # The last one of any cycle, and not of each.
    assert not is_due(kept, OTHER)


def test_the_export_of_a_cycle_stays_through_the_90th_day_after_its_report(kept: Kept) -> None:
    assert (
        reason(kept, AT_FIRST_LOCK, HELD_UNTIL)
        == f"cycle 1 uses it, so it stays through {HELD_UNTIL}"
    )
    assert is_due(kept, AT_FIRST_LOCK, HELD_UNTIL + timedelta(days=1))


def test_the_export_of_a_cycle_without_a_report_stays(kept: Kept) -> None:
    kept.publish({"cycles/01/report.md": None}, REPORTED)
    assert reason(kept, AT_FIRST_LOCK) == "cycle 1 uses it and has no report on main"


def test_the_last_report_counts_also_when_it_is_of_a_deviation(kept: Kept) -> None:
    kept.report(1, REPORTED + timedelta(days=100), "deviation-1/report.md")
    last = HELD_UNTIL + timedelta(days=100)
    assert f"through {last}" in reason(kept, AT_FIRST_LOCK, last)
    assert is_due(kept, AT_FIRST_LOCK, last + timedelta(days=1))


def test_a_report_that_came_again_counts_from_its_last_day(kept: Kept) -> None:
    kept.publish({"cycles/01/report.md": None}, REPORTED + timedelta(days=5))
    kept.report(1, REPORTED + timedelta(days=10))
    assert not is_due(kept, AT_FIRST_LOCK, HELD_UNTIL + timedelta(days=10))


def test_a_changed_report_does_not_start_the_days_anew(kept: Kept) -> None:
    kept.publish({"cycles/01/report.md": "Corrected.\n"}, REPORTED + timedelta(days=50))
    assert is_due(kept, AT_FIRST_LOCK, HELD_UNTIL + timedelta(days=1))


def test_the_export_of_a_run_after_the_last_report_stays(kept: Kept) -> None:
    """Its report is still to come."""
    day = HELD_UNTIL + timedelta(days=5)
    kept.run(1, OTHER, day, kind="deviation", reason="Why.", deviation_number=1)
    last = day + timedelta(days=90)
    assert f"through {last}" in reason(kept, OTHER, last)
    assert is_due(kept, OTHER, last + timedelta(days=1))


def test_the_export_of_the_cycle_before_stays_for_the_next_report(kept: Kept) -> None:
    assert reason(kept, SCORING) == "cycle 2 uses it and has no report on main"
    cycle_two_is_over(kept)
    held = REPORTED + timedelta(days=91)
    assert f"cycle 2 uses it, so it stays through {held}" == reason(kept, SCORING, held)
    assert is_due(kept, SCORING, held + timedelta(days=1))


def test_a_count_that_monitor_did_not_handle_holds_its_export(kept: Kept) -> None:
    kept.count(2, OTHER, date(2027, 3, 29), monitored=False)
    kept.count(2, an_export(10), date(2027, 4, 5), monitored=False)
    found = kept.read(LATER)
    waiting = [one for one in found.kept if one.waits]
    assert [one.data_version for one in waiting] == [OTHER.data_version]
    assert waiting[0].reason == "the count of 2027-03-29 of cycle 2 is not monitored yet"
    kept.monitor(2)
    assert is_due(kept, OTHER)


def test_a_count_of_a_cycle_with_a_report_waits_for_nothing(kept: Kept) -> None:
    for path in (kept.store.root / "monitoring/cycle-01").iterdir():
        path.unlink()
    assert is_due(kept, WEEKLY)


def unnamed(place: Kept, day: date = EARLY) -> None:
    place.store.keep_export(OTHER)
    place.written_on(OTHER, day)


def test_a_plan_on_main_holds_the_export_of_its_fitted_value(kept: Kept) -> None:
    unnamed(kept)
    assert rules(kept, LATER)[OTHER.data_version] == "next-count"
    kept.publish({"cycles/03/cycle.json": plan(3, OTHER.data_version)})
    # The checkout can be behind.
    git(kept.repo, "reset", "-q", "--hard", "HEAD~1")
    assert reason(kept, OTHER) == "cycle 3 uses it and has no report on main"


def test_a_plan_that_only_a_lock_tag_has_holds_it_too(kept: Kept) -> None:
    unnamed(kept)
    kept.count(2, an_export(20), date(2027, 3, 29), stop=True)
    kept.lock(3, an_export(20), date(2027, 3, 29), fitted_on=OTHER.data_version)
    kept.publish({"cycles/03/cycle.json": None})
    assert reason(kept, OTHER) == "cycle 3 uses it and has no report on main"


def test_an_export_given_with_keep_stays(kept: Kept) -> None:
    assert reason(kept, WEEKLY, LATER, WEEKLY.data_version) == "--keep names it"
    both = (WEEKLY.data_version, AT_FIRST_LOCK.data_version)
    assert rules(kept, LATER, *both) == {}


def test_the_export_of_an_unfinished_lock_stays(kept: Kept) -> None:
    unnamed(kept)
    kept.pending(3, OTHER, date(2027, 3, 29))
    kept.written_on(OTHER, EARLY)
    assert reason(kept, OTHER) == "an unfinished lock of cycle 3 names it"


def test_an_export_that_nothing_names_stays_until_a_count_after_it(kept: Kept) -> None:
    unnamed(kept, date(2027, 3, 23))
    assert reason(kept, OTHER) == "no record names it, and no count came after it"
    kept.count(2, an_export(20), date(2027, 3, 29))
    assert is_due(kept, OTHER)


# The 18 months, which go before every reason.


@pytest.mark.parametrize(
    ("first", "limit"),
    [
        (date(2027, 3, 1), date(2028, 9, 1)),
        (date(2027, 8, 31), date(2029, 2, 28)),
        (date(2026, 8, 31), date(2028, 2, 29)),
        (date(2027, 6, 30), date(2028, 12, 30)),
        (date(2027, 12, 31), date(2029, 6, 30)),
    ],
)
def test_the_limit_is_the_same_day_18_months_later(first: date, limit: date) -> None:
    assert month_limit(first) == limit


def hold_by_count(place: Kept) -> Export:
    return NEWEST


def hold_by_cycle(place: Kept) -> Export:
    return AT_SECOND_LOCK


def hold_by_unfinished_lock(place: Kept) -> Export:
    place.pending(3, OTHER, LAST)
    return OTHER


def hold_by_monitor(place: Kept) -> Export:
    place.count(2, OTHER, date(2027, 3, 29), monitored=False)
    place.count(2, an_export(10), date(2027, 4, 5), monitored=False)
    return OTHER


def hold_by_plan(place: Kept) -> Export:
    unnamed(place)
    place.publish({"cycles/03/cycle.json": plan(3, OTHER.data_version)})
    return OTHER


@pytest.mark.parametrize(
    "hold", [hold_by_count, hold_by_cycle, hold_by_unfinished_lock, hold_by_monitor, hold_by_plan]
)
def test_no_reason_holds_an_export_past_18_months(
    hold: Callable[[Kept], Export], kept: Kept
) -> None:
    export = hold(kept)
    assert reason(kept, export)
    keep = (export.data_version,)
    assert rules(kept, date(2028, 12, 4), *keep)[export.data_version] == "eighteen-months"


def test_an_export_goes_in_the_last_week_before_its_limit(kept: Kept) -> None:
    limit = month_limit(LAST)
    assert not is_due(kept, NEWEST, limit - timedelta(days=7))
    assert is_due(kept, NEWEST, limit - timedelta(days=6))


def test_the_earliest_record_gives_the_day_of_an_export(kept: Kept) -> None:
    kept.count(2, WEEKLY, date(2027, 3, 29))
    limit = month_limit(EARLY)
    assert not is_due(kept, WEEKLY, limit - timedelta(days=7))
    assert rules(kept, limit - timedelta(days=6))[WEEKLY.data_version] == "eighteen-months"


# What is refused. Nothing changes then.


def refused(place: Kept, match: str | None, *keep: str, today: date = LATER) -> None:
    before = place.state()
    with pytest.raises((OpenEvalError, OSError), match=match):
        place.read(today, *keep)
    arguments = ["--records", str(place.store.root), "--repo", str(place.repo), "--delete"]
    for version in keep:
        arguments += ["--keep", version]
    with pytest.MonkeyPatch.context() as patch:
        fixed = datetime.fromisoformat(f"{today}T12:00:00+00:00")
        real = read_retention
        patch.setattr(
            retention, "read_retention", lambda *a, **given: real(*a, **given, clock=lambda: fixed)
        )
        assert main(["delete-exports", *arguments]) == 2
    assert place.state() == before


def away(place: Kept, name: str) -> None:
    (place.store.root / name).rename(place.folder / "away")


@pytest.mark.parametrize(
    ("name", "match"),
    [
        ("exports", "exports cannot be read.*Is its disk there"),
        ("locks", "has none. Is its disk there"),
        ("counts", "no count of cycle 1.*Is its disk there"),
        ("counts/cycle-01", "no count of cycle 1.*Is its disk there"),
        ("scores", "no score run of cycle 1.*Is its disk there"),
        ("locks/cycle-02", "origin has a lock of cycle 2"),
    ],
)
def test_records_of_which_a_part_is_away_are_refused(name: str, match: str, kept: Kept) -> None:
    away(kept, name)
    refused(kept, match)


def test_an_empty_folder_of_exports_is_refused(kept: Kept) -> None:
    away(kept, "exports")
    (kept.store.root / "exports").mkdir()
    refused(kept, "Is its disk there")


def test_a_link_for_the_exports_is_refused_with_what_to_do(kept: Kept) -> None:
    away(kept, "exports")
    (kept.store.root / "exports").symlink_to(kept.folder / "away")
    refused(kept, "is a link.*ordinary folder inside the records folder")


@pytest.mark.parametrize("name", ["locks/cycle-01/history.csv", "exports/{}/matches.csv"])
def test_a_file_behind_a_link_is_refused(name: str, kept: Kept) -> None:
    path = kept.store.root / name.format(AT_FIRST_LOCK.data_version)
    path.rename(kept.folder / "away")
    path.symlink_to(kept.folder / "away")
    refused(kept, "link")


@pytest.mark.parametrize(
    "name",
    [
        "locks/cycle-01/lock.json",
        f"counts/cycle-02/{LAST}.json",
        "scores/cycle-01/run-1/run.json",
    ],
)
def test_a_record_that_cannot_be_read_is_refused(name: str, kept: Kept) -> None:
    (kept.store.root / name).write_bytes(b"{}")
    refused(kept, None)


def test_a_plan_that_cannot_be_read_is_refused(kept: Kept) -> None:
    kept.publish({"cycles/03/cycle.json": "{}"})
    refused(kept, None)


def test_a_kept_file_that_is_not_the_recorded_one_is_refused(kept: Kept) -> None:
    path = kept.store.export_folder(AT_FIRST_LOCK.data_version) / "matches.csv"
    path.write_bytes(b"other")
    refused(kept, "is not the file that the record names")


def test_an_origin_that_cannot_be_reached_is_refused(kept: Kept) -> None:
    kept.origin.rename(kept.folder / "gone.git")
    before = kept.state_of_records()
    with pytest.raises(OpenEvalError):
        kept.read(LATER)
    assert kept.state_of_records() == before


def test_an_origin_without_a_main_is_refused(kept: Kept) -> None:
    git(kept.origin, "update-ref", "-d", "refs/heads/main")
    refused(kept, "no branch main")


def test_a_lock_tag_that_the_checkout_does_not_have_is_refused(kept: Kept) -> None:
    git(kept.repo, "tag", "-d", "cycle-02-lock")
    refused(kept, "does not have cycle-02-lock.*git fetch --tags")
    git(kept.repo, "tag", "cycle-02-lock", "cycle-01-lock")
    refused(kept, "does not have cycle-02-lock")


def test_a_lock_that_origin_does_not_have_is_refused(kept: Kept) -> None:
    git(kept.origin, "tag", "-d", "cycle-02-lock")
    refused(kept, "origin has no tag of it")


def test_a_lock_that_stopped_after_its_push_is_no_reason_to_refuse(kept: Kept) -> None:
    commit = git(kept.repo, "rev-parse", "cycle-02-lock").strip()
    locks = kept.store.root / "locks"
    shutil.rmtree(kept.store.root / "counts/cycle-02")
    shutil.rmtree(kept.store.root / "monitoring/cycle-02")
    (locks / "cycle-02").rename(locks / f"cycle-02.pending-{commit}")
    assert reason(kept, AT_SECOND_LOCK) == "an unfinished lock of cycle 2 names it"


def test_a_shallow_checkout_is_refused(kept: Kept) -> None:
    """Its first commit seems to bring every file, so a report would look newer than it is."""
    shutil.rmtree(kept.repo)
    git(kept.folder, "clone", "-q", "--depth", "1", f"file://{kept.origin}", "repo")
    git(kept.repo, "fetch", "-q", "--depth", "1", "--tags")
    refused(kept, "shallow")


def test_an_export_to_keep_that_is_not_there_is_refused(kept: Kept) -> None:
    refused(kept, "--keep 0123456789ab", "0123456789ab")


def test_a_record_of_a_later_day_than_the_clock_is_refused(kept: Kept) -> None:
    refused(kept, "this clock says", today=LAST)


def test_a_clock_without_a_zone_is_refused(kept: Kept) -> None:
    with pytest.raises(RetentionError, match="time zone"):
        read_retention(kept.store.root, kept.repo, clock=lambda: datetime(2027, 9, 6))


# The command.


@pytest.fixture
def command(
    kept: Kept, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Callable[..., tuple[int, list[str], str]]:
    fixed = datetime.fromisoformat(f"{LATER}T12:00:00+00:00")
    real = read_retention
    monkeypatch.setattr(
        retention, "read_retention", lambda *a, **given: real(*a, **given, clock=lambda: fixed)
    )

    def run(*more: str) -> tuple[int, list[str], str]:
        folders = ["--records", str(kept.store.root), "--repo", str(kept.repo)]
        code = main(["delete-exports", *folders, *more])
        shown = capsys.readouterr()
        return code, shown.out.splitlines(), shown.err

    return run


def test_without_delete_the_command_only_lists(kept: Kept, command: Callable) -> None:
    before = kept.state()
    code, lines, error = command()
    assert (code, error) == (0, "")
    assert kept.state() == before
    first, weekly = AT_FIRST_LOCK.data_version, WEEKLY.data_version
    due = [line for line in lines if line.startswith("due: ")]
    assert set(due) == {
        f"due: export {first} of {FIRST_LOCK}: an export goes 90 days after the last report of "
        "its cycle, or after the cycle was declared ended",
        f"due: export {weekly} of {EARLY}: a weekly export goes at the next weekly count",
    }
    assert "- locks/cycle-01/history.csv" in lines
    assert f"kept: export {NEWEST.data_version}: the last count read it" in lines
    assert any("encrypted backup" in line and first in line and weekly in line for line in lines)
    assert lines[-1].startswith("Nothing was deleted.")


def test_with_delete_what_is_due_goes_and_nothing_else(kept: Kept, command: Callable) -> None:
    listed = {name for one in kept.read(LATER).due for name in one.files}
    before, *refs = kept.state()
    code, lines, error = command("--delete")
    assert (code, error) == (0, "")
    after, *refs_after = kept.state()
    assert refs_after == refs
    assert before.keys() - after.keys() == listed
    assert len(after.keys() - before.keys()) == 2
    assert all(name.startswith("deletions/") for name in after.keys() - before.keys())
    assert {name: after[name] for name in before.keys() & after.keys()} == {
        name: data for name, data in before.items() if name not in listed
    }
    assert sum(line.startswith("deleted: ") for line in lines) == 2
    assert not any("Nothing was deleted" in line for line in lines)
    with pytest.raises(DeletedExportError, match="on 2027-09-06.*90 days"):
        kept.store.kept_export(AT_FIRST_LOCK.data_version, AT_FIRST_LOCK.matches_sha256)
    # A second one finds nothing.
    assert "no export is due" in command("--delete")[1]


def test_what_waits_for_monitor_is_named_and_the_rest_goes(kept: Kept, command: Callable) -> None:
    kept.count(2, OTHER, date(2027, 3, 29), monitored=False)
    kept.count(2, an_export(10), date(2027, 4, 5), monitored=False)
    code, lines, error = command("--delete")
    assert code == 2
    assert OTHER.data_version in error and "open-eval monitor" in error
    versions = kept.store.exports()
    assert OTHER.data_version in versions
    assert WEEKLY.data_version not in versions


def test_a_deletion_that_stopped_is_finished_by_the_next(
    kept: Kept, command: Callable, monkeypatch: pytest.MonkeyPatch
) -> None:
    cycle_two_is_over(kept)
    # Else the day on which the test runs would be that of a new reading.
    kept.written_on(SCORING, SCORED)
    due = [one for one in kept.read(LATER).due if one.data_version == SCORING.data_version]
    real = Path.unlink

    def stop(path: Path, missing_ok: bool = False) -> None:
        real(path, missing_ok)
        if path.name.startswith("window_counts-"):
            raise KeyboardInterrupt

    with monkeypatch.context() as patch, pytest.raises(KeyboardInterrupt):
        patch.setattr(Path, "unlink", stop)
        kept.store.delete_export(due[0])
    assert kept.store.exports()[SCORING.data_version] == {"matches.csv"}
    # Its day came from the counts, which are gone.
    [again] = [one for one in kept.read(LATER).due if one.data_version == SCORING.data_version]
    assert again.first_day == due[0].first_day
    assert command("--delete")[0] == 0
    assert SCORING.data_version not in kept.store.exports()


def test_what_was_made_from_an_export_that_went_by_hand_goes_too(kept: Kept) -> None:
    shutil.rmtree(kept.store.export_folder(AT_FIRST_LOCK.data_version))
    [one] = [d for d in kept.read(LATER).due if d.data_version == AT_FIRST_LOCK.data_version]
    assert one.files == ("locks/cycle-01/history.csv",)


def test_an_export_that_was_read_again_is_judged_by_its_files(
    kept: Kept, command: Callable
) -> None:
    assert command("--delete")[0] == 0
    kept.count(2, WEEKLY, date(2027, 3, 29))
    assert reason(kept, WEEKLY) == "the last count read it"
    assert kept.store.kept_export(WEEKLY.data_version, WEEKLY.matches_sha256) == WEEKLY


def test_an_old_file_of_counts_that_cannot_be_read_does_not_stop_it(kept: Kept) -> None:
    [counts] = kept.store.export_folder(SCORING.data_version).glob("window_counts-*")
    counts.write_text(json.dumps({"format": 9}))
    os.utime(counts)
    assert reason(kept, SCORING)
