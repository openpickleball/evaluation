# SPDX-License-Identifier: AGPL-3.0-or-later
from pathlib import Path

import pytest

from open_evaluation import OpenEvalError
from open_evaluation.standin import write_stand_in


def test_the_refusal_shows_the_path_as_it_was_typed(tmp_path: Path) -> None:
    (tmp_path / "real").mkdir()
    (tmp_path / "real" / "file").touch()
    (tmp_path / "typed").symlink_to(tmp_path / "real")
    with pytest.raises(OpenEvalError) as refusal:
        write_stand_in(tmp_path / "typed", seed=1)
    assert str(refusal.value) == f"{tmp_path / 'typed'} is not empty. Choose a new folder."
