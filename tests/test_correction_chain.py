# SPDX-License-Identifier: AGPL-3.0-or-later
"""A corrected lock is used only when origin and the private records agree on all of it.

Cycle 2 of these repositories is corrected twice. So a read of the locks around cycle 2,
1 and 3 meets its corrections as the cycle's own, as the next one's and as those of the
cycle before.
"""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from conftest import git
from lock_repo import FakeClock, Place
from open_evaluation import OpenEvalError
from open_evaluation.lock_correction import (
    CorrectedLock,
    LockCorrection,
    read_corrections,
    read_lock,
    render_correction,
)
from open_evaluation.score_sources import CycleLocks, ScoreError, UntaggedCorrection, read_locks
from open_evaluation.typed_json import encode
from relock_repo import (
    DIGEST,
    WRONG,
    add_fourth_lock,
    build_wrong,
    correct,
    correct_wrongly,
    release_template,
)
from score_repo import BRANCH, LATER, ScorePlace, add_third_lock, copy_scoring
from test_lock_correction import IS_FIXED

__all__ = ["release_template"]  # a fixture

LOCK, R1, R2, R3 = (f"cycle-02-lock{end}" for end in ("", "-r1", "-r2", "-r3"))
FILE_1, FILE_2 = "cycles/02/lock-r1.md", "cycles/02/lock-r2.md"


@pytest.fixture(scope="session")
def chain_template(release_template: Place, tmp_path_factory: pytest.TempPathFactory) -> ScorePlace:
    """Four locked cycles. The second is corrected twice, because the first try was wrong too."""
    place = build_wrong(release_template, tmp_path_factory.mktemp("chain"), {2: DIGEST})
    add_third_lock(place)
    add_fourth_lock(place)
    place.to_tag(2)
    correct_wrongly(place, 2, **{"METHOD.md": "e" * 64})
    correct(place, 2)
    return place


@pytest.fixture
def chain(chain_template: ScorePlace, tmp_path: Path) -> ScorePlace:
    return copy_scoring(chain_template, tmp_path)


def read(place: ScorePlace, cycle: int) -> CycleLocks:
    return read_locks(place.repo, place.remote(), place.store, cycle)


def record_path(place: ScorePlace, number: int) -> Path:
    return place.records / f"corrections/cycle-02/r{number}.json"


def commit_of(place: ScorePlace, tag: str) -> str:
    return place.remote()[f"refs/tags/{tag}"]


def move(place: ScorePlace, tag: str, commit: str) -> None:
    """Put a tag of origin on a commit that the checkout has."""
    git(place.repo, "push", "-q", "-f", "origin", f"{commit}:refs/tags/{tag}")


def remove(place: ScorePlace, tag: str) -> None:
    git(place.origin, "update-ref", "-d", f"refs/tags/{tag}")


def commit_tree(place: ScorePlace, tree: str, *parents: str) -> str:
    given = [part for parent in parents for part in ("-p", parent)]
    return git(place.repo, "commit-tree", tree, *given, "-m", "Forged").strip()


def tree_with(place: ScorePlace, commit: str, name: str, text: str, mode: str = "100644") -> str:
    """The tree of a commit with one file more, or another text or mode of one."""
    git(place.repo, "switch", "-q", "--detach", commit)
    path = place.repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755 if mode == "100755" else 0o644)
    git(place.repo, "add", name)
    tree = git(place.repo, "write-tree").strip()
    git(place.repo, "reset", "-q", "--hard")
    return tree


def forge_second(place: ScorePlace, correction: LockCorrection) -> None:
    """Publish and record this second correction, which agree with each other in all."""
    [first, _] = read_corrections(place.store, 2)
    parent = commit_of(place, R1)
    text = render_correction(correction, first.lock)
    move(place, R2, commit_tree(place, tree_with(place, parent, FILE_2, text), parent))
    record_path(place, 2).write_bytes(encode(correction))


def second(place: ScorePlace) -> LockCorrection:
    return read_corrections(place.store, 2)[1]


