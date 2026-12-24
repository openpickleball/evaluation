# SPDX-License-Identifier: AGPL-3.0-or-later
"""The analyses of METHOD.md section 11 that a report gives for information only.

A result holds counts, means and intervals, and no code of a player, match, event,
club or submitter.
"""

import math
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from open_engine import Config, Match, MatchType, Player, RatingFormat, ScoringType, replay

from .baselines import team_a_won
from .cycle_data import CycleData
from .eligibility import eligible, with_fewest_earlier
from .game_share import expected_match_share
from .intervals import RESAMPLES, Interval
from .metrics import Bin, bin_index, bins
from .published_sets import publishes
from .rows import (
    Estimate,
    Table,
    Values,
    by_date,
    engine_values,
    estimate,
    minus,
    point_share,
    win_values,
)
from .stability import (
    Settling,
    Stability,
    settling_of,
    stability_of,
    trajectories,
    weekly_ratings,
)

# The value of a small group, next to its matches' predictions, points at single matches.
MIN_MATCHES = 20
EXPERIENCE_GROUPS: Mapping[str, tuple[int, float]] = {
    "0": (0, 0),
    "1 to 4": (1, 4),
    "5 or more": (5, math.inf),
}
ALL = "all"
LOCKED = "Locked release"
DEFAULTS = "Engine defaults"
TUNED_ELO = "Elo, tuned and calibrated"
CANDIDATE = "Candidate"

type MonthPart = Literal["history", "window"]


@dataclass(frozen=True)
class Measure:
    """One number of a table: a metric of one side, or a paired difference, in one group.

    An estimate with a count of 1 or more and no value is hidden. withheld tells why:
    True when the group is large enough itself, but a smaller one could be worked out
    from it, and False when the group is the small one.
    """

    table: str
    group: str
    side: str
    measure: str
    estimate: Estimate
    withheld: bool = False


@dataclass(frozen=True)
class WindowPlay:
    """Matches of the window that are not scored, or that come from tournaments.

    A match can be in more than one of the counts.
    """

    singles: int
    rally: int
    tournaments: int
    tournament_matches: int


@dataclass(frozen=True)
class BinRow:
    """A bin with the date interval of its observed mean, or None when there can be none."""

    bin: Bin
    interval: Interval | None


@dataclass(frozen=True)
class BinTable:
    """The bins of one side's predictions. Empty bins are left out, and small ones are not."""

    side: str
    predicts: Literal["win_probability", "point_share"]
    matches: int
    bins: tuple[BinRow, ...]


@dataclass(frozen=True)
class Declined:
    """The two counts of METHOD.md section 7, for the comparison with no burn-in.

    candidate counts matches that only the candidate declined, and locked those that
    only the locked release declined.
    """

    candidate: int
    locked: int


@dataclass(frozen=True)
class Information:
    """Every result for information only, but for the play checks of section 13.

    The tables of measures are match_type, experience, live_frozen, month,
    exact_share and no_burn_in. months says which part of the ledger each group of the
    month table is from. settling is None when fewer than 20 players have enough matches.
    no_burn_in_declined belongs to the table no_burn_in and is None without it.
    """

    window: WindowPlay
    measures: tuple[Measure, ...]
    tournament_days: int
    months: Mapping[str, MonthPart]
    reliability: tuple[BinTable, ...]
    settling: Settling | None
    stability: Stability
    no_burn_in_declined: Declined | None = None


def build_information(data: CycleData, table: Table, resamples: int = RESAMPLES) -> Information:
    """Every analysis of the cycle. table is the baselines' and gives their tuned settings."""
    every = [
        match
        for match in eligible(data.ledger, data.cfg, burn_in=0)
        if match.played_on >= data.window_start
    ]
    in_window = [match for match in every if match.match_id in data.locked]
    tournament = [match for match in in_window if match.match_type is MatchType.TOURNAMENT]
    fewest = {match.match_id: count for match, count in with_fewest_earlier(data.ledger, data.cfg)}
    by_month = _by_month(data)
    settling = settling_of(trajectories(data.ledger, data.cfg))
    stability = stability_of(weekly_ratings(data.ledger, data.cfg))
    if settling is not None or stability != Stability(None, None):
        publishes(data.ledger)
    return Information(
        window=_window_play(data),
        measures=(
            *_match_types(data, resamples),
            *_experience(data, table, in_window, fewest, resamples),
            *_live_against_frozen(data, tournament, fewest, resamples),
            *_months(data, by_month, resamples),
            *_exact_share(data, resamples),
            *_no_burn_in(data, in_window, fewest, resamples),
        ),
        tournament_days=len({match.played_on for match in tournament}),
        months={month: _part(matches[0], data) for month, matches in by_month.items()},
        reliability=tuple(_reliability(data, table, resamples)),
        settling=settling,
        stability=stability,
        no_burn_in_declined=_declined(data, every),
    )


