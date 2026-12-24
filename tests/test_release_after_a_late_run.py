# SPDX-License-Identifier: AGPL-3.0-or-later
"""The export of a late run is held for its own 90 days, and so is the check of a release on it."""

from datetime import date

import pytest

from conftest import git
from lock_repo import FakeClock, at
from open_evaluation.engine_release import EngineReleaseError, check_engine_release
from score_repo import ScorePlace
from test_engine_release import engine_template, evidence, evidence_template, installed

__all__ = ["engine_template", "evidence", "evidence_template", "installed"]  # fixtures


def old_deviation_report(place: ScorePlace, day: date) -> None:
    """Bring the report of a deviation onto main on a day, long before the scored run."""
    head = git(place.repo, "rev-parse", "HEAD").strip()
    git(place.repo, "fetch", "-q", "origin")
    git(place.repo, "switch", "-q", "--detach", "origin/main")
    report = place.repo / "cycles/01/deviation-1/report.md"
    report.parent.mkdir(parents=True)
    report.write_text("A report.\n")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("GIT_COMMITTER_DATE", f"{day}T12:00:00+00:00")
        git(place.repo, "add", "-A")
        git(place.repo, "commit", "-qm", "Add a report")
        git(place.repo, "push", "-q", "origin", "HEAD:main")
        git(place.repo, "switch", "-q", "--detach", head)
        git(place.repo, "merge", "-q", "--no-ff", "-m", "Update", "origin/main")


@pytest.mark.usefixtures("installed")
def test_the_days_start_with_the_later_of_the_report_and_the_run(evidence: ScorePlace) -> None:
    """The run was on 2027-04-13, and its own report is not on main."""
    old_deviation_report(evidence, date(2027, 1, 4))

    def check(day: date) -> int:
        clock = FakeClock(at(day))
        return check_engine_release(evidence.repo, evidence.records, 1, clock=clock).cycle

    with pytest.raises(EngineReleaseError, match="90 days"):
        check(date(2027, 7, 13))
    assert check(date(2027, 7, 12)) == 1
