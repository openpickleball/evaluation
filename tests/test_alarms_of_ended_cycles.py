# SPDX-License-Identifier: AGPL-3.0-or-later
"""The next report gives the alarms of a cycle that ended without one (METHOD.md section 12)."""

import json
import re
from datetime import date, timedelta

import pytest

from cycle_ends import LATE_REASON, activity, ended
from lock_repo import TERM, FakeClock, at
from notes_repo import OFF, deviations_part, items, monitor, note
from open_evaluation.cli import main
from open_evaluation.export_day import export_time
from open_evaluation.score import SubmittersListed
from open_evaluation.window import Stop
from score_repo import AFTER, HISTORY, LATE, SECOND_LOCK, WINDOW, ScorePlace, _days, add_third_lock
from test_ended_cycles_scored import REASON, killed, second_clock, second_report
from test_late_locks_scored import THIRD

__all__ = ["killed"]  # a fixture

TITLE = "### Monitoring of cycles that ended without a result"
ALARM = "Cycle 01: The alarm at 100 scored matches, at the count of 2027-03-15."


def told(text: str) -> list[str]:
    """What the report says under the title, or nothing without it."""
    part = deviations_part(text)
    if TITLE not in part:
        return []
    return items(part.split(TITLE)[1].split("\n### ")[0])


def end(place: ScorePlace) -> None:
    place.merge(ended(1, REASON), pull=False)


def test_the_next_report_gives_the_alarm_and_what_was_found(killed: ScorePlace) -> None:
    monitor(killed, OFF)
    note(killed, "alarm", "One league played with another scoring.", checkpoint=100)
    end(killed)
    text = second_report(killed)
    assert told(text) == [
        f"{ALARM} What the investigation found: One league played with another scoring."
    ]
    # No figure of monitoring.
    assert not re.search(r"0\.0619|0\.1219|0\.0319|173", deviations_part(text))


def test_a_missing_finding_is_said_and_stops_nothing(killed: ScorePlace) -> None:
    monitor(killed, OFF)
    end(killed)
    assert told(second_report(killed)) == [f"{ALARM} No finding is recorded"]


def test_the_look_names_a_missing_finding_with_the_cycle_that_ended(
    killed: ScorePlace, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monitor(killed, OFF)
    end(killed)
    listed = killed.score(2, clock=second_clock(), submitter_check=None)
    assert isinstance(listed, SubmittersListed)
    monkeypatch.setattr("open_evaluation.score.run_score", lambda *args, **given: listed)
    folders = ["--repo", killed.repo, "--data", killed.data, "--records", killed.records]
    capsys.readouterr()
    assert main(["score", *map(str, folders), "--cycle", "2"]) == 0
    [line] = [one for one in capsys.readouterr().out.splitlines() if "the alarm of" in one]
    assert line.startswith("No finding is recorded for the alarm of checkpoint 100 of cycle 1.")
    assert "--cycle 1 --about alarm --checkpoint 100" in line
    # The score of cycle 2 does not wait for it.
    assert "refused" not in line


@pytest.mark.parametrize(
    ("monitored", "words"),
    [
        (True, "Cycle 01: No alarm went off at a count that was monitored"),
        (False, "Cycle 01: No count was monitored, so no alarm was checked"),
    ],
)
def test_a_cycle_without_an_alarm_is_named_too(
    monitored: bool, words: str, killed: ScorePlace
) -> None:
    if monitored:
        monitor(killed)
    end(killed)
    assert told(second_report(killed)) == [words]


def test_a_finding_that_the_report_cannot_show_is_left_out(killed: ScorePlace) -> None:
    monitor(killed, OFF)
    note(killed, "alarm", f"The {TERM} was closed.", checkpoint=100)
    end(killed)
    text = second_report(killed)
    [line] = told(text)
    assert line.startswith(ALARM) and "cannot show" in line and TERM not in text


@pytest.mark.parametrize("folder", ["monitoring", "counts"])
def test_damaged_records_never_stop_the_score(folder: str, killed: ScorePlace) -> None:
    monitor(killed, OFF)
    end(killed)
    [path] = (killed.records / folder / "cycle-01").glob("*.json")
    path.write_bytes(b"{")
    [line] = told(second_report(killed))
    assert "Cycle 01: Its monitoring records cannot be read" in line


def test_lost_counts_are_no_quiet_window(killed: ScorePlace) -> None:
    end(killed)
    for path in (killed.records / "counts/cycle-01").iterdir():
        path.unlink()
    [line] = told(second_report(killed))
    assert "Cycle 01: Its monitoring records cannot be read" in line


def test_damaged_notes_leave_the_alarm(killed: ScorePlace) -> None:
    monitor(killed, OFF)
    note(killed, "alarm", "Chance.", checkpoint=100)
    end(killed)
    for path in (killed.records / "notes/cycle-01").iterdir():
        path.write_text(json.dumps({}))
    [line] = told(second_report(killed))
    assert line.startswith(ALARM) and "notes" in line and "cannot be read" in line


def test_a_cycle_whose_report_is_public_has_told_it(killed: ScorePlace) -> None:
    monitor(killed, OFF)
    end(killed)
    killed.merge({"cycles/01/deviation-1/report.md": "Evidence.\n"}, pull=False)
    assert told(second_report(killed)) == []


def test_cycles_with_results_add_nothing(scored_place: ScorePlace) -> None:
    add_third_lock(scored_place)
    text = second_report(scored_place)
    assert TITLE not in text


def test_a_late_lock_has_no_window_and_no_alarm(scoring: ScorePlace) -> None:
    times = activity({2: SECOND_LOCK})
    scoring.score()
    scoring.to_main()
    scoring.write_data(*HISTORY, LATE, *WINDOW, *AFTER[:10])
    scoring.merge(ended(2))
    scoring.lock(3, FakeClock(at(THIRD)), late_reason=LATE_REASON, lock_times=times)
    stop, fourth = date(2027, 4, 2), date(2027, 4, 5)
    rows = (*HISTORY, LATE, *WINDOW, *AFTER, *_days(date(2027, 3, 27), stop, 401))
    scoring.write_data(*rows)
    scoring.write_run(fourth, Stop(stop, True, fourth, "c" * 12), cycle=3)
    scoring.lock(4, FakeClock(at(fourth)), lock_times=times)
    due = export_time(stop, fourth)
    scoring.write_export(rows, window=(THIRD + timedelta(days=1), stop), exported_at=due)
    scoring.to_tag(3)
    scored = scoring.score(3, clock=FakeClock(due), lock_times=times)
    assert TITLE not in scoring.report(scored.commit, folder="cycles/03")
