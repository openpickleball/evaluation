# SPDX-License-Identifier: AGPL-3.0-or-later
"""How long an export stays when its cycle has no result, or ended without one."""

from dataclasses import replace
from datetime import date, timedelta

import pytest

from conftest import git
from cycle_ends import ended
from open_evaluation.retention import RetentionError, month_limit
from open_evaluation.window import Stop
from retention_repo import (
    AT_FIRST_LOCK,
    AT_SECOND_LOCK,
    FIRST_LOCK,
    NEWEST,
    REPORTED,
    SCORED,
    SCORING,
    Kept,
    an_export,
    run_command,
)
from test_retention import is_due, kept, kept_template, reason

__all__ = ["kept", "kept_template"]  # fixtures

LONG_AFTER = date(2028, 4, 3)
DECLARED = date(2027, 12, 6)
REASON = "It cannot finish."
SCORE_TAG = "cycle-01-score"


def take_the_result_away(place: Kept) -> None:
    """Leave cycle 1 with a locked run that failed, and with no report."""
    place.publish({"cycles/01/report.md": None}, REPORTED)
    if git(place.origin, "tag", "--list", SCORE_TAG):
        git(place.repo, "push", "-q", "origin", f":refs/tags/{SCORE_TAG}")


def stop_the_run_before_its_report(place: Kept) -> None:
    (place.store.run_folder(1, 1) / "report/report.md").unlink()


def finish_the_run(place: Kept) -> None:
    (place.store.run_folder(1, 1) / "failure.txt").unlink()


# Until the result, or a declaration.


def test_without_a_result_nothing_goes(kept: Kept) -> None:
    take_the_result_away(kept)
    assert "cycle 1 uses it and has no report on main" in reason(kept, AT_FIRST_LOCK, LONG_AFTER)


def test_the_report_of_a_deviation_alone_starts_no_days(kept: Kept) -> None:
    take_the_result_away(kept)
    kept.report(1, REPORTED, "deviation-1/report.md")
    why = reason(kept, AT_FIRST_LOCK, LONG_AFTER)
    assert "cycle 1 uses it and has no report of its result on main" in why
    assert "no report of its result" in reason(kept, SCORING, LONG_AFTER)


def test_a_result_whose_report_is_not_on_main_starts_no_days(kept: Kept) -> None:
    kept.publish({"cycles/01/report.md": None}, REPORTED)
    assert git(kept.origin, "tag", "--list", SCORE_TAG)
    kept.report(1, REPORTED, "deviation-1/report.md")
    assert "no report of its result" in reason(kept, AT_FIRST_LOCK, LONG_AFTER)


def test_a_report_without_a_result_on_origin_starts_no_days(kept: Kept) -> None:
    """Only the tag shows that there is a result. A file alone can be a mistake."""
    take_the_result_away(kept)
    kept.publish({"cycles/01/report.md": "Written by hand.\n"}, REPORTED)
    assert "no report of its result" in reason(kept, AT_FIRST_LOCK, LONG_AFTER)


def test_the_days_start_with_the_declaration(kept: Kept) -> None:
    take_the_result_away(kept)
    stop_the_run_before_its_report(kept)
    kept.report(1, REPORTED, "deviation-1/report.md")
    kept.publish(ended(1, REASON), DECLARED)
    last = DECLARED + timedelta(days=90)
    assert f"stays through {last}" in reason(kept, AT_FIRST_LOCK, last)
    assert is_due(kept, AT_FIRST_LOCK, last + timedelta(days=1))


def test_a_report_after_the_declaration_starts_them_again(kept: Kept) -> None:
    take_the_result_away(kept)
    stop_the_run_before_its_report(kept)
    kept.publish(ended(1, REASON), DECLARED)
    later = DECLARED + timedelta(days=30)
    kept.report(1, later, "deviation-1/report.md")
    last = later + timedelta(days=90)
    assert f"stays through {last}" in reason(kept, AT_FIRST_LOCK, last)
    assert is_due(kept, AT_FIRST_LOCK, last + timedelta(days=1))


def test_a_run_after_the_declaration_starts_them_again(kept: Kept) -> None:
    take_the_result_away(kept)
    stop_the_run_before_its_report(kept)
    kept.publish(ended(1, REASON), DECLARED)
    later = DECLARED + timedelta(days=30)
    kept.run(1, SCORING, later, kind="deviation", reason="Try.", deviation_number=1)
    last = later + timedelta(days=90)
    # The next cycle has its declaration too, so only cycle 1 holds the export.
    kept.publish(ended(2, REASON), DECLARED)
    assert f"cycle 1 uses it, so it stays through {last}" in reason(kept, SCORING, last)
    assert is_due(kept, SCORING, last + timedelta(days=1))


