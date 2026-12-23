# SPDX-License-Identifier: AGPL-3.0-or-later
"""When a cycle's data are exported, from METHOD.md section 2, "When a match is final"."""

from datetime import UTC, date, datetime, time, timedelta

# A dispute lasts 30 days, and the backend voids the expired ones once a day.
_WAIT = timedelta(days=32)
_NOON = time(12, tzinfo=UTC)


def export_time(stop: date, next_lock_date: date) -> datetime:
    """The moment of the export that a cycle is scored on.

    It follows from two dates that are fixed before it, so that nobody can choose
    it after seeing how matches are going.
    """
    return datetime.combine(max(stop + _WAIT, next_lock_date), _NOON)
