# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which matches can be scored, from METHOD.md section 3."""

from collections import Counter
from collections.abc import Iterable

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
    played: Counter[tuple[str, RatingFormat]] = Counter()
    found: list[Match] = []
    for match in sorted(ledger, key=ledger_order):
        players = match.team_a + match.team_b
        kind = match.rating_format
        rules = match.game_format
        if (
            kind in DOUBLES_FAMILY
            and rules.scoring is ScoringType.SIDE_OUT
            and (rules.scoring, rules.points_to) in cfg.allowed_game_formats
            and rules.win_by in _WIN_MODEL_WIN_BY
            and all(played[player, kind] >= burn_in for player in players)
        ):
            found.append(match)
        # Every row is a match the backend counts, so each one is an earlier match.
        for player in players:
            played[player, kind] += 1
            if kind.parent is not None and cfg.category_feeds_parent:
                played[player, kind.parent] += 1
    return found
