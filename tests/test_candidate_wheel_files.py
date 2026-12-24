# SPDX-License-Identifier: AGPL-3.0-or-later
"""A candidate's wheel holds the engine and nothing that could take the place of other code."""

import zipfile
from pathlib import Path

import pytest

from open_evaluation.candidate import CandidateError, candidate_lock
from test_candidate import LOCKED, PACKAGE, engine_candidate, make_wheel


@pytest.mark.parametrize(
    "name",
    [
        # Its folder is first on the path, so these would replace this package and Python's own.
        "open_evaluation/predict.py",
        "csv.py",
        "open_engine.py",
        "openpickleball_engine-1.1.0.data/purelib/json.py",
        "other-1.0.0.dist-info/RECORD",
        "../csv.py",
        "/csv.py",
        "open_engine/../csv.py",
    ],
)
def test_a_wheel_with_a_file_outside_the_engine_is_refused(name: str, tmp_path: Path) -> None:
    wheel = make_wheel(tmp_path / "engine.whl")
    with zipfile.ZipFile(wheel, "a") as archive:
        archive.writestr(name, "")
    with pytest.raises(CandidateError, match="files outside"):
        candidate_lock(engine_candidate(wheel), LOCKED, PACKAGE, wheel)
