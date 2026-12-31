# SPDX-License-Identifier: AGPL-3.0-or-later
import argparse
import re
import subprocess
from pathlib import Path

import pytest

from open_evaluation import __version__
from open_evaluation.cli import build_parser, main

# Every option of every command. A clock, a package index, a number of resamples or a way
# past a guard must never be one, so a new option needs a look at this list.
OPTIONS = {
    "changelog": {"--repo", "--cycle"},
    "check-cycles": {"--repo", "--base", "--candidate-wheel"},
    "check-engine-release": {"--repo", "--records", "--cycle"},
    "check-label-change": {"--repo", "--records", "--current-wheel", "--reason"},
    "check-terms": {"--repo", "--hashes", "--text-env", "--require-list"},
    "count": {"--data", "--records"},
    "delete-exports": {"--records", "--repo", "--keep", "--delete"},
    "exports": {"--repo", "--records"},
    "fit-team-weight": {"--data", "--export-date", "--out", "--jobs"},
    "lock": {"--repo", "--data", "--records", "--cycle", "--candidate-wheel", "--late-reason"},
    "monitor": {"--records"},
    "note": {"--records", "--repo", "--cycle", "--about", "--date", "--checkpoint", "--text"},
    "pdf": {"--repo", "--records", "--cycle", "--deviation"},
    "relock": {
        "--repo",
        "--records",
        "--cycle",
        "--reason",
        "--release-wheel",
        "--candidate-wheel",
    },
    "score": {
        "--repo",
        "--data",
        "--records",
        "--cycle",
        "--submitter-check",
        "--candidate-wheel",
        "--deviation",
    },
    "simulate": {"--out", "--seed", "--replicates", "--jobs", "--compare", "--hashes"},
    "stand-in": {"--out", "--seed", "--every-group", "--estimates"},
    "study": {"--name", "--out", "--jobs", "--compare"},
    "validate": {"--data"},
}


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


def test_no_command_can_change_the_clock_the_index_the_resamples_or_a_guard() -> None:
    parser = build_parser()
    [commands] = [one for one in parser._actions if isinstance(one, argparse._SubParsersAction)]
    found = {}
    for name, command in commands.choices.items():
        # A positional argument would be a way to give something without a name.
        assert all(action.option_strings for action in command._actions)
        found[name] = {text for action in command._actions for text in action.option_strings}
    assert found == {name: options | {"-h", "--help"} for name, options in OPTIONS.items()}
    top = {text for action in parser._actions for text in action.option_strings}
    assert top == {"-h", "--help", "--version"}


def test_only_named_places_read_the_environment() -> None:
    """The variables that git and the wording check get. None of them reaches a guard."""
    package = Path(main.__code__.co_filename).parent
    readers = {
        path.relative_to(package).as_posix()
        for path in package.rglob("*.py")
        if re.search(r"\b(environb?|getenvb?)\b", path.read_text())
    }
    assert readers == {"paths.py", "terms.py"}
