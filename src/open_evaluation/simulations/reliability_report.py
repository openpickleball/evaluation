# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Markdown report and the CSV files of the study of reliability.

Every sentence has to hold for every possible result, because nobody edits the report after
a run. A verdict is only ever named by its own words. The table of the candidates says what
each of them gains, with its price for a regular beside it. The text of the connectivity cap
under it shows what the cap gains in the two closed groups, and what it costs there. No other
text names a gain of a candidate.
"""

from collections import Counter
from collections.abc import Callable, Iterable, Sequence

from open_engine import __version__ as engine_version

from ..intervals import Interval
from .gaming import ROUNDS
from .label_leagues import (
    ATTENDANCE,
    AWAY,
    AWAY_STEP_SD,
    FABRICATED,
    JOIN_NIGHT,
    NEWCOMER_SKILLS,
    POOL,
    RISE,
    RISE_FROM,
    SHOCK,
    SHOCK_NIGHT,
    TANKED,
    Event,
    LabelWorld,
    players_of,
)
from .labels import (
    CANDIDATES,
    CAPS,
    CHANGE_POINT,
    CONNECTIVITY,
    FLAGGED_FOR,
    GROWTHS,
    INACTIVITY,
    LABELS,
    LEANING,
    LIMIT,
    MATCHES,
    MISS_SCALE,
    PARTNERS,
    PENALTIES,
    PRESENT,
    RD_ALONE,
    SELF_REPORTED,
    SLACK,
    TOGETHER,
)
from .league import SKILL_MEAN, SKILL_RANGE, SKILL_SD, TRUTH_SCALE
from .noisy_league import LEAGUE_FORM_SD, SELF_REPORTED_SHARE
from .reliability_study import (
    BASE,
    BIN_STARTS,
    CLOSE,
    ESTABLISHED,
    EVERYONE,
    FALL,
    FAR,
    GAIN,
    LEAST_LEAGUES,
    MAPPINGS,
    NAME,
    NOT_SETTLED,
    OVERALL,
    POOLED,
    REACHED,
    REGULARS,
    SPECIAL,
    STATED,
    STEADY,
    STRONG_LEAN,
    TARGETS,
    TOO_FEW,
    WORLDS,
    BinRow,
    Finding,
    GainRow,
    ReliabilityResults,
    StatedRow,
    StepRow,
    Words,
)
from .report import csv_text, table

REPORT_NAME = "reliability.md"
STEPS = "error-steps.csv"
STATED_ERRORS = "stated-errors.csv"
GAINS = "label-comparisons.csv"
LOSSES = "losses.csv"
PICKS = "picked-strengths.csv"
MAPPED = "mappings.csv"
BINS = "error-by-label.csv"
SHOWN = "shown-label.csv"
REACH = "matches-needed.csv"
SHARES = "established.csv"
LEANS = "leans.csv"
MOVED = "moved-labels.csv"
CSV_NAMES = (
    STEPS,
    STATED_ERRORS,
    GAINS,
    LOSSES,
    PICKS,
    MAPPED,
    BINS,
    SHOWN,
    REACH,
    SHARES,
    LEANS,
    MOVED,
)
ERROR_FIGURE = "error-by-label.png"
STATED_FIGURE = "stated-errors.png"

_MAPPED_AT = (20, 40, 60, 80, 90, 100)
_CLOSED = "closed group"
_CLOSED_WORLDS = (_CLOSED, "closed group, same level")
_WORLDS = {world.name: world for world in WORLDS}
_OFFSET = round(SKILL_MEAN - _WORLDS[_CLOSED].group_mean, 6)
_IMPROVERS = "improvers"

type _Cell = tuple[str, str]  # a world and a kind of player
type _Row = StepRow | StatedRow | GainRow


def signed(value: float, digits: int) -> str:
    """With a sign, but none for a value that rounds to 0."""
    text = f"{value:+.{digits}f}"
    return text if text.strip("+-0.") else f"{0:.{digits}f}"


def bin_name(at: int) -> str:
    if at == len(BIN_STARTS) - 1:
        return f"exactly {BIN_STARTS[at]}"
    return f"{BIN_STARTS[at]} to below {BIN_STARTS[at + 1]}"


def _bullets(lines: Iterable[str]) -> str:
    return "\n".join(f"- {line}" for line in lines)


def _number(value: float | None, digits: int = 3) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def _percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1%}"


def _median(value: float | None) -> str:
    return "not reached" if value is None else f"{value:g}"


def _bracket(interval: Interval, digits: int) -> str:
    return f"[{signed(interval.low, digits)}, {signed(interval.high, digits)}]"


def _found(row: _Row, digits: int) -> str:
    """The difference and its verdict. Too few leagues have no difference."""
    if row.finding.corrected is None:
        return row.verdict
    return f"{signed(row.finding.corrected.estimate, digits)} {row.verdict}"


def _cell_name(cell: _Cell) -> str:
    world, kind = cell
    return f"{world} ({kind})"


def markdown(results: ReliabilityResults) -> str:
    """The whole report."""
    blocks = [
        "# Reliability against rating error on simulated leagues",
        *_limits(results),
        *_run(results),
        *_falls(results),
        *_states(results),
        *_gains(results),
        *_candidates(results),
        *_information(results),
        *_how(),
        *_files(),
    ]
    return "\n\n".join(blocks) + "\n"


def _limits(results: ReliabilityResults) -> list[str]:
    return [
        "## What this study cannot say",
        _bullets(
            [
                "**No number here is a promise to a player.** Every number describes leagues that "
                "we made up. Real leagues can differ in every way.",
                "**The expected errors depend on our choice of scenarios.** The pooled mapping "
                f"mixes {len(results.scenarios)} scenarios with equal weight. Other scenarios, or "
                "other weights, would give other expected errors.",
                "**What an input adds follows from the scenarios.** For example, the true skill "
                f"of the closed group was drawn with a mean {_OFFSET:g} lower than the pool's. The "
                "change of skill during a break is our assumption too, so the study can't say how "
                "fast reliability should fade.",
                "**A result covers these formulas and strengths.** It does not cover the idea "
                "behind them: another formula for the same input can do better or worse.",
                "**The connectivity measure was not attacked.** Its known weaknesses "
                "(openpickleball/engine#86) are not simulated here.",
                "**Only `v1` was studied.** Other settings of the engine can give other results.",
                "**It is no ship verdict.** `METHOD.md` section 9 decides on real matches, and "
                "this study has none. It also proposes no text for players.",
            ]
        ),
    ]


# What was run


def _numbers(first: int, count: int) -> str:
    return f"Leagues {first} to {first + count - 1}"


def _run(results: ReliabilityResults) -> list[str]:
    sizes = results.sizes
    low, high = SKILL_RANGE
    least, most = ATTENDANCE
    return [
        "## What was run",
        "Reliability is the number from 0 to 100 that the engine reports beside a rating. This "
        "study asks three things of it in leagues where true skill is known. Does the rating "
        "error fall as reliability rises? Does the error that a value stands for in one world "
        "hold in another? And would another input make it tell more?",
        _bullets(
            [
                f"Engine: openpickleball-engine {engine_version}, base settings `{BASE.name}` "
                f"(parameter fingerprint {BASE.cfg.parameter_fingerprint()}).",
                f"Seed: {results.seed}. It is part of the code, and no option changes it.",
                f"Worlds: {len(results.scenarios) + len(results.others)}. Leagues in each world: "
                f"{sizes.tuning + sizes.test}.",
                f"{_numbers(0, sizes.tuning)} are the tuning leagues. They fit every mapping and "
                f"pick the strengths. {_numbers(sizes.tuning, sizes.test)} are the test leagues, "
                "and every other number comes from them.",
                f"Comparisons: {results.compared:,}. Each verdict is corrected for that number.",
                "After the first run, the text about the price of a candidate was corrected, and "
                "a table of the cap's price in the closed groups was added. No number of the "
                "study changed. The first output is in commit c5a876f.",
            ]
        ),
        "### The leagues",
        _bullets(
            [
                f"A league has {sizes.nights} weekly nights with {ROUNDS} rounds each, and a pool "
                f"of {POOL} players. True skill is drawn with mean {SKILL_MEAN:g} and SD "
                f"{SKILL_SD:g}, and kept within {low:g} to {high:g}. Everybody starts new.",
                f"Each player comes on a night with their own chance, drawn from {least:g} to "
                f"{most:g}. Those who came play random doubles. Whoever finds no seat sits out.",
                "A match is one game to 11, win by 2. A form term, drawn for each match with an "
                f"SD of {LEAGUE_FORM_SD:g}, is added to the difference of the teams' mean skills. "
                "The sum gives the chance of each point through `expected_point_share` on the "
                f"scale {TRUTH_SCALE:g}.",
                f"A match is self-reported with a chance of {SELF_REPORTED_SHARE:.0%}, and is a "
                "league match otherwise. All four players confirm a self-reported one. Matches "
                "are rated live, in the order of play.",
            ]
        ),
        "In most scenarios something happens to a few **special players**, or they do something. "
        "The **regulars** are the players who are special at no time in that world.",
        table(["Scenario", "Special players", "What happens"], _named(results.scenarios)),
        "The other assumptions have no part in the pooled mapping:",
        table(["Assumption", "Special players", "What differs"], _named(results.others)),
        "Leagues with the same number start each kind of random draw from the same seed in every "
        "world. So the worlds in a count are not independent confirmations.",
        "### The rating error",
        _bullets(
            [
                "A **counted match** is a match that the engine took into the ratings. It declines "
                "some, such as too many self-reported ones between the same two teams.",
                "A **reading** is one player after one night. A player has a reading after every "
                "night from their first counted match on, also after a night on which they were "
                "absent.",
                "The readings of a special player count from the night on which the event starts. "
                "Their earlier ones count nowhere.",
                "The **error** is the rating minus true skill on that night, minus the regulars' "
                "mean of the same difference, as an absolute value. It is on the scale of true "
                "skill. So the offset of a closed group counts as error.",
                "The special players are not part of this reference. But their matches change the "
                "ratings of the regulars, and so can shift it.",
                "The regulars' own offset is left out by this. Everybody starts at "
                f"{BASE.cfg.default_rating:g}, the mean of true skill is {SKILL_MEAN:g}, and no "
                "match inside a pool can correct that.",
            ]
        ),
        "### How a verdict is made",
        "A league gives one number to a comparison: the mean over its readings. For all "
        f"scenarios together, one number is the mean over the {len(results.scenarios)} leagues "
        "with the same number, one of each scenario. Repeated "
        "readings of a player are not independent, so they never count as separate "
        "observations. Each comparison has a 95% t interval over the test leagues that have such "
        "a reading, and a wider one that is corrected for the number of comparisons. The "
        "verdict looks at the corrected interval, and the first of these that fits is the one "
        "given:",
        _bullets(
            [
                "A clear difference: the interval is wholly on one side of 0, and the estimate "
                "reaches the bar of that measure.",
                "A small one: the whole interval lies within the bar on either side of 0.",
                f"**{NOT_SETTLED}**: neither fits, and the study does not settle which is true.",
                f"**{TOO_FEW}**: fewer than {LEAST_LEAGUES} leagues have such a reading. There is "
                "no interval then.",
            ]
        ),
        "The intervals leave out the uncertainty of the fitted mappings and of the picked "
        f"strengths, which come from {sizes.tuning} tuning leagues a world. The bars are our "
        "assumptions. A verdict uses the unrounded numbers.",
    ]


_MADE_UP = "at most 24 of the 78 made-up matches count (nights 1 to 4 and 14 to 17)"


def _event(world: LabelWorld, special: int) -> str:
    """What happens to the special players of a world, or what they do."""
    match world.event:
        case Event.SHOCK:
            return f"Their skill drops by {-SHOCK:g} before night {SHOCK_NIGHT} and stays there."
        case Event.IMPROVERS:
            return f"Their skill rises by {RISE:g} before each night from night {RISE_FROM} on."
        case Event.NEWCOMERS:
            skills = ", ".join(f"{skill:.1f}" for skill in NEWCOMER_SKILLS)
            return f"They join on night {JOIN_NIGHT}, with true skills of {skills}."
        case Event.CLOSED_GROUP:
            return (
                "They only ever play each other. Their true skill is drawn with a mean of "
                f"{world.group_mean:.1f}."
            )
        case Event.FIXED_PAIRS:
            return (
                f"They are {special // 2} pairs who always play together, against anybody. A pair "
                "comes together, and the first player's chance to come counts for both."
            )
        case Event.TANKING:
            return (
                f"They lose every match 0-11 on nights {TANKED[0]} to {TANKED[1]}, and then play "
                "normally. If they meet as opponents, the match is played normally too. Their "
                "true skill does not change."
            )
        case Event.FABRICATED:
            return (
                f"After each night they enter {FABRICATED} self-reported matches that were never "
                "played. One of them wins each 11-0, each time with another partner. The same "
                f"{FABRICATED} line-ups come back every night, and the engine counts at most "
                f"{BASE.cfg.self_reported_max_repeats} self-reported matches between the same two "
                f"teams in {BASE.cfg.self_reported_repeat_window_days} days. So {_MADE_UP}."
            )
        case Event.BREAKS:
            return (
                f"They are absent on nights {AWAY[0]} to {AWAY[1]}. Their skill takes a random "
                f"step with an SD of {AWAY_STEP_SD:g} before each of these nights."
            )
        case Event.SELF_REPORTERS:
            return (
                "Every match with one of them is self-reported, and every other one is a league "
                "match."
            )
    return ""


def _described(world: LabelWorld) -> list[str]:
    """Who is special in a world, and all that differs from the steady one."""
    regulars, special = players_of(world)
    among = "of the pool" if len(regulars) < POOL else "more players"
    what = [_event(world, len(special))]
    if world.step_sd:
        what.append(
            f"Everybody's skill takes a random step with an SD of {world.step_sd:g} before each "
            "night after the first."
        )
    if world.form_sd != LEAGUE_FORM_SD:
        what.append(f"The form has an SD of {world.form_sd:g}.")
    if world.self_reported_form_sd is not None:
        what.append(
            f"The form of a self-reported match has an SD of {world.self_reported_form_sd:g}."
        )
    if world.skill_sd != SKILL_SD:
        what.append(f"True skill has an SD of {world.skill_sd:g}.")
    return [
        f"{len(special)} {among}" if special else "none",
        " ".join(filter(None, what)) or "Nothing.",
    ]


def _named(worlds: Iterable[str]) -> list[list[str]]:
    return [[f"`{world}`", *_described(_WORLDS[world])] for world in worlds]


# Counts of verdicts


def _verdicts(rows: Iterable[_Row], words: Words) -> list[str]:
    counts = Counter(row.verdict for row in rows)
    return [str(counts[word]) for word in words.every]


def _groups(results: ReliabilityResults, rows: Sequence[_Row], words: Words) -> list[list[str]]:
    """The counts by the kind of world and of player, and those of every cell together."""
    found = []
    for worlds, what in ((results.scenarios, "scenarios"), (results.others, "other assumptions")):
        for kind in (REGULARS, SPECIAL):
            own = [row for row in rows if row.world in worlds and row.kind == kind]
            found.append([f"{len(worlds)} {what}", kind, *_verdicts(own, words)])
    every = [row for row in rows if row.world != OVERALL]
    return [*found, ["all", "all", *_verdicts(every, words)]]


def _by_cell(results: ReliabilityResults, rows: Sequence[_Row], words: Words) -> str:
    return table(
        ["World and players", *words.every],
        [
            [_cell_name(cell), *_verdicts([r for r in rows if (r.world, r.kind) == cell], words)]
            for cell in results.cells
        ],
    )


def _details(results: ReliabilityResults, rows: Sequence[_Row], header: Sequence[str]) -> str:
    """The difference and the verdict of each comparison, by cell."""
    return table(
        ["World", "Players", *header],
        [
            [*cell, *(_found(row, 3) for row in rows if (row.world, row.kind) == cell)]
            for cell in results.cells
        ],
    )


# The three measures


def _falls(results: ReliabilityResults) -> list[str]:
    bins = [bin_name(at) for at in range(len(BIN_STARTS))]
    return [
        "## Does the error fall as the label rises?",
        "The **present label** is the engine's own `reliability()`, without the limit that keeps "
        "a player with too few verified matches just below 60. It is cut into seven bins: "
        f"{', '.join(bins)}.",
        "Each comparison is the mean error in a bin minus that in the next higher one, in the "
        "leagues that have readings in both.",
        _bullets(
            [
                f"**{FALL.above}**: the error is lower in the higher bin, by at least "
                f"{FALL.bar:g}. This is what a useful label should do.",
                f"**{FALL.below}**: the error is higher in the higher bin, by at least "
                f"{FALL.bar:g}.",
                f"**{FALL.within}**: the difference is within {FALL.bar:g} either way.",
            ]
        ),
        table(["Worlds", "Players", *FALL.every], _groups(results, results.steps, FALL)),
        f"![The mean error in each bin of the present label, in every world]({ERROR_FIGURE})",
        "### Counts in every world",
        _by_cell(results, results.steps, FALL),
        "### Every step",
        "The error in the lower bin minus that in the higher one, and the verdict. "
        f"`{STEPS}` has the intervals.",
        _details(
            results,
            results.steps,
            [f"{low}, then {high}" for low, high in zip(bins, bins[1:], strict=False)],
        ),
    ]


def _states(results: ReliabilityResults) -> list[str]:
    blocks = [
        "## Does a stated error hold in another world?",
        "A **mapping** gives the expected error at each whole value of a label. It is the mean "
        "error of the tuning leagues there, made so that it never rises with the label. A label "
        "is rounded down to a whole number before a mapping is used.",
        _bullets(
            [
                "**The steady mapping** is fitted on the world in which nothing happens.",
                f"**The pooled mapping** is fitted on all {len(results.scenarios)} scenarios "
                "together, with the readings of all players. So a scenario is not new to it. "
                "Only the other assumptions are.",
            ]
        ),
        "Each comparison is the observed error minus the one that the mapping states, in one bin "
        "of the present label.",
        _bullets(
            [
                f"**{STATED.above}**: the ratings are further off than the mapping says, by at "
                f"least {STATED.bar:g}.",
                f"**{STATED.below}**: they are closer than the mapping says, by at least "
                f"{STATED.bar:g}.",
                f"**{STATED.within}**: the difference is within {STATED.bar:g} either way.",
            ]
        ),
        table(
            ["Mapping", "Worlds", "Players", *STATED.every],
            [
                [mapping, *row]
                for mapping in MAPPINGS
                for row in _groups(
                    results, [r for r in results.stated if r.mapping == mapping], STATED
                )
            ],
        ),
        "![The observed error minus the one that the pooled mapping states, in every world]"
        f"({STATED_FIGURE})",
    ]
    for mapping in MAPPINGS:
        rows = [row for row in results.stated if row.mapping == mapping]
        blocks += [
            f"### The {mapping} mapping",
            "Counts in every world:",
            _by_cell(results, rows, STATED),
            "The observed error minus the stated one in each bin, and the verdict. "
            f"`{STATED_ERRORS}` has the intervals.",
            _details(results, rows, [bin_name(at) for at in range(len(BIN_STARTS))]),
        ]
    return blocks


def _strengths(values: Iterable[float], *, digits: int = 2) -> str:
    return ", ".join(f"{value:.{digits}f}" for value in values)


def _formulas() -> list[list[str]]:
    caps, penalties = _strengths(CAPS, digits=0), _strengths(PENALTIES)
    factor = "The present label x (1 - r x "
    return [
        [
            CONNECTIVITY,
            "At most C while the engine's `connected` is false. That is so for a group that never "
            "meets the others, and also for a player who is not yet tied to enough others. So the "
            "cap also holds most players in their first nights, regulars included.",
            f"C = {caps}",
            "yes, as an option that is off by default",
        ],
        [
            PARTNERS,
            f"{factor}max(0, (s - 0.25) / 0.75)), where s is the share of the counted matches "
            "with the most frequent partner. No change below 5 counted matches.",
            f"r = {penalties}",
            "no, it keeps no match count for each partner",
        ],
        [
            SELF_REPORTED,
            f"{factor}s), where s is the share of the counted matches that are self-reported.",
            f"r = {penalties}",
            "no, but it has the counts",
        ],
        [
            INACTIVITY,
            "The present formula, with the RD as of the night taken as sqrt(RD^2 + d^2 x days "
            f"since the player's last counted match), at most {BASE.cfg.rd_max:g}. The engine has "
            f"d = {BASE.cfg.rd_growth_per_day:g}. After a night on which the player had a counted "
            "match, it equals the present label. So it can only differ while a player has none.",
            f"d = {_strengths(GROWTHS)}",
            "no. openpickleball/engine#196 describes it, closed as not planned",
        ],
        [
            LEANING,
            f"{factor}min(1, max(0, (z - 1) / 2))), where z is the absolute sum of the last 20 "
            "misses, divided by the root of their sum of squares. No change below 5 misses, or "
            "when all are 0.",
            f"r = {penalties}",
            "no, but each miss is in the match result",
        ],
        [
            CHANGE_POINT,
            f"At most C for {FLAGGED_FOR} counted matches after a flag. Two sums start at 0. With "
            f"x = miss / {MISS_SCALE:g}, each counted match adds x - {SLACK:g} to one and "
            f"-x - {SLACK:g} to the other, and neither falls below 0. When one is above "
            f"{LIMIT:g}, both go back to 0 and the player is flagged.",
            f"C = {caps}",
            "no",
        ],
        [
            TOGETHER,
            f"The label of `{INACTIVITY}` x the factors of `{PARTNERS}`, `{SELF_REPORTED}` and "
            f"`{LEANING}`, and at most the lower of the caps that apply. Each at its middle "
            "strength.",
            "one",
            "no",
        ],
        [
            RD_ALONE,
            "The RD on that night, from 0 at its maximum to 100.",
            "reference",
            "it has the RD",
        ],
        [MATCHES, "The counted matches, at most 100.", "reference", "it has the count"],
    ]


_AGAINST = {PRESENT: "the present label", RD_ALONE: f"`{RD_ALONE}`", MATCHES: f"`{MATCHES}`"}


def _gains(results: ReliabilityResults) -> list[str]:
    counts = []
    apart = []
    for against, name in _AGAINST.items():
        rows = [row for row in results.gains if row.against == against]
        together = [row for row in rows if row.world == OVERALL]
        counts += [[name, *row] for row in _groups(results, rows, GAIN)]
        counts.append([name, f"{OVERALL} together", EVERYONE, *_verdicts(together, GAIN)])
        apart += [
            f"Compared with {name}, {len(together)} labels in each world:",
            _by_cell(results, rows, GAIN),
        ]
    return [
        "## Does another input tell more?",
        "### The labels",
        "Each label below is worked out beside the engine, and none is given back to it. So all "
        "of them belong to the same ratings. A **miss** is the point share of a player's team "
        "minus the one that the engine predicted before the match.",
        table(["Label", "What it is", "Strengths", f"In engine {engine_version}?"], _formulas()),
        "### The measure",
        "The **loss** of a label is the mean squared difference between the error and the one "
        "that the label's own pooled mapping gives. A lower loss means that the label tells more "
        "about the error. A label that is lower for everybody by one rule gains next to nothing "
        "by that, because every label has a mapping of its own.",
        "Each comparison is the loss of the present label, or of a reference, minus that of the "
        "other label. So a difference above 0 favours the other label.",
        _bullets(
            [
                f"**{GAIN.above}**: the loss is lower, by at least {GAIN.bar:g}.",
                f"**{GAIN.below}**: the loss is higher, by at least {GAIN.bar:g}.",
                f"**{GAIN.within}**: the difference is within {GAIN.bar:g} either way.",
            ]
        ),
        "### How often each verdict came up",
        "These counts are over the labels at all their strengths. The labels are compared with "
        "the present one, and the candidates also with each of the two references. The next "
        "section has the candidates one by one.",
        table(["Compared with", "Worlds", "Players", *GAIN.every], counts),
        *apart,
    ]


# The candidates


def adds_something(results: ReliabilityResults, label: str) -> list[_Cell]:
    """The cells in which a label is better than the present one and both references."""
    better = {
        (row.world, row.kind, row.against)
        for row in results.gains
        if row.label == label and row.verdict == GAIN.above
    }
    return [
        cell for cell in results.cells if all((*cell, against) in better for against in _AGAINST)
    ]


def _candidates(results: ReliabilityResults) -> list[str]:
    against_present = {
        (row.label, row.world, row.kind): row for row in results.gains if row.against == PRESENT
    }
    needed = {
        row.label: _median(row.median)
        for row in results.reached
        if (row.world, row.target) == (STEADY, ESTABLISHED)
    }
    shares = {(row.world, row.kind, row.label): row.established for row in results.established}
    total = len(results.cells)
    rows = []
    for candidate, label in results.picks.items():
        strengths = len(CANDIDATES[candidate])
        cells = adds_something(results, label)
        where = f": {'; '.join(map(_cell_name, cells))}" if cells else ""
        own = [against_present[(label, *cell)] for cell in results.cells]
        named = (
            (OVERALL, EVERYONE),
            (STEADY, REGULARS),
            (_IMPROVERS, REGULARS),
            (_IMPROVERS, SPECIAL),
        )
        rows.append(
            [
                f"{label} (picked from {strengths})" if strengths > 1 else label,
                f"{len(cells)} of {total}{where}",
                *_verdicts(own, GAIN),
                *(against_present[(label, *cell)].verdict for cell in named),
                needed[label],
                needed[PRESENT],
            ]
        )
    return [
        "## The candidates",
        "Each candidate stands here at one strength: the one with the lowest loss on the tuning "
        "leagues of all scenarios. The test leagues had no part in the pick.",
        _bullets(
            [
                "**Adds something in**: the worlds and players for which the candidate was "
                f"{GAIN.above} than the present label, than `{RD_ALONE}` and than `{MATCHES}`.",
                f"The next five columns count its verdicts against the present label in all "
                f"{total} pairs of a world and a kind of player.",
                "The four after them are single verdicts against the present label. The first of "
                "them is over all players of all scenarios.",
                "**The price for a regular** is in the last two columns: how many counted "
                f"matches a regular of `{STEADY}` needed until the label was `{ESTABLISHED}`, "
                f"which means at least {BASE.cfg.established_reliability_threshold:g} with at least "
                f"{BASE.cfg.established_min_verified_matches} verified matches. It is the median "
                "over all these players.",
            ]
        ),
        table(
            [
                "Candidate",
                "Adds something in",
                *GAIN.every,
                "All scenarios together",
                f"Regulars of `{STEADY}`",
                f"Regulars of `{_IMPROVERS}`",
                "The improvers",
                f"Matches to `{ESTABLISHED}`",
                f"Matches to `{ESTABLISHED}`, present label",
            ],
            rows,
        ),
        "For a cap, the price falls on the players whom it holds. Any candidate can cost other "
        f"players more than it costs a regular of `{STEADY}`. `{SHARES}` has the share of "
        f"readings that are `{ESTABLISHED}` for each world and kind of player.",
        f"`{GAINS}` has every strength with its intervals, and `{PICKS}` the losses that the "
        "strengths were picked by.",
        "### The connectivity cap and the offset of a closed group",
        "A closed group never plays anybody else, so nothing in its matches shows how its level "
        "compares with that of the pool. Any gain for such a group depends on the offset that "
        f"we chose. In `{_CLOSED}` the true skill of the group is drawn with a mean {_OFFSET:g} "
        f"lower than the pool's, and in `{_CLOSED_WORLDS[1]}` with the same mean. This is the "
        "connectivity cap at its "
        f"picked strength (`{results.picks[CONNECTIVITY]}`) against the present label, with the "
        "corrected interval:",
        table(
            ["World", "Players", "Difference in loss", "Interval", "Verdict"],
            [
                [
                    world,
                    kind,
                    *_loss_cells(against_present[results.picks[CONNECTIVITY], world, kind]),
                ]
                for world in _CLOSED_WORLDS
                for kind in (SPECIAL, REGULARS)
            ],
        ),
        "Only part of the price stands in the table above, with the candidates: the matches that "
        f"a regular of `{STEADY}` needs. What the cap costs the players of these two worlds is in "
        f"the share of their readings that are `{ESTABLISHED}`:",
        table(
            ["World", "Players", "Present label", f"`{results.picks[CONNECTIVITY]}`"],
            [
                [
                    world,
                    kind,
                    *(
                        _percent(shares[world, kind, label])
                        for label in (PRESENT, results.picks[CONNECTIVITY])
                    ),
                ]
                for world in _CLOSED_WORLDS
                for kind in (SPECIAL, REGULARS)
            ],
        ),
    ]


def _loss_cells(row: GainRow) -> list[str]:
    corrected = row.finding.corrected
    if corrected is None:
        return ["n/a", "n/a", row.verdict]
    return [signed(corrected.estimate, 5), _bracket(corrected, 5), row.verdict]


# The information


def _information(results: ReliabilityResults) -> list[str]:
    return [
        "## For information",
        "These numbers have no verdict, and nothing should be read into a small difference "
        "between two of them. Unless a text says otherwise, a mean or a share is the mean over "
        "the test leagues of that of each league. `n/a` means that no league has such a "
        "reading.",
        *_errors_by_bin(results),
        *_own_mappings(results),
        *_shown(results),
        *_needed(results),
        *_leaning(results),
        *_moving(results),
    ]


def _errors_by_bin(results: ReliabilityResults) -> list[str]:
    bins = range(len(BIN_STARTS))
    found = {(row.world, row.kind, row.bin): row for row in results.bins}
    header = ["World", "Players", *map(bin_name, bins)]

    def own(cell: _Cell) -> list[BinRow]:
        return [found[(*cell, at)] for at in bins]

    def few(row: BinRow) -> str:
        return "*" if 0 < row.leagues < LEAST_LEAGUES else ""

    return [
        "### The error in each bin of the present label",
        "The mean error:",
        table(
            header,
            [
                [*cell, *(_number(row.error) + few(row) for row in own(cell))]
                for cell in results.cells
            ],
        ),
        f"The share of the readings with an error of at most {CLOSE:g}:",
        table(
            header,
            [
                [*cell, *(_percent(row.close) + few(row) for row in own(cell))]
                for cell in results.cells
            ],
        ),
        f"`*`: fewer than {LEAST_LEAGUES} leagues have a reading in that bin, so its number says "
        "little. "
        f"`{BINS}` has the numbers of readings and leagues, and also the mean absolute "
        "difference between rating and true skill without any reference.",
    ]


def _own_mappings(results: ReliabilityResults) -> list[str]:
    mappings = {f"`{world}`": own for world, own in results.mappings.own.items()}
    pooled = results.mappings.of_present()[POOLED]
    return [
        "### How far the expected error moves with our assumptions",
        "The expected error at some values of the present label, when the mapping is fitted on "
        "the tuning leagues of one world alone. A value without a reading takes the error of the "
        "next lower one that has a reading, or of the lowest one with a reading.",
        table(
            ["Fitted on", *map(str, _MAPPED_AT)],
            [
                [name, *(_number(own[at]) for at in _MAPPED_AT)]
                for name, own in {**mappings, "all scenarios (pooled)": pooled}.items()
            ],
        ),
    ]


def _shown(results: ReliabilityResults) -> list[str]:
    return [
        "### The label that players see",
        "The engine shows at most 59.9 to a player with fewer than "
        f"{BASE.cfg.established_min_verified_matches} verified matches. A self-reported match is "
        "not a verified one. A reading is held when this limit makes the shown value lower than "
        "the present label.",
        table(
            [
                "World",
                "Players",
                "Readings",
                "Held",
                "Mean error, held",
                "Mean error, not held",
                f"Mean error, not held and at least {REACHED[0]}",
            ],
            [
                [
                    row.world,
                    row.kind,
                    f"{row.readings:,}",
                    _percent(row.held),
                    _number(row.held_error),
                    _number(row.free_error),
                    _number(row.free_error_from_60),
                ]
                for row in results.shown
            ],
        ),
    ]


def _needed(results: ReliabilityResults) -> list[str]:
    found = {(row.world, row.label, row.target): row for row in results.reached}
    names = [f"at least {level}" for level in REACHED] + [f"`{ESTABLISHED}`"]
    header = [column for name in names for column in (f"Matches, {name}", f"Got there, {name}")]

    def cells(world: str, label: str) -> list[str]:
        rows = [found[world, label, target] for target in TARGETS]
        return [text for row in rows for text in (_median(row.median), _percent(row.share))]

    shares = [row for row in results.established if row.label == PRESENT]
    return [
        "### How many matches a label needs",
        "The counted matches of a regular on the first night with a label of that height: the "
        "median over the regulars of all test leagues, and the share of them who got there. A "
        "player who never did counts as later than everybody who did. `not reached` means that "
        "at most half of them got there.",
        f"Every label in `{STEADY}`:",
        table(
            ["Label", *header],
            [[label.name, *cells(STEADY, label.name)] for label in LABELS if label.name != MATCHES],
        ),
        "The present label in every world:",
        table(
            ["World", *header],
            [[world, *cells(world, PRESENT)] for world in results.mappings.own],
        ),
        f"How many readings are `{ESTABLISHED}` with the present label, of all readings and of "
        f"those with an error of at least {FAR:g}:",
        table(
            ["World", "Players", "All readings", f"Error of at least {FAR:g}"],
            [
                [row.world, row.kind, _percent(row.established), _percent(row.far_established)]
                for row in shares
            ],
        ),
        f"`{REACH}` and `{SHARES}` have every label except `{MATCHES}`.",
    ]


def _leaning(results: ReliabilityResults) -> list[str]:
    return [
        "### Which way a lean points",
        f"A reading leans when z, as in `{LEANING}`, is at least {STRONG_LEAN:g}. The lean "
        "points to the error when the results are above the predicted ones and the rating is "
        "too low, or the reverse.",
        table(
            ["World", "Players", "Readings that lean", "Of these, pointing to the error"],
            [
                [row.world, row.kind, f"{row.leans:,}", _percent(row.to_error)]
                for row in results.leans
            ],
        ),
    ]


def _moving(results: ReliabilityResults) -> list[str]:
    columns = list(dict.fromkeys((row.world, row.night) for row in results.moved))
    found = {(row.label, row.world, row.night): row.interval for row in results.moved}
    return [
        "### Moving one's own label",
        "The leagues with thrown matches and with made-up ones were also played honestly: the "
        "same draws, with the thrown matches played normally and nothing made up. The table has "
        "the special players' mean label minus that in the honest league, with a plain 95% "
        "interval over the leagues. A player without a counted match has a label of 0. In "
        f"`{Event.FABRICATED}`, {_MADE_UP}.",
        table(
            ["Label", *(f"`{world}`, after night {night}" for world, night in columns)],
            [
                [
                    label.name,
                    *(
                        f"{signed(own.estimate, 1)} {_bracket(own, 1)}"
                        for own in (found[(label.name, *column)] for column in columns)
                    ),
                ]
                for label in LABELS
            ],
        ),
        "A player who enters made-up matches with the score that the engine expects can erase a "
        f"lean. That follows from the formula of `{LEANING}`, and it was not simulated.",
    ]


def _how() -> list[str]:
    return [
        "## How to run it",
        f"`uv run open-eval study --name {NAME} --out <folder>`",
        "`--jobs` sets the number of processes, which changes no result. `--compare <folder>` "
        "compares every line of the text files with those of a published report.",
    ]


def _files() -> list[str]:
    plain = "with its 95% interval, its corrected interval and its verdict"
    return [
        "## Files",
        _bullets(
            [
                f"`{STEPS}`: every comparison of neighbouring bins, {plain} (lower bin minus "
                "higher bin).",
                f"`{STATED_ERRORS}`: every comparison with a mapping, {plain} (observed minus "
                "stated).",
                f"`{GAINS}`: every comparison of two labels, {plain} (above 0 favours the first).",
                f"`{LOSSES}`: the mean loss of every label.",
                f"`{PICKS}`: the loss of every label on the tuning leagues, and which strengths "
                "were picked.",
                f"`{MAPPED}`: every mapping at every whole label.",
                f"`{BINS}`: the error in each bin of the present label.",
                f"`{SHOWN}`: what the limit for few verified matches holds.",
                f"`{REACH}`: how many matches a label needs, for every label except `{MATCHES}`.",
                f"`{SHARES}`: how many readings are `{ESTABLISHED}`, for every label except "
                f"`{MATCHES}`.",
                f"`{LEANS}`: which way a lean points.",
                f"`{MOVED}`: how far players moved their own labels.",
            ]
        ),
    ]


# The CSV files


def _six(value: float | None) -> str:
    """Six digits, or an empty cell. A value that rounds to 0 has no sign."""
    if value is None:
        return ""
    text = f"{value:.6f}"
    return text if text.strip("-0.") else "0.000000"


_FINDING = [
    "leagues",
    "difference",
    "low_95",
    "high_95",
    "low_corrected",
    "high_corrected",
    "verdict",
]


def _finding(found: Finding, verdict: str) -> list[object]:
    plain, corrected = found.interval, found.corrected
    if plain is None or corrected is None:
        return [found.leagues, *[""] * 5, verdict]
    values = (plain.estimate, plain.low, plain.high, corrected.low, corrected.high)
    return [found.leagues, *map(_six, values), verdict]


def _mapping_rows(results: ReliabilityResults) -> list[list[object]]:
    fitted = [(world, PRESENT, own) for world, own in results.mappings.own.items()]
    fitted += [
        (POOLED, label.name, own)
        for label, own in zip(LABELS, results.mappings.pooled, strict=True)
    ]
    return [
        [where, label, knot, _six(error)]
        for where, label, own in fitted
        for knot, error in enumerate(own)
    ]


def csv_files(results: ReliabilityResults) -> dict[str, str]:
    """The text of every CSV file, by its name in CSV_NAMES."""
    where = ["world", "players"]

    def rows[Row](own: Iterable[Row], cells: Callable[[Row], list[object]]) -> list[list[object]]:
        return [[row.world, row.kind, *cells(row)] for row in own]

    picked = set(results.picks.values())
    contents = (
        csv_text(
            [*where, "lower_bin", "higher_bin", *_FINDING],
            rows(
                results.steps,
                lambda r: [
                    bin_name(r.bin),
                    bin_name(r.bin + 1),
                    *_finding(r.finding, r.verdict),
                ],
            ),
        ),
        csv_text(
            [*where, "mapping", "bin", *_FINDING],
            rows(
                results.stated,
                lambda r: [r.mapping, bin_name(r.bin), *_finding(r.finding, r.verdict)],
            ),
        ),
        csv_text(
            [*where, "label", "compared_with", *_FINDING],
            rows(results.gains, lambda r: [r.label, r.against, *_finding(r.finding, r.verdict)]),
        ),
        csv_text(
            [*where, "label", "loss"], rows(results.losses, lambda r: [r.label, _six(r.loss)])
        ),
        csv_text(
            ["label", "candidate", "tuning_loss", "picked"],
            [
                [
                    label.name,
                    label.candidate or "",
                    _six(loss),
                    "yes" if label.name in picked else "no",
                ]
                for label, loss in zip(LABELS, results.tuning_losses, strict=True)
            ],
        ),
        csv_text(["fitted_on", "label", "value", "expected_error"], _mapping_rows(results)),
        csv_text(
            [
                *where,
                "bin",
                "readings",
                "leagues",
                "mean_error",
                "share_within_0.25",
                "mean_error_without_reference",
            ],
            rows(
                results.bins,
                lambda r: [
                    bin_name(r.bin),
                    r.readings,
                    r.leagues,
                    *map(_six, (r.error, r.close, r.raw_error)),
                ],
            ),
        ),
        csv_text(
            [
                *where,
                "readings",
                "held_share",
                "held_error",
                "other_error",
                "other_error_from_60",
            ],
            rows(
                results.shown,
                lambda r: [
                    r.readings,
                    *map(_six, (r.held, r.held_error, r.free_error, r.free_error_from_60)),
                ],
            ),
        ),
        csv_text(
            ["world", "label", "target", "median_matches", "share_who_got_there"],
            [
                [r.world, r.label, r.target, _median(r.median), _six(r.share)]
                for r in results.reached
            ],
        ),
        csv_text(
            [*where, "label", "established_share", "established_share_of_errors_from_0.4"],
            rows(
                results.established,
                lambda r: [r.label, _six(r.established), _six(r.far_established)],
            ),
        ),
        csv_text(
            [*where, "leaning_readings", "share_pointing_to_the_error"],
            rows(results.leans, lambda r: [r.leans, _six(r.to_error)]),
        ),
        csv_text(
            ["world", "night", "label", "difference", "low_95", "high_95"],
            [
                [
                    r.world,
                    r.night,
                    r.label,
                    *map(_six, (r.interval.estimate, r.interval.low, r.interval.high)),
                ]
                for r in results.moved
            ],
        ),
    )
    return dict(zip(CSV_NAMES, contents, strict=True))
