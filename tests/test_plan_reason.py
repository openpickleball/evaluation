# SPDX-License-Identifier: AGPL-3.0-or-later
"""A lock fixes the reason in its plan, so it refuses one that no report could show."""

import pytest

from conftest import match_id, player
from lock_repo import Place
from open_evaluation.publish import IdentifierError
from open_evaluation.terms import ForbiddenTermError
from test_lock import merge_plan

BAD = [
    (f"The match {match_id(1)} was wrong.", IdentifierError),
    # A match after the lock date, and a player without separators.
    (f"See {match_id(3).lower()}.", IdentifierError),
    (f"See {player(1).replace('-', '')}.", IdentifierError),
    ("Zebra crossing.", ForbiddenTermError),
]


@pytest.mark.parametrize(("reason", "error"), BAD)
def test_a_lock_refuses_a_plan_whose_reason_no_report_could_show(
    reason: str, error: type[Exception], place: Place
) -> None:
    merge_plan(place, reason=reason)
    before = (place.state(), sorted(place.records.rglob("*")))
    with pytest.raises(error, match="cycle.json"):
        place.lock()
    assert (place.state(), sorted(place.records.rglob("*"))) == before


def test_a_reason_that_only_looks_like_a_code_stops_a_lock(place: Place) -> None:
    """No export names a withheld match, so it can be the code of one."""
    merge_plan(place, reason="See M-ABCD-0000-0101.")
    before = (place.state(), sorted(place.records.rglob("*")))
    with pytest.raises(IdentifierError, match="form of a code"):
        place.lock()
    assert (place.state(), sorted(place.records.rglob("*"))) == before
