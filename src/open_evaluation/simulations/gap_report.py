# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Markdown report and the CSV files of the study of a rating gap.

Every sentence has to hold for every possible result, because nobody edits the report after a
run. What follows from the two conditions was fixed in the plan, and is printed here.
"""

from collections.abc import Callable, Iterable, Sequence

from open_engine import __version__ as engine_version

from ..eligibility import BURN_IN
from ..intervals import Interval
from ..rating_gap import (
    LARGEST_DIFFERENCE,
    LEAST_MATCHES,
    LEAST_PLAYERS,
    LEAST_USABLE,
    RANGE,
    WIDEST,
    Outcome,
)
from ..report_text import bullets, document, heading, image, table
from .gap_leagues import (
    BASE,
    CELLS,
    ESTIMATE_RANGE,
    ESTIMATE_SD,
    FORM_SD,
    GIVING,
    LEVEL_SD,
    PLACING_SD,
    ROUNDS,
    STEP_SD,
    UNDERSTATED,
    GapCell,
)
from .gap_study import (
    ERROR_BAR,
    NAME,
    RATE_BAR,
    CellRow,
    CheckRow,
    GapResults,
    Recovery,
    blocked_by_cell,
    blocked_rows,
    cell_rows,
    check_works,
    falling_short,
    method_recovers,
    unbarred_failures,
    verdict_rows,
)
from .league import SKILL_MEAN
from .report import csv_text
from .weight_study import Rate

REPORT_NAME = "rating-gap.md"
CELL_FILE = "cells.csv"
LEAGUES = "leagues.csv"
CSV_NAMES = (CELL_FILE, LEAGUES)
FIGURE = "errors.png"

_NUMBERS = {cell.name: number for number, cell in enumerate(CELLS, 1)}
_HABITS = {
    "": "nothing else",
    "understated": f"everybody understates the distance from the average by {1 - UNDERSTATED:.0%}",
    "form": f"in each match a form term with SD {FORM_SD:g} is added to the log-odds of a point",
    "changing level": "after the estimate, the true level takes a normal step with SD "
    f"{STEP_SD:g} before each night but the first",
}
_BARRED = "cells 1 to 9"


# Words and numbers


def _signed(value: float) -> str:
    """An error in percentage points, without a sign when it rounds to 0."""
    text = f"{100 * value:+.1f}"
    return text if float(text) else "0.0"


def _error(value: float | None, interval: Interval | None) -> str:
    if value is None:
        return "n/a"
    ends = "n/a" if interval is None else f"{_signed(interval.low)}, {_signed(interval.high)}"
    return f"{_signed(value)} [{ends}]"


def _some(value: float | None, show: Callable[[float], str]) -> str:
    return "n/a" if value is None else show(value)


def _rate(rate: Rate) -> str:
    interval = rate.interval
    if interval is None:
        return "n/a"
    return f"{rate.share:.1%} [{interval.low:.1%}, {interval.high:.1%}]"


def _marked(row: CheckRow) -> str:
    return f"{_rate(row.rate)}{' fails' if row.fails else ''}"


def _plain(value: float | None, digits: int = 6) -> str:
    """A number for a file, or an empty cell. A value that rounds to 0 has no sign."""
    if value is None:
        return ""
    text = f"{value:.{digits}f}"
    return text if float(text) else f"{0:.{digits}f}"


def _name(cell: GapCell) -> str:
    return f"`{cell.name}`"


def _of(count: int, of: int) -> str:
    return f"{count:,} of {of:,}"


def _largest(results: GapResults) -> str:
    return f"{results.sizes.matches[-1]:,}"


def _smallest(results: GapResults) -> str:
    return f"{results.sizes.matches[0]:,}"


def _by_size(
    results: GapResults, header: Sequence[str], line: Callable[[CellRow], list[str]]
) -> list[str]:
    """A table of all cells for each size."""
    rows = cell_rows(results)
    blocks = []
    for size in results.sizes.matches:
        blocks += [
            heading(3, f"At {size:,} usable matches"),
            table(header, [line(row) for row in rows if row.size == size]),
        ]
    return blocks


def markdown(results: GapResults) -> str:
    """The whole report."""
    return document(
        [
            "# Is the share at a rating gap of one point measured right, on simulated leagues",
            *_outcome(results),
            *_limits(results),
            *_run(results),
            *_recovery(results),
            *_check(results),
            *_rule(results),
            *_information(results),
            *_how(),
            *_files(),
        ]
    )


# The frame


def _outcome(results: GapResults) -> list[str]:
    found, works = method_recovers(results), check_works(results)
    blocks = [
        heading(2, "The outcome"),
        "A rating gap of one point is taken to mean a side-out game of about 11-4, which is 73% of "
        "the points. Issue #47 sets what the players' own estimates would have to show before "
        "that decision is reopened. This study asks whether the calculation behind the rule finds "
        "the share where it is known, and whether its check stops the leagues in which it cannot.",
        "**This says nothing about real players.** No real estimate was read.",
        "Two conditions were fixed before the study was run:",
        bullets(
            [
                f"**The calculation finds the true share.** In {_BARRED} (mixed courts, and three "
                "groups by level or by rating) at least half of the leagues have an interval that "
                f"is narrow enough at {_largest(results)} usable matches, and the 95% "
                f"interval of the median error is within {100 * ERROR_BAR:g} percentage points. "
                f"At {_smallest(results)}, none of "
                "these cells and none of the strict ones (10 to 12) is precise "
                "and clearly misses by more.",
                "**The check works.** Where courts follow the players' own estimates, a verdict "
                f"above or below the range is not clearly more frequent than {RATE_BAR:.0%}. "
                f"Of the leagues in {_BARRED} that are otherwise ready for a verdict, the check "
                f"does not clearly block more than {RATE_BAR:.0%}.",
            ]
        ),
        heading(3, "What was found"),
    ]
    if found and works:
        blocks.append("**Both conditions hold.**")
    else:
        blocks += (
            ["**The calculation finds the true share.**"] if found else _calculation_missed(results)
        )
        blocks += ["**The check works.**"] if works else _check_failed(results)
    blocks.append(heading(3, "What follows, as it was fixed before the study was run"))
    if found and works:
        blocks.append(
            "The rule, with its check, can be added to `METHOD.md` in a change of its own. It "
            "still needs two cycle reports in a row before the decision is reopened, and nothing "
            "changes by itself."
        )
    else:
        blocks.append(
            "`METHOD.md` gets no rule. The maintainer revises the rule first, and no real "
            "estimate is compared before that."
        )
    return blocks


def _calculation_missed(results: GapResults) -> list[str]:
    short = falling_short(results)
    # A cell that is not precise or not settled does not show that the calculation is wrong.
    said = (
        "**The calculation does not find the true share well enough.**"
        if any(row.recovery is Recovery.FAILS for row in short)
        else "**The study does not show that the calculation finds the true share.**"
    )
    return [
        f"{said} These cells keep the first "
        "condition from holding. The error is in percentage points, with the 95% interval of the "
        "median.",
        table(
            ["Cell", "Usable matches", "Median error", "Reading"],
            [
                [_name(row.cell), f"{row.size:,}", _error(row.error, row.interval), row.recovery]
                for row in short
            ],
        ),
    ]


def _check_failed(results: GapResults) -> list[str]:
    failing = [
        [f"Verdicts in {_name(row.cell)}", row] for row in verdict_rows(results) if row.fails
    ]
    sound = blocked_rows(results)
    failing += [[f"Sound leagues blocked, {_BARRED} together", row] for row in sound if row.fails]
    blocks = ["**The study does not show that the check works.**"]
    if failing:
        blocks = [
            "**The check does not work well enough.**",
            f"The whole 95% interval of these rates lies above {RATE_BAR:.0%}:",
            table(
                ["What", "Usable matches", "Leagues", "Rate"],
                [
                    [what, f"{row.size:,}", _of(row.rate.count, row.rate.of), _rate(row.rate)]
                    for what, row in failing
                ],
            ),
        ]
    if not sound[-1].ready:
        blocks.append(
            f"The check could not be tried on sound leagues, because no league in {_BARRED} was "
            f"ready for a verdict at {_largest(results)} usable matches."
        )
    return blocks


def _limits(results: GapResults) -> list[str]:
    low, high = (end + side * WIDEST / 2 for end, side in zip(RANGE, (-1, 1), strict=True))
    rates = len(verdict_rows(results)) + len(blocked_rows(results))
    return [
        heading(2, "What this study cannot say"),
        bullets(
            [
                "**Every player and match is made up.** We chose the levels, the errors of the "
                "estimates and who gives one.",
                "**Points come from the engine's own model of points,** in which every point has "
                "the same chance. Real play may not follow it.",
                "**One format.** Every match is one side-out game to 11 in doubles.",
                "**The leagues have courts that we chose.** A real organizer can assign them in a "
                "way that no cell has.",
                "**Only large misses are found.** At the widest interval that the rule allows, "
                f"the measured share has to be below about {low:.0%} or above about {high:.0%} "
                "before the rule says anything against 11-4.",
                "**Groups need more data.** In the pilots before this study, three groups needed "
                "about three times the least data of the rule before the interval was narrow "
                "enough.",
                "**A shared habit cannot be corrected.** If players understate how far they are "
                "from the average as a group, neither the calculation nor the check can tell.",
                f"**Only `{BASE.name}` was studied,** and `v2` was not tested. The scale of the "
                "engine cancels in the calculation, so `v2` should change little except where "
                f"`{BASE.name}` cuts ratings off at {BASE.cfg.min_rating:g}.",
                "**The sizes are nested.** A larger size holds the matches of the smaller one, so "
                "they are not separate confirmations.",
                f"**The intervals are not corrected** for their number. There are "
                f"{len(results.cells)} cells at {len(results.sizes.matches)} sizes, and {rates} "
                "rates that the second condition reads.",
                "**The bars are our assumptions.**",
            ]
        ),
    ]


def _run(results: GapResults) -> list[str]:
    sizes, cell = results.sizes, results.cells[0]
    low, high = ESTIMATE_RANGE
    leagues = sizes.leagues * len(results.cells)
    return [
        heading(2, "What was run"),
        bullets(
            [
                f"Engine: openpickleball-engine {engine_version}, settings `{BASE.name}` "
                f"(parameter fingerprint {BASE.cfg.parameter_fingerprint()}).",
                f"Seed: {results.seed}. It is part of the code, and no option changes it.",
                f"Leagues: {sizes.leagues} in each of {len(results.cells)} cells, so {leagues:,} "
                "leagues. Each is independent of every other.",
                f"Each league is read at {' and '.join(f'{size:,}' for size in sizes.matches)} "
                "usable matches.",
                "The seed, the sizes, the cells, the bars and the rules were fixed before the "
                "study was run. Unrounded numbers decide every reading.",
            ]
        ),
        heading(3, "What all leagues have in common"),
        bullets(
            [
                f"{cell.players} players, who all start new at {BASE.cfg.default_rating:g}. True "
                f"level is normal with mean {SKILL_MEAN:g} and SD {LEVEL_SD:g} points, where a "
                "point is the true gap of one point.",
                f"Each player gives an estimate with a chance of {GIVING:.0%}. It is the true "
                f"level plus a normal error with SD {ESTIMATE_SD:g}, kept within {low:.2f} to "
                f"{high:.2f} and rounded to two decimals.",
                f"One night a week, {cell.present} random players play {ROUNDS} rounds on "
                f"{cell.present // 4} courts. A match is one game to 11, win by 2, entered as a "
                "league match.",
                "The log-odds of a point are the gap of the mean true levels of the two teams, "
                "times the log-odds that belong to the true result.",
            ]
        ),
        heading(3, "The calculation and the rule"),
        bullets(
            [
                f"A usable match is side-out doubles in which every player has {BURN_IN} earlier "
                "matches, with at least one estimate on each team.",
                "The calculation measures how the estimates and the points each move with the "
                "ratings just before a match, and divides one by the other.",
                "The check compares the estimates with strengths that come from the points alone, "
                "worked out apart for the odd and the even dates. It reads no rating.",
                f'"{Outcome.NOT_ENOUGH.capitalize()}": fewer than {LEAST_PLAYERS} players with an '
                f"estimate and {LEAST_MATCHES} counted matches, fewer than {LEAST_USABLE:,} usable "
                f"matches, no result, or an interval wider than {WIDEST:g}.",
                f'"{Outcome.DISAGREE.capitalize()}": otherwise, when the check has no result or '
                f"differs from the calculation by more than {LARGEST_DIFFERENCE:g}.",
                f'"{Outcome.ABOVE.capitalize()}" or "{Outcome.BELOW.lower()}": otherwise, when '
                f"the whole interval is outside {RANGE[0]:.0%} to {RANGE[1]:.0%} of the points. "
                "The decision is reopened only when two cycle reports in a row say the same one.",
                f'"{Outcome.NO_LARGE_MISS.capitalize()}": everything else.',
            ]
        ),
        heading(3, "The cells"),
        table(
            ["Number", "Cell", "True share", "What else is true"],
            [
                [
                    str(_NUMBERS[cell.name]),
                    _name(cell),
                    f"{cell.true_share:.1%}",
                    _HABITS[cell.habit],
                ]
                for cell in results.cells
            ],
        ),
        bullets(
            [
                "Mixed: everybody who is there is drawn at random in each round.",
                "Three groups: those who are there are sorted in each round and split into three "
                "equal groups, and each group is mixed. They are sorted by true level plus a "
                f"normal error with SD {PLACING_SD:g} that is new in each round, by the current "
                "rating, or by their own estimate. A player who gave none is placed by a guess "
                "with the same error as an estimate, also new in each round.",
                "Half of the rounds by own estimate: in each round the courts follow the "
                "estimates with a chance of one half, and are mixed otherwise.",
                "Strict: sorted by level, with the same error, and put on courts four by four.",
                "With a form term, the true share is the mean chance of a point over that term.",
            ]
        ),
    ]


# A section for each question


def _recovery(results: GapResults) -> list[str]:
    points = f"{100 * ERROR_BAR:g} percentage points"
    missed = unbarred_failures(results)
    size = _largest(results)
    named = (
        [
            f"At {size} usable matches these are precise and do not recover the true share:",
            bullets(f"{_name(row.cell)}: {_error(row.error, row.interval)}" for row in missed),
        ]
        if missed
        else [f"None of them is precise and does not recover the true share at {size} matches."]
    )
    return [
        heading(2, "Does the calculation find the true share"),
        "The error is the measured share minus the true one, in percentage points. The tables "
        "have the median over the leagues with a result, and its 95% interval by order "
        "statistics.",
        bullets(
            [
                '"Narrow enough" counts the leagues of a cell whose interval is no wider than '
                f"{WIDEST:g}, so that the rule could give a verdict.",
                f'"{Recovery.NOT_PRECISE}": fewer than half of the leagues are narrow enough. This '
                "is no success. The rule would mostly give no verdict there.",
                f'"{Recovery.RECOVERS}": the whole interval of the median error is within '
                f"{points}.",
                f'"{Recovery.FAILS}": the whole interval is more than {points} above or below 0.',
                f'"{Recovery.NOT_SETTLED}": anything else.',
            ]
        ),
        *_by_size(
            results,
            ["Number", "Cell", "Leagues with a result", "Narrow enough", "Median error", "Reading"],
            lambda row: [
                str(_NUMBERS[row.cell.name]),
                _name(row.cell),
                _of(row.results, row.leagues),
                _some(row.narrow.share, "{:.1%}".format),
                _error(row.error, row.interval),
                row.recovery,
            ],
        ),
        heading(3, "The cells without a bar"),
        f"Cells 10 to 12 and 15 to 20 set no bar at {size} usable matches. Cells 15 and 16 were "
        "expected to miss, because a shared habit cannot be corrected. Cells 13 and 14 are there "
        "for the check.",
        *named,
        heading(3, "The figure"),
        image("Median error of the measured share in each cell", FIGURE),
    ]


def _check(results: GapResults) -> list[str]:
    alone = {(row.cell, row.size): row for row in blocked_by_cell(results)}
    sound = [cell for cell in results.cells if (cell, results.sizes.matches[0]) in alone]
    leagues = results.sizes.leagues
    return [
        heading(2, "Does the check work"),
        f'A rate "fails" when its whole 95% Wilson interval lies above {RATE_BAR:.0%}. "Ready '
        'without the check" counts the leagues that have enough data and a narrow interval, so '
        "that only the check can stop a verdict.",
        heading(3, "Courts by own estimates"),
        "The rate is that of a verdict above or below the range, over all leagues of the cell. "
        "Where few leagues are ready, a low rate says little about the check.",
        table(
            ["Cell", "Usable matches", "Ready without the check", "Verdicts"],
            [
                [_name(row.cell), f"{row.size:,}", _of(row.ready, leagues), _marked(row)]
                for row in verdict_rows(results)
            ],
        ),
        heading(3, "Sound leagues that the check blocks"),
        f"The leagues of {_BARRED} are read together, among those that are ready.",
        table(
            ["Usable matches", "Ready without the check", "Blocked"],
            [
                [f"{row.size:,}", _of(row.ready, leagues * len(sound)), _marked(row)]
                for row in blocked_rows(results)
            ],
        ),
        "Each cell alone, for information. There is no bar for these.",
        table(
            ["Cell", *(f"{size:,}" for size in results.sizes.matches)],
            [
                [_name(cell), *(_rate(alone[cell, size].rate) for size in results.sizes.matches)]
                for cell in sound
            ],
        ),
    ]


def _rule(results: GapResults) -> list[str]:
    return [
        heading(2, "What the rule said"),
        "How often each outcome came up in one reading of a league. A single reading reopens "
        "nothing.",
        *_by_size(
            results,
            ["Cell", *(outcome.capitalize() for outcome in Outcome)],
            lambda row: [
                _name(row.cell),
                *(_some(row.outcomes[one].share, "{:.1%}".format) for one in Outcome),
            ],
        ),
    ]


def _information(results: GapResults) -> list[str]:
    return [
        heading(2, "For information: the intervals and simpler calculations"),
        "Nothing here decides. The errors are medians in percentage points, over the leagues in "
        "which that calculation has a result.",
        bullets(
            [
                '"Holds the true share": how often the 95% interval has the true share in it, '
                "among the leagues with a result.",
                '"Every match the same": the main calculation when each match counts the same, and '
                "not each point.",
                '"Estimates against scores": the points compared with the estimates directly, '
                "without ratings.",
                '"Check": the second calculation, which the rule compares with the first.',
            ]
        ),
        *_by_size(
            results,
            [
                "Cell",
                "Median width",
                "Holds the true share",
                "Every match the same",
                "Estimates against scores",
                "Check",
            ],
            lambda row: [
                _name(row.cell),
                _some(row.width, "{:.3f}".format),
                _rate(row.coverage),
                *(_some(value, _signed) for value in (row.by_match, row.direct, row.check)),
            ],
        ),
    ]


def _how() -> list[str]:
    return [
        heading(2, "How to run it"),
        f"`uv run open-eval study --name {NAME} --out <folder>`",
        "`--jobs` sets the number of processes, which changes no result. `--compare <folder>` "
        "compares every line of the text files with those of a published report.",
    ]


def _files() -> list[str]:
    return [
        heading(2, "Files"),
        bullets(
            [
                f"`{CELL_FILE}`: every number of the tables by cell and size. Errors are shares, "
                "not percentage points.",
                f"`{LEAGUES}`: one row for each league and size, from which every other number "
                f"can be worked out again with the true shares in `{CELL_FILE}`.",
            ]
        ),
    ]


# The CSV files


def _ends(interval: Interval | None, digits: int = 6) -> list[str]:
    if interval is None:
        return ["", ""]
    return [_plain(interval.low, digits), _plain(interval.high, digits)]


def _cell_file(results: GapResults) -> str:
    return csv_text(
        [
            "number",
            "cell",
            "usable_matches",
            "true_share",
            "leagues",
            "with_result",
            "narrow",
            "error",
            "error_low_95",
            "error_high_95",
            "reading",
            "width",
            "covered",
            "by_match_error",
            "direct_error",
            "check_error",
            *(outcome.replace(" ", "_") for outcome in Outcome),
        ],
        [
            [
                _NUMBERS[row.cell.name],
                row.cell.name,
                row.size,
                _plain(row.cell.true_share, 9),
                row.leagues,
                row.results,
                row.narrow.count,
                _plain(row.error),
                *_ends(row.interval),
                row.recovery,
                _plain(row.width),
                row.coverage.count,
                *(_plain(value) for value in (row.by_match, row.direct, row.check)),
                *(rate.count for rate in row.outcomes.values()),
            ]
            for row in cell_rows(results)
        ],
    )


def _league_file(results: GapResults) -> str:
    rows: list[Iterable[object]] = []
    for look in results.looks:
        reading = look.reading
        main = reading.main
        rows.append(
            [
                look.cell,
                look.league,
                look.size,
                reading.players,
                # More digits than elsewhere: a count of the other file must not turn on them.
                _plain(None if main is None else main.estimate, 9),
                *_ends(main, 9),
                *(_plain(value, 9) for value in (reading.check, look.direct, look.by_match)),
                reading.outcome,
            ]
        )
    return csv_text(
        [
            "cell",
            "league",
            "usable_matches",
            "players",
            "share",
            "low_95",
            "high_95",
            "check",
            "direct",
            "by_match",
            "outcome",
        ],
        rows,
    )


def csv_files(results: GapResults) -> dict[str, str]:
    """The text of every CSV file, by its name in CSV_NAMES."""
    return {CELL_FILE: _cell_file(results), LEAGUES: _league_file(results)}
