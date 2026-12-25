# SPDX-License-Identifier: AGPL-3.0-or-later
"""A cycle that is declared ended because its run cannot finish, and the next one."""

from datetime import timedelta

import pytest

from conftest import git
from cycle_ends import ended
from lock_repo import TERM, FakeClock
from open_evaluation.ended import EndedError
from open_evaluation.score import ScoreError
from open_evaluation.score_record import ScoreRecord
from score_repo import (
    AFTER,
    HISTORY,
    LATE,
    LATER,
    SCORE_TAG,
    WINDOW,
    ScorePlace,
    add_third_lock,
)
from test_score_deviation import change_method

REASON = "The locked code needs more memory than any machine we have."
FILE = "cycles/01/ended.json"


def second_clock() -> FakeClock:
    return FakeClock(LATER + timedelta(hours=1))


def refused(place: ScorePlace, match: str, cycle: int = 1, **options: object) -> None:
    """The score is refused, and it leaves everything as it was."""
    before = place.state()
    with pytest.raises(ScoreError, match=match):
        place.score(cycle, **options)
    assert place.state() == before


def stop_a_run(place: ScorePlace, where: str, error: BaseException) -> None:
    """Score cycle 1, and have this error end the run at a function of score."""

    def fail(*args: object, **given: object) -> None:
        raise error

    with pytest.MonkeyPatch.context() as patch, pytest.raises(type(error)):
        patch.setattr(f"open_evaluation.score.{where}", fail)
        place.score()


@pytest.fixture
def killed(scoring: ScorePlace) -> ScorePlace:
    """The locked run of cycle 1 was killed, and cycle 2 can be scored."""
    stop_a_run(scoring, "build_cycle_data", KeyboardInterrupt())
    add_third_lock(scoring)
    return scoring


@pytest.fixture
def unpublished(scoring: ScorePlace) -> ScorePlace:
    """The locked run of cycle 1 made its report, its push failed, and cycle 2 can be scored."""
    stop_a_run(scoring, "_push", ScoreError("the push failed"))
    add_third_lock(scoring)
    return scoring


def back_to_the_first(place: ScorePlace) -> None:
    place.to_tag()
    place.write_export()


def second_report(place: ScorePlace) -> str:
    return place.report(place.score(2, clock=second_clock()).commit, folder="cycles/02")


# The next cycle.


def test_the_next_cycle_waits_for_the_declaration_and_gives_its_reason(killed: ScorePlace) -> None:
    refused(killed, "Score it first", 2, clock=second_clock(), submitter_check=None)
    killed.merge(ended(1, REASON), pull=False)
    text = second_report(killed)
    assert "Cycle 01 was declared ended without a result" in text
    assert f"`{FILE}`" in text and REASON in text


def test_without_a_declaration_the_report_names_none(
    scored_place: ScorePlace,
) -> None:
    add_third_lock(scored_place)
    assert "was declared ended" not in second_report(scored_place)


def test_a_reason_that_the_report_cannot_show_is_left_in_its_file(killed: ScorePlace) -> None:
    killed.merge(ended(1, f"The {TERM} broke."), pull=False)
    text = second_report(killed)
    assert f"Its reason is in the file `{FILE}`" in text and TERM not in text


def test_a_declaration_that_is_not_valid_stops_the_score(killed: ScorePlace) -> None:
    killed.merge(ended(1, "Locked  late"), pull=False)
    before = killed.state()
    with pytest.raises(EndedError, match=f"{FILE} on main.*exactly"):
        killed.score(2, clock=second_clock())
    assert killed.state() == before


# The cycle itself.


@pytest.mark.parametrize("options", [{}, {"submitter_check": None}])
def test_the_cycle_gets_no_result_any_more(options: dict[str, object], killed: ScorePlace) -> None:
    killed.merge(ended(1, REASON), pull=False)
    back_to_the_first(killed)
    refused(killed, "ended without a result", **options)
    assert SCORE_TAG not in killed.remote()


def test_a_deviation_can_follow_a_declaration_without_a_failed_run(killed: ScorePlace) -> None:
    back_to_the_first(killed)
    refused(killed, "without --deviation", deviation="A larger machine ran it.")
    killed.merge(ended(1, REASON), pull=False)
    # The same code on another machine, for example. It is evidence only.
    evidence = killed.score(deviation="A larger machine ran it.")
    assert evidence.record is None and SCORE_TAG not in killed.remote()
    text = killed.report(evidence.commit, folder="cycles/01/deviation-1")
    assert "Cycle 01 was declared ended without a result" in text and REASON in text


def test_a_deviation_on_changed_code_can_follow_it_too(killed: ScorePlace) -> None:
    killed.merge(ended(1, REASON), pull=False)
    back_to_the_first(killed)
    change_method(killed)
    assert killed.score(deviation="The new code needs less memory.").record is None


def test_a_deviation_after_it_takes_the_export_that_the_locked_code_read(
    killed: ScorePlace,
) -> None:
    killed.merge(ended(1, REASON), pull=False)
    killed.to_tag()
    killed.write_export((*HISTORY, LATE, *WINDOW[1:], *AFTER))
    refused(killed, "that export only", deviation="Another export.")


# A run that made its report.


def test_a_declaration_beside_a_finished_run_does_not_count(unpublished: ScorePlace) -> None:
    unpublished.merge(ended(1, "Nobody likes it."), pull=False)
    refused(unpublished, f"{FILE}.*does not count.*Score cycle 1 again", 2, clock=second_clock())
    second = {path.name: path.read_bytes() for path in unpublished.data.iterdir()}
    back_to_the_first(unpublished)
    record = unpublished.score().record
    assert isinstance(record, ScoreRecord) and SCORE_TAG in unpublished.remote()
    for name, data in second.items():
        (unpublished.data / name).write_bytes(data)
    unpublished.to_tag(2)
    assert "declared ended" not in second_report(unpublished)


def test_a_finished_run_that_is_not_public_stops_the_next_cycle(unpublished: ScorePlace) -> None:
    refused(unpublished, "has made its report.*Score cycle 1 again", 2, clock=second_clock())


def test_a_deviation_on_main_does_not_stand_for_a_finished_run(unpublished: ScorePlace) -> None:
    unpublished.merge({"cycles/01/deviation-1/report.md": "Evidence.\n"}, pull=False)
    refused(unpublished, "has made its report.*Score cycle 1 again", 2, clock=second_clock())


def test_a_run_that_failed_after_it_wrote_its_report_is_finished(killed: ScorePlace) -> None:
    killed.store.write_run_file(1, len(killed.runs()), "report/report.md", b"A report.")
    killed.store.write_run_file(1, len(killed.runs()), "failure.txt", b"OSError")
    killed.merge(ended(1, REASON), pull=False)
    refused(killed, f"{FILE}.*does not count.*Score cycle 1 again", 2, clock=second_clock())


def test_the_result_stands_when_both_came_at_the_same_moment(scored_place: ScorePlace) -> None:
    add_third_lock(scored_place)
    scored_place.merge(ended(1, REASON), pull=False)
    assert "was declared ended" not in second_report(scored_place)
    assert "cycle-01-score" in git(scored_place.origin, "tag", "--list")
