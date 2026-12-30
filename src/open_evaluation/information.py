# SPDX-License-Identifier: AGPL-3.0-or-later
"""The analyses of METHOD.md section 11 that a report gives for information only.

A result holds counts, means and intervals, and no code of a player, match, event,
club or submitter.
"""

import math
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from itertools import combinations, product
from typing import Literal

from open_engine import Config, Match, MatchType, Player, RatingFormat, ScoringType, replay

from .baselines import team_a_won
from .breaks import Breaks, find_breaks
from .cycle_data import MIN_MATCHES, CycleData
from .eligibility import eligible, with_fewest_earlier
from .engine_run import Prediction
from .few_sums import Factors
from .game_share import expected_match_share
from .group_results import group_wins
from .intervals import RESAMPLES, Interval
from .kept_answer import kept
from .metrics import Bin, bin_index, bins
from .published_sets import publishes
from .rows import (
    LOCKED,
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
from .segment_groups import ones, published_rows, segments_of
from .stability import (
    Settling,
    Stability,
    settling_of,
    stability_of,
    trajectories,
    weekly_ratings,
)
from .stand_outs import (
    LIMITS,
    Side,
    favourites,
    few_stand_out,
    nearly_all_even,
    nearly_same_chances,
    nearly_same_shares,
)
from .withheld import (
    CANDIDATE,
    DEFAULTS,
    counts_only,
    favourites_hidden,
    hides_favourites,
    shown_kinds,
    shown_systems,
    withheld_group,
)

EXPERIENCE_GROUPS: Mapping[str, tuple[int, float]] = {
    "0": (0, 0),
    "1 to 4": (1, 4),
    "5 or more": (5, math.inf),
}
SCORED_GROUP = "5 or more"
ALL = "all"
TUNED_ELO = "Elo, tuned and calibrated"


@dataclass(frozen=True)
class Measure:
    """One number of a table: a metric of one side, or a paired difference, in one group.

    An estimate with a count of 1 or more and no value is hidden. withheld tells why:
    True when the group is large enough itself, but a smaller one could be worked out from it, or
    a few matches that stand out in its predictions, or when its side gets counts only. False when
    the group is the small one.
    """

    table: str
    group: str
    side: str
    measure: str
    estimate: Estimate
    withheld: bool = False


@dataclass(frozen=True)
class WindowPlay:
    """Counts of all matches of the window: singles, rally matches and those of tournaments.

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

    The tables of measures are match_type, experience, live_frozen, month, exact_share,
    no_burn_in and break. settling is None when fewer than 20 players have enough matches.
    no_burn_in_declined belongs to the table no_burn_in and is None without it.
    """

    window: WindowPlay
    measures: tuple[Measure, ...]
    tournament_days: int
    reliability: tuple[BinTable, ...]
    settling: Settling | None
    stability: Stability
    no_burn_in_declined: Declined | None = None


def build_information(data: CycleData, table: Table, resamples: int = RESAMPLES) -> Information:
    """Every analysis of the cycle. table is the baselines' and gives their tuned settings."""
    every = _eligible_window(data)
    in_window = [match for match in every if match.match_id in data.locked]
    tournament = [match for match in in_window if match.match_type is MatchType.TOURNAMENT]
    fewest = {match.match_id: count for match, count in with_fewest_earlier(data.ledger, data.cfg)}
    settling = settling_of(trajectories(data.ledger, data.cfg))
    stability = stability_of(weekly_ratings(data.ledger, data.cfg))
    if settling is not None or stability != Stability(None, None):
        publishes(data.ledger)
    declined = _declined(data, every)
    return Information(
        window=window_play(data),
        measures=(
            *_match_types(data, resamples),
            *_experience(data, table, in_window, fewest, resamples),
            *_live_against_frozen(data, tournament, fewest, resamples),
            *_months(data, resamples),
            *_exact_share(data, resamples),
            *_no_burn_in(data, table, every, fewest, resamples),
            *_by_longest_break(data, resamples),
        ),
        tournament_days=len({match.played_on for match in tournament}),
        reliability=tuple(_reliability(data, table, resamples)),
        settling=settling,
        stability=stability,
        no_burn_in_declined=declined,
    )


def _eligible_window(data: CycleData) -> list[Match]:
    """The matches of the window that could be scored if there were no burn-in."""
    return [
        match
        for match in eligible(data.ledger, data.cfg, burn_in=0)
        if match.played_on >= data.window_start
    ]


def _withheld_months(
    months: Mapping[str, Sequence[Match]], kinds: Collection[MatchType]
) -> Collection[str]:
    """The fewest months to hide, the smallest first, so that no few matches follow.

    kinds are the match types that are shown. They divide the same matches as the months.
    """
    large = [month for month, matches in months.items() if len(matches) >= MIN_MATCHES]
    large.sort(key=lambda month: len(months[month]))
    for count in range(len(large)):
        for hidden in combinations(large, count):
            if not _gives_a_few(months, {*large} - {*hidden}, kinds):
                return hidden
    return large


def _gives_a_few(
    months: Mapping[str, Sequence[Match]], shown: Collection[str], kinds: Collection[MatchType]
) -> bool:
    """Whether sums of the shown months, the shown match types and the total give a few matches.

    Such a sum counts a match by the factor of its month plus that of its type. The hidden
    months share one factor, and so do the hidden types. A match falls out when its two
    factors cancel. So the types and months fall into sides that cancel within themselves,
    and every match across two sides stays in the sum. A sum with few matches thus needs two
    sides with few across, and any such two sides give one. For a choice of types, the fewest
    are across when each month is on the side of most of its matches.
    """
    columns: defaultdict[str | None, Counter[MatchType | None]] = defaultdict(Counter)
    for month, matches in months.items():
        for match in matches:
            kind = match.match_type if match.match_type in kinds else None
            columns[month if month in shown else None][kind] += 1
    if 0 < columns[None].total() < MIN_MATCHES:
        return True
    for count in range(len(kinds) + 1):
        for side in combinations(kinds, count):
            across = 0
            for column in columns.values():
                here = sum(column[kind] for kind in side)
                across += min(here, column.total() - here)
            if 0 < across < MIN_MATCHES:
                return True
    return False


def _group_measures(
    table: str,
    group: str,
    side: str,
    matches: Sequence[Match],
    values: Values,
    resamples: int,
    withheld: Collection[str] = (),
) -> Iterator[Measure]:
    """The estimates of a group, or its count alone when it is small or the withheld one."""
    hidden = len(matches) < MIN_MATCHES or group in withheld
    for name, one in values.items():
        found = (
            Estimate(len(matches), None, None, None)
            if hidden
            else estimate(matches, one, resamples)
        )
        yield Measure(table, group, side, name, found, group in withheld)


def _sizes(groups: Mapping[str, Sequence[object]]) -> dict[str, int]:
    return {group: len(matches) for group, matches in groups.items()}


def _only(values: Values, *names: str) -> Values:
    return {name: values[name] for name in names}


def window_play(data: CycleData) -> WindowPlay:
    """The plain counts of the window, which tell nothing of any result."""
    window = [record for record in data.records if record.match.played_on >= data.window_start]
    tournament = [one for one in window if one.match.match_type is MatchType.TOURNAMENT]
    return WindowPlay(
        singles=sum(one.match.rating_format is RatingFormat.SINGLES for one in window),
        rally=sum(one.match.game_format.scoring is ScoringType.RALLY for one in window),
        tournaments=len({one.event for one in tournament if one.event is not None}),
        tournament_matches=len(tournament),
    )


def _by_type(matches: Iterable[Match]) -> dict[str, list[Match]]:
    groups: dict[str, list[Match]] = {kind.value: [] for kind in MatchType}
    for match in matches:
        groups[match.match_type.value].append(match)
    return groups


def _match_types(data: CycleData, resamples: int) -> Iterator[Measure]:
    groups = _by_type(data.scored)
    withheld = withheld_group(_sizes(groups))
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


def _by_both_releases(data: CycleData, in_window: Iterable[Match]) -> list[Match]:
    """The matches that the defaults predicted too.

    With counts only they take no match out, as in the table of the baselines.
    """
    if DEFAULTS in counts_only(data):
        return [*in_window]
    return [match for match in in_window if match.match_id in data.default]


@dataclass(frozen=True)
class _ExperienceGroup:
    """An experience group, and which of its numbers would tell how a few of its matches ended.

    even says that the locked release called nearly all of its matches even, so that no side has a
    number. defaults says what the engine's defaults have: their numbers, these without the
    accuracy, or counts only. A group with fewer than 20 matches has counts for that reason alone.
    """

    name: str
    matches: tuple[Match, ...]
    even: bool = False
    defaults: Literal["numbers", "no_accuracy", "counts"] = "numbers"


def _experience_groups(
    data: CycleData, common: Iterable[Match], fewest: Mapping[str, int]
) -> list[_ExperienceGroup]:
    """The groups of these matches. Who won decides nothing."""
    groups = _by_experience(common, fewest)
    return [_experience_group(data, name, own) for name, own in groups.items()]


def _experience_group(data: CycleData, name: str, matches: Sequence[Match]) -> _ExperienceGroup:
    """The rule of the main table (METHOD.md section 7), on the matches of this group."""
    found = _ExperienceGroup(name, tuple(matches))
    if DEFAULTS in counts_only(data):
        found = replace(found, defaults="counts")
    if len(matches) < MIN_MATCHES:
        return found
    if nearly_all_even(matches, data.locked):
        return replace(found, even=True, defaults="counts")
    if found.defaults == "counts":
        return found
    if (
        nearly_all_even(matches, data.default)
        or nearly_same_chances(matches, data.locked, data.default)
        or nearly_same_shares(matches, data.locked, data.default)
    ):
        return replace(found, defaults="counts")
    # The last group repeats the accuracies of the baseline table.
    repeats = name == SCORED_GROUP and DEFAULTS in favourites_hidden(data)
    if repeats or hides_favourites((matches, data.default), [(matches, data.locked)]):
        return replace(found, defaults="no_accuracy")
    return found


def _in_experience(data: CycleData, table: Table, matches: Iterable[Match]) -> list[Match]:
    """The matches of the experience groups, which all the systems there predicted."""
    elo = table.tuned["Elo"].calibrated
    ours = [match for match in matches if match.match_id in data.locked]
    return [match for match in _by_both_releases(data, ours) if match.match_id in elo]


def _experience(
    data: CycleData,
    table: Table,
    in_window: Iterable[Match],
    fewest: Mapping[str, int],
    resamples: int,
) -> Iterator[Measure]:
    """The locked release against the defaults and tuned Elo, on what all three predict."""
    elo = table.tuned["Elo"].calibrated
    common = _in_experience(data, table, in_window)
    # No total of these matches is published, so a small group hides no other one.
    for one in _experience_groups(data, common, fewest):
        group, matches = one.name, one.matches
        # With counts only, the defaults can have declined some, and have no value for those.
        predicted = [match for match in matches if match.match_id in data.default]
        sides = {
            side: _only(values, "brier", "accuracy")
            for side, values in (
                (LOCKED, engine_values(matches, data.locked)),
                (DEFAULTS, engine_values(predicted, data.default)),
                (TUNED_ELO, win_values(matches, elo)),
            )
        }
        counts = {
            side: len(predicted) if side == DEFAULTS else len(matches)
            for side in sides
            if one.even or (side == DEFAULTS and one.defaults == "counts")
        }
        for side, values in sides.items():
            if side in counts:
                yield from _withheld_side(group, side, counts[side], values)
            elif side == DEFAULTS and one.defaults == "no_accuracy":
                shown = _only(values, "brier")
                yield from _group_measures("experience", group, side, matches, shown, resamples)
                yield from _withheld_side(group, side, len(matches), ("accuracy",))
            else:
                yield from _group_measures("experience", group, side, matches, values, resamples)
        for side in (DEFAULTS, TUNED_ELO):
            name = f"{side} minus locked release"
            if side in counts:
                yield from _withheld_side(group, name, counts[side], ("brier",))
                continue
            difference = minus(_only(sides[side], "brier"), sides[LOCKED])
            yield from _group_measures("experience", group, name, matches, difference, resamples)


def _withheld_side(
    group: str, side: str, predicted: int, measures: Iterable[str]
) -> Iterator[Measure]:
    """The count of a side in place of numbers that it cannot have."""
    for name in measures:
        found = Estimate(predicted, None, None, None)
        yield Measure("experience", group, side, name, found, withheld=predicted > 0)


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


def _withheld_live(gaps: Mapping[str, Sequence[float]]) -> Collection[str]:
    """The groups of 20 matches or more to hide, by how far apart live and frozen are in each.

    The difference of two scores is over the matches in which the chances differ, so 1 to 19 of
    those tell how they ended. The total less the shown groups gives the hidden ones together.
    When those have 1 to 19 such matches, the shown group with the fewest goes too. One in which
    nothing differs tells nothing and takes nothing away, so it stays.
    """
    withheld = {*withheld_group(_sizes(gaps))}
    large = {group for group, own in gaps.items() if len(own) >= MIN_MATCHES}
    withheld |= {group for group in large if few_stand_out(gaps[group])}
    if few_stand_out(gap for own in gaps.values() for gap in own):
        # Without the total, nothing can be taken from it.
        return withheld | ({ALL} if sum(map(len, gaps.values())) >= MIN_MATCHES else set())
    for limit in LIMITS:
        apart = {group: sum(gap > limit for gap in own) for group, own in gaps.items()}
        shown = {group: apart[group] for group in gaps if group in large - withheld}
        if 0 < sum(apart.values()) - sum(shown.values()) < MIN_MATCHES:
            withheld.add(min((one for one in shown if shown[one]), key=lambda one: shown[one]))
    return withheld


def _live_against_frozen(
    data: CycleData, tournament: Sequence[Match], fewest: Mapping[str, int], resamples: int
) -> Iterator[Measure]:
    """Live minus frozen: positive means that updating within the day predicted worse.

    METHOD.md, section 11, says when a group or the total is withheld.
    """
    frozen = frozen_chances(data.ledger, tournament, data.cfg)
    groups = _by_experience(tournament, fewest)
    gaps = {
        group: [
            abs(data.locked[one.match_id].win_probability - frozen[one.match_id]) for one in own
        ]
        for group, own in groups.items()
    }
    withheld = _withheld_live(gaps)
    for group, matches in (groups | {ALL: tournament}).items():
        live = _only(engine_values(matches, data.locked), "brier")
        difference = minus(live, win_values(matches, frozen))
        yield from _group_measures(
            "live_frozen", group, "Live minus frozen", matches, difference, resamples, withheld
        )


def _months(data: CycleData, resamples: int) -> Iterator[Measure]:
    """The scored set by month.

    The months before the window are in the report of the cycle before too. Subtracting
    one from the other would give the few matches that only one of the two has. METHOD.md
    asks for the match types and not for the months, so where the two together would give a
    few matches, a month is withheld. All of them are when a system has numbers on only a part
    of the scored matches. With a candidate they also give way to its segments and their bins.
    """
    months, withheld = _by_month(data)
    for month, matches in months.items():
        values = _only(engine_values(matches, data.locked), "brier", "accuracy")
        yield from _group_measures("month", month, LOCKED, matches, values, resamples, withheld)


@kept
def _by_month(data: CycleData) -> tuple[Mapping[str, Sequence[Match]], Collection[str]]:
    """The scored matches of each month, and the months that are withheld."""
    months: defaultdict[str, list[Match]] = defaultdict(list)
    for match in sorted(data.scored, key=lambda one: one.played_on):
        months[f"{match.played_on:%Y-%m}"].append(match)
    if any(len(one) < len(data.scored) for one in shown_systems(data).values()):
        return months, months
    withheld = {*_withheld_months(months, shown_kinds(data.scored))}
    if data.candidate is not None:
        rows = segments_of(data).rows.copy()
        for month in sorted(months, key=lambda month: (-len(months[month]), month)):
            if month in withheld or len(months[month]) < MIN_MATCHES:
                continue
            own = months[month]
            won = favourites(own, data.locked)
            if not rows.add({"locked_errors": [ones(own)], "results": [won]}):
                withheld.add(month)
    return months, withheld


@kept
def breaks_of(data: CycleData) -> Breaks:
    """The groups by longest break, which give way to every other table of the report."""
    rows = published_rows(data) if data.candidate is None else segments_of(data).rows
    given = [*rows.locked_errors]
    months, withheld = _by_month(data)
    for month, matches in months.items():
        if month not in withheld and len(matches) >= MIN_MATCHES:
            given.append(ones(matches))
    return find_breaks(data, given)


def _by_longest_break(data: CycleData, resamples: int) -> Iterator[Measure]:
    found = breaks_of(data)
    for group, matches in found.groups.items():
        values = _only(engine_values(matches, data.locked), "share_mae", "brier")
        yield from _group_measures(
            "break", group, LOCKED, matches, values, resamples, found.withheld
        )


def published_results(data: CycleData) -> list[Factors]:
    """The factor of each match in every published count of wins.

    These are the numbers of the locked release, the candidate and the engine's defaults, also on
    singles and rally matches. Those of the baselines are not among them (METHOD.md, section 13).
    """
    if data.no_result is not None:
        return []
    rows = published_rows(data) if data.candidate is None else segments_of(data).rows
    months, withheld = _by_month(data)
    found = [*rows.results]

    def add(matches: Sequence[Match], predictions: Mapping[str, Prediction]) -> None:
        found.append(favourites(matches, predictions))

    for month, matches in months.items():
        if month not in withheld and len(matches) >= MIN_MATCHES:
            add(matches, data.locked)
    systems, hidden = shown_systems(data), favourites_hidden(data)
    for name, predictions in ((DEFAULTS, data.default), (CANDIDATE, data.candidate)):
        if name in systems and name not in hidden:
            add([one for one in data.scored if one.match_id in systems[name]], predictions)
    fewest = {match.match_id: count for match, count in with_fewest_earlier(data.ledger, data.cfg)}
    in_window = [match for match in _eligible_window(data) if match.match_id in data.locked]
    for one in _experience_groups(data, _by_both_releases(data, in_window), fewest):
        if len(one.matches) >= MIN_MATCHES and not one.even:
            add(one.matches, data.locked)
            if one.defaults == "numbers":
                add(one.matches, data.default)
    return [*found, *group_wins(data)]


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


def _parts(
    data: CycleData, table: Table, every: Iterable[Match], fewest: Mapping[str, int]
) -> Iterator[list[Match]]:
    """The parts that the published sets divide these matches into.

    Matches are in one part when they have the same experience group and the same of the
    engines and tuned baselines predicted them.
    """
    sides = [data.locked, data.candidate or {}]
    if DEFAULTS not in counts_only(data):
        sides.append(data.default)
    sides += [one.calibrated for one in table.tuned.values()]
    for group, matches in _by_experience(every, fewest).items():
        parts: defaultdict[tuple[bool, ...], list[Match]] = defaultdict(list)
        for match in matches:
            parts[tuple(match.match_id in side for side in sides)].append(match)
        # What neither side of the comparison predicted has no result here to give away.
        found = [own for by_side, own in parts.items() if by_side[0] or by_side[1]]
        # The undivided last group is the scored set, whose results are there at any size.
        if len(parts) > 1 or group != SCORED_GROUP:
            yield from found


def _tells_of_a_few(
    data: CycleData,
    candidate: Side,
    every: Iterable[Match],
    groups: Iterable[_ExperienceGroup],
    fewest: Mapping[str, int],
) -> bool:
    """Whether a sum with the scores with no burn-in leaves 1 to 19 matches, by the predictions.

    Less the comparison of the candidate, these scores are on the matches outside the scored set.
    There each experience group has the scores of the locked release and of the engine's defaults,
    where they are shown. So a match drops out when the candidate gives it the chance of one of
    these two, or calls it even, and each group can have another of the three.
    """
    scored = {match.match_id for match in data.scored}
    outside = [m for m in every if m.match_id in data.locked and m.match_id not in scored]
    # The distances from an even call: the candidate and the locked release on the matches of both,
    # and the locked release and the defaults on those of the group.
    parts: list[tuple[_ExperienceGroup, list[tuple[float, float, float, float]]]] = []
    by_name = _by_experience(outside, fewest)
    for group in groups:
        inside = {match.match_id for match in group.matches}
        gaps = []
        for name in (match.match_id for match in by_name[group.name]):
            ours = data.locked[name].win_probability - 0.5
            theirs = candidate[name].win_probability - 0.5 if name in candidate else None
            own = data.default[name].win_probability - 0.5 if name in data.default else 0.0
            gaps.append(
                (
                    0.0 if theirs is None else theirs,
                    0.0 if theirs is None else ours,
                    ours if name in inside else 0.0,
                    own if name in inside else 0.0,
                )
            )
        parts.append((group, gaps))
    small = range(-2, 3)
    for theirs, ours in product((0, 1), small):
        for limit in LIMITS:
            left = 0
            for group, gaps in parts:
                shown = len(group.matches) >= MIN_MATCHES and not group.even
                choices = product(
                    small if shown else (0,),
                    (-1, 0, 1) if shown and group.defaults != "counts" else (0,),
                )
                left += min(
                    sum(
                        abs(theirs * a + ours * b + locked * c + default * d) > limit
                        for a, b, c, d in gaps
                    )
                    for locked, default in choices
                )
            if 0 < left < MIN_MATCHES:
                return True
    return False


def _no_burn_in(
    data: CycleData,
    table: Table,
    every: Sequence[Match],
    fewest: Mapping[str, int],
    resamples: int,
) -> Iterator[Measure]:
    """A parameter set's comparison on the window with no burn-in.

    It is given only when every part of _parts has 20 matches or more. The scored set, the
    candidate's comparison, the common sets, the experience groups and this set are each
    made of whole parts. So any sum of them with any factors counts all the matches of a
    part alike, and what is left of it is nothing or a whole part. The parts outside this
    set count too: a group less this set can leave the few that one side declined.

    The months and match types divide those parts further, and that adds nothing here. They
    are inside the scored set, of which this set holds just what the candidate's comparison
    holds. So this set tells something new only of the newer players, where none of them is.
    Live against frozen and the submitting team's share are other quantities. A sum with
    them holds one of their own groups, and none that is shown has fewer than 20 matches.

    It also needs that no few matches stand out in the predictions (_tells_of_a_few).
    """
    candidate = data.candidate
    if data.plan.rule != "parameter-set" or candidate is None:
        return
    common = [m for m in every if m.match_id in data.locked and m.match_id in candidate]
    # Without any match there is no number to withhold.
    parts = [*_parts(data, table, every, fewest)]
    groups = _experience_groups(data, _in_experience(data, table, every), fewest)
    withheld = bool(common) and (
        CANDIDATE in counts_only(data)
        or any(len(one) < MIN_MATCHES for one in parts)
        or _tells_of_a_few(data, candidate, every, groups, fewest)
    )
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
        bin_rows(data.scored, chances, won, resamples),
    )
    shares = [point_share(match) for match in data.scored]
    yield BinTable(
        LOCKED,
        "point_share",
        len(found),
        bin_rows(data.scored, [one.expected for one in found], shares, resamples),
    )
    won = [float(team_a_won(match)) for match in table.common]
    for name, baseline in table.tuned.items():
        chances = [baseline.calibrated[match.match_id] for match in table.common]
        yield BinTable(
            f"{name}, tuned and calibrated",
            "win_probability",
            len(table.common),
            bin_rows(table.common, chances, won, resamples),
        )


def bin_rows(
    matches: Sequence[Match],
    predicted: Sequence[float],
    observed: Sequence[float],
    resamples: int,
    *,
    private: bool = False,
) -> tuple[BinRow, ...]:
    """The bins of a reliability or point-share table, with their date intervals.

    private is as in rows.estimate: only monitoring asks for the intervals on few dates.
    """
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
                private=private,
            ),
        )
        for one, (_, positions) in zip(
            bins(predicted, observed), sorted(members.items()), strict=True
        )
    )
