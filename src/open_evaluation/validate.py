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
from .estimates import ESTIMATES_FILE, parse_estimates
from .output import say
from .paths import private_path
from .records import Export, is_there
from .window_counts import (
    COUNTS_FILE,
    WindowCounts,
    WindowCountsError,
    check_disputed,
    parse_counts,
)


@dataclass(frozen=True)
class InputSummary:
    """The counts of a valid data folder.

    The chain counts and the number of estimates are None without their file.
    """

    data_version: str
    matches: int
    players: int
    first_day: date | None
    last_day: date | None
    by_rating_format: dict[str, int]
    by_match_type: dict[str, int]
    chains: WindowCounts | None
    estimates: int | None


def validate(data_dir: Path) -> InputSummary:
    """Read a data folder: its matches, and what a scoring export has beside them.

    Raises PrivatePathError when the folder or a file is inside a checkout, InputError
    for the first bad row, WindowCountsError for counts that no score could use, and
    EstimatesError for estimates that break a rule.
    """
    folder = private_path(data_dir)
    # Every path is checked before any file is read, because one can be a symlink.
    matches_path = private_path(folder / MATCHES_FILE)
    counts_link = folder / COUNTS_FILE
    counts_path = private_path(counts_link)
    estimates_link = folder / ESTIMATES_FILE
    estimates_path = private_path(estimates_link)

    # One read, so the version and the rows describe the same bytes.
    data = matches_path.read_bytes()
    matches = [record.match for record in parse_matches(data)]
    players = {player for match in matches for player in match.team_a + match.team_b}

    chains = None
    # A broken link is an error, not a folder without the file.
    if is_there(counts_link):
        chains = parse_counts(counts_path.read_bytes(), Export(data))
        check_disputed(chains)
    estimates = None
    if is_there(estimates_link):
        estimates = len(parse_estimates(estimates_path.read_bytes(), players))

    return InputSummary(
        data_version=data_version(data),
        matches=len(matches),
        players=len(players),
        first_day=matches[0].played_on if matches else None,
        last_day=matches[-1].played_on if matches else None,
        by_rating_format=_count(RatingFormat, [match.rating_format for match in matches]),
        by_match_type=_count(MatchType, [match.match_type for match in matches]),
        chains=chains,
        estimates=estimates,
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
    try:
        summary = validate(args.data)
    except WindowCountsError as error:
        # Here the file is what is checked. Elsewhere it is one more reason to stop.
        error.exit_code = 1
        raise
    dates = f"{summary.first_day} to {summary.last_day}" if summary.matches else "none"
    say(f"matches: {summary.matches}")
    say(f"players: {summary.players}")
    say(f"dates: {dates}")
    say(f"rating formats: {_listed(summary.by_rating_format)}")
    say(f"match types: {_listed(summary.by_match_type)}")
    if summary.chains is None:
        say(f"chain counts: no {COUNTS_FILE}")
    else:
        for line in _chain_lines(summary.chains):
            say(line)
    found = f"no {ESTIMATES_FILE}" if summary.estimates is None else summary.estimates
    say(f"estimates: {found}")
    say(f"data_version: {summary.data_version}")
    return 0


def _chain_lines(counts: WindowCounts) -> list[str]:
    return [
        f"window: {counts.window_start} to {counts.stopping_date}",
        f"withheld chains: {sum(one.chains for one in counts.withheld_window_chains)}",
        f"unconfirmed chains: {sum(one.chains for one in counts.unconfirmed_window_matches)}",
        f"corrected chains: {counts.corrected_window_chains}",
        f"disputed chains: {sum(one.chains for one in counts.disputed_window_chains)}",
        f"overdue matches: {counts.overdue_window_matches}",
    ]


def _listed(counts: dict[str, int]) -> str:
    return ", ".join(f"{name} {count}" for name, count in counts.items()) or "none"
