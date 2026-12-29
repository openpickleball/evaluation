# SPDX-License-Identifier: AGPL-3.0-or-later
"""The report of the first cycle that locks with a change of a label names it, and no other."""

import shutil
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import git
from cycle_ends import ended
from lock_repo import TERM, FakeClock, Place, copy_place
from open_evaluation import score
from open_evaluation.cycle_report import render
from open_evaluation.cycle_result import CycleResult, ShownLabelChange
from open_evaluation.label_change import (
    LabelChangeError,
    LabelChangeRecord,
    MadeUp,
    record_file,
    records_between,
)
from open_evaluation.release import Release
from open_evaluation.typed_json import encode
from report_data import LOCK_RECORD, deviation, result_of
from score_repo import BRANCH, LATER, ScorePlace, add_third_lock, build_scoring
from test_older_windows import THIRD_EXPORT
from test_unpublished_deviations import next_report, publish
from test_windows_after_ended_cycles import lock_the_fourth

OLD = Release("1.1.0", "1" * 64, "v1", "2" * 16)
NEW = Release("1.2.0", "3" * 64, "v2", "4" * 16)
REASON = "The threshold of established moves to 70."
HEADING = "\n## Changes since the previous cycle\n"
SENTENCE = (
    "The move from engine 1.1.0 with `v1` to engine 1.2.0 with `v2` is a change of a label only. "
    "It changes no rating and no prediction."
)


def record(
    number: int = 1, reason: str = REASON, release: Release = NEW, replaces: Release = OLD
) -> dict[str, str]:
    found = LabelChangeRecord(1, number, release, replaces, reason, MadeUp("5" * 64, 9, 5, 9), None)
    return {record_file(number): encode(found).decode()}


def changes_part(text: str) -> str:
    [_, after] = text.split(HEADING)
    return after.split("\n## ")[0]


# The words.


@pytest.fixture(scope="module")
def result() -> CycleResult:
    return result_of()


def test_the_report_names_the_change_with_its_reason(result: CycleResult) -> None:
    shown = ShownLabelChange(1, NEW, OLD, "It is | clearer.")
    second = replace(LOCK_RECORD, cycle=2)
    later = replace(result, lock=second, previous_lock=LOCK_RECORD, label_changes=(shown,))
    for one in (replace(result, label_changes=(shown,)), later, deviation(later)):
        text = render(one)["report.md"]
        found = " ".join(changes_part(text).split())
        assert f"{SENTENCE} Reason, from `label-changes/01.json`: It is \\| clearer." in found
        assert text.count("a change of a label only") == 1
        assert "gain" not in found


def test_a_reason_that_cannot_be_shown_is_left_out(result: CycleResult) -> None:
    changes = tuple(ShownLabelChange(number, NEW, OLD, None) for number in (1, 2))
    text = render(replace(result, label_changes=changes))["report.md"]
    found = " ".join(changes_part(text).split())
    for name in ("01", "02"):
        assert f"{SENTENCE} Its reason is in the file `label-changes/{name}.json`" in found


def test_a_move_to_another_set_of_the_same_engine_names_the_sets(result: CycleResult) -> None:
    shown = ShownLabelChange(1, replace(NEW, engine_version="1.1.0"), OLD, None)
    text = render(replace(result, label_changes=(shown,)))["report.md"]
    assert "from engine 1.1.0 with `v1` to engine 1.1.0 with `v2`" in " ".join(text.split())


def test_a_report_without_a_change_says_nothing_of_labels(result: CycleResult) -> None:
    assert "change of a label" not in render(result)["report.md"]


# Which changes belong to a cycle.


def test_the_records_between_two_commits(repo: Path) -> None:
    commits = []
    for files in ({"a.txt": "x"}, record(1), record(2) | {"label-changes/x.md": "x"}):
        for name, text in files.items():
            (repo / name).parent.mkdir(exist_ok=True)
            (repo / name).write_text(text)
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "Change something")
        commits.append(git(repo, "rev-parse", "HEAD").strip())
    start, first, second = commits

    def numbers(before: str | None, after: str) -> list[int]:
        return [one.number for one in records_between(repo, before, after)]

    assert numbers(None, start) == numbers(start, start) == numbers(second, second) == []
    assert numbers(start, first) == numbers(None, first) == [1]
    assert numbers(first, second) == [2]
    assert numbers(start, second) == numbers(None, second) == [1, 2]


def test_a_record_that_cannot_be_read_is_named(repo: Path) -> None:
    (repo / "label-changes").mkdir()
    (repo / record_file(1)).write_text("{}")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "Change something")
    with pytest.raises(LabelChangeError, match="label-changes/01.json: "):
        records_between(repo, None, "HEAD")


@pytest.mark.parametrize("reason", [REASON, f"A {TERM} label."])
def test_only_the_first_cycle_that_locks_with_the_change_names_it(
    reason: str, lock_template: Place, tmp_path: Path, no_flush: None
) -> None:
    place: ScorePlace = build_scoring(lock_template, tmp_path, between=record(reason=reason))
    first = place.report(place.score().commit)
    assert "change of a label" not in first
    add_third_lock(place)
    second = place.report(place.score(2, clock=FakeClock(LATER)).commit, folder="cycles/02")
    found = " ".join(changes_part(second).split())
    assert SENTENCE in found and "before the lock of" not in found
    assert (REASON in found, TERM in second) == (reason == REASON, False)


