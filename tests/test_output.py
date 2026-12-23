# SPDX-License-Identifier: AGPL-3.0-or-later
"""No text from outside may reach the output as a GitHub Actions command.

The runner obeys a line that starts with "::", after any spaces, and "##[" anywhere in a line.
"""

import subprocess
from pathlib import Path

import pytest

from conftest import csv_bytes, git, match_row
from open_evaluation.cli import main
from open_evaluation.terms import term_hash

BREAKS = ["\n", "\r", "\v", "\f", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"]
HOSTILE = [*(f"a{line_break} ::error::x" for line_break in BREAKS), "a##[error]x"]


def github_commands(output: str) -> list[str]:
    return [line for line in output.splitlines() if line.lstrip().startswith("::") or "##[" in line]


def run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str]:
    """The exit code and everything printed, on stdout and stderr."""
    try:
        code = main(list(args))
    except SystemExit as stop:
        code = int(stop.code or 0)
    return code, "".join(capsys.readouterr())


@pytest.fixture(autouse=True)
def outside_github(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)


@pytest.fixture(params=HOSTILE, ids=ascii)
def hostile(request: pytest.FixtureRequest) -> str:
    return request.param


def make_repo(folder: Path, *, listed: bool) -> Path:
    folder.mkdir()
    git(folder, "init", "-q")
    if listed:
        (folder / "checks").mkdir()
        (folder / "checks/forbidden-terms.sha256").write_text(term_hash("quokka"))
    return folder


def test_paths_of_tracked_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], hostile: str
) -> None:
    repo = make_repo(tmp_path / "repo", listed=True)
    (repo / f"{hostile}.md").write_text("quokka")
    (repo / f"{hostile}.pdf").write_bytes(b"%PDF-broken")
    (repo / f"{hostile}.png").write_bytes(b"\0")
    (repo / f"{hostile}.gone").write_text("fine")
    git(repo, "add", ".")
    (repo / f"{hostile}.gone").unlink()
    code, output = run(capsys, "check-terms", "--repo", str(repo))
    assert code == 1
    assert len(output.splitlines()) == 4
    assert github_commands(output) == []


def test_the_warning_that_there_is_no_list(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    hostile: str,
) -> None:
    repo = make_repo(tmp_path / hostile, listed=False)
    command = ("check-terms", "--repo", str(repo))
    code, output = run(capsys, *command)
    assert (code, len(output.splitlines())) == (0, 1)
    assert github_commands(output) == []

    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    code, annotated = run(capsys, *command)
    assert annotated == f"::warning::{output}"


@pytest.mark.parametrize("option", ["--repo", "--hashes", "--text-env"])
def test_a_value_the_wording_check_cannot_use(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], hostile: str, option: str
) -> None:
    repo = make_repo(tmp_path / "repo", listed=True)
    folder = tmp_path / hostile
    folder.mkdir()
    code, output = run(capsys, "check-terms", "--repo", str(repo), option, str(folder))
    assert (code, len(output.splitlines())) == (2, 1)
    assert github_commands(output) == []


def test_a_malformed_list(tmp_path: Path, capsys: pytest.CaptureFixture[str], hostile: str) -> None:
    repo = make_repo(tmp_path / "repo", listed=True)
    hashes = tmp_path / hostile
    hashes.write_text(hostile)
    code, output = run(capsys, "check-terms", "--repo", str(repo), "--hashes", str(hashes))
    assert code == 2
    assert github_commands(output) == []


@pytest.mark.parametrize("args", [("{}",), ("validate", "--data", "x", "--{}"), ("validate", "{}")])
def test_arguments_that_are_not_known(
    capsys: pytest.CaptureFixture[str], hostile: str, args: tuple[str, ...]
) -> None:
    code, output = run(capsys, *(arg.format(hostile) for arg in args))
    assert code == 2
    assert github_commands(output) == []


def test_validate(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    hostile: str,
) -> None:
    data = tmp_path / hostile
    code, output = run(capsys, "validate", "--data", str(data))
    assert (code, github_commands(output)) == (2, [])

    data.mkdir()
    for content in (hostile.encode(), csv_bytes(match_row(1, submitter=f'"{hostile}"'))):
        (data / "matches.csv").write_bytes(content)
        code, output = run(capsys, "validate", "--data", str(data))
        assert (code, github_commands(output)) == (1, [])

    git(data, "init", "-q")
    monkeypatch.chdir(data)
    code, output = run(capsys, "validate", "--data", str(data))
    assert (code, github_commands(output)) == (2, [])


def test_the_real_command(tmp_path: Path) -> None:
    repo = make_repo(tmp_path / "repo", listed=True)
    (repo / "a\n::error::x").write_text("quokka")
    (repo / "##[error]x").write_text("quokka")
    git(repo, "add", ".")
    result = subprocess.run(
        ["open-eval", "check-terms", "--repo", str(repo)], capture_output=True, text=True
    )
    assert result.returncode == 1
    assert github_commands(result.stdout + result.stderr) == []
