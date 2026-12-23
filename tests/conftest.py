# SPDX-License-Identifier: AGPL-3.0-or-later
import subprocess
from pathlib import Path

import pytest


def git(folder: Path, *args: str) -> str:
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.org"]
    return subprocess.run(
        ["git", "-C", str(folder), *identity, *args], capture_output=True, text=True, check=True
    ).stdout


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """An empty throwaway repository."""
    folder = tmp_path / "repo"
    folder.mkdir()
    git(folder, "init", "-q")
    return folder


def player(number: int) -> str:
    """An invented player code."""
    return f"P-TEST-{number:04d}"


def match_id(number: int) -> str:
    """An invented match code."""
    return f"M-TEST-0000-{number:04d}"


def match_row(number: int = 1, **changes: str) -> dict[str, str]:
    """One valid row of matches.csv, with invented codes and the given changes."""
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
        "best_of": "3",
        "team_a": f"{player(1)};{player(2)}",
        "team_b": f"{player(3)};{player(4)}",
        "games": "11-5;9-11;12-10",
        "confirmed_by": f"{player(1)};{player(3)}",
        "submitted_via": "user",
        "submitter": player(1),
        "submitter_team": "A",
    }
    assert changes.keys() <= row.keys()
    return row | changes


def withheld_row(number: int, chain: int, **changes: str) -> dict[str, str]:
    """One valid row of withheld.csv, with invented codes and the given changes."""
    return {
        "match_id": match_id(number),
        "played_on": "2027-03-14",
        "chain_id": match_id(chain),
        "status_at_export": "disputed",
    } | changes


def csv_bytes(*rows: dict[str, str]) -> bytes:
    """The rows as a CSV file. No cell used in these tests needs quoting."""
    lines = [",".join(rows[0]), *(",".join(row.values()) for row in rows)]
    return "".join(f"{line}\n" for line in lines).encode()