@pytest.fixture
def before_the_first(lock_template: Place, tmp_path: Path, no_flush: None) -> ScorePlace:
    """The first cycle locked with the change, and it can be scored."""
    (tmp_path / "template").mkdir()
    template = copy_place(lock_template, tmp_path / "template")
    template.merge(record())
    # A copy of this clone would still push to the template.
    shutil.rmtree(template.folder / "other")
    return build_scoring(template, tmp_path / "place")


def test_the_first_cycle_names_a_change_before_its_lock(before_the_first: ScorePlace) -> None:
    place = before_the_first
    found = " ".join(changes_part(place.report(place.score().commit)).split())
    assert "This is the first cycle" in found
    assert f"{SENTENCE} Reason, from `label-changes/01.json`: {REASON}" in found


# A cycle that ended without a public report names nothing, so the next report does.

OLDER = "It came before the lock of cycle {}. Reason"


def test_a_change_of_an_ended_cycle_is_named_by_the_next_report(
    before_the_first: ScorePlace,
) -> None:
    place = before_the_first
    place.merge(ended(1, "The run cannot finish."), pull=False)
    text = changes_part(next_report(place))
    assert "`release.json`): not changed" in text
    found = " ".join(text.split())
    assert SENTENCE in found and OLDER.format("01") in found


def test_a_public_deviation_of_an_ended_cycle_has_named_it(before_the_first: ScorePlace) -> None:
    place = before_the_first
    place.merge(ended(1, "The run cannot finish."), pull=False)
    scored = place.score(deviation="A try.")
    text = place.report(scored.commit, folder="cycles/01/deviation-1")
    assert SENTENCE in " ".join(changes_part(text).split())
    publish(place, 1, scored.commit)
    assert "change of a label" not in next_report(place)


def test_a_deviation_after_a_report_that_named_it_says_nothing_false(
    before_the_first: ScorePlace,
) -> None:
    place = before_the_first
    place.merge(ended(1, "The run cannot finish."), pull=False)
    assert SENTENCE in " ".join(next_report(place).split())
    git(place.repo, "push", "-q", "origin", BRANCH.replace("01", "02"))
    clock = FakeClock(LATER + timedelta(hours=1))
    again = place.score(2, clock=clock, deviation="Once more.")
    text = place.report(again.commit, folder="cycles/02/deviation-1")
    found = " ".join(changes_part(text).split())
    assert "no public report" not in found
    assert SENTENCE in found and OLDER.format("01") in found


@pytest.mark.parametrize("lost", [False, True])
def test_the_changes_since_the_last_public_report_are_named(
    lost: bool, lock_template: Place, tmp_path: Path, no_flush: None
) -> None:
    """Also when this machine has lost the lock of the cycle that has the report."""
    place = build_scoring(lock_template, tmp_path, between=record())
    place.score()
    git(place.repo, "push", "-q", "origin", BRANCH)
    add_third_lock(place)
    place.merge(ended(2, "The run cannot finish."), pull=False)
    lock_the_fourth(place)
    if lost:
        (place.records / "locks/cycle-01/lock.json").write_text("{}")
    scored = place.score(3, clock=FakeClock(THIRD_EXPORT))
    found = " ".join(changes_part(place.report(scored.commit, folder="cycles/03")).split())
    assert SENTENCE in found and OLDER.format("02") in found


# Where the settings come from.

FITTED = "were fitted on the league and tournament play of one club, not on matches submitted"


def test_the_settings_of_v1_and_v2_stay_named_after_a_label_change(
    lock_template: Place, tmp_path: Path, no_flush: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """v1 became v5 and then v6 by label changes, and v2 became v3. v8 was a new fit."""
    moves = {1: ("v1", "v5"), 2: ("v5", "v6"), 3: ("v8", "v9"), 4: ("v2", "v3")}
    texts = {
        name: text
        for number, (old, new) in moves.items()
        for name, text in record(
            number,
            release=replace(NEW, parameter_set=new),
            replaces=replace(OLD, parameter_set=old),
        ).items()
    }
    place = build_scoring(lock_template, tmp_path, between=texts)
    place.score()
    git(place.repo, "push", "-q", "origin", BRANCH)
    add_third_lock(place)
    results = []

    def kept(result: CycleResult) -> dict[str, str]:
        results.append(result)
        return render(result)

    monkeypatch.setattr(score, "render", kept)
    place.score(2, clock=FakeClock(LATER))
    # Two matches a day are too few for the full list of limitations, so the matches are others.
    full = result_of()
    parts = {name: getattr(full, name) for name in ("data", "table", "information", "checks")}
    [result] = (replace(one, **parts) for one in results)

    def limitation(parameter_set: str) -> str:
        """The sentence about the fit, when this set is the one that ran."""
        release = replace(result.release, parameter_set=parameter_set)
        text = " ".join(render(replace(result, release=release))["report.md"].split())
        found = [line for line in text.split(" - ") if FITTED in line]
        return found[0] if found else ""

    assert limitation("v1").startswith(f"The settings `v1` {FITTED} through OPEN.")
    for name in ("v5", "v6"):
        own = (
            f"The settings `{name}` have the rating settings of `v1`, which {FITTED} through OPEN."
        )
        assert limitation(name).startswith(own)
    units = f"those of `v1` in other rating units. They {FITTED} through OPEN."
    assert limitation("v2").startswith(f"The settings `v2` are {units}")
    of_v2 = f"The settings `v3` have the rating settings of `v2`, which are {units}"
    assert limitation("v3").startswith(of_v2)
    assert limitation("v8") == limitation("v9") == ""
