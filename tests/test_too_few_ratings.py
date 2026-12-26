# SPDX-License-Identifier: AGPL-3.0-or-later
"""A cycle with too few matches has no part with ratings, so nothing asks for any."""

import pytest

from open_evaluation.cycle_data import CycleData, build_cycle_data
from score_data import CFG, LOCK, STOP, plan_with, records_of, small_ledger, wide_ledger
from test_candidate_ratings import code_ratings, in_repository, register


def data_of(ledger: list) -> CycleData:
    return build_cycle_data(
        records_of(ledger),
        lock_date=LOCK,
        stop=STOP,
        cfg=CFG,
        plan=plan_with(in_repository()),
        wheel=None,
    )


def test_ratings_that_fail_do_not_take_the_outcome_away(monkeypatch: pytest.MonkeyPatch) -> None:
    register(monkeypatch, lambda *given: 1 / 0)
    data = data_of(small_ledger())
    assert data.too_few
    assert (data.locked_ratings, data.candidate_ratings) == (None, None)


def test_a_cycle_with_enough_matches_has_them(monkeypatch: pytest.MonkeyPatch) -> None:
    register(monkeypatch, code_ratings)
    data = data_of(wide_ledger())
    assert not data.too_few
    assert data.locked_ratings is not None and data.candidate_ratings is not None
