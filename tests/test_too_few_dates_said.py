# SPDX-License-Identifier: AGPL-3.0-or-later
"""A report without an interval gives the true reason for it: too few dates, not too few matches."""

import pytest
from open_engine import MatchType

import segment_data
from few_matches import part
from open_evaluation.cycle_report import render
from report_data import result_of
from segment_data import Played, cycle


@pytest.mark.parametrize("dates", [2, 3, 4, 29])
def test_many_matches_on_few_dates_are_not_called_too_few(
    dates: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same four players are in every match."""
    monkeypatch.setattr(segment_data, "GROUPS", 1)
    played = [Played(MatchType.LEAGUE, day=11 + n % dates, won=n % 4 > 1) for n in range(60)]
    text = part(render(result_of(cycle(played, "none")))["report.md"], "In plain language")
    assert "60 matches were scored." in text
    assert "too few matches" not in text
    assert (
        "The scored matches are on too few dates to show an interval, so this report does not say "
        "which of the two predicted better."
    ) in text
