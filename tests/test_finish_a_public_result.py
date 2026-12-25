# SPDX-License-Identifier: AGPL-3.0-or-later
"""The report of a public result passed every check before its push, so it can be finished."""

from pathlib import Path

import pytest

from conftest import git
from cycle_ends import ended
from lock_repo import FakeClock, Place
from open_evaluation import score as score_module
from open_evaluation.score import ScoreError
from score_repo import LATER, ScorePlace, add_third_lock, build_scoring
from test_ended_cycles_scored import REASON
from test_texts_and_older_codes import FULL, WITH_WORDS, WORDS

LATE_REASON = f"A failure of {WORDS} held it up."


def score_second(place: ScorePlace, **options: object) -> str:
    scored = place.score(2, clock=FakeClock(LATER), **options)
    return place.report(scored.commit, folder="cycles/02")


def stop_after_the_push(place: ScorePlace) -> None:
    def stop(*args: object, **given: object) -> None:
        raise OSError("the disk is full")

    with pytest.MonkeyPatch.context() as patch, pytest.raises(ScoreError, match="disk is full"):
        patch.setattr(score_module, "_commit_report", stop)
        score_second(place)
    assert "refs/tags/cycle-02-score" in place.remote()


@pytest.fixture
def late(lock_template: Place, tmp_path: Path, no_flush: None) -> ScorePlace:
    """The reason of the late lock of cycle 2 has two words that are a code of WITH_WORDS."""
    return build_scoring(lock_template, tmp_path, late_reason=LATE_REASON)


@pytest.mark.parametrize("last_is_public", [True, False])
def test_an_unpublished_deviation_of_the_cycle_before_does_not_stop_it(
    last_is_public: bool, late: ScorePlace
) -> None:
    late.merge(ended(1, REASON), pull=False)
    for number, public in ((1, not last_is_public), (2, last_is_public)):
        late.write_export(FULL if public else WITH_WORDS)
        scored = late.score(deviation="Try it.")
        if public:
            folder = f"cycles/01/deviation-{number}"
            text = late.report(scored.commit, folder=folder)
            late.merge({f"{folder}/report.md": text}, pull=False)
    add_third_lock(late)
    stop_after_the_push(late)
    assert LATE_REASON in score_second(late)


@pytest.mark.parametrize("what", ["run.json", "matches.csv"])
def test_a_damaged_record_of_the_cycle_before_does_not_stop_it(
    what: str, scoring: ScorePlace
) -> None:
    scoring.score()
    git(scoring.repo, "push", "-q", "origin", "refs/heads/score/cycle-01")
    add_third_lock(scoring)
    stop_after_the_push(scoring)
    [folder] = {scoring.store.export_folder(run.data_version) for run in scoring.runs().values()}
    paths = [scoring.store.run_folder(1, one) / "run.json" for one in scoring.runs()]
    for path in paths if what == "run.json" else [folder / "matches.csv"]:
        path.chmod(0o600)
        path.write_bytes(b"damaged")
    assert "# Cycle 02" in score_second(scoring)
