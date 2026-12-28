# SPDX-License-Identifier: AGPL-3.0-or-later
"""What share of points the stronger team wins when the estimates of two teams differ by one point.

Players can give an estimate of their own rating. How estimates and points each move with the
engine's ratings just before a match gives the share, and the errors of the estimates mostly
cancel. A second calculation without any rating has to agree, because the first reads too high when
courts follow the players' own estimates. The rule at the end says what the share means for the
decision that a gap of one point is a game of about 11-4 (issue #47).

Everything here is a pure function of matches, estimates and ratings, and reads no file.
"""

import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from open_engine import Config, Match

from .eligibility import eligible
from .intervals import Interval, IntervalError, two_way_interval

LEAST_PLAYERS = 400  # with an estimate and enough counted matches
LEAST_MATCHES = 10  # counted matches that such a player needs
LEAST_USABLE = 2500
WIDEST = 0.12  # the widest interval that can give a verdict
RANGE = (0.69, 0.79)  # about 11-5 to 11-3
LARGEST_DIFFERENCE = 0.08  # between the two calculations
LEAST_IN_HALF = 4  # matches in each half of the dates that the check needs of a player

# In floating point, 0.80 and 0.72 differ by a hair more than 0.08.
_HAIR = 1e-12
_STEPS = 50
_SETTLED = 1e-12
# What keeps the strength of a player finite who won every point: this times its square.
_PENALTY = 0.0005
_STRENGTH_SETTLED = 1e-9
_CLOSE = 1e-3  # how much of the residual a solution of the linear system may leave


@dataclass(frozen=True)
class Usable:
    """A match of the main calculation, as an interval needs it. Every gap is team A minus B."""

    match: Match
    estimate_gap: float
    rating_gap: float  # just before the match
    won: int  # points of team A, over all games
    points: int  # of both teams

    @property
    def match_id(self) -> str:
        return self.match.match_id

    @property
    def played_on(self) -> date:
        return self.match.played_on

    @property
    def players(self) -> tuple[str, ...]:
        return self.match.team_a + self.match.team_b


def counted_matches(
    ledger: Iterable[Match], cfg: Config, before: Mapping[str, Sequence[float]]
) -> list[Match]:
    """The side-out doubles that the engine counted, burn-in included, in order of play."""
    return [match for match in eligible(ledger, cfg, burn_in=0) if match.match_id in before]


def usable_matches(
    ledger: Iterable[Match],
    cfg: Config,
    estimates: Mapping[str, float],
    before: Mapping[str, Sequence[float]],
) -> list[Usable]:
    """The matches after the burn-in with at least one estimate on each team.

    before has the ratings of the four players just before each match, those of team A first, and
    leaves out every match that the engine declined.
    """
    usable = []
    for match in eligible(ledger, cfg):
        ratings = before.get(match.match_id)
        of_a, of_b = (
            [estimates[player] for player in team if player in estimates]
            for team in (match.team_a, match.team_b)
        )
        if ratings is None or not of_a or not of_b:
            continue
        won, points = _points(match)
        size = len(match.team_a)
        usable.append(
            Usable(
                match=match,
                estimate_gap=_mean(of_a) - _mean(of_b),
                rating_gap=_mean(ratings[:size]) - _mean(ratings[size:]),
                won=won,
                points=points,
            )
        )
    return usable


def _points(match: Match) -> tuple[int, int]:
    """The points of team A and of both teams, over all games."""
    won = sum(a for a, _ in match.games)
    return won, won + sum(b for _, b in match.games)


def _mean(values: Sequence[float]) -> float:
    return math.fsum(values) / len(values)


def share_at(log_odds: float) -> float:
    if log_odds < 0:
        # The other form would overflow.
        odds = math.exp(log_odds)
        return odds / (1 + odds)
    return 1 / (1 + math.exp(-log_odds))


# The main calculation


def log_odds_per_point(
    gaps: Sequence[float], won: Sequence[float], points: Sequence[float]
) -> float | None:
    """The log-odds of winning a point per unit of the gap, or None when they do not settle.

    Every point counts the same. With shares for won and 1 for points, every match does.
    """
    rows = list(zip(gaps, won, points, strict=True))
    found = 0.0
    for _ in range(_STEPS):
        chances = [share_at(found * gap) for gap in gaps]
        both = list(zip(rows, chances, strict=True))
        left = math.fsum(gap * (a - n * chance) for (gap, a, n), chance in both)
        bend = math.fsum(n * gap * gap * chance * (1 - chance) for (gap, _, n), chance in both)
        if bend <= 0:
            return None
        step = left / bend
        found += step
        if abs(step) < _SETTLED:
            return found
    return None


