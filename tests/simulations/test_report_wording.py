# SPDX-License-Identifier: AGPL-3.0-or-later
"""The wording check of METHOD.md section 15, on every sentence that the report can hold.

The command checks what it writes. Some sentences depend on the results, so each of them is
rendered here, and a term in one is found before a run happens to print it.
"""

from dataclasses import replace
from pathlib import Path

import pytest
from small import small_results

from open_evaluation.simulations.report import CSV_NAMES, REPORT_NAME, csv_files, markdown
from open_evaluation.simulations.suite import Results
from open_evaluation.simulations.summary import Band, WithinSummary
from open_evaluation.terms import HASH_LIST, ForbiddenTermError, check_text, load_hashes, term_hash

HASHES = load_hashes(Path(__file__).parents[2] / HASH_LIST)
ZERO = Band(0.0, 0.0, 0.0)


def drift(direction: str, slope: Band) -> Results:
    results = small_results()
    return replace(results, drift=replace(results.drift, direction=direction, slope=slope))


def no_established_players() -> Results:
    """The last week of a drift so short that nobody has 10 matches."""
    results = small_results()
    *weeks, last = results.drift.weekly
    last = replace(last, established_mean=None, established_gap=None)
    return replace(results, drift=replace(results.drift, weekly=(*weeks, last)))


def bars(matches: int | None) -> Results:
    results = small_results()
    changed = tuple(replace(bar, matches=matches) for bar in results.recovery.bars)
    return replace(results, recovery=replace(results.recovery, bars=changed))


def newcomers(**changes: object) -> Results:
    results = small_results()
    levels = tuple(replace(level, **changes) for level in results.convergence.levels)
    return replace(results, convergence=replace(results.convergence, levels=levels))


def settled(matches: Band | None, never: int) -> tuple[WithinSummary, ...]:
    return tuple(WithinSummary(tolerance, matches, never) for tolerance in (0.25, 0.1))


def isolation(nights: float | None) -> Results:
    results = small_results()
    rates = tuple(
        replace(rate, nights_to_within=nights, cross_matches_to_within=nights)
        for rate in results.isolation.rates
    )
    return replace(results, isolation=replace(results.isolation, rates=rates))


def residual(value: Band | None) -> Results:
    results = small_results()
    rows = tuple(replace(row, residual=value) for row in results.lopsided.rows)
    return replace(results, lopsided=replace(results.lopsided, rows=rows))


def sandbag_background(players: int) -> Results:
    results = small_results()
    gaming = replace(results.sizes.gaming, sandbag_background=players)
    return replace(results, sizes=replace(results.sizes, gaming=gaming))


def recovered(matches: Band | None, never: int) -> Results:
    results = small_results()
    rows = tuple(replace(row, within=settled(matches, never)) for row in results.sandbagging.rows)
    return replace(results, sandbagging=replace(results.sandbagging, rows=rows))


def variety(lowest: int) -> Results:
    results = small_results()
    return replace(results, padding=replace(results.padding, lowest_variety=lowest))


SPANS_ZERO = "The 10th to 90th percentile range of the slope spans zero"
CAVEAT = "high reliability there does not mean the rating has reached true skill"
STARTED_THERE = "this reflects where it started, not fast convergence"
FULL_VARIETY = "so T's factor is 1 throughout"
AT_START = Band(3.5, 3.5, 3.5)
FAR = Band(0.5, 0.5, 0.5)
FIRST = Band(1.0, 1.0, 1.0)

# What the results are, a text that the report must then hold, and one that it must not.
BRANCHES = {
    "inflation": (drift("inflation", FIRST), "Direction: **inflation**", SPANS_ZERO),
    "deflation": (drift("deflation", FIRST), "Direction: **deflation**", SPANS_ZERO),
    "no clear drift": (
        drift("no clear drift", Band(0.0, -1.0, 1.0)),
        "Direction: **no clear drift**",
        "Direction: **inflation**",
    ),
    "slope spans zero": (drift("inflation", Band(0.5, -1.0, 1.0)), SPANS_ZERO, "**deflation**"),
    "nobody has 10 matches": (no_established_players(), "(over their own true skill) | n/a |", ""),
    "bar not reached": (bars(None), "| not reached by 12 | not reached by 12 |", ""),
    "bar reached": (bars(8), "| 8 | 8 |", "not reached by"),
    "newcomer never within": (newcomers(within=settled(None, 2)), "| n/a | 2 of 2 |", ""),
    "newcomer within": (
        newcomers(within=settled(Band(7.0, 7.0, 7.0), 0)),
        "| 7.0 [7.0, 7.0] | 0 of 2 |",
        STARTED_THERE,
    ),
    "reliable and wrong": (newcomers(end_reliability=95.0, end_minus_true=FAR), CAVEAT, ""),
    "reliable and right": (
        newcomers(end_reliability=95.0, end_minus_true=ZERO),
        "is 95.0 (low), 95.0 (middle), 95.0 (high)",
        CAVEAT,
    ),
    "settled at the start": (
        newcomers(within=settled(FIRST, 0), settled=AT_START),
        STARTED_THERE,
        "",
    ),
    "pools never within": (isolation(None), "| not within 4 nights | not within 4 nights |", ""),
    "pools within": (isolation(3.0), "| 3 | 3 |", "not within 4 nights"),
    "no cross matches": (isolation(3.0), "| 3 | n/a (no cross matches) |", ""),
    "empty bin": (residual(None), "| n/a |", ""),
    "someone sits out": (
        sandbag_background(24),
        "X every round and 1 other player(s) sitting out each round on 6 courts",
        "everyone every round on 6 courts. X plays",
    ),
    "nobody sits out": (
        sandbag_background(23),
        "everyone every round on 6 courts. X plays",
        "sitting out",
    ),
    "X never recovers": (recovered(None, 2), "| not within 12 (2 of 2) |", ""),
    "X recovers in some": (recovered(FIRST, 1), "| 1.0 [1.0, 1.0]; not within 12 in 1 of 2 |", ""),
    "X recovers in all": (recovered(FIRST, 0), "| 1.0 [1.0, 1.0] |", "not within 12"),
    "full variety": (variety(12), FULL_VARIETY, "T's count falls below"),
    "low variety": (variety(11), "T's count falls below the target of 12", FULL_VARIETY),
}


@pytest.mark.parametrize("branch", BRANCHES)
def test_every_sentence_that_depends_on_the_results_is_checked(branch: str) -> None:
    results, expected, excluded = BRANCHES[branch]
    text = markdown(results)
    assert expected in text
    assert not excluded or excluded not in text
    check_text(text, REPORT_NAME, HASHES)


def test_the_csv_files_hold_no_forbidden_term() -> None:
    files = csv_files(small_results())
    assert files.keys() == set(CSV_NAMES)
    for name, text in files.items():
        check_text(text, name, HASHES)


def test_the_check_reads_the_words_of_the_report() -> None:
    with pytest.raises(ForbiddenTermError):
        check_text(markdown(small_results()), REPORT_NAME, {term_hash("closed groups")})
