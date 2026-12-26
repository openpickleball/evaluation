# SPDX-License-Identifier: AGPL-3.0-or-later
"""Code in this repository that ends the program, which is not an Exception in Python."""

from dataclasses import replace
from typing import Any

import pytest

from conftest import player
from open_evaluation.candidate import IN_REPOSITORY, parity_holds
from score_data import RELEASE
from score_repo import ScorePlace
from shift_cycles import score_command
from test_candidate_ratings import in_repository, register
from test_rating_shifts_private import ANSWER, code_place, names_a_player, parts

__all__ = ["code_place", "parts"]  # fixtures

PARTS = ("predict", "ratings")


def break_part(monkeypatch: pytest.MonkeyPatch, part: str, error: BaseException) -> None:
    def fail(*given: Any) -> Any:
        raise error

    register(monkeypatch)
    entry = replace(IN_REPOSITORY["test"], **{part: fail})
    monkeypatch.setitem(IN_REPOSITORY, "test", entry)


@pytest.mark.parametrize("part", PARTS)
def test_an_exit_is_a_failed_run_that_shows_no_player(
    part: str,
    code_place: ScorePlace,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert score_command(code_place) == 0
    break_part(monkeypatch, part, SystemExit(player(1)))
    capsys.readouterr()
    try:
        code: object = score_command(code_place, *ANSWER)
    except SystemExit as error:
        code = f"ended by {error!r}"
    shown = capsys.readouterr()
    assert code == 2
    assert shown.err == "open-eval: the candidate's code failed: SystemExit: (code)\n"
    assert not names_a_player(f"{shown.out}{shown.err}")
    [failure] = code_place.records.rglob("failure.txt")
    assert failure.read_text() == "PredictionError"
    assert "refs/tags/cycle-01-score" not in code_place.remote()


@pytest.mark.parametrize("part", PARTS)
def test_the_maintainer_can_still_stop_a_run(
    part: str, code_place: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert score_command(code_place) == 0
    break_part(monkeypatch, part, KeyboardInterrupt())
    with pytest.raises(KeyboardInterrupt):
        score_command(code_place, *ANSWER)


@pytest.mark.parametrize("part", PARTS)
@pytest.mark.usefixtures("code_place")
def test_an_exit_is_a_failed_parity(part: str, monkeypatch: pytest.MonkeyPatch) -> None:
    break_part(monkeypatch, part, SystemExit(0))
    try:
        holds: object = parity_holds(in_repository(), RELEASE)
    except SystemExit as error:
        holds = f"ended by {error!r}"
    assert holds is False
    break_part(monkeypatch, part, KeyboardInterrupt())
    with pytest.raises(KeyboardInterrupt):
        parity_holds(in_repository(), RELEASE)