def test_a_right_chain_gives_the_last_record_to_every_cycle(chain: ScorePlace) -> None:
    original = read_lock(chain.store, 2)
    first, last = read_corrections(chain.store, 2)
    steps = (CorrectedLock(first, original), CorrectedLock(last, first.lock))
    assert last.lock != original
    own, before, after = (read(chain, cycle) for cycle in (2, 1, 3))
    assert (own.lock, own.corrections) == (last.lock, steps)
    # The commit is still the one of the lock itself, where a score runs.
    assert own.commit == commit_of(chain, LOCK)
    # The report of cycle 1 does not list what happened to the next lock.
    assert (before.following, before.corrections) == (last.lock, ())
    assert (after.previous, after.corrections) == (last.lock, steps)
    for locks in (own, before, after):
        assert (locks.previous_corrected, locks.unread_corrections) == ((), ())
        assert locks.untagged_corrections == ()
    assert steps[0].changed == ("method_sha256", "locked_release.installed_files_sha256")
    assert steps[1].changed == ("method_sha256",)


def test_the_chain_is_read_without_the_tags_of_the_checkout(chain: ScorePlace) -> None:
    for tag in (LOCK, R1, R2):
        git(chain.repo, "tag", "-d", tag)
    assert read(chain, 2).lock == second(chain).lock
    assert git(chain.repo, "tag", "--list", f"{LOCK}*") == ""


# Each of these breaks the chain in one place, and gives the first tag that is wrong.


def gap(place: ScorePlace) -> str:
    move(place, R3, commit_of(place, R2))
    remove(place, R2)
    record_path(place, 2).rename(record_path(place, 3))
    return R3


def no_first(place: ScorePlace) -> str:
    remove(place, R1)
    return R2


def leading_zero(place: ScorePlace) -> str:
    move(place, f"{LOCK}-r02", commit_of(place, R2))
    return f"{LOCK}-r02"


def number_zero(place: ScorePlace) -> str:
    move(place, f"{LOCK}-r0", commit_of(place, R1))
    return f"{LOCK}-r0"


def other_name(place: ScorePlace) -> str:
    move(place, f"{LOCK}-x", commit_of(place, R2))
    return f"{LOCK}-x"


def foreign_parent(place: ScorePlace) -> str:
    """The files are right, and the commit does not stand on the first correction."""
    lock = commit_of(place, LOCK)
    move(place, R2, commit_tree(place, f"{commit_of(place, R2)}^{{tree}}", lock))
    return R2


def second_parent(place: ScorePlace) -> str:
    parents = commit_of(place, R1), commit_of(place, LOCK)
    move(place, R2, commit_tree(place, f"{commit_of(place, R2)}^{{tree}}", *parents))
    return R2


def no_parent(place: ScorePlace) -> str:
    move(place, R2, commit_tree(place, f"{commit_of(place, R2)}^{{tree}}"))
    return R2


def second_file(place: ScorePlace) -> str:
    tree = tree_with(place, commit_of(place, R2), "cycles/02/more.md", "More.\n")
    move(place, R2, commit_tree(place, tree, commit_of(place, R1)))
    return R2


def changed_file(place: ScorePlace) -> str:
    """The public file of the first correction is another one from the second commit on."""
    tree = tree_with(place, commit_of(place, R2), FILE_1, "Another text.\n")
    move(place, R2, commit_tree(place, tree, commit_of(place, R1)))
    return R2


def other_mode(place: ScorePlace) -> str:
    text = place.report(commit_of(place, R2), "lock-r2.md", "cycles/02")
    tree = tree_with(place, commit_of(place, R1), FILE_2, text, "100755")
    move(place, R2, commit_tree(place, tree, commit_of(place, R1)))
    return R2


def no_file(place: ScorePlace) -> str:
    move(place, R2, commit_tree(place, f"{commit_of(place, R1)}^{{tree}}", commit_of(place, R1)))
    return R2


def no_commit(place: ScorePlace) -> str:
    move(place, R2, git(place.repo, "rev-parse", f"{R2}^{{tree}}").strip())
    return R2


def other_public_text(place: ScorePlace) -> str:
    text = place.report(commit_of(place, R2), "lock-r2.md", "cycles/02")
    tree = tree_with(place, commit_of(place, R1), FILE_2, text + "\n")
    move(place, R2, commit_tree(place, tree, commit_of(place, R1)))
    return R2


def other_private_record(place: ScorePlace) -> str:
    record_path(place, 2).write_bytes(encode(replace(second(place), reason="Another one.")))
    return R2


def unreadable_private_record(place: ScorePlace) -> str:
    record_path(place, 1).write_bytes(b"{")
    return R1


def missing_private_record(place: ScorePlace) -> str:
    record_path(place, 2).unlink()
    return R2


def no_private_record(place: ScorePlace) -> str:
    record_path(place, 1).unlink()
    record_path(place, 2).unlink()
    return R1


