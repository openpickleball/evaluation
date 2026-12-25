# SPDX-License-Identifier: AGPL-3.0-or-later
"""What reports after the next one say and need of a cycle that ended long before."""

import pytest

from conftest import git
from cycle_ends import ended
from notes_repo import OFF, monitor, note
from open_evaluation import score
from open_evaluation.score import Scored
from score_repo import ScorePlace
from test_alarms_of_ended_cycles import ALARM, end, told
from test_ended_cycles_scored import REASON, killed, second_report
from test_older_windows import report, third
from test_windows_after_ended_cycles import lock_the_fourth

__all__ = ["killed", "third"]  # fixtures


@pytest.mark.parametrize("name", ["run.json", "window_counts"])
def test_finishing_a_public_result_needs_no_record_that_a_fresh_score_does_not(
    name: str, third: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    def stop(*args: object, **given: object) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch, pytest.raises(KeyboardInterrupt):
        patch.setattr(score, "_finish", stop)
        report(third)
    assert git(third.origin, "tag", "--list", "cycle-03-score")
    if name == "run.json":
        paths = [*(third.records / "scores/cycle-01").glob("run-*/run.json")]
    else:
        version = third.runs(1)[1].data_version
        paths = [*third.store.export_folder(version).glob("window_counts-*.json")]
    assert paths
    for path in paths:
        path.write_bytes(b"{")
    assert isinstance(third.score(3), Scored)


def test_the_alarm_of_a_cycle_that_was_declared_after_a_later_report_is_given(
    killed: ScorePlace,
) -> None:
    monitor(killed, OFF)
    second = {"cycles/02/deviation-1/report.md": "Evidence.\n"}
    killed.merge(ended(2, REASON) | second, pull=False)
    end(killed)
    lock_the_fourth(killed)
    # The report of the deviation of cycle 2 has told of cycle 2.
    assert told(report(killed)) == [f"{ALARM} No finding is recorded"]


def test_a_finding_recorded_while_the_next_cycle_is_scored_is_in_the_report_after_it(
    killed: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monitor(killed, OFF)
    end(killed)
    real = score._push

    def push(*args: object) -> None:
        note(killed, "alarm", "Chance.", checkpoint=100)
        real(*args)

    with monkeypatch.context() as patch:
        patch.setattr(score, "_push", push)
        assert told(second_report(killed)) == [f"{ALARM} No finding is recorded"]
    lock_the_fourth(killed)
    assert told(report(killed)) == [f"{ALARM} What the investigation found: Chance."]
