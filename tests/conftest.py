# SPDX-License-Identifier: AGPL-3.0-or-later
import subprocess
from datetime import date, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from open_engine import Match, MatchType, RatingFormat

if TYPE_CHECKING:
    from lock_repo import Place
    from score_repo import ScorePlace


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


DAY = date(2027, 3, 1)


def engine_match(
    number: int,
    day: int = 0,
    *,
    a: tuple[int, ...] = (1, 2),
    b: tuple[int, ...] = (3, 4),
    games: tuple[tuple[int, int], ...] = ((11, 5),),
    rating_format: RatingFormat = RatingFormat.DOUBLES,
    **changes: object,
) -> Match:
    """An invented league match, some days after DAY. Players are given by number."""
    fields = {"match_type": MatchType.LEAGUE} | changes
    return Match(
        match_id=match_id(number),
        team_a=tuple(player(one) for one in a),
        team_b=tuple(player(one) for one in b),
        games=games,
        played_on=DAY + timedelta(days=day),
        rating_format=rating_format,
        **fields,
    )


# lock_repo imports this file, so its functions are only imported when they are used.
@pytest.fixture(scope="session")
def lock_template(tmp_path_factory: pytest.TempPathFactory) -> "Place":
    """The throwaway repository that place copies."""
    from lock_repo import build_template

    return build_template(tmp_path_factory.mktemp("template"))


@pytest.fixture
def place(lock_template: "Place", tmp_path: Path) -> "Place":
    """A throwaway repository of the test's own, with a local folder as its remote."""
    from lock_repo import copy_place

    return copy_place(lock_template, tmp_path)


@pytest.fixture(scope="session")
def scoring_template(
    lock_template: "Place", tmp_path_factory: pytest.TempPathFactory
) -> "ScorePlace":
    """The repository with two locked cycles that scoring copies."""
    from score_repo import build_scoring

    return build_scoring(lock_template, tmp_path_factory.mktemp("scoring"))


@pytest.fixture(scope="session")
def scored_template(
    scoring_template: "ScorePlace", tmp_path_factory: pytest.TempPathFactory
) -> "ScorePlace":
    """The repository of scoring_template once its first cycle has its result."""
    from score_repo import copy_scoring

    place = copy_scoring(scoring_template, tmp_path_factory.mktemp("scored"))
    place.score()
    return place


@pytest.fixture
def no_flush(monkeypatch: pytest.MonkeyPatch) -> None:
    """Do not wait for the disk. The tests of the records themselves do not use this."""
    monkeypatch.setattr("os.fsync", lambda handle: None)


@pytest.fixture
def scored_place(scored_template: "ScorePlace", tmp_path: Path, no_flush: None) -> "ScorePlace":
    """A repository of the test's own whose first cycle has its result."""
    from score_repo import copy_scoring

    return copy_scoring(scored_template, tmp_path)


@pytest.fixture
def scoring(scoring_template: "ScorePlace", tmp_path: Path, no_flush: None) -> "ScorePlace":
    """A repository of the test's own whose first cycle, with no candidate, can be scored."""
    from score_repo import copy_scoring

    return copy_scoring(scoring_template, tmp_path)