def private_record_without_a_tag(place: ScorePlace) -> str:
    remove(place, R2)
    return R2


def private_records_without_any_tag(place: ScorePlace) -> str:
    remove(place, R1)
    remove(place, R2)
    return R1


def corrects_another_commit(place: ScorePlace) -> str:
    """Both forms agree, and name the lock and not the first correction."""
    forge_second(place, replace(second(place), corrects=commit_of(place, LOCK)))
    return R2


def changes_nothing(place: ScorePlace) -> str:
    # The text of such a correction cannot be made, so the public file has any other.
    correction = replace(second(place), lock=read_corrections(place.store, 2)[0].lock)
    record_path(place, 2).write_bytes(encode(correction))
    return R2


BROKEN: list[Callable[[ScorePlace], str]] = [
    gap,
    no_first,
    leading_zero,
    number_zero,
    other_name,
    foreign_parent,
    second_parent,
    no_parent,
    second_file,
    changed_file,
    other_mode,
    no_file,
    no_commit,
    other_public_text,
    other_private_record,
    unreadable_private_record,
    missing_private_record,
    no_private_record,
    private_record_without_a_tag,
    private_records_without_any_tag,
    corrects_another_commit,
    changes_nothing,
]


def check_broken(place: ScorePlace, tag: str) -> None:
    """The cycle itself and the one before are refused, and the next one goes on."""
    for cycle in (2, 1):
        with pytest.raises(
            ScoreError, match=f"the corrected lock {tag}, which this version cannot read: ."
        ):
            read(place, cycle)
    locks = read(place, 3)
    assert locks.previous == read_lock(place.store, 2)
    assert locks.corrections == ()
    on_origin = {name.removeprefix("refs/tags/") for name in place.remote()}
    # A report shows these, so each must be a tag that a reader can find.
    assert set(locks.previous_corrected) <= on_origin
    assert locks.unread_corrections == locks.previous_corrected
    kept = (f"{LOCK}-{path.stem}" for path in sorted(record_path(place, 1).parent.glob("*")))
    only_private = tuple(UntaggedCorrection(2, name) for name in kept if name not in on_origin)
    assert locks.untagged_corrections == only_private
    assert (tag in locks.previous_corrected) == (tag in on_origin)
    assert tag in {*locks.previous_corrected, *(one.tag for one in only_private)}


@pytest.mark.parametrize("breaks", BROKEN, ids=lambda breaks: breaks.__name__)
def test_a_wrong_chain_is_refused_and_does_not_stop_the_next_cycle(
    breaks: Callable[[ScorePlace], str], chain: ScorePlace
) -> None:
    check_broken(chain, breaks(chain))


@pytest.mark.parametrize("name", [name for name in IS_FIXED if name != "cycle"])
def test_a_correction_of_a_fixed_field_is_refused(name: str, chain: ScorePlace) -> None:
    """The public file and the private record agree, so only the rule of the fields is left."""
    given = second(chain)
    assert getattr(given.lock, name) != IS_FIXED[name]
    forge_second(chain, replace(given, lock=replace(given.lock, **{name: IS_FIXED[name]})))
    check_broken(chain, R2)
    with pytest.raises(ScoreError, match=name):
        read(chain, 2)


def test_a_correction_for_another_cycle_is_refused(chain: ScorePlace) -> None:
    given = second(chain)
    record_path(chain, 2).write_bytes(encode(replace(given, lock=replace(given.lock, cycle=3))))
    check_broken(chain, R2)


def test_a_forged_correction_that_breaks_no_rule_is_read(chain: ScorePlace) -> None:
    """The forging in this file is right in all but what each test breaks."""
    forge_second(chain, replace(second(chain), reason="Another one."))
    assert read(chain, 2).lock == second(chain).lock


def test_a_missing_record_is_named(chain: ScorePlace) -> None:
    record_path(chain, 2).unlink()
    with pytest.raises(ScoreError, match="has no record of it"):
        read(chain, 2)


