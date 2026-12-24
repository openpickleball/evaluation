# SPDX-License-Identifier: AGPL-3.0-or-later
"""A corrected lock of the previous cycle is named, and does not cost this cycle its result."""

import pytest

from conftest import git
from lock_repo import FakeClock
from score_repo import BRANCH, LATER, MAIN, ScorePlace, add_third_lock


@pytest.mark.parametrize(
    "tags", [(), ("cycle-01-lock-r1",), ("cycle-01-lock-r10", "cycle-01-lock-r2")]
)
def test_the_report_says_that_the_previous_lock_was_corrected(
    tags: tuple[str, ...], scoring: ScorePlace
) -> None:
    scoring.score()
    git(scoring.repo, "push", "-q", "origin", BRANCH)
    add_third_lock(scoring)
    for name in tags:
        git(scoring.origin, "update-ref", f"refs/tags/{name}", MAIN)
    scored = scoring.score(2, clock=FakeClock(LATER))
    text = scoring.report(scored.commit, folder="cycles/02")
    changes = text.split("## Changes since the previous cycle")[1].split("\n## ")[0]
    assert "The method (`METHOD.md`): not changed" in changes
    assert ("corrected" in changes) == bool(tags)
    if tags:
        in_order = sorted(tags, key=lambda name: int(name.rpartition("r")[2]))
        assert ", ".join(f"`{name}`" for name in in_order) in changes
        assert "original record" in changes
        assert "`cycle-01-lock`" in changes
