# SPDX-License-Identifier: AGPL-3.0-or-later
"""The labels that the study of reliability compares, from 0 to 100.

Each is worked out beside the engine, from what the engine reports. None is given back to it,
so no rating and no prediction can change.
"""

import math
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field, replace
from datetime import date

from open_engine import Config, Match, MatchResult, MatchType, PlayerSummary, RatingState
from open_engine import reliability as engine_reliability

from .rating import LiveEngine

PRESENT = "present"
CONNECTIVITY = "connectivity cap"
PARTNERS = "partner concentration"
SELF_REPORTED = "self-reported share"
INACTIVITY = "faster inactivity"
LEANING = "leaning misses"
CHANGE_POINT = "change-point flag"
TOGETHER = "all together"
RD_ALONE = "RD alone"
MATCHES = "matches"

CAPS = (55, 40, 20)
PENALTIES = (0.25, 0.50, 0.75)
GROWTHS = (0.02, 0.04, 0.08)
MIDDLE = 1  # the strength that "all together" uses
CANDIDATES: dict[str, tuple[float | None, ...]] = {
    CONNECTIVITY: CAPS,
    PARTNERS: PENALTIES,
    SELF_REPORTED: PENALTIES,
    INACTIVITY: GROWTHS,
    LEANING: PENALTIES,
    CHANGE_POINT: CAPS,
    TOGETHER: (None,),
}

FREE_PARTNER_SHARE = 0.25
LEAST_MATCHES = 5  # before partners or misses say anything
LAST_MISSES = 20
FREE_LEAN = 1.0
FULL_LEAN = 3.0
MISS_SCALE = 0.18
SLACK = 0.25
LIMIT = 6.0
FLAGGED_FOR = 10  # counted matches
_PLACES = 6


@dataclass(frozen=True)
class Label:
    name: str
    candidate: str | None = None  # None for the present label and the two references


def _strength(value: float) -> str:
    return f"{value:.2f}" if value < 1 else f"{value:g}"


LABELS = (
    Label(PRESENT),
    *(
        Label(name if strength is None else f"{name}, {_strength(strength)}", name)
        for name, strengths in CANDIDATES.items()
        for strength in strengths
    ),
    Label(RD_ALONE),
    Label(MATCHES),
)


@dataclass(frozen=True)
class Facts:
    """What the labels of one player on one night are made of."""

    present: float  # the engine's own reliability
    faster: tuple[float, ...]  # the same, at each rate of GROWTHS
    certainty: float  # from the RD alone
    matches: int  # that counted
    partner_share: float  # of the matches, with the most frequent partner
    self_reported_share: float
    lean: float | None  # above 0 when the results are better than predicted
    flagged: bool
    connected: bool


def label_values(facts: Facts) -> tuple[float, ...]:
    """The value of every label, in the order of LABELS.

    They are rounded, so that a value that is whole on paper falls on its own side of a cut.
    """
    present = facts.present
    concentrated = 0.0
    if facts.matches >= LEAST_MATCHES:
        concentrated = max(0, (facts.partner_share - FREE_PARTNER_SHARE) / (1 - FREE_PARTNER_SHARE))
    leaning = 0.0
    if facts.lean is not None:
        leaning = min(1, max(0, (abs(facts.lean) - FREE_LEAN) / (FULL_LEAN - FREE_LEAN)))
    parts = (concentrated, facts.self_reported_share, leaning)
    by_partners, by_reports, by_lean = (
        tuple(1 - penalty * part for penalty in PENALTIES) for part in parts
    )
    apart = tuple(100.0 if facts.connected else cap for cap in CAPS)
    flagged = tuple(cap if facts.flagged else 100.0 for cap in CAPS)
    together = facts.faster[MIDDLE] * by_partners[MIDDLE] * by_reports[MIDDLE] * by_lean[MIDDLE]
    values = (
        present,
        *(min(present, cap) for cap in apart),
        *(present * factor for factor in by_partners),
        *(present * factor for factor in by_reports),
        *facts.faster,
        *(present * factor for factor in by_lean),
        *(min(present, cap) for cap in flagged),
        min(together, apart[MIDDLE], flagged[MIDDLE]),
        facts.certainty,
        min(100.0, facts.matches),
    )
    return tuple(round(value, _PLACES) for value in values)


