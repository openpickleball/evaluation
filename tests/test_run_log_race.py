# SPDX-License-Identifier: AGPL-3.0-or-later
"""Another run that is logged between the checks of a run and its own record."""

from collections.abc import Callable

import pytest

from open_evaluation import OpenEvalError, score
from open_evaluation.records import Records, read_export
from score_repo import HISTORY, WINDOW, ScorePlace
from test_score_deviation import change_method


def once(action: Callable[[], object], real: Callable[..., object]) -> Callable[..., object]:
    """The real function, which first runs the action on its first call."""
    waiting = [action]

    def call(*args: object, **options: object) -> object:
        if waiting:
            waiting.pop()()
        return real(*args, **options)

    return call


def test_a_run_on_another_export_after_the_checks_stops_the_locked_run(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    def other() -> None:
        scoring.write_export((*HISTORY, *WINDOW))
        scoring.score(submitter_check=None)

    before = scoring.remote()
    checked = read_export(scoring.data).data_version
    monkeypatch.setattr(score, "changes_between", once(other, score.changes_between))
    with pytest.raises(OpenEvalError, match="Run score again"):
        scoring.score()
    assert [run.kind for run in scoring.runs().values()] == ["submitters"]
    assert scoring.remote() == before
    # The log is read before the export is kept, so nothing is left of the refused run.
    assert checked not in scoring.store.exports()


def test_two_deviations_never_get_one_number(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    scoring.fail_locked()
    change_method(scoring)
    # The other run comes at the last moment: after the log was read for the last time.
    other = once(lambda: scoring.score(deviation="The other."), Records.keep_export)
    monkeypatch.setattr(Records, "keep_export", other)
    with pytest.raises(OpenEvalError, match="Run score again"):
        scoring.score(deviation="This one.")
    assert [run.deviation_number for run in scoring.runs().values()] == [None, None, 1]
