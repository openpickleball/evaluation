# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a candidate's code or engine can hand over that is no prediction, setting or message."""

from decimal import Decimal
from typing import Any

import pytest

from conftest import match_id
from open_evaluation.candidate import CandidateError
from open_evaluation.codes import hide_codes
from open_evaluation.cycle_plan import ParametersCandidate
from open_evaluation.engine_run import Prediction, PredictionError, by_id, parameters_config
from test_candidate import RELEASE


@pytest.mark.parametrize("value", [None, "0.5", True, Decimal("0.5")])
def test_a_value_that_is_no_number_is_refused(value: Any) -> None:
    for one in (Prediction(match_id(1), value, 0.5), Prediction(match_id(1), 0.5, value)):
        with pytest.raises(PredictionError, match="from 0 to 1"):
            by_id([one])


@pytest.mark.parametrize("label", ["version", "params_version"])
def test_a_label_is_no_parameter_at_scoring_either(label: str) -> None:
    # The fingerprint leaves labels out, so it cannot show one.
    plan = ParametersCandidate(
        "parameters", RELEASE.parameter_set, {label: "v3"}, RELEASE.parameter_fingerprint, RELEASE
    )
    with pytest.raises(CandidateError, match=f"must not hold {label}"):
        parameters_config(plan)


@pytest.mark.parametrize("before", ["x", "X", "7", "_"])
@pytest.mark.parametrize("code", ["P-0A1B-2C3D", "M-0A1B-2C3D-4E5F", "S-abcDEF12"])
def test_a_code_right_after_a_word_is_hidden(before: str, code: str) -> None:
    assert hide_codes(f"no rating: {before}{code}") == f"no rating: {before}(code)"
