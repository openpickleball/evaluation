# SPDX-License-Identifier: AGPL-3.0-or-later
"""The output folder is checked before the simulation, and nothing in it is replaced."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from small import small_results

from open_evaluation.cli import main
from open_evaluation.simulations import command

not_as_root = pytest.mark.skipif(os.geteuid() == 0, reason="root can write everywhere")


@pytest.fixture
def never_simulated(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object) -> None:
        raise AssertionError("the simulation started")

    monkeypatch.setattr(command, "run", refuse)


@pytest.fixture
def read_only(tmp_path: Path) -> Iterator[Path]:
    folder = tmp_path / "read-only"
    folder.mkdir()
    folder.chmod(0o500)
    yield folder
    folder.chmod(0o700)


def refused(out: Path, capsys: pytest.CaptureFixture[str]) -> bool:
    code = main(["simulate", "--out", str(out)])
    error = capsys.readouterr().err
    return code == 2 and str(out) in error and error.count("\n") == 1


@pytest.mark.usefixtures("never_simulated")
def test_a_parent_that_is_a_file_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "file").touch()
    assert refused(tmp_path / "file" / "out", capsys)


@pytest.mark.usefixtures("never_simulated")
def test_a_symlink_to_nothing_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "link").symlink_to(tmp_path / "absent")
    assert refused(tmp_path / "link", capsys)


@not_as_root
@pytest.mark.usefixtures("never_simulated")
def test_a_parent_that_cannot_be_written_to_is_refused(
    read_only: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert refused(read_only / "out", capsys)


@not_as_root
@pytest.mark.usefixtures("never_simulated")
def test_a_folder_that_cannot_be_written_to_is_refused(
    read_only: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert refused(read_only, capsys)


@pytest.mark.parametrize("name", ["behavior.md", "drift.csv", "drift.png"])
def test_a_file_that_appears_during_the_run_is_kept(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"

    def run_beside_another_program(*args: object) -> object:
        out.mkdir(exist_ok=True)
        (out / name).write_text("mine")
        return small_results()

    monkeypatch.setattr(command, "run", run_beside_another_program)
    assert main(["simulate", "--out", str(out)]) == 2
    assert name in capsys.readouterr().err
    assert (out / name).read_text() == "mine"