def test_a_declaration_beside_a_finished_run_starts_no_days(kept: Kept) -> None:
    take_the_result_away(kept)
    finish_the_run(kept)
    kept.publish(ended(1, REASON), DECLARED)
    assert "no report" in reason(kept, AT_FIRST_LOCK, DECLARED + timedelta(days=91))


def test_a_declaration_of_a_late_lock_beside_a_finished_run_starts_none_either(
    kept: Kept,
) -> None:
    take_the_result_away(kept)
    finish_the_run(kept)
    kept.publish(ended(1), DECLARED)
    assert "no report" in reason(kept, AT_FIRST_LOCK, DECLARED + timedelta(days=91))


def test_a_declaration_beside_a_result_changes_nothing(kept: Kept) -> None:
    kept.publish(ended(1, REASON), DECLARED)
    assert is_due(kept, AT_FIRST_LOCK, REPORTED + timedelta(days=91))


@pytest.mark.parametrize("declared", [False, True])
def test_18_months_end_every_wait(declared: bool, kept: Kept) -> None:
    take_the_result_away(kept)
    limit = month_limit(FIRST_LOCK)
    if declared:
        kept.publish(ended(1, REASON), limit - timedelta(days=30))
    assert not is_due(kept, AT_FIRST_LOCK, limit - timedelta(days=8))
    assert is_due(kept, AT_FIRST_LOCK, limit)


def test_the_command_deletes_nothing_of_a_cycle_that_can_get_its_result(
    kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    take_the_result_away(kept)
    kept.report(1, REPORTED, "deviation-1/report.md")
    capsys.readouterr()
    assert run_command(kept, LONG_AFTER, "--delete") == 0
    out = capsys.readouterr().out
    left = kept.store.exports().keys()
    assert {AT_FIRST_LOCK.data_version, SCORING.data_version} <= left
    assert "warning" not in out


def test_a_wrong_declaration_on_main_stops_the_command(
    kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    take_the_result_away(kept)
    kept.publish(ended(1, "Locked  late"), DECLARED)
    before = kept.state()
    capsys.readouterr()
    assert run_command(kept, LONG_AFTER, "--delete") != 0
    assert kept.state() == before
    said = capsys.readouterr().err
    assert "cycles/01/ended.json on main" in said and "Nothing is deleted" in said


# After a late lock.


def lock_the_third(place: Kept) -> None:
    """Lock cycle 3 without a count of cycle 2."""
    for folder in ("counts", "monitoring"):
        for path in (place.store.root / folder / "cycle-02").iterdir():
            path.unlink()
    place.lock(3, an_export(8), date(2027, 3, 22))
    place.count(3, an_export(9), date(2027, 3, 29))


@pytest.fixture
def late_second(kept: Kept) -> Kept:
    """Cycle 3 is locked with the stop that the lock of cycle 2 has."""
    lock_the_third(kept)
    return kept


def lacks_a_count(place: Kept, cycle: int = 2) -> None:
    with pytest.raises(RetentionError, match=f"no count of cycle {cycle}"):
        place.read(SCORED + timedelta(days=100))


def test_a_missing_count_needs_a_declaration_that_the_lock_was_late(late_second: Kept) -> None:
    lacks_a_count(late_second)
    late_second.publish(ended(2, REASON), SCORED)
    lacks_a_count(late_second)


def test_a_missing_count_of_a_late_cycle_is_accepted(late_second: Kept) -> None:
    late_second.publish(ended(2), SCORED)
    # The export of the late lock goes 90 days after the declaration.
    assert is_due(late_second, AT_SECOND_LOCK, SCORED + timedelta(days=100))


def test_no_other_missing_count_is_accepted_with_it(late_second: Kept) -> None:
    late_second.publish(ended(2), SCORED)
    for path in (late_second.store.root / "counts/cycle-01").iterdir():
        path.unlink()
    lacks_a_count(late_second, 1)


def test_a_count_that_the_next_lock_used_is_a_lost_one(
    kept: Kept, monkeypatch: pytest.MonkeyPatch
) -> None:
    """That lock has a stop of its own, so there was a count and its record is away."""
    real, other = Kept._lock_record, Stop(date(2027, 3, 19), True, date(2027, 3, 22), "d" * 12)
    monkeypatch.setattr(Kept, "_lock_record", lambda *args: replace(real(*args), previous=other))
    lock_the_third(kept)
    kept.publish(ended(2), SCORED)
    lacks_a_count(kept)


def test_the_cycle_after_a_late_one_uses_the_scoring_export(late_second: Kept) -> None:
    late_second.publish(ended(2), SCORED)
    assert "cycle 3 uses it" in reason(late_second, SCORING, SCORED + timedelta(days=100))


def test_a_count_of_a_late_cycle_does_no_harm(kept: Kept) -> None:
    kept.publish(ended(2), SCORED)
    assert "the last count read it" in reason(kept, NEWEST, SCORED + timedelta(days=100))
