# SPDX-License-Identifier: AGPL-3.0-or-later
"""The simulate command runs the wording check of METHOD.md section 15 before it writes."""

from pathlib import Path

import pytest
from small import small_results

from open_evaluation.cli import main
from open_evaluation.simulations import command
from open_evaluation.simulations.suite import Results
from open_evaluation.terms import HASH_LIST, term_hash

PLANTED = "zebra crossing"  # made up


@pytest.fixture
def checkout(repo: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A throwaway checkout, whose folder below the top is the current one."""
    (repo / HASH_LIST).parent.mkdir()
    below = repo / "below"
    below.mkdir()
    monkeypatch.chdir(below)
    return repo


@pytest.fixture
def never_simulated(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object) -> None:
        raise AssertionError("the simulation started")

    monkeypatch.setattr(command, "run", refuse)


@pytest.fixture
def planted(monkeypatch: pytest.MonkeyPatch) -> None:
    """A report that holds the made-up term."""
    report = command.markdown

    def with_term(results: Results) -> str:
        return report(results) + f"\nA {PLANTED}.\n"

    monkeypatch.setattr(command, "run", lambda *args: small_results())
    monkeypatch.setattr(command, "markdown", with_term)


@pytest.mark.usefixtures("planted")
def test_a_term_in_the_report_leaves_the_folder_empty(
    checkout: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (checkout / HASH_LIST).write_text(term_hash(PLANTED) + "\n")
    out = tmp_path / "out"
    assert main(["simulate", "--out", str(out)]) == 1
    error = capsys.readouterr().err
    assert "behavior.md" in error
    assert "zebra" not in error
    assert list(out.iterdir()) == []


@pytest.mark.usefixtures("planted")
def test_the_list_can_be_named(tmp_path: Path) -> None:
    listed, other = tmp_path / "listed", tmp_path / "other"
    listed.write_text(term_hash(PLANTED) + "\n")
    other.write_text(term_hash("purple giraffe") + "\n")
    for hashes, code, files in ((listed, 1, 0), (other, 0, 17)):
        out = tmp_path / f"out-{hashes.name}"
        assert main(["simulate", "--out", str(out), "--hashes", str(hashes)]) == code
        assert len(list(out.iterdir())) == files


@pytest.mark.usefixtures("never_simulated")
def test_a_missing_list_is_refused_before_the_simulation(
    checkout: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["simulate", "--out", str(tmp_path / "out")]) == 2
    assert f"there is no hash list at {checkout / HASH_LIST}" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


@pytest.mark.usefixtures("never_simulated")
def test_an_empty_list_is_refused_before_the_simulation(
    checkout: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (checkout / HASH_LIST).write_text("# nothing yet\n")
    assert main(["simulate", "--out", str(tmp_path / "out")]) == 2
    assert f"the hash list at {checkout / HASH_LIST} is empty" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


@pytest.mark.usefixtures("never_simulated")
def test_outside_a_checkout_the_list_must_be_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(["simulate", "--out", str(tmp_path / "out")]) == 2
    error = capsys.readouterr().err
    assert "--hashes" in error
    assert error.count("\n") == 1
    assert not (tmp_path / "out").exists()
