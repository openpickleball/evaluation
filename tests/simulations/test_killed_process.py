# SPDX-License-Identifier: AGPL-3.0-or-later
import time
from multiprocessing import active_children
from pathlib import Path
from threading import Thread

import pytest
from small import SMALL_SIZES

from open_evaluation.cli import main
from open_evaluation.simulations import command


def kill_the_first_child() -> None:
    """Kill the first process that this one starts, before it can have done its work."""
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        for child in active_children():
            child.kill()
            return
        time.sleep(0.001)


def test_a_killed_process_is_an_error_and_not_a_found_problem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(command, "SIZES", SMALL_SIZES)
    killer = Thread(target=kill_the_first_child)
    killer.start()
    out = tmp_path / "out"
    try:
        assert main(["simulate", "--out", str(out), "--replicates", "2", "--jobs", "2"]) == 2
    finally:
        killer.join()
    error = capsys.readouterr().err
    assert error.startswith("open-eval: a process of the simulation was stopped")
    assert error.count("\n") == 1
    assert not out.exists() or not any(out.iterdir())
