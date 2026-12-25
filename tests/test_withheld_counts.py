# SPDX-License-Identifier: AGPL-3.0-or-later
"""window_counts.json gives the withheld chains by state, and the hash of no other file."""

import pytest

from open_evaluation.window_counts import UnreadableCountsError, WindowCountsError
from score_repo import ScorePlace
from test_window_counts import parse

FIELD = "withheld_window_chains"
HELD, DISPUTED = ({"state": state, "chains": 1} for state in ("held_duplicate", "disputed"))


def check_refused(place: ScorePlace, message: str) -> None:
    """Refused as an export to make again: nothing is logged and no deviation opens."""
    before = place.state()
    with pytest.raises(WindowCountsError, match=message) as found:
        place.score(submitter_check=None)
    assert not isinstance(found.value, UnreadableCountsError)
    assert place.state() == before
    assert place.runs() == {}


def test_the_chains_by_state_are_read() -> None:
    found = getattr(parse(**{FIELD: [HELD, DISPUTED]}), FIELD)
    assert [(one.state, one.chains) for one in found] == [("held_duplicate", 1), ("disputed", 1)]


def test_a_file_that_does_not_give_them_is_refused() -> None:
    with pytest.raises(WindowCountsError, match=f"{FIELD} must be a list"):
        parse(**{FIELD: None})


@pytest.mark.parametrize(
    ("listed", "message"),
    [
        ([HELD, HELD], f"{FIELD}.1 repeats a combination"),
        ([{"state": "pending", "chains": 0}], f"{FIELD}.0.chains must be 1 or more"),
    ],
)
def test_each_state_is_listed_once_and_with_a_chain(
    listed: list[dict[str, object]], message: str
) -> None:
    with pytest.raises(WindowCountsError, match=message):
        parse(**{FIELD: listed})


@pytest.mark.parametrize("listed", [[HELD, DISPUTED], [DISPUTED, HELD]])
def test_the_report_has_the_chains_of_every_state(
    listed: list[dict[str, object]], scoring: ScorePlace
) -> None:
    scoring.write_export(**{FIELD: listed})
    text = scoring.report(scoring.score().commit)
    assert "| Disputed | 1 |" in text
    assert "| Pending | 0 |" in text


def test_counts_with_the_hash_of_a_withheld_file_are_refused(scoring: ScorePlace) -> None:
    scoring.write_export(withheld_sha256="0" * 64)
    check_refused(scoring, "withheld_sha256 must be null")
