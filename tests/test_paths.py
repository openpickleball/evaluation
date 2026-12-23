# SPDX-License-Identifier: AGPL-3.0-or-later
import shutil
from pathlib import Path

import pytest

from conftest import csv_bytes, git, match_row, withheld_row
from open_evaluation import paths
from open_evaluation.cli import main
from open_evaluation.paths import PrivatePathError, private_path

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def checkout(repo: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A throwaway checkout that is the current folder."""
    monkeypatch.chdir(repo)
    return repo


@pytest.fixture
def outside(tmp_path: Path) -> Path:
    """A valid data folder outside every checkout."""
    folder = tmp_path / "private"
    folder.mkdir()
    (folder / "matches.csv").write_bytes(csv_bytes(match_row()))
    return folder


def test_a_folder_outside_is_returned_resolved(
    checkout: Path, outside: Path, tmp_path: Path
) -> None:
    link = tmp_path / "link"
    link.symlink_to(outside)
    assert private_path(link) == outside.resolve()


def test_a_folder_whose_name_starts_like_the_checkout_is_outside(checkout: Path) -> None:
    sibling = checkout.with_name(checkout.name + "-data")
    assert private_path(sibling) == sibling.resolve()


@pytest.mark.parametrize("name", [".", "data/deep", ".git/data", "../repo/data", "x/../data"])
def test_a_path_inside_the_checkout_is_refused(checkout: Path, name: str) -> None:
    for path in (Path(name), checkout / name):
        with pytest.raises(PrivatePathError):
            private_path(path)


def test_a_relative_path_out_of_the_checkout_is_accepted(checkout: Path, outside: Path) -> None:
    assert private_path(Path("../private")) == outside.resolve()


def test_a_path_is_refused_from_a_subfolder(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (checkout / "docs").mkdir()
    monkeypatch.chdir(checkout / "docs")
    with pytest.raises(PrivatePathError):
        private_path(Path("../data"))


def test_a_symlink_into_the_checkout_is_refused(checkout: Path, tmp_path: Path) -> None:
    (checkout / "data").mkdir()
    link = tmp_path / "link"
    link.symlink_to(checkout / "data")
    for path in (link, link / "deeper"):
        with pytest.raises(PrivatePathError):
            private_path(path)


def test_a_checkout_reached_through_a_symlink_is_still_a_checkout(
    checkout: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    link = tmp_path / "link"
    link.symlink_to(checkout)
    monkeypatch.chdir(link)
    with pytest.raises(PrivatePathError):
        private_path(checkout / "data")


def test_a_symlink_loop_is_refused(checkout: Path, tmp_path: Path) -> None:
    (tmp_path / "a").symlink_to(tmp_path / "b")
    (tmp_path / "b").symlink_to(tmp_path / "a")
    with pytest.raises(PrivatePathError):
        private_path(tmp_path / "a" / "data")


def test_a_path_with_a_nul_is_refused(checkout: Path) -> None:
    with pytest.raises(PrivatePathError, match="cannot be resolved"):
        private_path(Path("../a\0b"))


def test_every_worktree_of_the_repository_is_refused(
    checkout: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git(checkout, "commit", "-q", "--allow-empty", "-m", "Start")
    other = tmp_path / "other"
    git(checkout, "worktree", "add", "-q", str(other))
    with pytest.raises(PrivatePathError):
        private_path(other / "data")
    monkeypatch.chdir(other)
    with pytest.raises(PrivatePathError):
        private_path(checkout / "data")


def test_the_checkout_of_the_package_is_refused_from_anywhere(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(PrivatePathError):
        private_path(ROOT / "data")


def test_git_variables_cannot_hide_the_checkout(
    checkout: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git(tmp_path, "init", "-q", "elsewhere")
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "elsewhere" / ".git"))
    with pytest.raises(PrivatePathError):
        private_path(checkout / "data")


def test_a_checkout_git_cannot_read_refuses_every_path(checkout: Path, outside: Path) -> None:
    shutil.rmtree(checkout / ".git")
    (checkout / ".git").write_text("gitdir: /nowhere\n")
    with pytest.raises(PrivatePathError, match="worktrees"):
        private_path(outside)


# validate uses the guard


def test_validate_accepts_a_folder_outside(checkout: Path, outside: Path) -> None:
    assert main(["validate", "--data", str(outside)]) == 0


def test_validate_refuses_a_folder_inside_before_reading_it(
    checkout: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (checkout / "matches.csv").write_text("not a header")
    assert main(["validate", "--data", "."]) == 2
    error = capsys.readouterr().err
    assert "inside the checkout" in error
    assert "header" not in error


@pytest.mark.parametrize("name", ["matches.csv", "withheld.csv"])
def test_validate_refuses_a_file_that_links_into_the_checkout(
    checkout: Path, outside: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    (outside / "matches.csv").write_text("not a header")
    inside = checkout / "kept.csv"
    inside.write_bytes(csv_bytes(withheld_row(2, 2)))
    (outside / name).unlink(missing_ok=True)
    (outside / name).symlink_to(inside)
    assert main(["validate", "--data", str(outside)]) == 2
    assert "inside the checkout" in capsys.readouterr().err


@pytest.mark.parametrize("kind", ["folder", "file", "broken link"])
def test_a_folder_in_any_other_checkout_is_refused(
    checkout: Path, tmp_path: Path, kind: str
) -> None:
    clone = tmp_path / "clone"
    (clone / "data").mkdir(parents=True)
    if kind == "folder":
        git(clone, "init", "-q")
    elif kind == "file":
        (clone / ".git").write_text("gitdir: /nowhere\n")
    else:
        (clone / ".git").symlink_to("/nowhere")
    link = tmp_path / "link"
    link.symlink_to(clone / "data")
    for path in (clone, clone / "data", clone / "data/deep/matches.csv", link):
        with pytest.raises(PrivatePathError, match="inside the checkout"):
            private_path(path)


def test_git_takes_input_and_an_index_of_its_own(repo: Path, tmp_path: Path) -> None:
    index = tmp_path / "index"
    blob = paths.git(repo, "hash-object", "-w", "--stdin", stdin=b"text\n").decode().strip()
    paths.git(repo, "update-index", "--add", "--cacheinfo", f"100644,{blob},a.md", index=index)
    assert paths.git(repo, "ls-files", index=index) == b"a.md\n"
    assert paths.git(repo, "ls-files") == b""
