# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which rating systems a report gives only counts for (METHOD.md section 7).

A mean and its count give a sum over a set of matches, and a reader can add and subtract
the sums of all the tables. What is left must never be a sum over 1 to 19 matches.
"""

from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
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
# matches that the locked release did not call even. The last three are of the defaults beside the
# candidate, when each alone could have numbers.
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
    return None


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
    return None


def _gives_a_few(data: CycleData, factor: Callable[[Match], int], matches: Iterable[Match]) -> bool:
    """Whether a sum with these factors, less the tables by match type, leaves 1 to 19 of these.

    The shown match types and the rest divide the scored matches, and the total of each is
    known. Taking a type away with the factor that most of its matches have leaves the fewest.
    """
    sizes = Counter(match.match_type.value for match in data.scored)
    hidden = {kind for kind, count in sizes.items() if count < MIN_MATCHES}
    hidden |= {*withheld_group(sizes)}
    groups: dict[str, Counter[int]] = {}
    for match in matches:
        kind = match.match_type.value
        groups.setdefault("" if kind in hidden else kind, Counter())[factor(match)] += 1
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

    These are the accuracy, with its difference, and the favourite-side bias. The candidate is
    tested beside the locked release, and the defaults beside every one of these numbers that a
    main table then has. So the defaults give way when the two together tell too much.
    """
    systems = shown_systems(data)
    given: list[Shown] = [(data.scored, data.locked)]
    hidden = set()
    for name, side in ((CANDIDATE, data.candidate), (DEFAULTS, data.default)):
        if side is None or name not in systems:
            continue
        own = [match for match in data.scored if match.match_id in systems[name]]
        given.append((own, data.locked))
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
