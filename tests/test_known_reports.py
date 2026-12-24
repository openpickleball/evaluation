# SPDX-License-Identifier: AGPL-3.0-or-later
"""A published deviation is only known when this machine has the run that made it."""

import pytest

from conftest import git
from open_evaluation import score
from open_evaluation.published_sets import Compared
from score_repo import ScorePlace

FOLDER = "cycles/01/deviation-1"
AGAIN = "To see it again."
SAME, UNKNOWN = Compared(), Compared(unknown=True)


def published(place: ScorePlace) -> dict[str, str]:
    """The files of this machine's first deviation, as its branch has them."""
    branch = "score/cycle-01-deviation-1"
    names = git(place.repo, "ls-tree", "-r", "--name-only", branch, f"{FOLDER}/").split()
    return {name: git(place.repo, "show", f"{branch}:{name}") for name in names}


def test_a_number_that_a_failed_run_of_this_machine_took_is_not_known(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: object, **options: object) -> None:
        raise ValueError("no table")

    scoring.score()
    with monkeypatch.context() as patch, pytest.raises(ValueError, match="no table"):
        patch.setattr(score, "build_table", fail)
        scoring.score(deviation=AGAIN)
    scoring.merge({f"{FOLDER}/report.md": "Another machine's.\n"}, pull=False)
    assert scoring.score(deviation=AGAIN).compared == UNKNOWN


@pytest.mark.parametrize("name", ["information.csv", "rows.csv"])
def test_another_report_with_the_number_of_this_machines_is_not_known(
    name: str, scoring: ScorePlace
) -> None:
    scoring.score()
    scoring.score(deviation=AGAIN)
    files = published(scoring)
    changed = {f"{FOLDER}/{name}": files[f"{FOLDER}/{name}"].replace("0.", "0.1", 1)}
    assert changed.items().isdisjoint(files.items())
    scoring.merge(files | changed, pull=False)
    assert scoring.score(deviation=AGAIN).compared == UNKNOWN


def test_a_report_of_this_machine_is_known_after_its_words_were_changed(
    scoring: ScorePlace,
) -> None:
    scoring.score()
    scoring.score(deviation=AGAIN)
    git(scoring.repo, "push", "-q", "origin", "score/cycle-01-deviation-1")
    assert scoring.score(deviation=AGAIN).compared == SAME
    files = published(scoring)
    files[f"{FOLDER}/report.md"] += "Read through.\n"
    scoring.merge(files, pull=False)
    assert scoring.score(deviation=AGAIN).compared == SAME


def test_a_branch_of_another_machine_on_origin_is_not_known(scoring: ScorePlace) -> None:
    scoring.score()
    branch = "refs/heads/score/cycle-01-deviation-1"
    git(scoring.origin, "update-ref", branch, "refs/heads/main")
    assert scoring.score(deviation=AGAIN).compared == UNKNOWN
