# SPDX-License-Identifier: AGPL-3.0-or-later
"""The checks of self-submitted play from METHOD.md section 13.

PlayChecks is for the report, so it holds only aggregates. The list of submitters is
private: the maintainer reads it, and the report says only whether it showed anything.
"""

import csv
import io
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Literal

from open_engine import Match, MatchType

from .baselines import team_a_won
from .cycle_data import CycleData
from .dataset import MatchRecord, SubmittedVia
from .information import MIN_MATCHES
from .published_sets import publishes
from .quartiles import Quartiles, quartiles
from .window_counts import WindowCounts
from .withheld import ChainState, WithheldMatch, chains_between

SUBMITTERS_FILE = "submitters.csv"


@dataclass(frozen=True)
class SubmittingTeam:
    """The matches that one of their players submitted, and the share that this team won.

    The share is None with fewer than 20 matches. withheld tells why there is none
    although there are enough of them. "submitters": they come from fewer than 20 players,
    and the share could be about one of them. "few_apart": 1 to 19 matches are either in
    here or scored, but not both, and the bins of the scored set would give their results.
    """

    matches: int
    share_won: float | None
    withheld: Literal["submitters", "few_apart"] | None = None


@dataclass(frozen=True)
class SubmitterSpread:
    """The matches of each submitter, and their share of all the matches of the window."""

    matches: Quartiles
    share: Quartiles


@dataclass(frozen=True)
class Connectivity:
    """The groups of players that no match connects with each other, in the whole ledger."""

    players: int
    groups: int
    outside_largest: int


@dataclass(frozen=True)
class PlayChecks:
    """The checks of a window. submitters is None when there are fewer than 20 of them."""

    match_types: Mapping[str, int]
    submitting_team: SubmittingTeam
    submitters: SubmitterSpread | None
    connectivity: Connectivity
    withheld_chains: Mapping[str, int]
    counts: WindowCounts


def build_play_checks(
    data: CycleData, withheld: Iterable[WithheldMatch], counts: WindowCounts
) -> PlayChecks:
    """The checks of every match in the window, of any format, and of the withheld chains."""
    window = [record for record in data.records if record.match.played_on >= data.window_start]
    kinds = Counter(record.match.match_type for record in window)
    return PlayChecks(
        match_types={kind.value: kinds[kind] for kind in MatchType},
        submitting_team=_submitting_team(window, data.scored),
        submitters=_spread(submitter_counts(window)),
        connectivity=_connectivity(data.ledger),
        withheld_chains=_withheld_chains(data, withheld),
        counts=counts,
    )


def submitter_counts(records: Iterable[MatchRecord]) -> dict[str, int]:
    """The number of matches of each submitter, most first. Private: it holds their codes."""
    counts = Counter(record.submitter for record in records)
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def submitters_csv(records: Iterable[MatchRecord]) -> bytes:
    """The private list for the maintainer's look. It tells nothing about any result."""
    counts = submitter_counts(records)
    total = sum(counts.values())
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(("submitter", "matches", "share"))
    for submitter, matches in counts.items():
        writer.writerow((submitter, matches, f"{matches / total:.4f}"))
    return out.getvalue().encode()


def _submitting_team(window: Iterable[MatchRecord], scored: Iterable[Match]) -> SubmittingTeam:
    found = [
        record
        for record in window
        if record.submitted_via is SubmittedVia.USER and record.submitter_team is not None
    ]
    if len(found) < MIN_MATCHES:
        return SubmittingTeam(len(found), None)
    # Their number is public too, so they are named even when the share is withheld.
    publishes(record.match for record in found)
    if len({record.submitter for record in found}) < MIN_MATCHES:
        return SubmittingTeam(len(found), None, "submitters")
    apart = {record.match.match_id for record in found} ^ {match.match_id for match in scored}
    if 0 < len(apart) < MIN_MATCHES:
        return SubmittingTeam(len(found), None, "few_apart")
    won = sum(team_a_won(record.match) == (record.submitter_team == "A") for record in found)
    return SubmittingTeam(len(found), won / len(found))


def _spread(counts: Mapping[str, int]) -> SubmitterSpread | None:
    total = sum(counts.values())
    matches = quartiles(counts.values())
    share = quartiles(count / total for count in counts.values())
    if matches is None or share is None:
        return None
    return SubmitterSpread(matches, share)


def _connectivity(ledger: Iterable[Match]) -> Connectivity:
    """Join the groups of the players of each match, always the smaller into the larger."""
    group_of: dict[str, set[str]] = {}
    for match in ledger:
        joined: set[str] = set()
        for player in match.team_a + match.team_b:
            group = group_of.get(player, {player})
            if group is joined:
                continue
            small, joined = sorted((joined, group), key=len)
            joined |= small
            for member in (*small, player):
                group_of[member] = joined
    # Each player leads to the one set of their group, so this counts players by group.
    sizes = Counter(id(group) for group in group_of.values()).values()
    return Connectivity(
        players=len(group_of),
        groups=len(sizes),
        outside_largest=len(group_of) - max(sizes, default=0),
    )


def _withheld_chains(data: CycleData, withheld: Iterable[WithheldMatch]) -> dict[str, int]:
    """The withheld chains with a match in the window, each once, by their state at export."""
    found = chains_between(withheld, data.window_start, data.stop)
    return {state.value: found[state] for state in ChainState}