@dataclass
class History:
    """What the engine keeps of no player: the counted matches in their order."""

    misses: deque[float] = field(default_factory=lambda: deque(maxlen=LAST_MISSES))
    partners: Counter[str] = field(default_factory=Counter)
    self_reported: int = 0
    up: float = 0.0
    down: float = 0.0
    flagged_for: int = 0  # more counted matches

    def add(self, miss: float, partner: str, *, self_reported: bool) -> None:
        self.misses.append(miss)
        self.partners[partner] += 1
        self.self_reported += self_reported
        self.flagged_for = max(0, self.flagged_for - 1)
        scaled = miss / MISS_SCALE
        self.up = max(0.0, self.up + scaled - SLACK)
        self.down = max(0.0, self.down - scaled - SLACK)
        if max(self.up, self.down) > LIMIT:
            self.up = self.down = 0.0
            self.flagged_for = FLAGGED_FOR

    @property
    def flagged(self) -> bool:
        return self.flagged_for > 0

    @property
    def partner_share(self) -> float:
        return max(self.partners.values()) / self.partners.total()

    @property
    def self_reported_share(self) -> float:
        return self.self_reported / self.partners.total()

    @property
    def lean(self) -> float | None:
        """The sum of the last misses, divided by the root of their sum of squares."""
        if len(self.misses) < LEAST_MATCHES:
            return None
        size = math.sqrt(math.fsum(miss**2 for miss in self.misses))
        return math.fsum(self.misses) / size if size else 0.0


class LabelEngine(LiveEngine):
    """The engine, with a history of every player beside it."""

    def __init__(self, cfg: Config) -> None:
        super().__init__(cfg)
        self.history: defaultdict[str, History] = defaultdict(History)
        self._faster = [replace(cfg, rd_growth_per_day=growth) for growth in GROWTHS]

    def record(self, match: Match) -> MatchResult:
        result = super().record(match)
        if result.counted:
            self_reported = match.match_type is MatchType.SELF_REPORTED
            # The surprise is team A's point share minus the one predicted before the match.
            misses = (result.surprise, -result.surprise)
            for miss, team in zip(misses, (match.team_a, match.team_b), strict=True):
                for player, partner in (team, team[::-1]):
                    self.history[player].add(miss, partner, self_reported=self_reported)
        return result

    def summary(self, player: str, as_of: date) -> PlayerSummary:
        return self._summary(player, as_of)

    def facts(self, player: str, as_of: date) -> Facts | None:
        """None before the first counted match."""
        state = self.state(player)
        if state is None:
            return None
        cfg, history = self.cfg, self.history[player]
        rd = _grown_rd(state, cfg, as_of)
        return Facts(
            present=engine_reliability(state, cfg, as_of),
            faster=tuple(engine_reliability(state, own, as_of) for own in self._faster),
            certainty=100 * (cfg.rd_max - rd) / (cfg.rd_max - cfg.rd_min),
            matches=state.matches_played,
            partner_share=history.partner_share,
            self_reported_share=history.self_reported_share,
            lean=history.lean,
            flagged=history.flagged,
            connected=self.summary(player, as_of).connectivity.connected,
        )


def _grown_rd(state: RatingState, cfg: Config, as_of: date) -> float:
    """The RD on a date, unrounded. The engine's own summary rounds it."""
    days = 0 if state.rd_as_of is None else (as_of - state.rd_as_of).days
    return min(cfg.rd_max, math.sqrt(state.rd**2 + cfg.rd_growth_per_day**2 * days))
