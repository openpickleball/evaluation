# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which matches can be scored, from METHOD.md section 3."""

from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date

from open_engine import Config, Match, RatingFormat, ScoringType, ledger_order

DOUBLES_FAMILY = frozenset(
    {
        RatingFormat.DOUBLES,
        RatingFormat.MIXED_DOUBLES,
        RatingFormat.DOUBLES_MEN,
        RatingFormat.DOUBLES_WOMEN,
    }
)
SINGLES_FAMILY = frozenset({RatingFormat.SINGLES})
BURN_IN = 5
_WIN_MODEL_WIN_BY = (1, 2)  # the engine gives no win probability for any other


@dataclass(frozen=True)
class Group:
    """Matches whose results a report never pools with those of others (METHOD.md section 3)."""

    name: str
    formats: frozenset[RatingFormat]
    scoring: ScoringType

    def has(self, match: Match) -> bool:
        return match.rating_format in self.formats and match.game_format.scoring is self.scoring


SIDE_OUT_DOUBLES = Group("side-out doubles", DOUBLES_FAMILY, ScoringType.SIDE_OUT)
SIDE_OUT_SINGLES = Group("side-out singles", SINGLES_FAMILY, ScoringType.SIDE_OUT)
RALLY_DOUBLES = Group("rally doubles", DOUBLES_FAMILY, ScoringType.RALLY)
RALLY_SINGLES = Group("rally singles", SINGLES_FAMILY, ScoringType.RALLY)
# These have results for information only. The first group closes a window and decides.
OTHER_GROUPS = (SIDE_OUT_SINGLES, RALLY_DOUBLES, RALLY_SINGLES)
GROUPS = (SIDE_OUT_DOUBLES, *OTHER_GROUPS)


def group_of(match: Match) -> Group:
    """The one group of a match. Every match is in one."""
    return next(group for group in GROUPS if group.has(match))


def eligible(
    ledger: Iterable[Match],
    cfg: Config,
    burn_in: int = BURN_IN,
    group: Group = SIDE_OUT_DOUBLES,
) -> list[Match]:
    """The burn-in-eligible matches of a group in the whole ledger, in order of play.

    It never reads a score, so the count that closes a window cannot depend on one.
    """
    return [
        match
        for match, fewest in with_fewest_earlier(ledger, cfg)
        if fewest >= burn_in and group.has(match) and _has_win_model(match, cfg)
    ]


def with_fewest_earlier(ledger: Iterable[Match], cfg: Config) -> Iterator[tuple[Match, int]]:
    """Every match in order of play, with the fewest earlier matches of any of its players.

    They are counted in the match's own rating format.
    """
    played: Counter[tuple[str, RatingFormat]] = Counter()
    for match in sorted(ledger, key=ledger_order):
        players = match.team_a + match.team_b
        kind = match.rating_format
        yield match, min(played[player, kind] for player in players)
        # Every row is a match the backend counts, so each one is an earlier match.
        for player in players:
            played[player, kind] += 1
            if kind.parent is not None and cfg.category_feeds_parent:
                played[player, kind.parent] += 1


def with_longest_break(ledger: Iterable[Match], cfg: Config) -> Iterator[tuple[Match, int | None]]:
    """Every match in order of play, with the longest break of any of its players in days.

    A break runs from the date of the player's last earlier match, counted as in
    with_fewest_earlier. It is None when a player has none, which no scored match has.
    """
    last: dict[tuple[str, RatingFormat], date] = {}
    for match in sorted(ledger, key=ledger_order):
        players = match.team_a + match.team_b
        kind = match.rating_format
        before = [last.get((player, kind)) for player in players]
        # In order of play the earliest of these dates is that of the longest break.
        dates = [day for day in before if day is not None]
        yield match, (match.played_on - min(dates)).days if len(dates) == len(players) else None
        for player in players:
            last[player, kind] = match.played_on
            if kind.parent is not None and cfg.category_feeds_parent:
                last[player, kind.parent] = match.played_on


def _has_win_model(match: Match, cfg: Config) -> bool:
    rules = match.game_format
    return (
        rules.scoring,
        rules.points_to,
    ) in cfg.allowed_game_formats and rules.win_by in _WIN_MODEL_WIN_BY
