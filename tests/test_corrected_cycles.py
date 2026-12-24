# SPDX-License-Identifier: AGPL-3.0-or-later
"""Cycles whose lock was recorded wrong: the correction gives them the result they had anyway."""

from dataclasses import asdict, fields
from datetime import date
from pathlib import Path

import pytest

from conftest import git
from lock_repo import FakeClock, Place, at, copy_place
from open_evaluation import score, score_sources
from open_evaluation.candidate import CandidateError
from open_evaluation.candidate_sections import BUILDERS
from open_evaluation.count import CountError, read_runs, run_count
from open_evaluation.engine_release import check_engine_release
from open_evaluation.lock_correction import CHANGEABLE
from open_evaluation.lock_record import EngineLock
from open_evaluation.release import EngineRecord, read_release
from open_evaluation.score_record import ScoreRecord
from open_evaluation.score_sources import ScoreError
from open_evaluation.window import Stop
from relock_repo import (
    DIGEST,
    WRONG,
    Change,
    build_wrong,
    correct,
    correct_wrongly,
    release_template,
    same_numbers,
    wrong_locks,
    wrong_template,
)
from score_repo import (
    BRANCH,
    CANCELLED,
    HISTORY,
    LATER,
    SCORE_TAG,
    SECOND_LOCK,
    STOP,
    WINDOW,
    ScorePlace,
    add_third_lock,
    copy_scoring,
)
from test_candidate import engine_candidate, make_wheel
from test_engine_release import kept, new_release, propose
from test_releases import release_text
from test_score_candidate import plan, section
from test_score_retry import fail_push

__all__ = ["release_template", "wrong_template"]  # fixtures


@pytest.fixture(scope="session")
def right(
    release_template: Place, tmp_path_factory: pytest.TempPathFactory
) -> tuple[ScoreRecord, ScoreRecord]:
    """The results of two cycles whose locks were recorded right."""
    return two_cycles(release_template, tmp_path_factory.mktemp("right"), {}, None)


@pytest.fixture
def wrong(wrong_template: ScorePlace, tmp_path: Path, no_flush: None) -> ScorePlace:
    return copy_scoring(wrong_template, tmp_path)


