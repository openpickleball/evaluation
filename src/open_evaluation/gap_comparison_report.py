# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a report says of the comparison with the players' own estimates (METHOD.md section 11).

A share is only ever shown as a whole percentage, and only here. No other file of a report and
no output of a command has one.
"""

import math
from collections.abc import Iterator, Mapping

from .cycle_result import CycleResult
from .eligibility import BURN_IN
from .estimates import ESTIMATES_FILE
from .gap_comparison import GapComparison, GapPair, NoComparison
from .intervals import LEAST_SHOWN_DATES
from .rating_gap import (
    LARGEST_DIFFERENCE,
    LEAST_MATCHES,
    LEAST_PLAYERS,
    LEAST_USABLE,
    RANGE,
    WIDEST,
    GapReading,
    Outcome,
    share_at,
)
from .report_numbers import named_cycles
from .report_text import bold, bullets, code, heading, paragraph

TITLE = "A rating gap by the players' own estimates"
_DECISION = "a gap of one point is a game of about 11-4"
_WHY_NONE: Mapping[NoComparison, str] = {
    "no_file": f"the export had no {code(ESTIMATES_FILE)}",
    "unreadable": f"the file {code(ESTIMATES_FILE)} of the export could not be read",
    "no_result": "the cycle has no result",
    "failed": "it could not be worked out",
}


def gap_comparison(result: CycleResult) -> list[str]:
    """The part of a report with results."""
    return [
        heading(3, TITLE),
        paragraph(
            "A gap of one point between two teams is taken to mean a side-out game of about 11-4, "
            f"which is {share_at(math.log(11 / 4)):.0%} of the points. This part asks what share "
            "of the points the stronger team won when the players' own estimates of two teams "
            "differed by one point. It uses every match of the export through the stopping date, "
            "and not only those of the window. It says nothing about whether the engine predicts "
            "better."
        ),
        *_comparison(result.gap),
        *_in_a_row(result),
    ]


def no_gap_comparison(result: CycleResult) -> list[str]:
    """What a report without a result says instead. A pair of other cycles can still be new."""
    return [
        paragraph(
            "This report also has no comparison with the players' own estimates, because the cycle "
            "has no result (METHOD.md, section 11)."
        ),
        *_pairs(result),
    ]


def _comparison(gap: GapComparison) -> list[str]:
    found = gap.reading
    if found is None:
        why = _WHY_NONE[gap.why_none]
        return [paragraph(f"This report does not have the comparison, because {why}.")]
    return [
        paragraph(bold(f"Result: {found.outcome}.")),
        bullets(
            (
                f"Players with an estimate and at least {LEAST_MATCHES} counted matches: "
                f"{found.players}",
                f"Usable matches: {found.usable}",
            )
        ),
        paragraph(
            "A counted match is one of side-out doubles that the locked release rated. A usable "
            f"match is a counted one in which every player had at least {BURN_IN} earlier matches "
            "and each team had at least one player with an estimate. The numbers of this "
            f"comparison are only in this report, and not in {code('information.csv')}."
        ),
        *_shares(gap, found),
        *_averages(gap),
    ]


def _shares(gap: GapComparison, found: GapReading) -> list[str]:
    if found.outcome is Outcome.NOT_ENOUGH or found.main is None:
        return [
            paragraph(
                f"A verdict needs at least {LEAST_PLAYERS} such players, {LEAST_USABLE:,} usable "
                "matches, a result of the calculation and a 95% interval of the share that is no "
                f"wider than {WIDEST}. Without them this report gives no share."
            )
        ]
    main = found.main
    won = f"The stronger team won {main.estimate:.0%} of the points"
    if gap.shows_ends:
        shares = f"{won}, with a 95% interval from {main.low:.0%} to {main.high:.0%}."
    else:
        shares = (
            f"{won}. The interval is not shown, because the usable matches are on fewer than "
            f"{LEAST_SHOWN_DATES} dates and its ends could give away the results of single matches."
        )
    return [
        paragraph(
            shares,
            *_check_and_verdict(found),
            "The shares are rounded to whole percentages. The unrounded numbers decided the "
            "result.",
        ),
        paragraph(_only_large_misses()),
    ]


def _check_and_verdict(found: GapReading) -> Iterator[str]:
    if found.check is None:
        yield "The check, which uses no rating, has no result, so there is no verdict."
        return
    yield f"The check, which uses no rating, gives {found.check:.0%}."
    low, high = (f"{share:.0%}" for share in RANGE)
    match found.outcome:
        case Outcome.DISAGREE:
            yield (
                f"The two differ by more than {100 * LARGEST_DIFFERENCE:.0f} points of share, so "
                "there is no verdict."
            )
        case Outcome.ABOVE:
            yield f"The whole interval is above {high} of the points (about 11-3)."
        case Outcome.BELOW:
            yield f"The whole interval is below {low} of the points (about 11-5)."
        case _:
            yield (
                f"The interval is neither wholly above {high} of the points (about 11-3) nor "
                f"wholly below {low} (about 11-5)."
            )


def _only_large_misses() -> str:
    low, high = RANGE
    return (
        "This comparison finds only large misses. At the widest interval that gives a verdict, the "
        f"measured share has to be below about {_middle(low - WIDEST, low):.0%} or above about "
        f"{_middle(high, high + WIDEST):.0%}."
    )


def _middle(low: float, high: float) -> float:
    """The share of an interval with these ends, which is symmetric in log-odds."""
    return share_at(sum(math.log(share / (1 - share)) for share in (low, high)) / 2)


def _averages(gap: GapComparison) -> list[str]:
    if gap.average_estimate is None or gap.average_rating is None:
        return []
    return [
        paragraph(
            f"The average estimate of these players is {gap.average_estimate:.1f}, and the average "
            "of their doubles ratings under the locked release at the stopping date is "
            f"{gap.average_rating:.1f}. This cannot show that the rating at which a new player "
            "starts is wrong, because players may misjudge themselves as a group."
        )
    ]


def _in_a_row(result: CycleResult) -> list[str]:
    rule = (
        f"The decision that {_DECISION} is reopened only when two official reports in a row are "
        "above the range, or two in a row are below it."
    )
    if result.is_deviation:
        only = "Only official reports count for this, and this is the report of a deviation."
        return [paragraph(rule, only)]
    pairs = _pairs(result)
    if not pairs:
        return [
            paragraph(
                rule, "So far no two official reports in a row are above the range, or below it."
            )
        ]
    return [paragraph(rule, "Nothing changes by itself."), *pairs]


def _pairs(result: CycleResult) -> list[str]:
    series = result.gap_series
    if series is None:
        return []
    return [
        *(paragraph(bold(_reopened(one))) for one in series.reopened),
        *(paragraph(_waiting(one)) for one in series.waiting),
    ]


def _reopened(pair: GapPair) -> str:
    return (
        f"The reports of cycles {pair.earlier} and {pair.later} are two in a row {pair.outcome}, "
        f"so the decision that {_DECISION} is reopened."
    )


def _waiting(pair: GapPair) -> str:
    one = len(pair.waits_for) == 1
    return (
        f"The reports of cycles {pair.earlier} and {pair.later} are both {pair.outcome}. Whether "
        f"they are two in a row waits for {named_cycles(pair.waits_for)}, which "
        f"{'has' if one else 'have'} neither an official report nor a declaration that "
        f"{'it' if one else 'they'} ended."
    )