def test_a_remote_that_cannot_be_reached_is_no_wrong_chain(
    chain: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Otherwise a lost connection would put the original record into the next report."""
    from open_evaluation import score_sources
    from open_evaluation.paths import GitError

    real = score_sources.fetch

    def lost(top: Path, ref_name: str) -> None:
        if ref_name.endswith(R1):
            raise GitError("the connection was lost")
        real(top, ref_name)

    monkeypatch.setattr(score_sources, "fetch", lost)
    with pytest.raises(GitError, match="connection was lost"):
        read(chain, 3)


# Cycles longer ago, and the report.


@pytest.fixture(scope="session")
def older_template(release_template: Place, tmp_path_factory: pytest.TempPathFactory) -> ScorePlace:
    """Four locked cycles. The record of the first named a commit that is nowhere."""
    folder = tmp_path_factory.mktemp("older")
    place = build_wrong(release_template, folder, {1: WRONG["commit"]})
    correct(place)
    place.score()
    git(place.repo, "push", "-q", "origin", BRANCH)
    add_third_lock(place)
    return place


@pytest.fixture
def older(older_template: ScorePlace, tmp_path: Path, no_flush: None) -> ScorePlace:
    return copy_scoring(older_template, tmp_path)


def test_a_cycle_long_ago_has_its_corrections_listed(older: ScorePlace) -> None:
    add_fourth_lock(older)
    [correction] = read_corrections(older.store, 1)
    locks = read(older, 3)
    assert locks.corrections == (CorrectedLock(correction, read_lock(older.store, 1)),)
    assert locks.unread_corrections == ()
    path = older.records / "corrections/cycle-01/r1.json"
    data = path.read_bytes()
    path.unlink()
    locks = read(older, 3)
    # The window is the same in both records.
    assert [window.cycle for window in locks.older_windows] == [1]
    assert (locks.corrections, locks.windows_left_out) == ((), ())
    assert (locks.previous_corrected, locks.unread_corrections) == ((), ("cycle-01-lock-r1",))
    path.write_bytes(data)
    (older.records / "locks/cycle-01/lock.json").unlink()
    locks = read(older, 3)
    assert (locks.corrections, locks.windows_left_out) == ((), (1,))
    assert locks.unread_corrections == ("cycle-01-lock-r1",)


def test_a_private_correction_long_ago_without_a_tag_is_kept_apart(older: ScorePlace) -> None:
    add_fourth_lock(older)
    git(older.origin, "update-ref", "-d", "refs/tags/cycle-01-lock-r1")
    for _ in range(2):
        locks = read(older, 3)
        assert (locks.corrections, locks.unread_corrections) == ((), ())
        assert locks.untagged_corrections == (UntaggedCorrection(1, "cycle-01-lock-r1"),)
        # The second time the original cannot be read either.
        (older.records / "locks/cycle-01/lock.json").write_bytes(b"{}")


def test_the_report_names_no_tag_that_origin_does_not_have(older: ScorePlace) -> None:
    git(older.origin, "update-ref", "-d", "refs/tags/cycle-01-lock-r1")
    assert "cycle-01-lock-r1" not in changes(older)


def changes(place: ScorePlace) -> str:
    text = place.report(place.score(2, clock=FakeClock(LATER)).commit, folder="cycles/02")
    return text.split("## Changes since the previous cycle")[1].split("\n## ")[0]


def test_the_report_uses_the_corrected_record_of_the_cycle_before(older: ScorePlace) -> None:
    text = changes(older)
    assert "original record" not in text
    assert "No commit touched the method or the code" in text


def test_the_report_goes_on_with_the_original_when_a_correction_cannot_be_used(
    older: ScorePlace,
) -> None:
    (older.records / "corrections/cycle-01/r1.json").unlink()
    text = changes(older)
    assert "The lock of cycle 01 was corrected (`cycle-01-lock-r1`)" in text
    assert "with its original record, `cycle-01-lock`" in text
    # The original names a commit that is nowhere, and the tag shows the right one.
    assert "No commit touched the method or the code" in text


@pytest.mark.parametrize("extra", ["second parent", "no parent"])
def test_a_lock_that_does_not_stand_on_one_commit_is_refused(extra: str, chain: ScorePlace) -> None:
    lock = commit_of(chain, LOCK)
    parents = (f"{lock}~1", f"{lock}~2") if extra == "second parent" else ()
    move(chain, LOCK, commit_tree(chain, f"{lock}^{{tree}}", *parents))
    with pytest.raises(ScoreError, match="cycle-02-lock does not have one parent"):
        read(chain, 2)


def test_a_broken_original_still_stops_the_cycles_beside_it(chain: ScorePlace) -> None:
    (chain.records / "locks/cycle-02/lock.json").write_bytes(b"{}")
    for cycle in (1, 2, 3):
        with pytest.raises(OpenEvalError, match="exactly these fields"):
            read(chain, cycle)
