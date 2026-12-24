# SPDX-License-Identifier: AGPL-3.0-or-later
"""The report says that each disputed chain is also withheld or unconfirmed, so it has to be."""

import pytest

from open_evaluation.window_counts import WindowCountsError
from score_repo import ScorePlace

WITHHELD = [{"state": "disputed", "chains": 1}]
UNCONFIRMED = [
    {"state": "disputed", "submitted_via": "user", "has_event": False, "chains": 2},
    {"state": "disputed", "submitted_via": "app", "has_event": True, "chains": 1},
    {"state": "pending", "submitted_via": "user", "has_event": False, "chains": 9},
]


def export(place: ScorePlace, state: str, chains: int) -> None:
    place.write_export(
        withheld_window_chains=WITHHELD,
        unconfirmed_window_matches=UNCONFIRMED,
        disputed_window_chains=[{"state": state, "chains": chains}],
    )


@pytest.mark.parametrize(
    ("state", "chains", "there"), [("disputed", 5, 4), ("dispute_expired", 1, 0)]
)
def test_disputed_chains_that_are_in_no_other_count_are_refused(
    state: str, chains: int, there: int, scoring: ScorePlace
) -> None:
    export(scoring, state, chains)
    before = scoring.state()
    with pytest.raises(
        WindowCountsError, match=f"disputed_window_chains.*{chains}.*{state}.* {there} "
    ):
        scoring.score(submitter_check=None)
    assert scoring.state() == before


def test_every_disputed_chain_can_be_withheld_or_unconfirmed(scoring: ScorePlace) -> None:
    export(scoring, "disputed", 4)
    scoring.score(submitter_check=None)
    assert len(scoring.runs()) == 1
