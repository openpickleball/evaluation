# SPDX-License-Identifier: AGPL-3.0-or-later
"""Sentences and lists that also have to be true after a cycle that ended without a result."""

import pytest

from cycle_ends import ended
from lock_repo import Place
from open_evaluation import engine_release
from open_evaluation.check_cycles import check_cycles
from score_repo import ScorePlace
from test_ended_cycles_scored import REASON, stop_a_run
from test_engine_release import check, engine_template, evidence, evidence_template, installed
from test_late_locks_scored import scored_after_late_ones

__all__ = ["engine_template", "evidence", "evidence_template", "installed"]  # fixtures


@pytest.mark.parametrize("late", [1, 2])
def test_a_report_after_late_locks_only_does_not_deny_them(
    late: int, place: Place, no_flush: None
) -> None:
    text = scored_after_late_ones(ScorePlace(place.folder), late)
    assert "no earlier lock" not in text and "This is the first cycle" not in text
    assert "No lock before this one counts, so there is none to compare with." in text


def test_a_deviation_with_nothing_before_it_is_no_rerun(scoring: ScorePlace) -> None:
    scoring.merge(ended(1, REASON), pull=False)
    scored = scoring.score(deviation="Another machine.")
    text = scoring.report(scored.commit, folder="cycles/01/deviation-1")
    assert "Nothing that the lock fixed was changed" in text
    assert "rerun" not in text


def test_a_deviation_after_a_locked_run_is_a_rerun(scoring: ScorePlace) -> None:
    stop_a_run(scoring, "build_cycle_data", KeyboardInterrupt())
    scoring.merge(ended(1, REASON), pull=False)
    scored = scoring.score(deviation="Another machine.")
    text = scoring.report(scored.commit, folder="cycles/01/deviation-1")
    assert "It is a rerun." in text


def test_the_check_names_every_file_that_a_cycle_without_a_result_can_have(
    scoring: ScorePlace,
) -> None:
    scoring.to_main()
    scoring.merge({"cycles/01/report.md": "By hand.\n"})
    [problem] = check_cycles(scoring.repo, "HEAD^1")
    assert "ended.json" in problem


@pytest.mark.usefixtures("installed")
def test_the_check_of_a_release_leaves_late_locks_out(
    evidence: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence.merge(ended(2), pull=False)
    real, given = engine_release.read_locks, []

    def spy(*args: object) -> object:
        given.append(args[4] if len(args) > 4 else None)
        return real(*args)

    monkeypatch.setattr(engine_release, "read_locks", spy)
    assert check(evidence).cycle == 1
    assert given == [frozenset({2})]
