# SPDX-License-Identifier: AGPL-3.0-or-later
"""Check a data folder and sum it up in counts."""

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path

from open_engine import MatchType, RatingFormat

from .dataset import MATCHES_FILE, data_version, parse_matches
from .output import say
from .paths import private_path
from .withheld import WITHHELD_FILE, parse_withheld


@dataclass(frozen=True)
class InputSummary:
    """The counts of a valid data folder. The withheld counts are None without a withheld.csv."""

    data_version: str
    matches: int
    players: int
    first_day: date | None
    last_day: date | None
    by_rating_format: dict[str, int]
    by_match_type: dict[str, int]
    withheld_matches: int | None
    withheld_chains: int | None


def validate(data_dir: Path) -> InputSummary:
    """Read both files of a data folder.

    Raises PrivatePathError when the folder or a file is inside a checkout, and
    InputError for the first bad row.
    """
    folder = private_path(data_dir)
    # Both files are checked before either is read, because one can be a symlink.
    matches_path = private_path(folder / MATCHES_FILE)
    withheld_link = folder / WITHHELD_FILE
    withheld_path = private_path(withheld_link)

    # One read, so the version and the rows describe the same bytes.
    data = matches_path.read_bytes()
    matches = [record.match for record in parse_matches(data)]

    withheld = None
    # A broken link is an error, not a folder without the file.
    if withheld_link.exists() or withheld_link.is_symlink():
        counted = {match.match_id for match in matches}
        withheld = parse_withheld(withheld_path.read_bytes(), counted)

    return InputSummary(
        data_version=data_version(data),
        matches=len(matches),
        players=len({player for match in matches for player in match.team_a + match.team_b}),
        first_day=matches[0].played_on if matches else None,
        last_day=matches[-1].played_on if matches else None,
        by_rating_format=_count(RatingFormat, [match.rating_format for match in matches]),
        by_match_type=_count(MatchType, [match.match_type for match in matches]),
        withheld_matches=None if withheld is None else len(withheld),
        withheld_chains=None if withheld is None else len({row.chain_id for row in withheld}),
    )


def _count(kind: type[StrEnum], values: list[StrEnum]) -> dict[str, int]:
    """How often each value occurs, in the order of the enum and without zeros."""
    counts = Counter(values)
    return {member.value: counts[member] for member in kind if counts[member]}


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    parser = commands.add_parser("validate", help="check a private data folder and print counts")
    parser.add_argument("--data", type=Path, required=True, help="the folder with matches.csv")
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> int:
    summary = validate(args.data)
    dates = f"{summary.first_day} to {summary.last_day}" if summary.matches else "none"
    say(f"matches: {summary.matches}")
    say(f"players: {summary.players}")
    say(f"dates: {dates}")
    say(f"rating formats: {_listed(summary.by_rating_format)}")
    say(f"match types: {_listed(summary.by_match_type)}")
    if summary.withheld_matches is None:
        say(f"withheld matches: no {WITHHELD_FILE}")
    else:
        say(f"withheld matches: {summary.withheld_matches}")
        say(f"withheld chains: {summary.withheld_chains}")
    say(f"data_version: {summary.data_version}")
    return 0


def _listed(counts: dict[str, int]) -> str:
    return ", ".join(f"{name} {count}" for name, count in counts.items()) or "none"
