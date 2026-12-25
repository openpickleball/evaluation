# SPDX-License-Identifier: AGPL-3.0-or-later
"""What later reports owe to the deviations of an earlier cycle that nobody published."""

from datetime import timedelta

import pytest

from conftest import git
from cycle_ends import ended
from lock_repo import FakeClock
from open_evaluation.publish import IdentifierError
from score_repo import (
    AFTER,
    BRANCH,
    HISTORY,
    LATE,
    LATER,
    NOW,
    WINDOW,
    ScorePlace,
    add_third_lock,
    after_the_stop,
)
from test_ended_cycles_scored import REASON
from test_older_windows import THIRD_EXPORT
from test_score_deviation import change_method
from test_windows_after_ended_cycles import lock_the_fourth

FULL = (*HISTORY, LATE, *WINDOW, *AFTER)
SHORT = (*HISTORY, LATE, WINDOW[0], *WINDOW[3:], *AFTER)
# A code without digits. Without its separators only the export shows that it is one.
CLUB, HIDDEN = "C-WXYZ-QRST", "cwxyzqrst"
WITH_CLUB = (*SHORT, after_the_stop(700) | {"club": CLUB})
TITLE = "### Deviations of earlier cycles that are not public"


def deviation(place: ScorePlace, number: int, *, public: bool = False) -> None:
    scored = place.score(deviation=f"Try {number}.")
    if public:
        publish(place, number, scored.commit)


def publish(place: ScorePlace, number: int, commit: str) -> None:
    folder = f"cycles/01/deviation-{number}"
    place.merge({f"{folder}/report.md": place.report(commit, folder=folder)}, pull=False)


def next_report(place: ScorePlace) -> str:
    add_third_lock(place)
    scored = place.score(2, clock=FakeClock(LATER))
    return place.report(scored.commit, folder="cycles/02")


def named(text: str) -> list[str]:
    """The items of the list of deviations that are not public."""
    if TITLE not in text:
        return []
    part = text.split(f"{TITLE}\n")[1].split("\n#")[0]
    return [line.removeprefix("- ") for line in part.splitlines() if line.startswith("- ")]


def item(number: int, run: int, cycle: str = "01") -> str:
    return (
        f"Cycle {cycle}, deviation {number} (run {run}), {NOW:%Y-%m-%d %H:%M} UTC: a deviation "
        "run. It made its report, and that report is not public"
    )


# A deviation that made its report.


def test_one_that_was_seen_and_dropped_is_named(scoring: ScorePlace) -> None:
    scoring.fail_locked()
    change_method(scoring)
    scoring.score(deviation="A secret fix.")
    [number] = [n for n, run in scoring.runs().items() if run.kind == "deviation"]
    scoring.merge(ended(1, REASON), pull=False)
    text = next_report(scoring)
    assert named(text) == [item(1, number)]
    assert "A secret fix" not in text


def test_one_beside_a_result_is_named_too(scoring: ScorePlace) -> None:
    scoring.score()
    git(scoring.repo, "push", "-q", "origin", BRANCH)
    deviation(scoring, 1)
    [number] = [n for n, run in scoring.runs().items() if run.kind == "deviation"]
    assert named(next_report(scoring)) == [item(1, number)]


def test_only_those_without_a_report_on_main_are_named(scoring: ScorePlace) -> None:
    scoring.merge(ended(1, REASON), pull=False)
    for number, public in ((1, True), (2, False), (3, True), (4, False)):
        deviation(scoring, number, public=public)
    runs = {run.deviation_number: number for number, run in scoring.runs().items()}
    assert named(next_report(scoring)) == [item(2, runs[2]), item(4, runs[4])]


def test_one_that_made_no_report_is_not_named(scoring: ScorePlace) -> None:
    scoring.merge(ended(1, REASON), pull=False)
    scoring.fail_locked(deviation="It crashes.")
    assert TITLE not in next_report(scoring)


def test_an_ordinary_report_says_nothing_of_it(scoring: ScorePlace) -> None:
    scoring.score()
    git(scoring.repo, "push", "-q", "origin", BRANCH)
    text = next_report(scoring)
    assert TITLE not in text and "not public" not in text


def test_every_later_report_names_it_until_it_is_public(scoring: ScorePlace) -> None:
    """Also that of a deviation, and that of a cycle after the next one."""
    scoring.merge(ended(1, REASON), pull=False)
    commit = scoring.score(deviation="Try 1.").commit
    [number] = [n for n, run in scoring.runs().items() if run.kind == "deviation"]
    add_third_lock(scoring)
    scoring.score(2, clock=FakeClock(LATER))
    git(scoring.repo, "push", "-q", "origin", "refs/heads/score/cycle-02")
    again = scoring.score(2, clock=FakeClock(LATER), deviation="Once more.")
    text = scoring.report(again.commit, folder="cycles/02/deviation-1")
    assert named(text) == [item(1, number)]
    lock_the_fourth(scoring)
    third = scoring.score(3, clock=FakeClock(THIRD_EXPORT))
    first, second = named(scoring.report(third.commit, folder="cycles/03"))
    assert first == item(1, number)
    assert second.startswith("Cycle 02, deviation 1 (run ")
    publish(scoring, 1, commit)
    last = scoring.score(
        3, clock=FakeClock(THIRD_EXPORT + timedelta(hours=1)), deviation="Once more."
    )
    assert named(scoring.report(last.commit, folder="cycles/03/deviation-1")) == [second]


# The codes of its export.


@pytest.fixture(params=["not public", "public, and not the last"])
def club_known(request: pytest.FixtureRequest, scoring: ScorePlace) -> ScorePlace:
    """The club is only in the export of a deviation that the next report does not go by."""
    scoring.merge(ended(1, f"The matches of {HIDDEN} were wrong."), pull=False)
    if request.param == "not public":
        scoring.write_export(SHORT)
        deviation(scoring, 1, public=True)
        scoring.write_export(WITH_CLUB)
        deviation(scoring, 2)
    else:
        scoring.write_export(WITH_CLUB)
        deviation(scoring, 1, public=True)
        scoring.write_export(FULL)
        deviation(scoring, 2, public=True)
    return scoring


def test_a_declaration_with_its_code_is_not_repeated(club_known: ScorePlace) -> None:
    text = next_report(club_known)
    assert HIDDEN not in text
    assert "Its reason is in the file `cycles/01/ended.json`" in text


def test_the_reason_of_a_deviation_cannot_hold_its_code(club_known: ScorePlace) -> None:
    next_report(club_known)
    before = club_known.runs(2)
    with pytest.raises(IdentifierError):
        club_known.score(2, clock=FakeClock(LATER), deviation=f"Those of {HIDDEN} looked odd.")
    assert club_known.runs(2) == before
