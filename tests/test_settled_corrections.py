# SPDX-License-Identifier: AGPL-3.0-or-later
"""An unfinished correction whose number has a finished record is no reason to run relock again.

One relock can keep its record just after another one finished the same number. Its push is
refused, and its record stays.
"""

from pathlib import Path

import pytest

from monitor_data import MONDAYS, OTHER_ENGINE, Folder, record_of
from open_evaluation.release import EngineMismatchError
from test_monitor import SMALL, folder

__all__ = ["folder"]

HINT = "unfinished on this machine. Run open-eval relock again"


def refusal(folder: Folder) -> str:
    with pytest.raises(EngineMismatchError) as error:
        folder.monitor()
    return str(error.value)


def leave_pending(folder: Folder, number: int) -> Path:
    """The record that a relock leaves when another one was faster."""
    corrections = folder.root / "corrections/cycle-01"
    data = (corrections / "r1.json").read_bytes()
    folder.store.write_pending_correction(1, number, "c" * 40, data)
    [path] = corrections.glob(f"r{number}.pending-*")
    return path


def test_only_an_unfinished_number_is_named(folder: Folder) -> None:
    original = folder.lock(record_of(locked_release=OTHER_ENGINE))
    folder.count(MONDAYS[0], SMALL)
    # The first correction did not repair the engine.
    folder.correct(original, record_of(locked_release=OTHER_ENGINE, method_sha256="d" * 64))
    left = leave_pending(folder, 1)
    assert HINT not in refusal(folder)
    leave_pending(folder, 2)
    assert HINT in refusal(folder)
    # Nothing is deleted.
    assert left.exists()
