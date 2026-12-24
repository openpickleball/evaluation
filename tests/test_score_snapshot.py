# SPDX-License-Identifier: AGPL-3.0-or-later
"""A result is made from what origin and the records held at its start, or it is not pushed."""

from collections.abc import Callable

import pytest

from conftest import git
from notes_repo import OFF, add_early_count, deviations_part, miss_mondays, monitor, note
from open_evaluation import score
from open_evaluation.monitor import LeftAlone, run_monitor
from open_evaluation.score_sources import ScoreError
from score_repo import BRANCH, MAIN, SCORE_TAG, ScorePlace
from test_reasons_in_report import MISSED
from test_run_log_race import once

# The first thing that is computed, and the last thing before the commit is built.
MOMENTS = ["build_cycle_data", "score_record_bytes"]
END = "while this one was computed.*Nothing was pushed.*Run score again"


def add_note(place: ScorePlace) -> None:
    note(place, "missed-monday", "The machine was off.", dates=(MISSED,))


def add_later_note(place: ScorePlace) -> None:
    """One that the report would not even show."""
    note(place, "late-export", "Slow.")


def add_monitoring(place: ScorePlace) -> None:
    monitor(place)


def add_look(place: ScorePlace) -> None:
    place.look()


def push(name: str) -> Callable[[ScorePlace], None]:
    return lambda place: git(place.origin, "update-ref", name, MAIN) and None


def move_main(place: ScorePlace) -> None:
    place.merge({"new.txt": "x\n"}, pull=False)


ARRIVALS: dict[str, tuple[Callable[[ScorePlace], None], str, str]] = {
    "note": (add_note, f"note on cycle 1 was written {END}", "Reason: The machine was off."),
    "note that shows nowhere": (
        add_later_note,
        f"note on cycle 1 was written {END}",
        "No reason is recorded",
    ),
    "monitoring": (
        add_monitoring,
        f"count of cycle 1 was monitored {END}",
        "Counts that were monitored: 2027-03-15.",
    ),
    "run": (add_look, f"run of cycle 1 was logged {END}", "Run 2, "),
    "main": (move_main, "moved on origin.*nothing was pushed.*Run score again", ""),
    "a correction of another lock": (
        push("refs/tags/cycle-02-lock-x"),
        "moved on origin.*nothing was pushed.*Run score again",
        "",
    ),
    "a deviation of this cycle": (
        push(f"{BRANCH}-deviation-7"),
        "moved on origin.*nothing was pushed.*Run score again",
        "",
    ),
}


@pytest.mark.parametrize("moment", MOMENTS)
@pytest.mark.parametrize("name", ARRIVALS)
def test_what_arrives_while_the_score_computes_stops_its_push(
    name: str, moment: str, scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    arrive, message, words = ARRIVALS[name]
    miss_mondays(scoring, MISSED)
    scoring.look()
    with monkeypatch.context() as patch, pytest.raises(ScoreError, match=message):
        patch.setattr(score, moment, once(lambda: arrive(scoring), getattr(score, moment)))
        scoring.score()
    assert SCORE_TAG not in scoring.remote()
    assert BRANCH not in scoring.remote()
    if name == "a correction of another lock":
        # Such a name corrects nothing, so it has to go before any score.
        git(scoring.origin, "update-ref", "-d", "refs/tags/cycle-02-lock-x")
    scored = scoring.score()
    assert scoring.remote()[SCORE_TAG] == scored.tagged
    assert words in deviations_part(scoring.report(scored.commit))


def test_nothing_comes_between_the_last_look_and_the_push(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every step of the score but the push is done when origin is read for the last time.

    This knows by which names score.py reads and pushes, and one of them is private. No other
    test can see a step between the two. So a change that only moves or renames these
    functions may change the names here.
    """
    steps: list[str] = []
    for name in ("remote_refs", "read_notes", "read_monitoring", "read_run_records", "_push"):
        real = getattr(score, name)

        def told(
            *args: object, name: str = name, real: Callable = real, **options: object
        ) -> object:
            steps.append(name)
            return real(*args, **options)

        monkeypatch.setattr(score, name, told)
    writes = score.Records.write_run_file

    def write(*args: object) -> None:
        steps.append("write")
        writes(*args)

    monkeypatch.setattr(score.Records, "write_run_file", write)
    scoring.look()
    steps.clear()
    scoring.score()
    before = steps[: steps.index("_push")]
    last = before[max(place for place, one in enumerate(before) if one == "write") + 1 :]
    assert last[0] == "remote_refs"
    assert sorted(last) == ["read_monitoring", "read_notes", "read_run_records", "remote_refs"]


def test_an_alarm_that_arrives_needs_its_finding_before_the_repeat(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    scoring.look()
    with monkeypatch.context() as patch, pytest.raises(ScoreError, match="was monitored while"):
        alarm = once(lambda: monitor(scoring, OFF), score.score_record_bytes)
        patch.setattr(score, "score_record_bytes", alarm)
        scoring.score()
    with pytest.raises(ScoreError, match="alarm of checkpoint 100 of cycle 1 went off"):
        scoring.score()
    note(scoring, "alarm", "It was chance.", checkpoint=100)
    scoring.score()
    assert SCORE_TAG in scoring.remote()


WAITING = (
    ". Run score again. The next report will call these counts not monitored: 2027-03-15. A run "
    "has written its report, and monitor then leaves the cycle alone"
)


@pytest.mark.parametrize("arrive", [add_monitoring, move_main])
def test_a_late_refusal_names_the_counts_that_nobody_can_monitor_any_more(
    arrive: Callable[[ScorePlace], None], scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_early_count(scoring)
    if arrive is move_main:
        monitor(scoring)
    scoring.look()
    with monkeypatch.context() as patch, pytest.raises(ScoreError) as error:
        late = once(lambda: arrive(scoring), score.score_record_bytes)
        patch.setattr(score, "score_record_bytes", late)
        scoring.score()
    assert str(error.value).endswith(WAITING)
    [left] = run_monitor(scoring.records)
    assert left == LeftAlone(1)
    text = deviations_part(scoring.report(scoring.score().commit))
    assert "- Counts that were not monitored: 2027-03-15" in text


def test_a_late_refusal_names_no_count_when_none_waits(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monitor(scoring)
    scoring.look()
    late = once(lambda: add_later_note(scoring), score.score_record_bytes)
    monkeypatch.setattr(score, "score_record_bytes", late)
    with pytest.raises(ScoreError, match="Run score again$"):
        scoring.score()
