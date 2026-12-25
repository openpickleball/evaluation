# SPDX-License-Identifier: AGPL-3.0-or-later
"""The export of a fitted value whose plan a late lock replaced, once later cycles are locked."""

import json
from datetime import date, timedelta

import pytest

from conftest import git
from cycle_ends import activity, ended
from lock_repo import FIRST_LOCK, FakeClock, at
from open_evaluation.retention import DAYS_AFTER_REPORT
from open_evaluation.window import Stop
from score_repo import HISTORY, WINDOW, ScorePlace
from test_replaced_plans import SECOND, fitted, is_due

__all__ = ["fitted"]  # a fixture

THIRD = SECOND + timedelta(weeks=1)


def test_it_stays_90_days_after_the_declaration(
    fitted: tuple[ScorePlace, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    place, version = fitted
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"{SECOND}T09:00:00+00:00")
    plan = json.loads(git(place.repo, "show", "cycle-01-lock~2:cycles/01/cycle.json"))
    text = git(place.repo, "show", "cycle-01-lock~2:cycles/01/plan.md")
    place.to_main()
    place.merge_lock(1)
    place.merge(
        ended(1)
        | {"cycles/02/plan.md": text, "cycles/02/cycle.json": json.dumps(plan | {"cycle": 2})}
    )
    late = activity({1: FIRST_LOCK})
    second = place.lock(2, FakeClock(at(SECOND)), lock_times=late).record
    assert second.standard_plan_reason == "stale_plan"
    place.merge_lock(2)
    place.write_data(*HISTORY, *WINDOW[:6])
    stop = Stop(date(2027, 3, 12), True, THIRD, "a" * 12)
    place.write_run(THIRD, stop, cycle=2)
    place.lock(3, FakeClock(at(THIRD)), lock_times=late)
    last = SECOND + timedelta(days=DAYS_AFTER_REPORT)
    assert not is_due(place, version, last)
    assert is_due(place, version, last + timedelta(days=1))
