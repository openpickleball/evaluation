# SPDX-License-Identifier: AGPL-3.0-or-later
"""An export of the previous cycle that this code cannot read does not cost the next result."""

import shutil
from dataclasses import replace

import pytest

from conftest import match_id, player, withheld_row
from lock_repo import FakeClock
from open_evaluation.records import read_scoring_export
from open_evaluation.score_export import read_earlier
from open_evaluation.typed_json import encode
from score_repo import APP, HISTORY, LATER, WINDOW, ScorePlace, add_third_lock

# Only this row holds match 777 and player 77, and its games cannot be read.
ODD = WINDOW[4] | {
    "match_id": match_id(777),
    "submitter": player(77),
    "team_a": f"{player(77)};{player(2)}",
    "confirmed_by": f"{player(77)};{player(3)}",
    "games": "x",
}
FROM_APP = WINDOW[-1] | {"match_id": match_id(778)}
WITHHELD = [withheld_row(779, 779, played_on="2027-03-05")]


@pytest.fixture
def unreadable(scoring: ScorePlace) -> ScorePlace:
    """Newer code made a deviation of cycle 1, on an export that this code cannot read."""
    scoring.score(submitter_check=None)
    [look] = scoring.runs().values()
    shutil.rmtree(scoring.records / "scores/cycle-01")
    scoring.write_export((*HISTORY, *WINDOW, ODD, FROM_APP), WITHHELD)
    export = read_scoring_export(scoring.data)
    scoring.store.keep_export(export)
    run = replace(
        look,
        kind="deviation",
        reason="Newer code.",
        deviation_number=1,
        data_version=export.data_version,
        matches_sha256=export.matches_sha256,
        withheld_sha256=export.withheld_sha256,
        counts_sha256=export.counts_sha256,
        submitter_check="nothing-found",
        resamples=20,
    )
    scoring.store.add_run(1, encode(run))
    scoring.merge({"cycles/01/deviation-1/report.md": "Evidence.\n"}, pull=False)
    return scoring


def test_the_next_cycle_gets_its_result_and_says_why_nothing_was_compared(
    unreadable: ScorePlace,
) -> None:
    add_third_lock(unreadable)
    scored = unreadable.score(2, clock=FakeClock(LATER))
    text = unreadable.report(scored.commit, folder="cycles/02")
    assert (
        "The window of the previous cycle was not compared, because this version cannot read "
        "the export that it was scored on." in text
    )
    assert "is there" not in text.split("was not compared")[1].split("\n")[0]


@pytest.mark.parametrize("cycle", [1, 2])
def test_the_codes_of_such_an_export_are_still_known(cycle: int, unreadable: ScorePlace) -> None:
    """For the check of a reason, whether the run was of this cycle or of the one before."""
    codes = read_earlier(unreadable.store, cycle, None).codes
    assert {match_id(777), match_id(778), match_id(779), player(77), APP} <= codes
    assert {"E-TEST-0001", "C-TEST-0001"} <= codes
