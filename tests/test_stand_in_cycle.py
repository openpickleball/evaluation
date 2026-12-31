# SPDX-License-Identifier: AGPL-3.0-or-later
"""The demonstration of a whole cycle: what it leaves, and that it reaches no real repository."""

import csv
import io
import os
import subprocess
from collections.abc import Iterator
from contextlib import redirect_stdout
from dataclasses import dataclass
from pathlib import Path

import pytest

import stand_in_cycle
from conftest import git
from lock_repo import FIRST_LOCK, ROOT, Place, at
from open_evaluation import cli
from open_evaluation.gap_comparison_report import TITLE
from open_evaluation.terms import read_pdf
from score_repo import FEW, ScorePlace
from stand_in_cycle import MARK, DemonstrationError, demonstrate, main, open_eval_at
from test_cycle_report import headings, part

# Only what a lock or a score could make, because other work can go on in the checkout.
_MADE_BY_A_CYCLE = (
    "refs/tags/cycle-*",
    "refs/heads/lock",
    "refs/heads/score",
    "refs/remotes/origin/lock",
    "refs/remotes/origin/score",
)


@dataclass(frozen=True)
class Surroundings:
    """What the demonstration must leave as it was."""

    folder: Path
    variables: dict[str, str]
    refs: str


@dataclass(frozen=True)
class Demonstration:
    place: ScorePlace
    pdf: Path
    output: str
    before: Surroundings
    after: Surroundings


def surroundings() -> Surroundings:
    refs = git(ROOT, "for-each-ref", *_MADE_BY_A_CYCLE)
    return Surroundings(Path.cwd(), dict(os.environ), refs)


@pytest.fixture(scope="module")
def shown(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Demonstration]:
    """One run with few resamples, for a user whose git signs each commit and cannot."""
    home = tmp_path_factory.mktemp("home")
    settings = home / ".gitconfig"
    settings.write_text("[commit]\n\tgpgSign = true\n[gpg]\n\tprogram = false\n")
    folder = tmp_path_factory.mktemp("demonstration") / "cycle"
    with pytest.MonkeyPatch.context() as patch, redirect_stdout(io.StringIO()) as output:
        patch.setenv("HOME", str(home))
        patch.setenv("GIT_CONFIG_GLOBAL", str(settings))
        before = surroundings()
        pdf = demonstrate(folder, FEW)
        after = surroundings()
    yield Demonstration(ScorePlace(folder), pdf, output.getvalue(), before, after)


def test_every_step_is_a_command_of_open_eval(shown: Demonstration) -> None:
    lines = [line for line in shown.output.splitlines() if line.startswith("$ open-eval ")]
    assert list(dict.fromkeys(line.split()[2] for line in lines)) == [
        "stand-in",
        "validate",
        "lock",
        "count",
        "monitor",
        "score",
        "pdf",
        "check-cycles",
        "check-terms",
    ]
    # Each one can be copied from the folder of the demonstration.
    assert str(shown.place.folder) not in "".join(lines)


def test_the_cycle_has_its_locks_its_result_and_its_monitoring(shown: Demonstration) -> None:
    tags = {name for name in shown.place.remote() if name.startswith("refs/tags/")}
    assert tags == {f"refs/tags/cycle-{name}" for name in ("01-lock", "02-lock", "01-score")}
    assert shown.place.public_record().scored_matches >= 400
    counts = list((shown.place.records / "counts/cycle-01").iterdir())
    assert len(counts) > 10
    assert len(list((shown.place.records / "monitoring/cycle-01").iterdir())) == len(counts)


def test_the_plan_the_report_and_the_pdf_say_what_they_are(shown: Demonstration) -> None:
    assert "demonstration on invented matches" in MARK
    assert git(shown.place.origin, "show", "main:cycles/01/plan.md").startswith(MARK)
    report = shown.pdf.with_name("report.md").read_text()
    assert report.split("\n\n")[1] == MARK
    words = "".join(read_pdf(shown.pdf.read_bytes())[0].split())
    assert "".join(MARK.strip("*").split()) in words


