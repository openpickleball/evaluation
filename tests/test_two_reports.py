# SPDX-License-Identifier: AGPL-3.0-or-later
"""Two reports of one cycle can give away a match by what differs between them.

METHOD.md section 14 has both published. So the tool warns, in the report and in the
command, whenever any set of matches that a report gives results for is another one.
"""

import re
import shutil
from datetime import timedelta

import pytest

from conftest import match_id, player
from score_repo import HISTORY, LATE, STOP, WINDOW, ScorePlace
from test_score_command import Run, run

__all__ = ["run"]  # a fixture

DOUBLES = WINDOW[0]
TOURNAMENT = {"match_type": "tournament", "event": "E-TEST-0001"}
WARNING = "Privacy warning."


def more(first: int, count: int, new: bool, **changes: str) -> list[dict[str, str]]:
    """Matches of the last day of the window, of known players or of four new ones each."""
    rows = []
    for number in range(first, first + count):
        names = [player(100 + 4 * number + n) if new else player(1 + n) for n in range(4)]
        rows.append(
            DOUBLES
            | {
                "match_id": match_id(number),
                "played_on": str(STOP),
                "team_a": ";".join(names[:2]),
                "team_b": ";".join(names[2:]),
                "confirmed_by": f"{names[0]};{names[2]}",
                "submitter": names[0],
            }
            | changes
        )
    return rows


BY_APP = {"submitted_via": "app", "submitter": "S-invented-app-1", "submitter_team": ""}
NEWCOMERS = more(500, 20, new=True)
DIFFERENT = {
    "a hidden group of tournament matches that is shown later": (
        [],
        more(600, 20, new=False, **TOURNAMENT),
    ),
    "the same scored set and three more matches of newcomers": (
        NEWCOMERS,
        more(700, 3, new=True, **BY_APP),
    ),
    "the same scored set and three more submissions by a team": (
        [],
        more(700, 3, new=True, rating_format="mixed_doubles"),
    ),
}


def second_report(
    place: ScorePlace, before: list[dict[str, str]], added: list[dict[str, str]]
) -> str:
    """Score, and give the report of a second run on an export with more matches."""
    place.write_export((*HISTORY, LATE, *WINDOW, *before))
    place.score()
    place.write_export((*HISTORY, LATE, *WINDOW, *before, *added))
    scored = place.score(deviation="A corrected export.")
    return place.report(scored.commit, folder="cycles/01/deviation-1")


@pytest.mark.parametrize("case", DIFFERENT)
def test_a_second_report_on_other_matches_warns(case: str, scoring: ScorePlace) -> None:
    text = second_report(scoring, *DIFFERENT[case])
    [line] = [one for one in text.splitlines() if WARNING in one]
    assert "not built on the same matches" in line
    # It tells no match, no code and no size.
    assert not re.search("[0-9]", line)


@pytest.mark.parametrize("added", [[], [DOUBLES | {"played_on": str(STOP + timedelta(days=1))}]])
def test_a_second_report_on_the_same_matches_does_not_warn(
    added: list[dict[str, str]], scoring: ScorePlace
) -> None:
    # The hash of an export with a later match is another one, and nothing in a report is.
    rows = [one | {"match_id": match_id(999)} for one in added]
    assert WARNING not in second_report(scoring, [], rows)


def test_the_command_asks_for_the_maintainer_before_a_second_report_is_published(
    scoring: ScorePlace, run: Run
) -> None:
    check = ("--submitter-check", "nothing-found")
    scoring.look()
    _, out, _ = run(scoring, *check)
    assert "maintainer agrees" not in out
    scoring.write_export((*HISTORY, LATE, *WINDOW, *more(600, 20, new=False)))
    scoring.look(deviation="A corrected export.")
    _, out, _ = run(scoring, *check, "--deviation", "A corrected export.")
    [line] = [one for one in out.splitlines() if one.startswith("WARNING")]
    assert "maintainer agrees" in line
    assert out.index(line) < out.index("push: git")
    assert not re.search("[0-9]", line)


def test_a_report_that_cannot_be_compared_warns_too(scoring: ScorePlace, run: Run) -> None:
    scoring.score()
    # The result is another machine's.
    shutil.rmtree(scoring.records / "scores")
    check = ("--submitter-check", "nothing-found")
    scoring.look(deviation="To see it again.")
    _, out, _ = run(scoring, *check, "--deviation", "To see it again.")
    [line] = [one for one in out.splitlines() if one.startswith("WARNING")]
    assert "could not be compared" in line
    text = scoring.report("score/cycle-01-deviation-1", folder="cycles/01/deviation-1")
    [line] = [one for one in text.splitlines() if WARNING in one]
    assert "could not be compared" in line


def test_a_result_after_another_machines_report_warns_each_time_that_it_is_finished(
    scoring: ScorePlace, run: Run
) -> None:
    scoring.merge({"cycles/01/deviation-1/report.md": "Evidence.\n"}, pull=False)
    check = ("--submitter-check", "nothing-found")
    scoring.look()
    for _ in range(2):
        _, out, _ = run(scoring, *check)
        [line] = [one for one in out.splitlines() if one.startswith("WARNING")]
        assert "could not be compared" in line
