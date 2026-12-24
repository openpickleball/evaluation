# SPDX-License-Identifier: AGPL-3.0-or-later
"""window_counts.json can give the withheld chains by state, and withheld.csv stays the rule."""

import json
import re

import pytest

from conftest import withheld_row
from open_evaluation.records import Export
from open_evaluation.window_counts import (
    UnreadableCountsError,
    WindowCountsError,
    parse_window_counts,
)
from score_repo import WITHHELD, ScorePlace
from test_window_counts import START, STOP, counts_file, parse

FIELD = "withheld_window_chains"
# Two rows of one disputed chain and a held duplicate are in the window, a pending chain is not.
ROWS = (*WITHHELD, withheld_row(9100, 9100, played_on="2027-01-05", status_at_export="pending"))
HELD, DISPUTED = ({"state": state, "chains": 1} for state in ("held_duplicate", "disputed"))
PENDING = {"state": "pending", "chains": 1}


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


def test_a_file_that_does_not_give_them_says_nothing() -> None:
    assert getattr(parse(), FIELD) is None
    assert getattr(parse(**{FIELD: None}), FIELD) is None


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
def test_chains_that_agree_with_the_withheld_file_leave_the_report_to_it(
    listed: list[dict[str, object]], scoring: ScorePlace
) -> None:
    scoring.write_export(withheld=ROWS, **{FIELD: listed})
    text = scoring.report(scoring.score().commit)
    assert "| Disputed | 1 |" in text
    assert "| Pending | 0 |" in text


@pytest.mark.parametrize(
    "listed",
    [
        [],
        [HELD],
        [HELD, DISPUTED | {"chains": 2}],
        [HELD, DISPUTED, {"state": "moderator_voided", "chains": 1}],
        # The chain before the window is not the window's.
        [HELD, DISPUTED, PENDING],
    ],
)
def test_chains_that_do_not_agree_have_to_be_exported_again(
    listed: list[dict[str, object]], scoring: ScorePlace
) -> None:
    scoring.write_export(withheld=ROWS, **{FIELD: listed})
    check_refused(scoring, f"{FIELD} .*withheld.csv.*Export all files again")


def test_counts_without_a_withheld_file_are_refused_for_now(scoring: ScorePlace) -> None:
    scoring.write_export(withheld_sha256=None)
    check_refused(scoring, re.escape("withheld.csv is required (METHOD.md, section 2)"))


def test_null_is_refused_too_when_there_is_no_file_beside_it() -> None:
    data = json.dumps(counts_file(withheld_sha256=None)).encode()
    with pytest.raises(WindowCountsError, match="withheld.csv is required") as found:
        parse_window_counts(data, Export(b"matches", None), START, STOP)
    assert not isinstance(found.value, UnreadableCountsError)
