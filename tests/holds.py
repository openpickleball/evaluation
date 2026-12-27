# SPDX-License-Identifier: AGPL-3.0-or-later
"""The hold on the candidate team-weight, for the tests of what comes after it."""

from dataclasses import replace

import pytest

from open_evaluation.candidate import IN_REPOSITORY


def lift_the_hold(monkeypatch: pytest.MonkeyPatch) -> None:
    """Have the code go on as it does without a hold, so that its later steps stay tested."""
    monkeypatch.setitem(
        IN_REPOSITORY, "team-weight", replace(IN_REPOSITORY["team-weight"], on_hold=None)
    )
