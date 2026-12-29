# SPDX-License-Identifier: AGPL-3.0-or-later
"""The check of the change caps in a deviation that runs on another release than the lock's.

The caps are the lock's, and the moves start at the values of the release that runs. The report
has to say so, because the result can be another one than from the locked values.
"""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from open_engine import Config

from conftest import git
from few_matches import make_parts, part
from lock_repo import Place
from open_evaluation.candidate_caps import build_change_caps
from open_evaluation.candidate_sections import BUILDERS
from open_evaluation.release import read_release
from score_repo import ScorePlace, build_scoring
from test_approved_move_texts import move_release
from test_caps_from_plan_to_report import other_values
from test_score_candidate import plan

DEVIATION = "cycles/01/deviation-1"
OTHER = (
    "This run scored another release than the one in the lock: engine 9.0.0 with the settings "
    "`v2`. The moves start at the values of that release, and not at those of the release in the "
    "lock. So a move can look smaller or larger here than it is from the lock."
)


@pytest.fixture
def scored(
    lock_template: Place, tmp_path: Path, no_flush: None, monkeypatch: pytest.MonkeyPatch
) -> Callable[[float], ScorePlace]:
    """Cycle 1 tests this k_min, and its locked run failed. The locked release has 0.2460."""
    make_parts(monkeypatch)
    monkeypatch.setitem(BUILDERS, "change_caps", build_change_caps)

    def build(k_min: float) -> ScorePlace:
        candidate = other_values(read_release(lock_template.repo / "release.json"), k_min=k_min)
        fields = plan("parameter-set", candidate)
        place = build_scoring(lock_template, tmp_path / "cycle", fields)
        place.fail_locked()
        return place

    return build


def shown(place: ScorePlace) -> str:
    commit = place.score(deviation="A newer release.").commit
    return part(place.report(commit, folder=DEVIATION), "Change caps")


def publish(monkeypatch: pytest.MonkeyPatch, k_min: float) -> None:
    """The release that runs has another k_min in its set v2."""
    other = replace(Config.published("v2"), k_min=k_min)
    monkeypatch.setattr(Config, "published", lambda name: other)


@pytest.mark.parametrize(
    ("running", "row"),
    [(0.06, "| `k_min` | 20% of the current value | 0.06 to 0.05 |"), (0.05, "moved no setting")],
)
def test_the_report_says_where_the_moves_start(
    running: float,
    row: str,
    scored: Callable[[float], ScorePlace],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """From the lock, the candidate is far past the cap of k_min."""
    place = scored(0.05)
    move_release(place, monkeypatch)
    publish(monkeypatch, running)
    text = shown(place)
    assert "the change caps of engine 1.2.0, the release in the lock" in text
    assert "past a cap" not in text and row in text
    assert OTHER in text


def test_a_deviation_on_the_locked_release_says_nothing_of_another(
    scored: Callable[[float], ScorePlace],
) -> None:
    place = scored(0.23)
    (place.repo / "METHOD.md").write_text("Another method.\n")
    git(place.repo, "commit", "-qam", "Change the method")
    text = shown(place)
    assert "0.24604316546762586 to 0.23 |" in text
    assert "another release" not in text and "This run scored" not in text