def score_unchecked(place: ScorePlace) -> score.Scored:
    """Score on a wrong record, as code without the check would."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(score, "_check_locked_run", lambda *args: None)
        patch.setattr(score, "differences", lambda *args: ())
        return place.score()


def merge_correction(place: ScorePlace, cycle: int) -> None:
    """Merge the pull request of the last correction of a cycle."""
    [*_, branch] = sorted(
        name.removeprefix("refs/heads/")
        for name in place.remote()
        if name.startswith(f"refs/heads/lock/cycle-{cycle:02d}-r")
    )
    place.to_main()
    git(place.repo, "fetch", "-q", "origin", branch)
    git(place.repo, "merge", "-q", "--no-ff", "-m", "Merge a correction", "FETCH_HEAD")
    git(place.repo, "push", "-q", "origin", "main")


def two_cycles(
    release: Place, folder: Path, changes: dict[int, Change], moment: tuple[str, int] | None
) -> tuple[ScoreRecord, ScoreRecord]:
    """Lock, count and score two cycles. At the moment, the lock of its cycle is corrected."""
    copy_place(release, folder)
    place = ScorePlace(folder)
    reached = []

    def reach(name: str) -> None:
        if moment is not None and moment[0] == name:
            reached.append(name)
            place.to_tag(moment[1])
            correct(place, moment[1])
            merge_correction(place, moment[1])

    with wrong_locks(changes):
        place.write_data(*HISTORY, CANCELLED)
        place.lock(1)
        place.merge_lock(1)
        reach("before the count")
        place.write_data(*HISTORY, CANCELLED, *WINDOW)
        assert run_count(place.data, place.records, lambda: at(date(2027, 3, 8))).stop is None
        reach("after the count")
        place.write_run(SECOND_LOCK, Stop(STOP, True, SECOND_LOCK, "a" * 12))
        place.lock(2, FakeClock(at(SECOND_LOCK)))
    place.merge_lock(2)
    place.write_export()
    reach("before the first score")
    place.to_tag(1)
    late = moment is not None and moment == ("after the first score", 1)
    first = (score_unchecked(place) if late else place.score()).record
    git(place.repo, "push", "-q", "origin", BRANCH)
    reach("after the first score")
    add_third_lock(place)
    second = place.score(2, clock=FakeClock(LATER)).record
    assert len(reached) == (moment is not None)
    assert first is not None and second is not None
    return first, second


# One lock with one wrong value.


def test_every_field_that_can_change_has_a_wrong_value_here() -> None:
    engine = {f"locked_release.{field.name}" for field in fields(EngineLock)}
    assert WRONG.keys() == (CHANGEABLE - {"locked_release"}) | engine


@pytest.mark.parametrize("name", WRONG)
def test_a_wrong_value_refuses_the_score_until_it_is_corrected(
    name: str,
    release_template: Place,
    right: tuple[ScoreRecord, ScoreRecord],
    tmp_path: Path,
    no_flush: None,
) -> None:
    place = build_wrong(release_template, tmp_path, {1: WRONG[name]})
    before = place.state()
    with pytest.raises(ScoreError, match="open-eval relock") as error:
        place.score()
    assert "not what the lock of cycle 1 fixed" in str(error.value)
    assert (place.runs(), place.state()) == ({}, before)
    done = correct(place)
    assert {one.partition(".")[0] for one in done.changed} == {name.partition(".")[0]}
    scored = place.score()
    assert same_numbers(scored.record, right[0])
    assert place.public_record() == scored.record


@pytest.mark.parametrize("submitter_check", [None, "nothing-found"])
def test_a_wrong_commit_is_no_difference_of_a_deviation(
    submitter_check: str | None, release_template: Place, tmp_path: Path, no_flush: None
) -> None:
    """The plan and the code are the locked ones, so there is nothing that a deviation changed."""
    place = build_wrong(release_template, tmp_path, {1: WRONG["commit"]})
    with pytest.raises(ScoreError, match="nothing differs"):
        place.score(deviation="Why.", submitter_check=submitter_check)


# Whole cycles.


@pytest.mark.parametrize(
    "moment",
    [
        ("before the count", 1),
        ("after the count", 1),
        ("before the first score", 1),
        ("after the first score", 1),
        ("before the first score", 2),
        ("after the first score", 2),
    ],
)
def test_both_cycles_get_their_results(
    moment: tuple[str, int],
    release_template: Place,
    right: tuple[ScoreRecord, ScoreRecord],
    tmp_path: Path,
    no_flush: None,
) -> None:
    found = two_cycles(release_template, tmp_path, {moment[1]: DIGEST}, moment)
    assert all(same_numbers(one, other) for one, other in zip(found, right, strict=True))


def test_two_corrections_in_a_row_give_the_same_result(
    wrong: ScorePlace, right: tuple[ScoreRecord, ScoreRecord]
) -> None:
    correct_wrongly(wrong, **{"METHOD.md": "0" * 64})
    with pytest.raises(ScoreError, match="METHOD.md: the sha256.*open-eval relock"):
        wrong.score()
    correct(wrong)
    assert same_numbers(wrong.score().record, right[0])


# The weekly count.


def test_the_count_uses_the_record_in_force(
    release_template: Place, tmp_path: Path, no_flush: None
) -> None:
    copy_place(release_template, tmp_path)
    place = ScorePlace(tmp_path)
    with wrong_locks({1: WRONG["locked_release.parameter_fingerprint"]}):
        place.write_data(*HISTORY, CANCELLED)
        place.lock(1)
    place.write_data(*HISTORY, CANCELLED, *WINDOW)

    def count() -> int:
        return run_count(place.data, place.records, lambda: at(date(2027, 3, 8))).eligible_in_window

    with pytest.raises(CountError, match="not the one that cycle 1 locked"):
        count()
    assert read_runs(place.store, 1) == []
    place.to_tag()
    correct(place)
    # The players of the window have five matches each before it, and it began on 2 March.
    eligible = count()
    assert eligible > 0
    assert [run.eligible_in_window for run in read_runs(place.store, 1)] == [eligible]


# A correction after the first locked run.


@pytest.fixture
def published(wrong: ScorePlace) -> ScorePlace:
    """The result came first, and then the record was corrected."""
    score_unchecked(wrong)
    done = correct(wrong)
    assert done.correction.first_score == "public"
    return wrong


def test_a_correction_after_the_result_makes_no_new_one(
    published: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    refs, log = published.remote(), published.runs()
    branch = git(published.repo, "rev-parse", BRANCH)

    def compute(*args: object, **options: object) -> None:
        raise AssertionError("a prediction was computed")

    monkeypatch.setattr(score, "build_cycle_data", compute)
    again = published.score()
    assert (again.tagged, again.commit) == (refs[SCORE_TAG], branch.strip())
    assert again.record == published.public_record()
    # Once the report is on main, there is nothing to finish either.
    published.merge({"cycles/01/report.md": "Read and merged.\n"}, pull=False)
    with pytest.raises(ScoreError, match="already has its result.*--deviation"):
        published.score()
    assert published.remote()[SCORE_TAG] == refs[SCORE_TAG]
    assert published.runs() == log


def test_a_result_that_was_never_published_is_repeated_after_the_correction(
    release_template: Place,
    right: tuple[ScoreRecord, ScoreRecord],
    tmp_path: Path,
    no_flush: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    place = build_wrong(release_template, tmp_path, {1: WRONG["commit"]})
    with monkeypatch.context() as patch, pytest.raises(ScoreError, match="does not show"):
        fail_push(patch, push=False, ask=True)
        score_unchecked(place)
    first = score.parse_score_record(place.store.run_file(1, 2, "report/score.json"), 1)
    assert correct(place).correction.first_score == "started"
    second = place.score()
    assert second.run == 3
    assert same_numbers(first, second.record)
    assert same_numbers(second.record, right[0])


# An engine candidate, and its later release.


def test_an_engine_release_is_checked_against_corrected_locks(
    release_template: Place,
    tmp_path: Path,
    no_flush: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    folder = tmp_path / "place"
    folder.mkdir()
    wheel = make_wheel(tmp_path / "engine.whl")
    release = read_release(release_template.repo / "release.json")
    candidate = asdict(engine_candidate(wheel, built_on=release))
    options = {"plan": plan("feature", candidate, "It is faster."), "wheel": wheel}
    changes = {1: WRONG["candidate"], 2: DIGEST}
    place = build_wrong(release_template, folder, changes, **options)
    for part in ("rating_shifts", "segments"):
        monkeypatch.setitem(BUILDERS, part, lambda data, part=part: section(part))
    with pytest.raises(ScoreError, match="the candidate: version.*open-eval relock"):
        place.score(candidate_wheel=wheel, index=lambda version: None)
    with pytest.raises(CandidateError, match="--candidate-wheel is needed"):
        correct(place)
    done = correct(place, candidate_wheel=wheel)
    assert "candidate.wheel_sha256" in done.changed
    place.to_tag(2)
    correct(place, 2)
    place.to_tag(1)
    place.score(candidate_wheel=wheel, index=lambda version: None)
    assert place.public_record().outcome == "evidence"

    propose(place, {"release.json": release_text(new_release(place))})
    # The installed engine stands for the new release, as in test_engine_release.py.
    monkeypatch.setattr(
        score_sources,
        "check_engine_against",
        lambda release, uv_lock, where: EngineRecord(release, "2" * 64),
    )
    record = check_engine_release(place.repo, place.records, 1)
    assert (record.matches, record.largest_difference) == (len(kept(place)), 0.0)
    git(place.repo, "clean", "-qfd")
    # It does read the corrections.
    (place.records / "corrections/cycle-02/r1.json").unlink()
    with pytest.raises(ScoreError, match="cycle-02-lock-r1, which this version cannot read"):
        check_engine_release(place.repo, place.records, 1)
