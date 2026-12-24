# SPDX-License-Identifier: AGPL-3.0-or-later
"""The branches that a real score makes pass the check that CI runs on them."""

import pytest

from conftest import git
from open_evaluation.cli import main
from score_repo import BRANCH, SCORE_TAG, ScorePlace


def check(place: ScorePlace, commit: str) -> int:
    """Run the command on the merge commit of a pull request, as CI does after its fetch."""
    git(place.repo, "fetch", "-q", "--tags", "origin")
    git(place.repo, "switch", "-q", "--detach", "origin/main")
    git(place.repo, "merge", "-q", "--no-ff", "-m", "Merge it", commit)
    return main(["check-cycles", "--repo", str(place.repo), "--base", "HEAD^1"])


def test_the_branches_of_a_score_and_a_deviation_pass(
    scoring: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    result = scoring.score()
    # The tag is only on origin, and CI fetches it.
    assert SCORE_TAG not in git(scoring.repo, "for-each-ref")
    deviation = scoring.score(deviation="To see it again.")
    assert check(scoring, scoring.remote()[BRANCH]) == 0
    assert check(scoring, result.commit) == 0
    assert check(scoring, deviation.commit) == 0
    # Both merged, and one public number changed.
    git(scoring.repo, "merge", "-q", "--no-ff", "-m", "Merge it", result.commit)
    git(scoring.repo, "push", "-q", "origin", "HEAD:main")
    table = scoring.repo / "cycles/01/rows.csv"
    table.write_text(table.read_text().replace("locked", "locked ", 1))
    git(scoring.repo, "commit", "-qam", "Change a number")
    changed = git(scoring.repo, "rev-parse", "HEAD").strip()
    capsys.readouterr()
    assert check(scoring, changed) == 1
    assert "cycles/01/rows.csv" in capsys.readouterr().err