def _withheld_group(counts: Mapping[str, int]) -> str | None:
    """The group to hide along with the small ones, when their total is published.

    The total less the shown groups gives the hidden ones together. When those are
    fewer than 20 matches, the smallest shown group goes too, the first of equal ones.
    It has at least 20 matches, so one is always enough.
    """
    shown = {group: count for group, count in counts.items() if count >= MIN_MATCHES}
    hidden = sum(counts.values()) - sum(shown.values())
    if not shown or not 0 < hidden < MIN_MATCHES:
        return None
    return min(shown, key=lambda group: shown[group])


def _group_measures(
    table: str,
    group: str,
    side: str,
    matches: Sequence[Match],
    values: Values,
    resamples: int,
    withheld: str | None = None,
) -> Iterator[Measure]:
    """The estimates of a group, or its count alone when it is small or the withheld one."""
    hidden = len(matches) < MIN_MATCHES or group == withheld
    for name, one in values.items():
        found = (
            Estimate(len(matches), None, None, None)
            if hidden
            else estimate(matches, one, resamples)
        )
        yield Measure(table, group, side, name, found, group == withheld)


def _sizes(groups: Mapping[str, Sequence[Match]]) -> dict[str, int]:
    return {group: len(matches) for group, matches in groups.items()}


def _only(values: Values, *names: str) -> Values:
    return {name: values[name] for name in names}


def _window_play(data: CycleData) -> WindowPlay:
    window = [record for record in data.records if record.match.played_on >= data.window_start]
    tournament = [one for one in window if one.match.match_type is MatchType.TOURNAMENT]
    return WindowPlay(
        singles=sum(one.match.rating_format is RatingFormat.SINGLES for one in window),
        rally=sum(one.match.game_format.scoring is ScoringType.RALLY for one in window),
        tournaments=len({one.event for one in tournament if one.event is not None}),
        tournament_matches=len(tournament),
    )


def _match_types(data: CycleData, resamples: int) -> Iterator[Measure]:
    groups = {
        kind.value: [match for match in data.scored if match.match_type is kind]
        for kind in MatchType
    }
    withheld = _withheld_group(_sizes(groups))
    for group, matches in groups.items():
        values = _only(
            engine_values(matches, data.locked), "brier", "log_loss", "accuracy", "favourite_bias"
        )
        yield from _group_measures(
            "match_type", group, LOCKED, matches, values, resamples, withheld
        )


def _by_experience(matches: Iterable[Match], fewest: Mapping[str, int]) -> dict[str, list[Match]]:
    """The matches of each group, by the fewest earlier matches of their players."""
    counted = [(match, fewest[match.match_id]) for match in matches]
    return {
        group: [match for match, count in counted if low <= count <= high]
        for group, (low, high) in EXPERIENCE_GROUPS.items()
    }


def _experience(
    data: CycleData,
    table: Table,
    in_window: Iterable[Match],
    fewest: Mapping[str, int],
    resamples: int,
) -> Iterator[Measure]:
    """The locked release against the defaults and tuned Elo, on what all three predict."""
    elo = table.tuned["Elo"].calibrated
    common = [
        match for match in in_window if match.match_id in data.default and match.match_id in elo
    ]
    # No total of these matches is published, so a small group hides no other one.
    for group, matches in _by_experience(common, fewest).items():
        sides = {
            side: _only(values, "brier", "accuracy")
            for side, values in (
                (LOCKED, engine_values(matches, data.locked)),
                (DEFAULTS, engine_values(matches, data.default)),
                (TUNED_ELO, win_values(matches, elo)),
            )
        }
        for side, values in sides.items():
            yield from _group_measures("experience", group, side, matches, values, resamples)
        for side in (DEFAULTS, TUNED_ELO):
            difference = minus(_only(sides[side], "brier"), sides[LOCKED])
            name = f"{side} minus locked release"
            yield from _group_measures("experience", group, name, matches, difference, resamples)


def frozen_chances(
    ledger: Sequence[Match], matches: Iterable[Match], cfg: Config
) -> dict[str, float]:
    """Team A's win probability in each match from ratings as of the day before it."""
    days: defaultdict[date, list[Match]] = defaultdict(list)
    for match in matches:
        days[match.played_on].append(match)
    found: dict[str, float] = {}
    for day, played in days.items():
        before = [match for match in ledger if match.played_on < day]
        engine = replay(before, cfg=cfg, as_of=day - timedelta(days=1))
        for match in played:
            for player in match.team_a + match.team_b:
                if player not in engine.players:
                    engine.add_player(Player(id=player))
            found[match.match_id] = engine.predict_win_probability(
                match.team_a, match.team_b, match.rating_format, match.game_format, match.best_of
            )
    return found


def _live_against_frozen(
    data: CycleData, tournament: Sequence[Match], fewest: Mapping[str, int], resamples: int
) -> Iterator[Measure]:
    """Live minus frozen: positive means that updating within the day predicted worse."""
    frozen = frozen_chances(data.ledger, tournament, data.cfg)
    groups = _by_experience(tournament, fewest)
    withheld = _withheld_group(_sizes(groups))
    for group, matches in (groups | {ALL: tournament}).items():
        live = _only(engine_values(matches, data.locked), "brier")
        difference = minus(live, win_values(matches, frozen))
        yield from _group_measures(
            "live_frozen", group, "Live minus frozen", matches, difference, resamples, withheld
        )


