# SPDX-License-Identifier: AGPL-3.0-or-later
import subprocess

import pytest

from open_evaluation import __version__
from open_evaluation.cli import main


def test_version_is_printed(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["--version"])
    assert stop.value.code == 0
    assert capsys.readouterr().out == f"open-eval {__version__}\n"


def test_a_command_is_required(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        main([])
    assert stop.value.code == 2
    assert "usage: open-eval" in capsys.readouterr().err


def test_console_script_is_installed() -> None:
    result = subprocess.run(["open-eval", "--version"], capture_output=True, text=True, check=True)
    assert result.stdout == f"open-eval {__version__}\n"
