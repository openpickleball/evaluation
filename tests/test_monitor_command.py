# SPDX-License-Identifier: AGPL-3.0-or-later
"""The monitor command: its one option, its words, and that it shows no metric."""

import argparse
import json
import re
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest

import open_evaluation
from monitor_data import (
    CALM,
    EVEN_HISTORY,
    LOCK_DATE,
    MONDAYS,
    OTHER_ENGINE,
    STRONG_HISTORY,
    UPSET,
    Folder,
    record_of,
    spread,
    window_rows,
)
from open_evaluation import monitor
from open_evaluation.cli import build_parser, main

START = LOCK_DATE + timedelta(days=1)


@pytest.fixture
def folder(tmp_path: Path, no_flush: None) -> Folder:
    return Folder(tmp_path / "records")


def run(folder: Folder) -> int:
    return main(["monitor", "--records", str(folder.root)])


def path(folder: Folder, day: str, cycle: str = "01") -> str:
    return f"{folder.root}/monitoring/cycle-{cycle}/{day}.json"


def test_the_records_folder_is_the_only_option() -> None:
    parser = build_parser()
    [commands] = [one for one in parser._actions if isinstance(one, argparse._SubParsersAction)]
    options = {
        name for action in commands.choices["monitor"]._actions for name in action.option_strings
    }
    assert options == {"-h", "--help", "--records"}


def test_the_command_passes_only_what_its_option_holds(monkeypatch: pytest.MonkeyPatch) -> None:
    given: list[tuple[tuple[object, ...], dict[str, object]]] = []

    def stand_in(*args: object, **options: object) -> Iterator[object]:
        given.append((args, options))
        return iter(())

    monkeypatch.setattr(monitor, "run_monitor", stand_in)
    assert main(["monitor", "--records", "a"]) == 0
    assert given == [((Path("a"),), {})]


def test_no_environment_variable_is_read() -> None:
    folder = Path(open_evaluation.__file__).parent
    for name in ("monitor.py", "monitor_record.py"):
        assert not re.search(r"\bos\b|environ|getenv", (folder / name).read_text())


def test_the_output_without_an_alarm(folder: Folder, capsys: pytest.CaptureFixture[str]) -> None:
    folder.lock()
    rows = window_rows(spread(START, MONDAYS[2], 120), CALM)
    folder.count(MONDAYS[0], [*EVEN_HISTORY, *rows[:20]])
    gone = folder.count(MONDAYS[1], [*EVEN_HISTORY, *rows[:21]])
    folder.export_file(gone).unlink()
    folder.count(MONDAYS[2], [*EVEN_HISTORY, *rows])
    assert run(folder) == 0
    out, err = capsys.readouterr()
    assert out.splitlines() == [
        "cycle 1, count of 2027-03-08: monitored",
        "checkpoints: none looked at",
        f"record: {path(folder, '2027-03-08')}",
        "cycle 1, count of 2027-03-15: its export is not kept any more, so nothing was computed",
        f"record: {path(folder, '2027-03-15')}",
        "cycle 1, count of 2027-03-22: monitored",
        "checkpoint 100: no alarm",
        f"record: {path(folder, '2027-03-22')}",
    ]
    assert err == ""
    assert run(folder) == 0
    assert capsys.readouterr().out == "nothing is left to monitor\n"


def test_the_output_with_an_alarm(folder: Folder, capsys: pytest.CaptureFixture[str]) -> None:
    folder.lock()
    rows = window_rows(spread(START, MONDAYS[0], 110), UPSET)
    folder.count(MONDAYS[0], [*STRONG_HISTORY, *rows])
    assert run(folder) == 0
    assert capsys.readouterr().out.splitlines() == [
        "cycle 1, count of 2027-03-08: monitored",
        "checkpoint 100: the alarm went off",
        f"record: {path(folder, '2027-03-08')}",
        "An alarm means investigate. It changes nothing for the open window.",
        "Then record the finding: open-eval note --records DIR --repo DIR --cycle 1 "
        "--about alarm --checkpoint 100 --text TEXT",
    ]


def test_the_output_of_a_look_without_an_interval(
    folder: Folder, capsys: pytest.CaptureFixture[str]
) -> None:
    folder.lock()
    folder.count(MONDAYS[0], [*STRONG_HISTORY, *window_rows([START] * 110, UPSET)])
    assert run(folder) == 0
    assert capsys.readouterr().out.splitlines()[1] == (
        "checkpoint 100: its matches give no interval, so there is no alarm"
    )


def test_a_cycle_that_is_left_alone_is_named(
    folder: Folder, capsys: pytest.CaptureFixture[str]
) -> None:
    folder.lock()
    folder.count(MONDAYS[0], EVEN_HISTORY)
    folder.log_run("locked", report=True)
    assert run(folder) == 0
    assert capsys.readouterr().out.splitlines() == [
        "cycle 1 is left alone: a score run has written its report, which says what was monitored",
        "nothing is left to monitor",
    ]
    assert folder.files() == {}


def test_what_was_done_is_told_before_a_refusal(
    folder: Folder, capsys: pytest.CaptureFixture[str]
) -> None:
    folder.lock(record_of(locked_release=OTHER_ENGINE))
    folder.count(MONDAYS[0], EVEN_HISTORY, stop=MONDAYS[0])
    folder.lock(record_of(2, MONDAYS[0]))
    folder.count(MONDAYS[1], EVEN_HISTORY, cycle=2)
    assert run(folder) == 2
    out, err = capsys.readouterr()
    assert out.splitlines() == [
        "cycle 2, count of 2027-03-15: monitored",
        "checkpoints: none looked at",
        f"record: {path(folder, '2027-03-15', '02')}",
    ]
    assert "cycle-01-lock" in err and "uv sync --locked" in err


NUMBER = re.compile(r"[0-9]+(?:[.,][0-9]+)*")


def numbers(value: object) -> Iterator[float]:
    """Every number in a JSON value."""
    if isinstance(value, dict | list):
        for one in value.values() if isinstance(value, dict) else value:
            yield from numbers(one)
    elif isinstance(value, int | float) and not isinstance(value, bool):
        yield value


@pytest.mark.parametrize(
    ("history", "scores"), [(EVEN_HISTORY, CALM), (STRONG_HISTORY, UPSET)], ids=["calm", "alarm"]
)
def test_no_number_of_a_record_is_in_the_output(
    history: list[dict[str, str]],
    scores: tuple[str, ...],
    folder: Folder,
    capsys: pytest.CaptureFixture[str],
) -> None:
    folder.lock()
    folder.count(MONDAYS[0], [*history, *window_rows(spread(START, MONDAYS[0], 217), scores)])
    assert run(folder) == 0
    captured = capsys.readouterr()
    text = (captured.out + captured.err).replace(str(folder.root), "")
    record = json.loads(folder.files()["2027-03-08.json"])
    found = list(numbers(record))
    assert 217 in found and len(found) > 40
    # A date, the cycle and the checkpoints are all that may stand there.
    shown = text.replace("2027-03-08", "").replace("cycle-01", "")
    assert set(NUMBER.findall(shown)) <= {"1", "100", "200"}
    for number in found:
        for digits in (1, 2, 3, 4, 6):
            for size in (abs(number), 100 * abs(number)):
                written = f"{size:.{digits}f}"
                assert written not in shown
        assert repr(abs(number)) not in shown or number in (1, 100, 200)
    assert "bias" not in text and "brier" not in text
