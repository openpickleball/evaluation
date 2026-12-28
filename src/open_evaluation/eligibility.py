# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which matches can be scored, from METHOD.md section 3."""

from collections import Counter
from collections.abc import Iterable, Iterator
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
BURN_IN = 5
_WIN_MODEL_WIN_BY = (1, 2)  # the engine gives no win probability for any other


def eligible(ledger: Iterable[Match], cfg: Config, burn_in: int = BURN_IN) -> list[Match]:
    """The burn-in-eligible matches of the whole ledger, in order of play.

    It never reads a score, so the count that closes a window cannot depend on one.
    """
    return [
        match
        for match, fewest in with_fewest_earlier(ledger, cfg)
        if fewest >= burn_in and _is_scorable(match, cfg)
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


def _is_scorable(match: Match, cfg: Config) -> bool:
    rules = match.game_format
    return (
        match.rating_format in DOUBLES_FAMILY
        and rules.scoring is ScoringType.SIDE_OUT
        and (rules.scoring, rules.points_to) in cfg.allowed_game_formats
        and rules.win_by in _WIN_MODEL_WIN_BY
    )