def test_the_report_has_the_four_groups(shown: Demonstration) -> None:
    folder = shown.pdf.parent
    text = part((folder / "report.md").read_text(), "Singles and rally matches")
    counts = {
        cells[1]: int(cells[4])
        for line in text.splitlines()
        if len(cells := [cell.strip() for cell in line.split("|")]) == 6 and cells[4].isdigit()
    }
    assert counts.keys() == {
        "Side-out doubles",
        "Side-out singles",
        "Rally doubles",
        "Rally singles",
    }
    assert min(counts["Side-out singles"], counts["Rally doubles"]) >= 100
    assert 0 < counts["Rally singles"] < 100
    assert headings(text, 3) == ["Side-out singles", "Rally doubles"]
    assert "This cycle has no result for rally singles" in text
    with (folder / "groups.csv").open() as file:
        rows = [row for row in csv.DictReader(file) if row["kind"] == "score"]
    assert {row["group"] for row in rows} == {"side-out singles", "rally doubles"}
    words = "".join(read_pdf(shown.pdf.read_bytes())[0].split())
    assert "Thiscyclehasnoresultforrallysingles" in words


def test_the_report_compares_the_made_up_estimates(shown: Demonstration) -> None:
    text = part(shown.pdf.with_name("report.md").read_text(), "For information only")
    _, found, text = text.partition(f"### {TITLE}\n")
    assert found and "**Result: not enough data.**" in text
    words = "".join(read_pdf(shown.pdf.read_bytes())[0].split())
    assert "Result:notenoughdata." in words


def test_only_the_scoring_export_has_estimates(shown: Demonstration) -> None:
    """The backend writes none with a weekly export."""
    exports = shown.place.store.exports()
    named = {version for version, names in exports.items() if any("estimates" in n for n in names)}
    assert named == {run.data_version for run in shown.place.runs().values()}
    assert len(exports) > 10
    lines = shown.output.splitlines()
    given = [line for line in lines if line.startswith("estimates: ")]
    assert len(given) == 3 and not any("no estimates.csv" in line for line in given)


def test_the_report_and_its_pdf_are_committed(shown: Demonstration) -> None:
    worktree = shown.pdf.parents[2]
    assert git(worktree, "status", "--porcelain") == ""
    assert "cycles/01/report.pdf" in git(worktree, "ls-files")


def test_its_origin_is_a_folder_and_git_refuses_another_address(shown: Demonstration) -> None:
    assert git(shown.place.repo, "remote", "get-url", "origin").strip() == str(shown.place.origin)
    assert shown.place.origin.is_dir()
    for repository in ("repo", "origin.git", "other"):
        for address in ("https://example.invalid/x.git", "ssh://example.invalid/x.git"):
            with pytest.raises(subprocess.CalledProcessError) as refused:
                git(shown.place.folder / repository, "ls-remote", address)
            assert "not allowed" in refused.value.stderr


def test_nothing_around_it_changes(shown: Demonstration) -> None:
    assert shown.after == shown.before


@pytest.mark.parametrize(
    "change",
    [
        ("set-url", "origin", "https://example.invalid/x.git"),
        ("set-url", "--push", "origin", "https://example.invalid/x.git"),
        ("set-url", "--add", "--push", "origin", "https://example.invalid/x.git"),
    ],
)
@pytest.mark.parametrize("command", ["lock", "score"])
def test_a_command_with_another_origin_is_not_run(
    command: str, change: tuple[str, ...], place: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    git(place.repo, "remote", *change)
    monkeypatch.setattr(cli, "main", lambda words: pytest.fail("the command was run"))
    with pytest.raises(DemonstrationError, match="origin is not the folder"):
        open_eval_at(place, at(FIRST_LOCK), command)


def test_a_folder_that_is_not_empty_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "mine.txt").write_text("mine")
    assert main(["--out", str(tmp_path)]) != 0
    assert "is not empty" in capsys.readouterr().err
    assert [path.name for path in tmp_path.iterdir()] == ["mine.txt"]


def test_a_folder_in_a_checkout_is_refused(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    for checkout in (repo, ROOT):
        assert main(["--out", str(checkout / "new-stand-in-cycle")]) != 0
        assert "is inside the checkout" in capsys.readouterr().err
        assert not (checkout / "new-stand-in-cycle").exists()


def test_a_step_that_fails_ends_it_with_a_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "main", lambda words: 1)
    assert main(["--out", str(tmp_path / "new")]) != 0
    assert "open-eval stand-in ended with 1" in capsys.readouterr().err


def test_a_git_command_that_fails_ends_it_with_the_words_of_git(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(stand_in_cycle, "demonstrate", lambda out: git(out, "no-such-command"))
    assert main(["--out", str(tmp_path)]) != 0
    assert "'no-such-command' is not a git command" in capsys.readouterr().err
