# SPDX-License-Identifier: AGPL-3.0-or-later
"""Whether a few matches stand out in the predictions of one system, or of two together.

The numbers of a report use the predictions themselves, unrounded. When nearly all matches are
alike in them, the numbers tell how the few others ended (METHOD.md, sections 3 and 7).

Everything here reads predictions and never who won. It imports nothing of cycle_data, few_sums
or withheld, because those import it.
"""

from collections.abc import Iterable, Mapping, Sequence

from open_engine import Match

from .engine_run import Prediction

# The value of a small group, next to its matches' predictions, points at single matches.
MIN_MATCHES = 20
# Chances this near to each other, or to 0.5, count as equal. The engine's rounding errors are far
# smaller, and an ordinary difference between two chances is far larger.
SAME = 0.000001
# What counts as zero: a gap within SAME, or an exact zero alone.
LIMITS = (SAME, 0)

type Side = Mapping[str, Prediction]


def few_stand_out(gaps: Iterable[float]) -> bool:
    """Whether 1 to 19 of these are not zero, with SAME as zero or exactly.

    Both count. The accuracy tells an exact zero from any other gap, and when no gap is larger
    than SAME, a difference of two scores is still over the matches with a gap. Gaps that are
    all within SAME but of very different size are not found (METHOD.md section 3).
    """
    found = [abs(gap) for gap in gaps]
    return any(0 < sum(gap > limit for gap in found) < MIN_MATCHES for limit in LIMITS)


def nearly_all_even(matches: Iterable[Match], predictions: Side) -> bool:
    """Whether all but 1 to 19 calls of one system are even.

    A call of exactly 0.5 has the same accuracy, Brier score and log loss whoever won, and one
    within SAME nearly the same Brier score and log loss. So one of these numbers alone can tell
    how the few others ended.
    """
    return few_stand_out(predictions[one.match_id].win_probability - 0.5 for one in matches)


def nearly_same_chances(matches: Iterable[Match], ours: Side, theirs: Side) -> bool:
    """Whether two systems give all but 1 to 19 matches the same chance."""
    return few_stand_out(
        ours[one.match_id].win_probability - theirs[one.match_id].win_probability for one in matches
    )


def nearly_same_shares(matches: Iterable[Match], ours: Side, theirs: Side) -> bool:
    """Whether two systems expect the same share of the points in all but 1 to 19 matches."""
    return few_stand_out(
        ours[one.match_id].expected - theirs[one.match_id].expected for one in matches
    )


def not_even(matches: Iterable[Match], predictions: Side, limit: float) -> Sequence[Match]:
    """The matches that this system does not call even, with this limit."""
    return [one for one in matches if abs(predictions[one.match_id].win_probability - 0.5) > limit]


def favourites(matches: Iterable[Match], predictions: Side) -> dict[str, int]:
    """The factors of the results in a count of the wins of the favourites.

    It is 1 when team A is the favourite and -1 when team B is. An even call always counts half,
    so it says nothing of the result.
    """
    chances = {match.match_id: predictions[match.match_id].win_probability for match in matches}
    return {name: 1 if chance > 0.5 else -1 for name, chance in chances.items() if chance != 0.5}


def bias_signs(matches: Iterable[Match], predictions: Side) -> dict[str, int]:
    """The factors of team A's shares in metrics.favourite_bias, which has no even call."""
    return {
        match.match_id: 1 if predictions[match.match_id].expected >= 0.5 else -1
        for match in matches
    }
