# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which rating systems a report gives only counts for (METHOD.md section 7).

A mean and its count give a sum over a set of matches, and a reader can add and subtract
the sums of all the tables. What is left must never be a sum over 1 to 19 matches.
"""

from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping

from open_engine import Match, MatchType

from .cycle_data import MIN_MATCHES, CycleData
from .few_sums import gives_a_few
from .stand_outs import Side, bias_signs, favourites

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


def counts_only(data: CycleData) -> frozenset[str]:
    """The systems without numbers on side-out doubles: DEFAULTS, CANDIDATE, both or neither.

    The other groups have a rule of their own (group_results.basis). Every baseline predicts
    every match, so none can be one. When only the two
    together give a few matches away, the defaults give way.
    """
    default, candidate = data.default, data.candidate

    def by_default(match: Match) -> int:
        return match.match_id in default

    def by_candidate(match: Match) -> int:
        return candidate is not None and match.match_id in candidate

    hidden = set()
    if _few_or_apart(data, by_default):
        hidden.add(DEFAULTS)
    if candidate is not None and _few_or_apart(data, by_candidate):
        hidden.add(CANDIDATE)
    if not hidden and (
        _gives_a_few(data, lambda match: by_default(match) + by_candidate(match))
        or _gives_a_few(data, lambda match: by_default(match) - by_candidate(match))
    ):
        hidden.add(DEFAULTS)
    return frozenset(hidden)


def _few_or_apart(data: CycleData, predicted: Callable[[Match], int]) -> bool:
    return sum(map(predicted, data.scored)) < MIN_MATCHES or _gives_a_few(data, predicted)


def _gives_a_few(data: CycleData, factor: Callable[[Match], int]) -> bool:
    """Whether a sum with these factors, less the tables by match type, leaves 1 to 19 matches.

    The shown match types and the rest divide the scored matches, and the total of each is
    known. Taking a type away with the factor that most of its matches have leaves the fewest.
    """
    sizes = Counter(match.match_type.value for match in data.scored)
    hidden = {kind for kind, count in sizes.items() if count < MIN_MATCHES}
    hidden |= {*withheld_group(sizes)}
    groups: dict[str, Counter[int]] = {}
    for match in data.scored:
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


def shown_systems(data: CycleData) -> dict[str, frozenset[str]]:
    """The scored side-out doubles of each system that has numbers on them, by its name."""
    hidden = counts_only(data)
    systems = {DEFAULTS: data.default, CANDIDATE: data.candidate}
    return {
        name: frozenset(match.match_id for match in data.scored if match.match_id in predicted)
        for name, predicted in systems.items()
        if predicted is not None and name not in hidden
    }
