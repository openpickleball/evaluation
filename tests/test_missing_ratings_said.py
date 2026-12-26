# SPDX-License-Identifier: AGPL-3.0-or-later
"""When only the candidate's code lacks something, a message does not blame this package."""

from pathlib import Path

import pytest

from conftest import git
from lock_repo import Place
from new_settings import same_ratings
from open_evaluation.candidate import IN_REPOSITORY, InRepository
from open_evaluation.candidate_sections import BUILDERS
from open_evaluation.check_cycles import plans_that_must_wait
from open_evaluation.score_sources import ScoreError
from open_evaluation.standin import generate
from score_repo import build_scoring
from shift_cycles import real_parts
from test_check_cycles import plan_files, problems
from test_lock import in_repository
from test_score_candidate import plan

__all__ = ["problems"]  # a fixture

NO_RATINGS = (
    "This part is missing, because the candidate's code gives no ratings: the rating-shift summary."
)
CANNOT = "because the code cannot make them yet"
WAITS = (
    "cycles/01/cycle.json: the candidate's code gives no ratings, so no report can say how far it "
    "moves them, and a cycle with it has to wait. Give its entry in IN_REPOSITORY a function "
    "ratings, and update package_sha256 in the plan: cycles/README.md, Candidates"
)


@pytest.fixture(autouse=True)
def without_ratings(monkeypatch: pytest.MonkeyPatch, no_flush: None) -> None:
    real_parts(monkeypatch)
    monkeypatch.setattr("open_evaluation.candidate.generate", lambda seed: generate(seed)[:60])
    monkeypatch.setitem(IN_REPOSITORY, "test", InRepository(same_ratings, {"w": 0.5}, True))


def report_of_a_deviation(template: Place, folder: Path) -> str:
    fields = plan("parameter-set", in_repository(template))
    place = build_scoring(template, folder / "cycle", fields)
    # Without a refused locked run no deviation runs before the result.
    with pytest.raises(ScoreError, match="cannot make these parts"):
        place.score()
    (place.repo / "METHOD.md").write_text("Another method.\n")
    git(place.repo, "commit", "-qam", "Change the method")
    scored = place.score(deviation="Newer code.")
    return place.report(scored.commit, folder="cycles/01/deviation-1")


def test_the_report_names_the_code_of_the_candidate(lock_template: Place, tmp_path: Path) -> None:
    text = report_of_a_deviation(lock_template, tmp_path)
    assert f"**This report is not complete.** {NO_RATINGS}" in text
    assert CANNOT not in text


def test_the_report_still_says_what_this_package_lacks(
    lock_template: Place, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delitem(BUILDERS, "segments")
    text = report_of_a_deviation(lock_template, tmp_path)
    others = "the results by match type, club and rating band."
    assert f"These parts are missing, {CANNOT}: {others} {NO_RATINGS}" in text


def test_the_check_says_what_to_do(
    place: Place, problems: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    problems(plan_files(place, rule="parameter-set", candidate=in_repository(place)))
    assert plans_that_must_wait(place.repo) == [WAITS]
    monkeypatch.delitem(BUILDERS, "segments")
    first, second = plans_that_must_wait(place.repo)
    assert first.endswith(
        "cannot make these parts of its report yet: the results by match type, club and rating band"
    )
    assert second == WAITS
