# SPDX-License-Identifier: AGPL-3.0-or-later
import pytest

from open_evaluation.simulations import behavior
from open_evaluation.simulations.behavior import BehaviorSizes, replicate_recovery
from open_evaluation.simulations.rating import DEFAULTS


def test_an_equal_true_skill_is_still_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def equal_skill(rng: object, players: list[str]) -> dict[str, float]:
        return dict.fromkeys(players, 3.5)

    monkeypatch.setattr(behavior, "draw_skills", equal_skill)
    with pytest.raises(ValueError):
        replicate_recovery(0, 0, BehaviorSizes(pool_sizes=(8,), recovery_nights=1), DEFAULTS)