def estimates_per_rating(usable: Sequence[Usable]) -> float | None:
    """How far the estimates move with the ratings, or None when they do not move along."""
    squares = math.fsum(row.rating_gap**2 for row in usable)
    along = math.fsum(row.estimate_gap * row.rating_gap for row in usable)
    return along / squares if along > 0 else None


def main_share(usable: Sequence[Usable]) -> Interval | None:
    """The share of points at an estimate gap of one point, with its interval."""
    gaps = [row.rating_gap for row in usable]
    slope = estimates_per_rating(usable)
    per_rating = log_odds_per_point(
        gaps, [row.won for row in usable], [row.points for row in usable]
    )
    if slope is None or per_rating is None or per_rating <= 0:
        return None
    squares = math.fsum(gap * gap for gap in gaps)
    theta = per_rating / slope
    chances = [share_at(per_rating * gap) for gap in gaps]
    bend = math.fsum(
        row.points * row.rating_gap**2 * chance * (1 - chance)
        for row, chance in zip(usable, chances, strict=True)
    )
    # What each match adds to theta. It sums to 0, and the interval takes a mean of values.
    added = [
        theta
        * row.rating_gap
        * (
            (row.won - row.points * chance) / (bend * per_rating)
            - (row.estimate_gap - slope * row.rating_gap) / (squares * slope)
        )
        for row, chance in zip(usable, chances, strict=True)
    ]
    # No report uses this yet. One that shows the interval must follow intervals.LEAST_SHOWN_DATES.
    try:
        found = two_way_interval(usable, [theta + len(usable) * one for one in added])
    except IntervalError:
        return None
    return Interval(share_at(theta), share_at(found.low), share_at(found.high))


# The check


@dataclass(frozen=True)
class _Row:
    """A match with its players as places in a list."""

    a: int
    b: int
    c: int
    d: int
    won: int
    points: int

    def gap(self, of: Sequence[float]) -> float:
        return (of[self.a] + of[self.b] - of[self.c] - of[self.d]) / 2


def strengths(matches: Iterable[Match]) -> dict[str, float] | None:
    """The strength of each player in log-odds of a point, from the points alone.

    The strength of a team is the mean of its two. They have the largest likelihood of the points
    minus a small penalty. None when they do not settle.
    """
    places: dict[str, int] = {}
    rows = []
    for match in matches:
        four = [places.setdefault(player, len(places)) for player in (*match.team_a, *match.team_b)]
        rows.append(_Row(*four, *_points(match)))
    found = [0.0] * len(places)
    value = _likelihood(rows, found)
    for _ in range(_STEPS):
        step = _newton_step(rows, found)
        # A full step can go too far. The likelihood has one top, so a shorter one gets nearer.
        for halvings in range(_STEPS):
            tried = [old + change / 2**halvings for old, change in zip(found, step, strict=True)]
            reached = _likelihood(rows, tried)
            if reached >= value - _HAIR * abs(value):
                break
        found, value = tried, reached
        if max(map(abs, step), default=0.0) < _STRENGTH_SETTLED:
            return dict(zip(places, found, strict=True))
    return None


def _likelihood(rows: Iterable[_Row], found: Sequence[float]) -> float:
    total = -_PENALTY * math.fsum(one * one for one in found)
    for row in rows:
        gap = row.gap(found)
        total += row.won * gap - row.points * (max(gap, 0.0) + math.log1p(math.exp(-abs(gap))))
    return total


def _newton_step(rows: Sequence[_Row], found: Sequence[float]) -> list[float]:
    """The step of Newton's method, by conjugate gradients."""
    left = [-2 * _PENALTY * one for one in found]
    scale = [2 * _PENALTY] * len(found)
    weights = []
    for row in rows:
        chance = share_at(row.gap(found))
        _add(left, row, (row.won - row.points * chance) / 2)
        weight = row.points * chance * (1 - chance)
        weights.append(weight)
        for at in (row.a, row.b, row.c, row.d):
            scale[at] += weight / 4
    step = [0.0] * len(found)
    scaled = [one / by for one, by in zip(left, scale, strict=True)]
    toward = scaled
    size = _dot(left, scaled)
    goal = _CLOSE**2 * size
    # In exact arithmetic it takes no more steps than there are players.
    for _ in range(2 * len(found)):
        if size <= goal:
            break
        bent = [2 * _PENALTY * one for one in toward]
        for row, weight in zip(rows, weights, strict=True):
            _add(bent, row, weight * row.gap(toward) / 2)
        length = size / _dot(toward, bent)
        step = [one + length * other for one, other in zip(step, toward, strict=True)]
        left = [one - length * other for one, other in zip(left, bent, strict=True)]
        scaled = [one / by for one, by in zip(left, scale, strict=True)]
        size, last = _dot(left, scaled), size
        toward = [one + size / last * other for one, other in zip(scaled, toward, strict=True)]
    return step


