# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the lock finds out about code whose predictions or ratings no score could use."""

from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any

import numpy as np
import pytest
from open_engine import Match, RatingFormat

from open_evaluation.candidate import IN_REPOSITORY, InRepository, parity_holds
from open_evaluation.predict import Ratings
from open_evaluation.standin import generate
from score_data import CFG, RELEASE
from test_candidate_ratings import code_predictions, code_ratings, in_repository, register


class Number(float):
    """It equals the float that it is made from, and is of another type."""


@pytest.fixture(autouse=True)
def short(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("open_evaluation.candidate.generate", lambda seed: generate(seed)[:60])


def with_values(ratings: Ratings, change: Any) -> dict[str, dict[str, Any]]:
    return {
        form: {name: change(value) for name, value in found.items()}
        for form, found in ratings.items()
    }


@pytest.mark.parametrize("kind", [np.float64, Number])
def test_ratings_that_no_score_takes_do_not_pass(
    kind: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    register(monkeypatch, lambda *given: with_values(code_ratings(*given), kind))
    assert not parity_holds(in_repository(), RELEASE)


@pytest.mark.parametrize("kind", [np.float64, Number])
def test_predictions_that_no_score_takes_do_not_pass(
    kind: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    def predictions(*given: Any) -> Any:
        return [replace(one, expected=kind(one.expected)) for one in code_predictions(*given)]

    entry = InRepository(predictions, {"start": CFG.default_rating}, True, code_ratings)
    monkeypatch.setitem(IN_REPOSITORY, "test", entry)
    assert not parity_holds(in_repository(), RELEASE)


def test_singles_that_are_not_those_of_the_release_do_not_pass(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def ratings(*given: Any) -> Any:
        found = code_ratings(*given)
        return found | with_values({"singles": found["singles"]}, lambda value: value + 0.1)

    register(monkeypatch, ratings)
    assert not parity_holds(in_repository(), RELEASE)


def test_only_the_ratings_are_compared_on_singles_too(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Sequence[Match]] = {}

    def predictions(ledger: Sequence[Match], cfg: Any, setting: Mapping[str, Any]) -> Any:
        seen["predict"] = ledger
        return code_predictions(ledger, cfg, setting)

    def ratings(ledger: Sequence[Match], *given: Any) -> Any:
        seen["ratings"] = ledger
        return code_ratings(ledger, *given)

    entry = InRepository(predictions, {"start": CFG.default_rating}, True, ratings)
    monkeypatch.setitem(IN_REPOSITORY, "test", entry)
    assert parity_holds(in_repository(), RELEASE)
    generated = [record.match for record in generate(1)[:60]]
    assert seen["predict"] == generated
    singles = [one for one in seen["ratings"] if one.rating_format is RatingFormat.SINGLES]
    assert len({name for one in singles for name in (*one.team_a, *one.team_b)}) >= 10
    assert [one for one in seen["ratings"] if one not in singles] == generated
    assert len({one.match_id for one in seen["ratings"]}) == len(seen["ratings"])
