# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which rating systems a report gives only counts for (METHOD.md section 7).

A mean and its count give a sum over a set of matches, and a reader can add and subtract
the sums of all the tables. What is left must never be a sum over 1 to 19 matches.
"""

from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from functools import cache
from itertools import product
from typing import Literal

from open_engine import Match, MatchType

from .cycle_data import MIN_MATCHES, CycleData
from .few_sums import gives_a_few
from .kept_answer import kept
from .stand_outs import (
    LIMITS,
    Side,
    bias_signs,
    favourites,
    nearly_all_even,
    nearly_same_chances,
    nearly_same_shares,
    not_even,
)

DEFAULTS = "Engine defaults"
CANDIDATE = "Candidate"

# The factors that a sum of scores is tried with. A reader who adds and subtracts needs no larger
# ones to make two systems, or an even call, cancel in every part of the matches.
_FACTORS = range(-2, 3)

# The predictions of a system, with the matches that a published number of it is on.
type Shown = tuple[Iterable[Match], Side]


def withheld_group(counts: Mapping[str, int]) -> Collection[str]:
    """The group to hide along with the small ones, when their total is published.

    The total less the shown groups gives the hidden ones together. When those are
    fewer than 20 matches, the smallest shown group goes too, the first of equal ones.
    It has at least 20 matches, so one is always enough.
    """
    shown = {group: count for group, count in counts.items() if count >= MIN_MATCHES}
    hidden = sum(counts.values()) - sum(shown.values())
    if not shown or not 0 < hidden < MIN_MATCHES:
        return ()
    return (min(shown, key=lambda group: shown[group]),)


def shown_kinds(matches: Iterable[Match]) -> list[MatchType]:
    """The match types that the table by match type gives results for, on these matches."""
    counts = {kind.value: 0 for kind in MatchType}
    for match in matches:
        counts[match.match_type.value] += 1
    withheld = withheld_group(counts)
    return [
        kind
        for kind in MatchType
        if counts[kind.value] >= MIN_MATCHES and kind.value not in withheld
    ]


# Why a system has counts only. The first three read only which matches it predicted: they are fewer
# than 20, all but 1 to 19, or a few apart from another table. The fourth is any of these on the
# matches that the locked release did not call even. "together" and the names with candidate are of
# the defaults beside the candidate, when each alone could have numbers. "sums" is any other sum of
# the scores (_sums_leave_a_few).
type CountsOnly = Literal[
    "few_predicted",
    "few_declined",
    "apart",
    "few_not_even",
    "own_even",
    "same_chance",
    "same_share",
    "together",
    "candidate_chance",
    "candidate_share",
    "sums",
    "candidate_favourites",
]
# The words of a report for each reason that its counts do not show.
WHY_COUNTS_ONLY: Mapping[CountsOnly, str] = {
    "apart": "its matches and those of another table here are only a few apart",
    "few_not_even": (
        "leaving out the matches that the locked release called even, it predicted or declined "
        "only a few, or its matches are only a few apart from those of another table here"
    ),
    "own_even": "it called nearly all of these matches even",
    "same_chance": "it gave nearly all of these matches the same chance as the locked release",
    "same_share": (
        "it expected the same share of the points as the locked release in nearly all of these "
        "matches"
    ),
    "together": (
        "its matches, taken together with those of the candidate, are only a few apart from "
        "those of another table here"
    ),
    "candidate_chance": "its chances and those of the candidate differ in only a few matches",
    "candidate_share": (
        "its expected shares of the points and those of the candidate differ in only a few matches"
    ),
    "sums": (
        "sums of its scores and those of the other systems would be over only a few of these "
        "matches"
    ),
    "candidate_favourites": (
        "the accuracy or the favourite-side bias of the locked release on just the matches that it "
        "predicted would, beside those of the candidate, tell how a few ended"
    ),
}


def counts_only(data: CycleData) -> frozenset[str]:
    """The systems without numbers on side-out doubles: DEFAULTS, CANDIDATE, both or neither.

    The other groups have a rule of their own (group_results.basis). Every baseline predicts
    every match, so none can be one.
    """
    return frozenset(why_counts_only(data))


@kept
def why_counts_only(data: CycleData) -> Mapping[str, CountsOnly]:
    """Each system with counts only, and why. It reads the predictions and never who won.

    When only the two together give a few matches away, the defaults give way.
    """
    # What a match called even adds to a score is known, so the others are tested apart too.
    parts = [data.scored, *(not_even(data.scored, data.locked, limit) for limit in LIMITS)]
    systems = {CANDIDATE: data.candidate, DEFAULTS: data.default}
    found = {
        name: why
        for name, side in systems.items()
        if side is not None and (why := _alone(data, side, parts)) is not None
    }
    if not found and data.candidate is not None:
        why = _beside_the_candidate(data, data.candidate, parts)
        if why is not None:
            found[DEFAULTS] = why
    return found


def _alone(data: CycleData, side: Side, parts: Sequence[Sequence[Match]]) -> CountsOnly | None:
    """Why this system has counts only, beside the numbers of the locked release alone."""
    scored, *uneven = parts
    predicted = [match for match in scored if match.match_id in side]

    def by_side(match: Match) -> int:
        return match.match_id in side

    if len(predicted) < MIN_MATCHES:
        return "few_predicted"
    if 0 < len(scored) - len(predicted) < MIN_MATCHES:
        return "few_declined"
    if _gives_a_few(data, by_side, scored):
        return "apart"
    for matches in uneven:
        if 0 < sum(map(by_side, matches)) < MIN_MATCHES or _gives_a_few(data, by_side, matches):
            return "few_not_even"
    if nearly_all_even(predicted, side):
        return "own_even"
    if nearly_same_chances(predicted, data.locked, side):
        return "same_chance"
    if nearly_same_shares(predicted, data.locked, side):
        return "same_share"
    return "sums" if _sums_leave_a_few(data, [side]) else None


def _beside_the_candidate(
    data: CycleData, candidate: Side, parts: Sequence[Sequence[Match]]
) -> CountsOnly | None:
    """Why the defaults give way, when each of the two could have numbers alone.

    The two published differences to the locked release add up. So a match that only one of the
    two predicted counts with the locked release's prediction in the place of the other's.
    """
    default = data.default

    def by_both(match: Match) -> int:
        return (match.match_id in default) + (match.match_id in candidate)

    def by_one(match: Match) -> int:
        return (match.match_id in default) - (match.match_id in candidate)

    if any(_gives_a_few(data, factor, part) for part in parts for factor in (by_both, by_one)):
        return "together"
    ours, theirs = ({**data.locked, **side} for side in (default, candidate))
    if nearly_same_chances(data.scored, ours, theirs):
        return "candidate_chance"
    if nearly_same_shares(data.scored, ours, theirs):
        return "candidate_share"
    if _sums_leave_a_few(data, [default, candidate]):
        return "sums"
    # Without the defaults, the table of the baselines is on all the scored matches. So the row of
    # the locked release on theirs goes with them, and the candidate keeps its two numbers.
    of_default, of_candidate = (
        [match for match in data.scored if match.match_id in side] for side in (default, candidate)
    )
    given = [(data.scored, data.locked), (of_candidate, data.locked)]
    new = (of_candidate, candidate)
    if not hides_favourites(new, given) and hides_favourites(
        new, [*given, (of_default, data.locked)]
    ):
        return "candidate_favourites"
    return None


def _sums_leave_a_few(data: CycleData, sides: Sequence[Side]) -> bool:
    """Whether a sum of the scores leaves 1 to 19 matches, with small whole factors.

    The scores are those of these systems, and of the locked release on the matches of each, on all
    the scored matches and on each shown match type. In a Brier score a result has the factor of
    the distance from 0.5 to the chance, and in the squared error of the shares that of the
    expected share, beside a term that only equal numbers of scores added and taken away cancel.
    So a match can drop out of a sum because two systems agree on it, because a call is even, or
    because the factors of its sets cancel, and each part of the matches can have another reason.
    """
    kinds = _shown_or_rest(data)
    cells: dict[tuple[str, tuple[bool, ...]], list[Match]] = {}
    for match in data.scored:
        inside = tuple(match.match_id in side for side in sides)
        cells.setdefault((kinds[match.match_type.value], inside), []).append(match)
    by_kind: dict[str, list[tuple[bool, ...]]] = {}
    for kind, inside in cells:
        by_kind.setdefault(kind, []).append(inside)

    @cache
    def left(
        kind: str, inside: tuple[bool, ...], own: tuple[int, ...], ours: int, limit: float
    ) -> tuple[int, int]:
        """How many matches of a cell stay: by the chances, and by the expected shares."""
        there = [
            (side, one) for side, one, here in zip(sides, own, inside, strict=True) if here and one
        ]
        # Each gap of a sum can be as large as the limit.
        most = limit * max(1, len(there))
        balanced = ours + sum(one for _, one in there) == 0
        by_chance = by_share = 0
        for match in cells[kind, inside]:
            name = match.match_id
            locked = data.locked[name]
            chance = ours * (locked.win_probability - 0.5) + sum(
                one * (side[name].win_probability - 0.5) for side, one in there
            )
            share = ours * locked.expected + sum(one * side[name].expected for side, one in there)
            by_chance += abs(chance) > most
            by_share += not balanced or abs(share) > most
        return by_chance, by_share

    # The opposite of a sum says the same, so the first factor is never negative.
    for own in product((0, 1), *[(-1, 0, 1)] * (len(sides) - 1)):
        for on_sets in product(_FACTORS, repeat=len(sides)):
            for limit in LIMITS:
                found = [0, 0]
                for kind, insides in by_kind.items():
                    # The factor of the locked release on this match type is free.
                    totals = [
                        [
                            left(kind, inside, own, free + _factor_of(on_sets, inside), limit)
                            for inside in insides
                        ]
                        for free in _FACTORS
                    ]
                    for place in (0, 1):
                        found[place] += min(sum(one[place] for one in total) for total in totals)
                if any(0 < one < MIN_MATCHES for one in found):
                    return True
    return False


def _factor_of(on_sets: Sequence[int], inside: Sequence[bool]) -> int:
    return sum(one for one, here in zip(on_sets, inside, strict=True) if here)


def _shown_or_rest(data: CycleData) -> Mapping[str, str]:
    """The match type of the scored matches of each type, or "" for the types without results."""
    sizes = Counter(match.match_type.value for match in data.scored)
    hidden = {kind for kind, count in sizes.items() if count < MIN_MATCHES}
    hidden |= {*withheld_group(sizes)}
    return {kind: "" if kind in hidden else kind for kind in sizes}


def _gives_a_few(data: CycleData, factor: Callable[[Match], int], matches: Iterable[Match]) -> bool:
    """Whether a sum with these factors, less the tables by match type, leaves 1 to 19 of these.

    The shown match types and the rest divide the scored matches, and the total of each is
    known. Taking a type away with the factor that most of its matches have leaves the fewest.
    """
    kinds = _shown_or_rest(data)
    groups: dict[str, Counter[int]] = {}
    for match in matches:
        groups.setdefault(kinds[match.match_type.value], Counter())[factor(match)] += 1
    left = sum(factors.total() - max(factors.values()) for factors in groups.values())
    return 0 < left < MIN_MATCHES


def hides_favourites(new: Shown, given: Collection[Shown]) -> bool:
    """Whether the accuracy or the bias of new, with those given, tells of 1 to 19 matches.

    The sum of the accuracies of two systems counts the matches in which both have one favourite,
    and their difference the others. One that only one of them calls even is in both. Either can
    be a few matches. When there is exactly one even call of only one, whether the wins are odd or
    even tells who won that match. The two biases do the same as the accuracies with the shares of
    the points, and have no even calls. Both numbers go in every case.
    """
    wins = [favourites(matches, side) for matches, side in given]
    if gives_a_few(favourites(*new), wins, wins=True):
        return True
    return gives_a_few(bias_signs(*new), [bias_signs(matches, side) for matches, side in given])


@kept
def favourites_hidden(data: CycleData) -> frozenset[str]:
    """The systems with numbers on side-out doubles, but without the two by favourite.

    These are the accuracy, with its difference, and the favourite-side bias. A main table has the
    locked release on all the scored matches and on those of each system with numbers, and every
    system is tested beside all of these rows. The candidate comes first, and the defaults are
    tested beside its two numbers too, so they give way when the two together tell too much.
    """
    systems = {
        name: [match for match in data.scored if match.match_id in names]
        for name, names in shown_systems(data).items()
    }
    given: list[Shown] = [(own, data.locked) for own in (data.scored, *systems.values())]
    hidden = set()
    for name, side in ((CANDIDATE, data.candidate), (DEFAULTS, data.default)):
        if side is None or name not in systems:
            continue
        own = systems[name]
        if hides_favourites((own, side), given):
            hidden.add(name)
        else:
            given.append((own, side))
    return frozenset(hidden)


def shown_systems(data: CycleData) -> dict[str, frozenset[str]]:
    """The scored side-out doubles of each system that has numbers on them, by its name."""
    hidden = counts_only(data)
    systems = {DEFAULTS: data.default, CANDIDATE: data.candidate}
    return {
        name: frozenset(match.match_id for match in data.scored if match.match_id in predicted)
        for name, predicted in systems.items()
        if predicted is not None and name not in hidden
    }