def _add(to: list[float], row: _Row, value: float) -> None:
    """Add a value to both players of team A, and take it from both of team B."""
    to[row.a] += value
    to[row.b] += value
    to[row.c] -= value
    to[row.d] -= value


def _dot(first: Iterable[float], second: Iterable[float]) -> float:
    return math.fsum(x * y for x, y in zip(first, second, strict=True))


def check_share(counted: Sequence[Match], estimates: Mapping[str, float]) -> float | None:
    """The same share from the counted matches without any rating, or None without a result.

    The dates in order are split into odd and even ones. The errors of the strengths in the two
    halves are independent, so they cancel in the product.
    """
    days = {day: at for at, day in enumerate(sorted({match.played_on for match in counted}))}
    halves = [[match for match in counted if days[match.played_on] % 2 == at] for at in (0, 1)]
    enough = _with_enough(counted, LEAST_MATCHES) & estimates.keys()
    for half in halves:
        enough &= _with_enough(half, LEAST_IN_HALF)
    if not enough:
        return None
    first, second = (strengths(half) for half in halves)
    if first is None or second is None:
        return None
    # The sums do not depend on the order, but the last bit of a sum could.
    players = sorted(enough)
    guess, one, two = (_centered([of[p] for p in players]) for of in (estimates, first, second))
    over = _dot(one, two)
    under = _dot(guess, [(x + y) / 2 for x, y in zip(one, two, strict=True)])
    return share_at(over / under) if over > 0 and under > 0 else None


def _centered(values: Sequence[float]) -> list[float]:
    middle = _mean(values)
    return [value - middle for value in values]


def _with_enough(matches: Iterable[Match], least: int) -> set[str]:
    """The players with at least so many of these matches."""
    played = Counter(player for match in matches for player in (*match.team_a, *match.team_b))
    return {player for player, count in played.items() if count >= least}


# The rule


class Outcome(StrEnum):
    NOT_ENOUGH = "not enough data"
    DISAGREE = "the calculations disagree"
    ABOVE = "above the range"
    BELOW = "below the range"
    NO_LARGE_MISS = "no large miss found"


@dataclass(frozen=True)
class GapReading:
    """What one cycle says about the share at a gap of one point."""

    players: int  # with an estimate and enough counted matches
    usable: int
    main: Interval | None
    check: float | None
    outcome: Outcome


def read_gap(
    ledger: Iterable[Match],
    cfg: Config,
    estimates: Mapping[str, float],
    before: Mapping[str, Sequence[float]],
) -> GapReading:
    """Both calculations on one ledger, and the rule. The arguments are as in usable_matches."""
    matches = list(ledger)
    counted = counted_matches(matches, cfg, before)
    usable = usable_matches(matches, cfg, estimates, before)
    players = len(_with_enough(counted, LEAST_MATCHES) & estimates.keys())
    main, check = main_share(usable), check_share(counted, estimates)
    outcome = read_rule(players, len(usable), main, check)
    return GapReading(players, len(usable), main, check, outcome)


def read_rule(players: int, usable: int, main: Interval | None, check: float | None) -> Outcome:
    """The first outcome that applies. Unrounded numbers decide."""
    if players < LEAST_PLAYERS or usable < LEAST_USABLE or main is None or not is_narrow(main):
        return Outcome.NOT_ENOUGH
    if check is None or abs(main.estimate - check) > LARGEST_DIFFERENCE + _HAIR:
        return Outcome.DISAGREE
    low, high = RANGE
    if main.low > high:
        return Outcome.ABOVE
    if main.high < low:
        return Outcome.BELOW
    return Outcome.NO_LARGE_MISS


def is_narrow(interval: Interval) -> bool:
    """Whether an interval is precise enough for a verdict."""
    return interval.high - interval.low <= WIDEST + _HAIR


def reopens(earlier: Outcome, latest: Outcome) -> bool:
    """Whether two cycle reports in a row reopen the decision: both off on the same side."""
    return earlier is latest and latest in (Outcome.ABOVE, Outcome.BELOW)
