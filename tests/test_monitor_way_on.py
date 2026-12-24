# SPDX-License-Identifier: AGPL-3.0-or-later
"""What monitor says when it stops, and the way on that it names."""

import re
from datetime import date

import pytest

from monitor_data import (
    CALM,
    EVEN_HISTORY,
    MONDAYS,
    OTHER_ENGINE,
    Folder,
    Row,
    record_of,
    spread,
    window_rows,
)
from open_evaluation.monitor import UnreadableExportError
from open_evaluation.monitor_record import read_monitoring
from open_evaluation.release import EngineMismatchError
from test_monitor import SMALL, START, done, folder

__all__ = ["folder"]


def rows(monday: date, played: int) -> list[Row]:
    return [*EVEN_HISTORY, *window_rows(spread(START, monday, played), CALM)]


def test_an_export_that_is_wrong_itself_has_a_way_on(folder: Folder) -> None:
    """The count of it could have had the first look, so only a person can pass it."""
    folder.lock()
    folder.count(MONDAYS[0], rows(MONDAYS[0], 30))
    spoiled = rows(MONDAYS[1], 110)
    spoiled[-1] |= {"games": "x"}
    run = folder.count(MONDAYS[1], spoiled)
    folder.count(MONDAYS[2], rows(MONDAYS[2], 120))
    folder.count(MONDAYS[3], rows(MONDAYS[3], 210))
    for _ in range(2):
        with pytest.raises(UnreadableExportError) as refusal:
            folder.monitor()
    assert list(folder.files()) == ["2027-03-08.json"]
    message = str(refusal.value)
    kept = folder.export_file(run).parent
    assert f"move the folder {kept} out of" in message
    assert re.search("If the export itself is wrong.*run monitor.*move the folder back", message)
    assert "is final" in message
    assert "before the next lock or score" in message

    away = folder.root / "away"
    kept.rename(away)
    assert done(folder.monitor()) == [(1, day) for day in MONDAYS[1:4]]
    records = read_monitoring(folder.store, 1)
    assert [one.export_kept for one in records] == [True, False, True, True]
    looks = [[one.matches for one in record.checkpoints] for record in records]
    assert looks == [[], [], [100], [200]]
    before = folder.files()
    away.rename(kept)
    assert folder.monitor() == []
    assert folder.files() == before


def test_another_engine_can_mean_a_wrong_lock_record(folder: Folder) -> None:
    folder.lock(record_of(locked_release=OTHER_ENGINE))
    folder.count(MONDAYS[0], SMALL)
    with pytest.raises(EngineMismatchError, match="refused there too, the lock record is wrong"):
        folder.monitor()
