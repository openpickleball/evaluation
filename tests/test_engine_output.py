# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a candidate's engine prints is data from outside, whatever its shape."""

from pathlib import Path

import pytest

from open_evaluation.engine_run import Prediction, PredictionError, by_id, predict_candidate
from score_data import records_of
from test_candidate import CFG, engine_candidate, make_wheel
from test_cycle_data import small_ledger
from test_engine_run import START

# Ends the process of the engine with this text as its whole output.
PRINT = "import os, sys\nsys.stdout.write({!r})\nsys.stdout.flush()\nos._exit(0)\n"


@pytest.mark.parametrize(
    "output",
    [
        "5",
        "null",
        '{"M-TEST-0000-0001": 0.5}',
        '["abc"]',
        "[5]",
        '[["M-TEST-0000-0001", 0.5]]',
        '[["M-TEST-0000-0001", 0.5, 0.5, 0.5]]',
        "[[7, 0.5, 0.5]]",
        "[[null, 0.5, 0.5]]",
        "[[[], 0.5, 0.5]]",
        "[" * 100_000,
    ],
)
def test_json_of_another_shape_is_refused(output: str, tmp_path: Path) -> None:
    wheel = make_wheel(tmp_path / "engine.whl", edit=PRINT.format(output))
    with pytest.raises(PredictionError) as caught:
        predict_candidate(engine_candidate(wheel), records_of(small_ledger()), CFG, wheel, START)
    assert "TEST" not in str(caught.value)


@pytest.mark.parametrize("name", [7, None, ["M"]])
def test_a_match_id_that_is_not_text_is_refused(name: object) -> None:
    with pytest.raises(PredictionError, match="match id"):
        by_id([Prediction(name, 0.5, 0.5)])