def _by_month(data: CycleData) -> dict[str, list[Match]]:
    """The eligible matches of the whole ledger that the locked release predicted.

    The month of the lock date is two groups, so that the groups of the window hold
    the scored set and nothing else.
    """
    lock_month = f"{data.lock_date:%Y-%m}"
    months: defaultdict[str, list[Match]] = defaultdict(list)
    for match in eligible(data.ledger, data.cfg):
        if match.match_id in data.locked:
            month = f"{match.played_on:%Y-%m}"
            group = f"{month}, {_part(match, data)}" if month == lock_month else month
            months[group].append(match)
    return dict(months)


def _months(
    data: CycleData, by_month: Mapping[str, Sequence[Match]], resamples: int
) -> Iterator[Measure]:
    # The scored set's total is published, and no total of the history is.
    withheld = _withheld_group(
        _sizes({key: one for key, one in by_month.items() if _part(one[0], data) == "window"})
    )
    for month, matches in by_month.items():
        values = _only(engine_values(matches, data.locked), "brier", "accuracy")
        yield from _group_measures("month", month, LOCKED, matches, values, resamples, withheld)


def _part(match: Match, data: CycleData) -> MonthPart:
    return "window" if match.played_on >= data.window_start else "history"


def _exact_share(data: CycleData, resamples: int) -> Iterator[Measure]:
    """The favourite-side bias against the share that the rules of a game lead to.

    The locked release's expected share is taken as the chance to win a point, as its
    win probability takes it, and it says which side is the favourite.
    """
    values = []
    for match in data.scored:
        chance = data.locked[match.match_id].expected
        bias = point_share(match) - expected_match_share(chance, match)
        values.append(bias if chance >= 0.5 else -bias)
    found = estimate(data.scored, values, resamples)
    yield Measure("exact_share", ALL, LOCKED, "favourite_bias", found)


def _declined(data: CycleData, every: Iterable[Match]) -> Declined | None:
    """What one side declined and the other predicted, of the window with no burn-in."""
    candidate = data.candidate
    if data.plan.rule != "parameter-set" or candidate is None:
        return None
    sides = [(match.match_id in data.locked, match.match_id in candidate) for match in every]
    return Declined(candidate=sides.count((True, False)), locked=sides.count((False, True)))


def _no_burn_in(
    data: CycleData, in_window: Iterable[Match], fewest: Mapping[str, int], resamples: int
) -> Iterator[Measure]:
    """A parameter set's comparison on the window with no burn-in.

    It is a total of the experience groups, and the scored set is public. So with a small
    group of newer players only the count is given: that group would follow from the rest.
    """
    candidate = data.candidate
    if data.plan.rule != "parameter-set" or candidate is None:
        return
    common = [match for match in in_window if match.match_id in candidate]
    newer = list(_by_experience(common, fewest).values())[:-1]
    withheld = any(0 < len(group) < MIN_MATCHES for group in newer)
    locked = _only(engine_values(common, data.locked), "brier", "log_loss")
    other = _only(engine_values(common, candidate), "brier", "log_loss")
    for side, values in (
        (LOCKED, locked),
        (CANDIDATE, other),
        ("Locked release minus candidate", minus(locked, other)),
    ):
        for name, one in values.items():
            found = (
                Estimate(len(common), None, None, None)
                if withheld
                else estimate(common, one, resamples)
            )
            yield Measure("no_burn_in", ALL, side, name, found, withheld)


def _reliability(data: CycleData, table: Table, resamples: int) -> Iterator[BinTable]:
    found = [data.locked[match.match_id] for match in data.scored]
    chances = [one.win_probability for one in found]
    won = [float(team_a_won(match)) for match in data.scored]
    yield BinTable(
        LOCKED,
        "win_probability",
        len(found),
        _bin_rows(data.scored, chances, won, resamples),
    )
    shares = [point_share(match) for match in data.scored]
    yield BinTable(
        LOCKED,
        "point_share",
        len(found),
        _bin_rows(data.scored, [one.expected for one in found], shares, resamples),
    )
    won = [float(team_a_won(match)) for match in table.common]
    for name, baseline in table.tuned.items():
        chances = [baseline.calibrated[match.match_id] for match in table.common]
        yield BinTable(
            f"{name}, tuned and calibrated",
            "win_probability",
            len(table.common),
            _bin_rows(table.common, chances, won, resamples),
        )


def _bin_rows(
    matches: Sequence[Match],
    predicted: Sequence[float],
    observed: Sequence[float],
    resamples: int,
) -> tuple[BinRow, ...]:
    if not matches:
        return ()
    members: defaultdict[int, list[int]] = defaultdict(list)
    for position, value in enumerate(predicted):
        members[bin_index(value)].append(position)
    return tuple(
        BinRow(
            one,
            by_date(
                [matches[position] for position in positions],
                [observed[position] for position in positions],
                resamples,
            ),
        )
        for one, (_, positions) in zip(
            bins(predicted, observed), sorted(members.items()), strict=True
        )
    )
