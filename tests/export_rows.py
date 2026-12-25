# SPDX-License-Identifier: AGPL-3.0-or-later
"""Invented exports in the exact form that the backend writes them.

The columns, their order and the cells follow the backend's evaluation_export.py, and the
counts its evaluation_chains.py. Nothing here comes from this package, so that a test shows
that the two agree.
"""

import csv
import hashlib
import io
import json
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, date, datetime, timedelta

from conftest import match_id, player

BACKEND_COLUMNS = (
    "match_id",
    "played_on",
    "played_at",
    "sequence",
    "rating_format",
    "match_type",
    "event",
    "club",
    "scoring",
    "points_to",
    "win_by",
    "cap",
    "best_of",
    "team_a",
    "team_b",
    "games",
    "confirmed_teams",
    "submitted_via",
    "submitter",
    "submitter_team",
)
USER = f"S-{'0123456789abcdef' * 2}"
APP = f"S-{'fedcba9876543210' * 2}"

type Row = dict[str, str]


def export_row(number: int = 1, **changes: str) -> Row:
    """One valid row with invented codes and the given changes."""
    row = {
        "match_id": match_id(number),
        "played_on": "2027-03-14",
        "played_at": "",
        "sequence": "0",
        "rating_format": "doubles",
        "match_type": "self_reported",
        "event": "",
        "club": "",
        "scoring": "side_out",
        "points_to": "11",
        "win_by": "2",
        "cap": "",
        "best_of": "1",
        "team_a": f"{player(1)};{player(2)}",
        "team_b": f"{player(3)};{player(4)}",
        "games": "11-5",
        "confirmed_teams": "A;B",
        "submitted_via": "user",
        "submitter": player(1),
        "submitter_team": "A",
    }
    assert tuple(row) == BACKEND_COLUMNS
    assert changes.keys() <= row.keys()
    return row | changes


def export_csv(*rows: Mapping[str, str]) -> bytes:
    """The bytes of a matches.csv, as the backend's csv writer gives them."""
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(BACKEND_COLUMNS)
    writer.writerows([row[column] for column in BACKEND_COLUMNS] for row in rows)
    return text.getvalue().encode()


def in_day_order(rows: Iterable[Row]) -> list[Row]:
    """The rows by day, with the places of each day counted from 0, as the backend does."""
    placed: list[Row] = []
    for row in sorted(rows, key=lambda one: one["played_on"]):
        same_day = bool(placed) and placed[-1]["played_on"] == row["played_on"]
        place = int(placed[-1]["sequence"]) + 1 if same_day else 0
        placed.append(row | {"sequence": str(place)})
    return placed


def counts_json(
    matches: bytes,
    window: tuple[date, date],
    exported_at: datetime,
    *,
    unconfirmed: Sequence[tuple[str, str, bool, int]] = (),
    corrected: int = 0,
    disputed: Mapping[str, int] | None = None,
    withheld: Mapping[str, int] | None = None,
    overdue: int = 0,
    **changes: object,
) -> bytes:
    """The bytes of a window_counts.json for these matches, with changes to its fields."""

    def by_state(chains: Mapping[str, int] | None) -> list[dict[str, object]]:
        return [{"state": state, "chains": many} for state, many in sorted((chains or {}).items())]

    moment = exported_at.astimezone(UTC)
    run = moment.replace(hour=3, minute=30, second=0, microsecond=0)
    fields = {
        "format": 1,
        "exported_at": moment.isoformat(),
        "matches_sha256": hashlib.sha256(matches).hexdigest(),
        "withheld_sha256": None,
        "window_start": window[0].isoformat(),
        "stopping_date": window[1].isoformat(),
        "unconfirmed_window_matches": [
            {"state": state, "submitted_via": via, "has_event": has_event, "chains": many}
            for state, via, has_event, many in sorted(unconfirmed)
        ],
        "corrected_window_chains": corrected,
        "disputed_window_chains": by_state(disputed),
        "withheld_window_chains": by_state(withheld),
        "expiry_runs": [(run - timedelta(days=1)).isoformat(), run.isoformat()],
        "overdue_window_matches": overdue,
    }
    return (json.dumps(fields | changes, indent=2) + "\n").encode()
