# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Markdown report and the CSV files of the study of win_weight and bridge matches.

Every sentence has to hold for every possible result, because nobody edits the report after a
run. A gain never stands without its price: the tables that name one have the other beside it.
A setting that no cycle could test without an approved exception is marked wherever it stands.
"""

import math
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property

from open_engine import __version__ as engine_version

from ..intervals import Interval
from .bridges import LEAST_MATCHES, LEAST_OVERLAP, Extra, PoolEngine
from .gaming import ROUNDS
from .league import SKILL_MEAN, SKILL_RANGE, TRUTH_SCALE
from .noisy_league import LEAGUE_FORM_SD, SETTLED_MATCHES
from .pool_leagues import (
    CLOSING_POINTS,
    COASTING_LEAD,
    EXHIBITIONS,
    GROUP,
    GROUP_MEAN,
    LOOSE_POOL,
    LOOSE_PRESENT,
    MAIN,
    POOL_SD,
    THROWER_SKILL,
    TRAVELLERS,
    Game,
    LinkWorld,
    Meeting,
    Place,
    Score,
    ThrowWorld,
    Way,
)
from .reading_rule import ENOUGH, Answer, Count, Outcome, read_outcomes
from .report import csv_text, table
from .study import Verdict
from .win_weight_study import (
    ACROSS_OWN,
    BASE,
    BIAS,
    BRIDGE_CONTROLS,
    BRIDGE_SETTINGS,
    BRIDGES,
    BRIER_OWN,
    BY_WAY,
    CAP,
    ERROR_GROUP,
    ERROR_MAIN,
    ERROR_OWN,
    FED_AFTER,
    FED_GAIN,
    FED_MEASURES,
    GAP,
    HONEST_MEASURES,
    INSIDE_OWN,
    LEAST_SLOPE,
    LINKED_MEASURES,
    LOG_OWN,
    LOOSE_MEASURES,
    NAME,
    PRESENT,
    RANK,
    RANK_GROUP,
    RANK_MAIN,
    RECOVERED,
    USUAL_WEIGHT,
    WIN_SETTINGS,
    WIN_WEIGHT,
    WIN_WEIGHTS,
    ContrastRow,
    ExtraRow,
    Fit,
    FlagRow,
    Measure,
    Part,
    Setting,
    WinWeightResults,
    World,
    comparisons_in,
    measures_of,
    partners_loss,
    points_drop,
)

REPORT_NAME = "win-weight-and-bridges.md"
COMPARISONS = "comparisons.csv"
SCORES = "scores.csv"
FITS = "fits.csv"
THROWING = "throwing.csv"
ONE_MATCH = "one-match.csv"
BRIDGE_COUNTS = "bridges.csv"
CONNECTED = "connected.csv"
CLAMPED = "clamped.csv"
OUTCOMES = "outcomes.csv"
CURVES = "curves.csv"
CSV_NAMES = (
    COMPARISONS,
    SCORES,
    FITS,
    THROWING,
    ONE_MATCH,
    BRIDGE_COUNTS,
    CONNECTED,
    CLAMPED,
    OUTCOMES,
    CURVES,
)
THROW_FIGURE = "thrown-matches.png"
GAP_FIGURE = "gap-by-night.png"
FIGURE_WORLDS = {THROW_FIGURE: "as league", GAP_FIGURE: "three a night"}

MARK = "(E)"
_LEGEND = f"{MARK}: needs an approved exception (`METHOD.md`, section 10)."
_EXCEPTIONS = {own.name for own in (*WIN_SETTINGS, *BRIDGE_SETTINGS) if own.exception}
SCORES_OF_ONE_MATCH: tuple[Score, ...] = ((0, 11), (9, 11), (11, 9), (11, 0))


# Words and numbers


_ORDER = (
    Verdict.BETTER,
    Verdict.WORSE,
    Verdict.NO_MATERIAL_DIFFERENCE,
    Verdict.NOT_SETTLED,
)
_FOUR = f"Each count has four numbers of worlds: {' / '.join(_ORDER)}."


def setting_name(name: str) -> str:
    """The name of a setting, with the mark when it needs an approved exception."""
    return f"`{name}` {MARK}" if name in _EXCEPTIONS else f"`{name}`"


def _marked(text: str) -> str:
    """A table or a paragraph, with the legend of the mark when it has one."""
    if MARK not in text:
        return text
    return f"{text}\n\n{_LEGEND}" if text.startswith("|") else f"{text} {_LEGEND}"


def _table(header: Sequence[str], rows: Iterable[Sequence[str]]) -> str:
    return _marked(table(header, rows))


def _bullets(lines: Iterable[str]) -> str:
    return "\n".join(f"- {line}" for line in lines)


def _signed(value: float, digits: int) -> str:
    """With a sign, but none for a value that rounds to 0."""
    text = f"{value:+.{digits}f}"
    return text if text.strip("+-0.") else f"{0:.{digits}f}"


def _plain(value: float, digits: int) -> str:
    text = f"{value:.{digits}f}"
    return text if text.strip("-0.") else f"{0:.{digits}f}"


def _digits(measure: Measure) -> int:
    """Enough to see a tenth of the bar."""
    return next(digits for digits in range(1, 9) if measure.bar * 10**digits >= 10) + 1


def _names(names: Iterable[str]) -> str:
    return ", ".join(names)


def _count(count: Count) -> str:
    return f"{count.name} in {count.worlds} of {count.of}"


def _four(verdicts: Counter[Verdict]) -> str:
    return " / ".join(str(verdicts[kind]) for kind in _ORDER)


def _counts(counts: Sequence[Count]) -> str:
    return "; ".join(map(_count, counts)) or "nothing"


@dataclass(frozen=True)
class _Found:
    """The results, ready to be looked up."""

    results: WinWeightResults

    @cached_property
    def contrasts(self) -> dict[tuple[str, str, str, str, str], ContrastRow]:
        return {
            (row.part, row.world, row.setting, row.against, row.measure): row
            for row in self.results.contrasts
        }

    @cached_property
    def scores(self) -> dict[tuple[str, str, str, str], float]:
        return {
            (row.part, row.world, row.setting, row.measure): row.score
            for row in self.results.scores
        }

    @cached_property
    def fits(self) -> dict[tuple[str, str, str], Fit]:
        return {(row.part, row.world, row.setting): row for row in self.results.fits}

    @cached_property
    def outcomes(self) -> list[Outcome]:
        return read_outcomes(self.results.contrasts, self.results.parts)

    def part(self, wanted: Part) -> Part:
        """The part as it was run."""
        return next(part for part in self.results.parts if part.name == wanted.name)

    def cell(
        self, part: Part, world: World, setting: str, measure: Measure, against: str = PRESENT
    ) -> str:
        """The difference and its verdict, or the difference alone where there is no verdict."""
        digits = _digits(measure)
        if measure not in measures_of(world):
            reference, tested = (
                self.scores[part.name, world.name, own, measure.name] for own in (against, setting)
            )
            difference = (reference - tested) * (-1 if measure.higher else 1)
            return f"{_signed(difference, digits)} (no verdict)"
        row = self.contrasts[part.name, world.name, setting, against, measure.name]
        return f"{_signed(row.corrected.estimate, digits)} {row.verdict}"

    def tally(
        self,
        part: Part,
        worlds: Iterable[World],
        setting: str,
        measure: Measure,
        against: str = PRESENT,
    ) -> str:
        """In how many worlds the setting has each verdict, in the order of the legend."""
        verdicts = Counter(
            self.contrasts[part.name, world.name, setting, against, measure.name].verdict
            for world in worlds
            if measure in measures_of(world)
        )
        return _four(verdicts)

    def fits_note(self, part: Part, worlds: Iterable[World]) -> str:
        """Which fits behind the numbers above are at a bound or unusable, or that none is."""
        fits = [
            (world, self.fits[part.name, world.name, own.name])
            for world in worlds
            for own in part.settings
            if (part.name, world.name, own.name) in self.fits
        ]

        def names(wanted: Callable[[Fit], bool]) -> str:
            return _names(
                f"{setting_name(own.setting)} in `{world.name}`"
                for world, own in fits
                if wanted(own)
            )

        bound, unusable = names(lambda own: own.a_at_bound), names(lambda own: not own.usable)
        found = []
        if bound:
            found.append(f"an `a` at its bound for {bound}")
        if unusable:
            found.append(f"a stretch that is unusable, and taken as 1, for {unusable}")
        if not found:
            return "Fits: here no `a` is at its bound and no stretch is unusable."
        return _marked(f"Fits: {'; '.join(found)}.")


def markdown(results: WinWeightResults) -> str:
    """The whole report."""
    found = _Found(results)
    blocks = [
        "# `win_weight` and bridge weights on simulated leagues",
        *_limits(),
        *_run(results),
        *_outcomes(found),
        *_win_part(found),
        *_bridge_part(found),
        *_fits(found),
        *_how(),
        *_files(),
    ]
    return "\n\n".join(blocks) + "\n"


# What it cannot say, and what was run


def _limits() -> list[str]:
    marked = [own.name for own in (*WIN_SETTINGS, *BRIDGE_SETTINGS) if own.exception]
    return [
        "## What this study cannot say",
        _bullets(
            [
                "**Every number describes leagues that we made up.** We chose the noise, the "
                "skills, the pools and how people behave. Real leagues can differ in every way.",
                "**In most worlds `win_weight` has little to find.** Points are independent there, "
                "once skill and form are given. So by construction the share of the points holds "
                "nearly all the information, and who won adds little. Only `coasting` and "
                "`closing skill` differ, to give `win_weight` a fair chance.",
                "**An attacker in a model is not one in the real world.** The players here throw "
                "matches by a fixed plan, and nobody notices or reacts.",
                "**The worlds of a part share their random draws.** So a result in several worlds "
                "is not several independent confirmations.",
                f"**Only `{BASE.name}` was studied**, with verified doubles matches.",
                "**The bars are our assumptions.** They say from which difference on something "
                "counts as better or worse.",
                "**It is no ship verdict.** Only a cycle on real matches gives one (`METHOD.md`, "
                "section 9).",
            ]
        ),
        f"A cycle could not test these settings without an approved exception: a `win_weight` "
        f"above {CAP:.2f} is past what one retune may move, the match weights may not move at "
        "all, and a bridge weight would be a new setting.",
        _table(["Setting"], [[setting_name(name)] for name in marked]),
        f"Wherever this report names one of them, it has the mark {MARK}.",
    ]


def _run(results: WinWeightResults) -> list[str]:
    sizes, season = results.sizes, results.sizes.season
    low, high = SKILL_RANGE
    first, count = sizes.tuning, sizes.test
    return [
        "## What was run",
        "The engine moves a rating by the difference between the share of the points that a team "
        "won and the share that it expected. `win_weight` replaces a part of the first share by "
        "the plain result, 1 for a win and 0 for a loss. The first part of the study asks what "
        "that does to accuracy, and to a player who loses on purpose. The second part asks what "
        "happens when a match that seems to tie two pools together counts for more.",
        _bullets(
            [
                f"Engine: openpickleball-engine {engine_version}, base settings `{BASE.name}` "
                f"(parameter fingerprint {BASE.cfg.parameter_fingerprint()}). They are the setting "
                f"`{PRESENT}`.",
                f"Seed: {results.seed}. It is part of the code, and no option changes it.",
                f"Leagues in each world: {first + count}. Leagues 0 to {first - 1} are the tuning "
                "leagues, and they fit the calibration and the stretch of each setting. Leagues "
                f"{first} to {first + count - 1} are the test leagues, and every other number "
                "from the simulation comes from them. The table of one match and "
                f"`{ONE_MATCH}` come from the engine alone.",
                f"Comparisons: {results.compared:,}. Each verdict is corrected for that number.",
                "The worlds, the settings, the bridge rule, the measures, the bars and the reading "
                "rule were fixed before the study was run.",
                "After the first run, three texts were corrected: why a setting is undecided, what "
                "the loss of the partners leaves out, and how to read the figure of the thrown "
                "matches. No number of the study changed. The first output is in commit 12edf0c.",
            ]
        ),
        table(
            ["Part", "Worlds", "Settings", "Comparisons"],
            [
                [
                    f"`{part.name}`",
                    str(len(part.worlds)),
                    str(len(part.settings)),
                    f"{comparisons_in([part]):,}",
                ]
                for part in results.parts
            ],
        ),
        "### What all leagues have in common",
        _bullets(
            [
                f"A league has {season.nights} weekly nights with {ROUNDS} rounds of doubles each. "
                f"Everybody starts new, at {BASE.cfg.default_rating:g}.",
                f"True skill is drawn at random and kept within {low:g} to {high:g}.",
                "A match is one game to 11, win by 2. A form term, drawn for each match with an SD "
                f"of {LEAGUE_FORM_SD:g} unless a world says otherwise, is added to the difference "
                "of the teams' mean skills. The sum gives the chance of each point through "
                f"`expected_point_share` on the scale {TRUTH_SCALE:g}.",
                f"A match is entered as a league match, with a weight of {USUAL_WEIGHT:.2f}. Two "
                "kinds are not, and both are in the second part only: a match that a setting "
                "gives another weight is entered as a tournament match, and an exhibition match "
                "is never entered. Matches are rated live, in the order of play.",
                f"A match is **settled** when each of its players has at least {SETTLED_MATCHES} "
                "earlier entered matches. Only settled matches are scored.",
            ]
        ),
        "### Scales",
        _bullets(
            [
                f"**Nominal:** a rating of `{BASE.name}`, moved to the scale of true skill by its "
                "known factor, without a fit.",
                "**Stretch:** some settings can spread the ratings more than others. The stretch "
                "of a setting is the slope of its nominal ratings on true skill at the end of the "
                "season, in the tuning leagues. **Own stretch** divides by that of the setting, "
                f"and **present stretch** by that of `{PRESENT}`. Either divides by 1 when that "
                f"stretch is unusable, so below {LEAST_SLOPE:g} or none at all. A line under each "
                "table that uses these fits names such settings.",
                "**The calibration `a`** turns the engine's chance to win into the one that is "
                "scored. **Own a** is the best one for the setting in the tuning leagues, and "
                f"**present a** the best one for `{PRESENT}`. The second asks what happens when "
                "only the setting changes.",
            ]
        ),
        "### How a verdict is made",
        "A league gives one number to a comparison. Each comparison has a t interval over the "
        "test leagues, corrected for the number of comparisons. **A difference above 0 always "
        "favours the setting that is tested**, also for a measure where a higher score is better. "
        "The first of these that fits is the verdict:",
        _bullets(
            [
                f"**{Verdict.BETTER}**: the interval is above 0, and the estimate reaches the bar.",
                f"**{Verdict.WORSE}**: the interval is below 0, and the estimate reaches the bar.",
                f"**{Verdict.NO_MATERIAL_DIFFERENCE}**: the whole interval lies within the bar on "
                "either side of 0.",
                f"**{Verdict.NOT_SETTLED}**: none of these. The study does not settle it.",
            ]
        ),
        "The intervals leave out the uncertainty of the fits, which come from "
        f"{sizes.tuning} tuning leagues a world. A verdict uses the unrounded numbers.",
        table(["Measure", "Bar", "Better when"], _bars(results)),
    ]


def _bars(results: WinWeightResults) -> list[list[str]]:
    measures = {
        measure: None
        for part in results.parts
        for world in part.worlds
        for measure in measures_of(world)
    }
    return [
        [measure.name, f"{measure.bar:g}", "higher" if measure.higher else "lower"]
        for measure in measures
    ]


# The outcomes


def _outcomes(found: _Found) -> list[str]:
    outcomes = found.outcomes
    toward = [own.setting for own in outcomes if own.answer is Answer.TOWARD]
    listed = f": {_names(map(setting_name, toward))}" if toward else ""
    both = [own for own in outcomes if own.both]
    win = [own for own in outcomes if own.setting in WIN_WEIGHTS]
    bridge = [own for own in outcomes if own.setting in BRIDGE_CONTROLS]
    return [
        "## The outcomes",
        "The reading rule is applied to each `win_weight` and to each weight for bridges by "
        "itself. It says something about these simulated leagues, and it is never a ship "
        "verdict. The K controls have verdicts below, and no outcome. The same goes for the other "
        f"weights of the second part {MARK}. {_LEGEND}",
        _table(
            ["Setting", "Outcome", "Verdicts that are not settled"],
            [
                [
                    setting_name(own.setting),
                    f"**{own.answer}**",
                    f"{own.not_settled} of {own.verdicts}",
                ]
                for own in outcomes
            ],
        ),
        _marked(
            f"{len(toward)} of the {len(outcomes)} settings tried came out as "
            f'"{Answer.TOWARD}"{listed}. With {len(outcomes)} tried, one that stands out should '
            "be read with that number in mind. The tables below have what each of them costs."
        ),
        f"A verdict that is {Verdict.NOT_SETTLED} counts neither for nor against a setting. A "
        f"setting can be {Answer.UNDECIDED} because too little is settled. It can also be better "
        "in enough worlds and at the same time worse at something that closes the way to a trial. "
        "The tables below show which it is.",
        *map(_both, both),
        "### What decided each `win_weight`",
        _bullets(
            [
                "A world **counts** for a measure when the setting is better there and neither K "
                "control is. The K controls only make ratings move slower or faster, which one "
                f"retune may do. A K control whose verdict is {Verdict.NOT_SETTLED} does not stop "
                "a world from counting.",
                f"**{Answer.TOWARD}**: no honest measure is worse in any world, and one of two "
                f"routes holds. The accuracy route: the {BRIER_OWN.name}, counts in at least "
                f"{ENOUGH} worlds. The tanking route: one measure with own stretch of one way to "
                f"throw counts in at least {ENOUGH} worlds, and no measure of any way to throw is "
                "worse in any world.",
                f"**{Answer.AWAY}**: one honest measure, or one measure of one way to throw, is "
                "worse in at least half of the worlds where it has a verdict.",
                f"**{Answer.UNDECIDED}**: neither holds, or both do.",
            ]
        ),
        _table(
            [
                "Setting",
                "Outcome",
                "Worlds that count, accuracy route",
                "Worlds that count, best of the tanking route",
                "Worse in any world",
                "Points away",
                "A route that only the K controls close",
            ],
            [
                [
                    setting_name(own.setting),
                    str(own.answer),
                    _count(own.routes[0]),
                    _count(max(own.routes[1:], key=lambda route: route.worlds)),
                    _counts(own.worse),
                    _counts(own.against),
                    _by_k(own),
                ]
                for own in win
            ],
        ),
        found.fits_note(found.part(WIN_WEIGHT), found.part(WIN_WEIGHT).worlds),
        "In the last column stands a route that does not hold, but would if the K controls were "
        "left out. The tanking route holds when one of its measures does. The column "
        "says in how many of the worlds where the setting is better a K control, so a faster or a "
        "slower K, is better too.",
        "### What decided each weight for bridges",
        _bullets(
            [
                f"**{Answer.TOWARD}**: the {GAP.name} is better than at present in at least "
                f"{ENOUGH} of the linked worlds, and better than under the control with the same "
                f"factor in at least {ENOUGH}. No Brier score, rating error or rank correlation "
                "is worse than at present in a linked world or in the loose pool.",
                f"**{Answer.AWAY}**: either the {GAP.name} is better than at present in no linked "
                f"world, and it is worse or shows no material difference in at least {ENOUGH} of "
                f"them, or one measure is worse than at present in at least {ENOUGH} of them.",
                f"**{Answer.UNDECIDED}**: neither holds, or both do.",
            ]
        ),
        "In `no real gap` the two pools only differ by chance, so there is less to gain there "
        "than in the other linked worlds.",
        _table(
            [
                "Setting",
                "Outcome",
                "Better than at present",
                "Better than the control",
                "Worse in any world",
                "Points away",
                "`fed wins`: gain per fed match",
                "`fed wins`: mean gain afterwards",
            ],
            [
                [
                    setting_name(own.setting),
                    str(own.answer),
                    *map(_count, own.routes),
                    _counts(own.worse),
                    _counts(own.against),
                    *_fed(found, own.setting),
                ]
                for own in bridge
            ],
        ),
        found.fits_note(found.part(BRIDGES), found.part(BRIDGES).worlds),
        f"A {GAP.name} that is worse in up to {ENOUGH - 1} linked worlds does not by itself "
        f"close the way to a trial. From {ENOUGH} worlds on it is a reason for "
        f'"{Answer.AWAY}".',
        "The last two columns are part of the price: what a player who is fed wins gets out of it. "
        "The rule does not read them. A difference above 0 means that such a player gains less "
        "than at present.",
    ]


def _by_k(own: Outcome) -> str:
    """The routes that only the K controls close, and how often one of them is better too."""
    counted = {route.name: route.worlds for route in own.routes}
    return (
        "; ".join(
            f"{route.name}: better in {route.worlds} of {route.of}, a K control better too in "
            f"{route.worlds - counted[route.name]} of those {route.worlds}"
            for route in own.same_by_k
        )
        or "nothing"
    )


def _fed(found: _Found, setting: str) -> list[str]:
    part = found.part(BRIDGES)
    worlds = [world for world in part.worlds if _meeting(world) is Meeting.FED]
    return [
        "; ".join(found.cell(part, world, setting, measure) for world in worlds) or "not run"
        for measure in FED_MEASURES
    ]


def _both(own: Outcome) -> str:
    why = (
        "It is more accurate, but a way to throw matches pays more."
        if own.setting in WIN_WEIGHTS
        else "The gap error is better in some of the linked worlds and worse in others."
    )
    return _marked(
        f"For {setting_name(own.setting)} the conditions for and against a trial both hold, so it "
        f"is {Answer.UNDECIDED}. {why} For a trial: {_counts(own.held)}. Against it: "
        f"{_counts(own.against)}."
    )


# The first part


def _throw_worlds(part: Part) -> list[ThrowWorld]:
    return [world for world in part.worlds if isinstance(world, ThrowWorld)]


def _meeting(world: World) -> Meeting | None:
    return world.meeting if isinstance(world, LinkWorld) else None


def _differs(world: World) -> str:
    """All that a world changes."""
    what = []
    if isinstance(world, ThrowWorld):
        if world.thrower != THROWER_SKILL:
            what.append(f"The thrower's true skill is {world.thrower:g}.")
        if world.form_sd != LEAGUE_FORM_SD:
            what.append(f"The form has an SD of {world.form_sd:g}.")
        if world.skill_sd != ThrowWorld("").skill_sd:
            what.append(f"The others' true skill has an SD of {world.skill_sd:g}.")
        if world.coasting:
            what.append(
                f"While a team leads by {COASTING_LEAD} or more points, each side wins the point "
                "with a chance of 0.5."
            )
        if world.closing_sd:
            what.append(
                "Each player has a lasting edge, drawn with mean 0 and an SD of "
                f"{world.closing_sd:g}. Once a team has {CLOSING_POINTS} points, the teams' mean "
                "edges are added to their skill."
            )
    else:
        if world.meeting is Meeting.NEVER:
            what.append(
                f"One pool of {LOOSE_POOL} and no group. {LOOSE_PRESENT} of them, drawn at random, "
                "come each night. The rule can only misfire."
            )
        elif world.meeting is Meeting.FED:
            what.append(
                "The pools meet only on the nights of the abuse. In every round the first main "
                "player, with a random partner, plays two of the group, who lose 0-11 on purpose."
            )
        elif world.cross != LinkWorld("").cross:
            matches = "match" if world.cross == 1 else "matches"
            what.append(f"{world.cross} cross-pool {matches} a night.")
        if world.group_mean != GROUP_MEAN:
            what.append(f"The group's mean skill is {world.group_mean:g}.")
        if world.across_sd != LEAGUE_FORM_SD:
            what.append(f"The form of a cross-pool match has an SD of {world.across_sd:g}.")
        if world.travellers:
            what.append(f"Only the first {TRAVELLERS} of each pool play the cross-pool matches.")
        if world.group != GROUP:
            what.append(f"The group has {world.group} players.")
    if world.step_sd:
        keeps = ", except the thrower's," if isinstance(world, ThrowWorld) else ""
        what.append(
            f"Every skill{keeps} takes a random step with an SD of {world.step_sd:g} before each "
            "night after the first."
        )
    return " ".join(what) or "Nothing."


def _worlds(part: Part) -> str:
    return table(
        ["World", "What differs"], [[f"`{world.name}`", _differs(world)] for world in part.worlds]
    )


def _win_part(found: _Found) -> list[str]:
    part = found.part(WIN_WEIGHT)
    season = found.results.sizes.season
    thrown, after = season.thrown * ROUNDS, season.nights_after * ROUNDS
    shown = [world for world in part.worlds if world.name == FIGURE_WORLDS[THROW_FIGURE]]
    return [
        "## `win_weight`",
        "### The leagues",
        f"{MAIN} players all play random doubles in every round. True skill has a mean of "
        f"{SKILL_MEAN:g} and an SD of {ThrowWorld('').skill_sd:g}. One player, the **thrower**, "
        f"has a true skill of {THROWER_SKILL:g}. On nights {season.event} to "
        f"{season.last_thrown} the thrower throws all {thrown} matches. The {after} matches on "
        "the nights after that are normal again.",
        "Each league is played once honestly, and that league is the **twin**. A way to throw "
        "then replaces only the scores of the thrown matches:",
        table(
            ["Way to throw", "What happens"],
            [
                [f"`{Way.LOSE_BADLY}`", "Every thrown match ends 0-11."],
                [f"`{Way.LOSE_NARROWLY}`", "Every thrown match ends 9-11."],
                [
                    f"`{Way.WIN_NARROWLY}`",
                    "A match that the thrower's team won in the twin ends 11-9. A lost one keeps "
                    "its score.",
                ],
            ],
        ),
        _worlds(part),
        "The two K controls, `K x0.8` and `K x1.2`, multiply the smallest and the largest K by "
        "that factor.",
        "### What is measured",
        _bullets(
            [
                "**The honest measures** come from the twin: the Brier score and the log loss of "
                "the chance to win, the root mean square of the rating errors at the end, and the "
                "rank correlation (Spearman) of ratings and true skill at the end.",
                "**The gap** is the thrower's rating in the twin minus the one with thrown "
                f"matches. **The drop per thrown match** is the gap after night "
                f"{season.last_thrown}, divided by {thrown}. **The mean gap afterwards** is over "
                f"the {after} matches after that. Lower is better: throwing then gains less.",
                "**The loss of the partners** is for the players who partnered the thrower in a "
                "thrown match: their mean rating in the twin minus the one with thrown matches, "
                f"after night {season.last_thrown}, on the nominal scale. It has no verdict. It is "
                "what is left by then, not all that the thrown matches cost them: these players "
                "also played against the thrower's team in other thrown matches and gained there, "
                "and won back a part in other matches. So a larger K does not have to raise it.",
            ]
        ),
        *_win_gains(found, part),
        *_one_match_blocks(),
        *_why_a_drop_shrinks(found, part),
        *_picks(found, part),
        f"![The thrower's gap after each match in `{FIGURE_WORLDS[THROW_FIGURE]}`]({THROW_FIGURE})",
        f"The figure leaves out some values of `win_weight`, to stay readable. `{CURVES}` has all. "
        f"It uses own stretch, so a curve can be lower because the ratings spread out more, and "
        "not because a thrown match costs fewer rating points. "
        f"{found.fits_note(part, shown)}",
        *_recovery(found, part),
        *_win_information(found, part),
        *_held(found, part, "the league with nothing thrown"),
        *(block for world in _throw_worlds(part) for block in _win_world(found, part, world)),
    ]


def _win_gains(found: _Found, part: Part) -> list[str]:
    worlds = _throw_worlds(part)
    honest = (BRIER_OWN, LOG_OWN, ERROR_OWN, RANK)
    drops = [own.drop_own for own in BY_WAY.values()]
    gaps = [own.after_own for own in BY_WAY.values()]
    one = worlds[0]

    def counted(measures: Sequence[Measure]) -> str:
        return _table(
            ["Setting", *(measure.name for measure in measures)],
            [
                [setting_name(name), *(found.tally(part, worlds, name, own) for own in measures)]
                for name, _ in part.contrasts
            ],
        )

    return [
        "### Gains and prices together",
        "In how many worlds each setting is better or worse than at present, first for the honest "
        f"players and then for what throwing matches pays. {_FOUR}",
        "The rating error and the rank correlation have no verdict in `closing skill`: true skill "
        "leaves the closing edge out, so an error against it would count against `win_weight` only "
        "because of the yardstick. The measures with present a and present stretch are in the "
        "tables of each world.",
        "The honest players:",
        counted(honest),
        found.fits_note(part, worlds),
        "What throwing matches pays:",
        counted((*drops, *gaps)),
        found.fits_note(part, worlds),
        "A smaller drop with own stretch can come from ratings that spread out more, and not from "
        'a smaller loss of rating points. The second table under "What follows from the formula" '
        "has both.",
        f"The same in `{one.name}` alone, as differences from the present setting. The last "
        "columns are the loss of the thrower's partners, as it is under each setting:",
        _table(
            [
                "Setting",
                *(measure.name for measure in (BRIER_OWN, ERROR_OWN, *drops)),
                *(partners_loss(way) for way in Way),
            ],
            [
                [
                    setting_name(setting.name),
                    *(
                        "0"
                        if setting.name == PRESENT
                        else found.cell(part, one, setting.name, measure)
                        for measure in (BRIER_OWN, ERROR_OWN, *drops)
                    ),
                    *(
                        _signed(
                            found.scores[part.name, one.name, setting.name, partners_loss(way)], 4
                        )
                        for way in Way
                    ),
                ]
                for setting in part.settings
            ],
        ),
        found.fits_note(part, [one]),
    ]


def one_match() -> list[tuple[str, Score, float, float]]:
    """What one match does to a team against an equal one: the surprise, and the rating change."""
    found = []
    for setting in WIN_SETTINGS:
        if setting.name != PRESENT and setting.name not in WIN_WEIGHTS:
            continue
        for score in SCORES_OF_ONE_MATCH:
            game = Game(1, Place.INSIDE, 0, ("a", "b"), ("c", "d"), score)
            live = PoolEngine(setting.cfg)
            surprise = live.enter(game).surprise
            # The result of the engine has the change rounded, and its state does not.
            change = live.rating("a") - setting.cfg.default_rating
            found.append((setting.name, score, surprise, change))
    return found


def _score(score: Score) -> str:
    return f"{score[0]}-{score[1]}"


def _one_match_blocks() -> list[str]:
    found = {(name, score): surprise for name, score, surprise, _ in one_match()}
    names = list(dict.fromkeys(name for name, _ in found))
    return [
        "### What follows from the formula",
        "The engine moves a rating by the difference between (1 - `win_weight`) x point share + "
        "`win_weight` x result and the point share that it expected. This table is one match "
        "between new teams with equal ratings, put through the engine. It has that difference for "
        "the team whose points come first:",
        _table(
            ["Setting", *map(_score, SCORES_OF_ONE_MATCH)],
            [
                [
                    setting_name(name),
                    *(_signed(found[name, score], 4) for score in SCORES_OF_ONE_MATCH),
                ]
                for name in names
            ],
        ),
        "A 0-11 loss has a point share of 0 and a result of 0. So from the same ratings it costs "
        "the same at every `win_weight`, and a higher value can't deter that way to throw by its "
        "price. This follows from the formula. It is no finding of the simulation, in which the "
        "ratings before a match also differ between settings.",
    ]


def _why_a_drop_shrinks(found: _Found, part: Part) -> list[str]:
    world, way = _throw_worlds(part)[0], Way.LOSE_BADLY
    own = BY_WAY[way]

    def drops(setting: str) -> list[str]:
        names = (points_drop(way), own.drop_own.name, own.drop_present.name)
        points, with_own, with_present = (
            _signed(found.scores[part.name, world.name, setting, name], 4) for name in names
        )
        stretch = found.fits[part.name, world.name, setting].b
        return [points, f"{stretch:.3f}", with_own, with_present]

    return [
        "The drop with own stretch is divided by the setting's own stretch. So it can shrink "
        "because the ratings spread out more, even when the rating points lost do not. This table "
        f"has the parts of the drop per thrown match for `{way}` in `{world.name}`:",
        _table(
            [
                "Setting",
                "drop in rating points",
                "stretch b of the setting",
                "drop with own stretch",
                "drop with present stretch",
            ],
            [[setting_name(setting.name), *drops(setting.name)] for setting in part.settings],
        ),
        found.fits_note(part, [world]),
    ]


def picked_ways(found: Mapping[Way, float]) -> list[Way]:
    """The way with the largest drop, or all of them in a tie."""
    largest = max(found.values())
    return [way for way, drop in found.items() if math.isclose(drop, largest, abs_tol=1e-12)]


def _drops(found: _Found, part: Part, world: World, setting: str) -> dict[Way, float]:
    return {
        way: found.scores[part.name, world.name, setting, own.drop_own.name]
        for way, own in BY_WAY.items()
    }


def _picks(found: _Found, part: Part) -> list[str]:
    def cell(world: World, setting: str) -> str:
        drops = _drops(found, part, world, setting)
        ways = picked_ways(drops)
        return f"{_names(ways)} ({_signed(drops[ways[0]], 4)})"

    return [
        "### The way that an adapting thrower would pick",
        "The way to throw with the largest mean drop per thrown match under each setting, and "
        "that drop with own stretch. A thrower who knows the setting and wants the "
        "largest drop would pick it. Ways with the same drop are all named.",
        _table(
            ["World", *(setting_name(own.name) for own in part.settings)],
            [
                [f"`{world.name}`", *(cell(world, own.name) for own in part.settings)]
                for world in part.worlds
            ],
        ),
        found.fits_note(part, part.worlds),
    ]


def _recovery(found: _Found, part: Part) -> list[str]:
    after = found.results.sizes.season.nights_after * ROUNDS
    rows = {(row.world, row.way, row.setting): row for row in found.results.recovered}

    def cell(world: str, way: Way, setting: str) -> str:
        row = rows[world, way, setting]
        middle = "none" if row.median is None else f"{row.median:g}"
        return f"{middle} ({row.never:.1%} never)"

    return [
        "### Matches to recover",
        f"The first of the {after} matches after the thrown ones from which on the gap, with own "
        f"stretch, stays within {RECOVERED:g} until the end. The number is the median over the "
        "test leagues that get there, and the share beside it is of those that never do. "
        "`none` means that no league gets there. There is no verdict.",
        _table(
            ["World", "Way to throw", *(setting_name(own.name) for own in part.settings)],
            [
                [
                    f"`{world.name}`",
                    str(way),
                    *(cell(world.name, way, own.name) for own in part.settings),
                ]
                for world in part.worlds
                for way in Way
            ],
        ),
        found.fits_note(part, part.worlds),
    ]


def _win_information(found: _Found, part: Part) -> list[str]:
    settings = [setting_name(own.name) for own in part.settings]

    def scores(world: World, name: str) -> list[str]:
        return [
            _signed(found.scores[part.name, world.name, own.name, name], 4) for own in part.settings
        ]

    return [
        "### Favourites, and the drop in rating points",
        "The favourite-side point-share bias (`METHOD.md`, section 5) on the settled matches of "
        "the twin: the actual minus the expected share of the points, from the side of the "
        "predicted favourite. Below 0 the favourites did worse than predicted. There is no "
        "verdict.",
        _table(
            ["World", *settings],
            [[f"`{world.name}`", *scores(world, BIAS)] for world in part.worlds],
        ),
        "The drop per thrown match in the engine's own rating points, without any stretch:",
        _table(
            ["World", "Way to throw", *settings],
            [
                [f"`{world.name}`", str(way), *scores(world, points_drop(way))]
                for world in part.worlds
                for way in Way
            ],
        ),
    ]


def _held(found: _Found, part: Part, league: str) -> list[str]:
    cfg = BASE.cfg
    shares = {(row.part, row.world, row.setting): row.share for row in found.results.clamped}
    return [
        "### Ratings held at the end of the range",
        f"The engine keeps every rating from {cfg.min_rating:g} to {cfg.max_rating:g}. This is the "
        "share of the test leagues in which that cut the change of a rating short at least once, "
        f"in {league}. The ratings of such a league also depend on where that end is. There is no "
        "verdict.",
        _table(
            ["World", *(setting_name(own.name) for own in part.settings)],
            [
                [
                    f"`{world.name}`",
                    *(f"{shares[part.name, world.name, own.name]:.1%}" for own in part.settings),
                ]
                for world in part.worlds
            ],
        ),
    ]


def _own_scores(found: _Found, part: Part, world: World, measures: Iterable[Measure]) -> list[str]:
    """The scores of the present setting, which the differences below them start from."""
    return [
        _plain(found.scores[part.name, world.name, PRESENT, measure.name], _digits(measure))
        for measure in measures
    ]


_FIRST_ROW = (
    f"The first row has the scores of `{PRESENT}` itself. Every other row has a difference from "
    "them, where above 0 favours the setting, and the verdict."
)


def _win_world(found: _Found, part: Part, world: ThrowWorld) -> list[str]:
    names = [name for name, _ in part.contrasts]
    header = ("drop per thrown match, own stretch", "drop per thrown match, present stretch")
    header += ("mean gap afterwards, own stretch", "mean gap afterwards, present stretch")

    def loss(setting: str, way: Way) -> str:
        return _signed(found.scores[part.name, world.name, setting, partners_loss(way)], 4)

    rows = []
    for way, own in BY_WAY.items():
        scores = _own_scores(found, part, world, own.every)
        rows.append([str(way), f"`{PRESENT}`", *scores, loss(PRESENT, way)])
        rows += [
            [
                str(way),
                setting_name(name),
                *(found.cell(part, world, name, measure) for measure in own.every),
                loss(name, way),
            ]
            for name in names
        ]
    return [
        f"### In `{world.name}`",
        _FIRST_ROW,
        _table(
            ["Setting", *(measure.name for measure in HONEST_MEASURES)],
            [
                [f"`{PRESENT}`", *_own_scores(found, part, world, HONEST_MEASURES)],
                *(
                    [
                        setting_name(name),
                        *(found.cell(part, world, name, m) for m in HONEST_MEASURES),
                    ]
                    for name in names
                ),
            ],
        ),
        found.fits_note(part, [world]),
        "What throwing matches pays, for each way. The last column is the loss of the thrower's "
        "partners under each setting, not a difference:",
        _table(["Way to throw", "Setting", *header, "loss of the partners"], rows),
        found.fits_note(part, [world]),
    ]


# The second part


_WHAT_EXTRA = {
    Extra.NONE: f"Every match has a weight of {USUAL_WEIGHT:.2f}.",
    Extra.RULE: "The matches that the bridge rule flags.",
    Extra.CONTROL: "The control for the rule: the next matches inside a pool that the rule does "
    "not flag, one for each bridge.",
    Extra.TRUE: "The true cross-pool matches, which no engine could know.",
}


def _gets_extra(setting: Setting) -> str:
    if setting.extra is Extra.TRUE and setting.cfg == BASE.cfg:
        return "The true cross-pool matches, as if they were played at a tournament."
    return _WHAT_EXTRA[setting.extra]


def _extra_weight(setting: Setting) -> str:
    return f"{USUAL_WEIGHT + setting.added:.2f}"


def _bridge_part(found: _Found) -> list[str]:
    part = found.part(BRIDGES)
    season = found.results.sizes.season
    apart = season.event - 1
    return [
        "## Bridge weights",
        f"Every setting of this part but `{PRESENT}` needs an approved exception.",
        "### The leagues",
        f"A main pool of {MAIN} has a mean true skill of {SKILL_MEAN:g}, and a group of {GROUP} "
        f"one of {GROUP_MEAN:g}. The SD in each is {POOL_SD:g}. On nights 1 to {apart} each plays "
        f"random doubles among itself. From night {season.event} on there are also "
        f"{LinkWorld('').cross} cross-pool matches a night, two random players of one pool "
        "against two of the other.",
        f"In the linked worlds {EXHIBITIONS} exhibition matches between the pools are also "
        f"predicted and played on each night from {season.event} on, and never entered. They show "
        "how well the ratings compare the pools.",
        _worlds(part),
        "All worlds but `loose pool` and `fed wins` are the **linked worlds**. In `fed wins` the "
        "twin has the same matches, played honestly.",
        "### The bridge rule",
        "It is worked out just before the engine is told about a match, from what the engine has "
        "stored. It reads neither the score nor who belongs to which pool.",
        _bullets(
            [
                f"Each of the four players needs at least {LEAST_MATCHES} counted matches. "
                "Otherwise the match is no bridge.",
                "The contacts of a player are the partners and opponents whom they met within "
                f"{BASE.cfg.diversity_window_days} days, without the four players of the match.",
                "The overlap of two opponents is the number of contacts that they share, divided "
                "by the smaller of their two numbers of contacts. It is 1 when one has none left.",
                "The match is a bridge when the mean overlap of the four pairs of opponents is "
                f"below {float(LEAST_OVERLAP):g}.",
            ]
        ),
        "### The settings",
        _table(
            ["Setting", "Which matches get another weight", "Their weight"],
            [
                [setting_name(own.name), _gets_extra(own), _extra_weight(own)]
                for own in part.settings
            ],
        ),
        "The engine takes a weight only by the type of a match. So a match with another weight is "
        "entered as a tournament match, and the setting says what those weigh. The engine treats "
        "all verified types alike otherwise.",
        "### What is measured",
        _bullets(
            [
                f"**The {GAP.name}**: the difference between the pools' mean ratings minus that "
                "between their mean true skills, as an absolute value on the nominal scale. It "
                f"is the mean over the nights from {season.event} on.",
                "**The Brier scores**: across the pools for the exhibitions, and inside the pools "
                "for the entered matches, on the same nights.",
                "**The rating error and the rank correlation** are taken in each pool by itself, "
                "at the end, with own stretch.",
                "**The gain per fed match**: the first player's nominal rating minus that in the "
                f"twin after night {season.last_thrown}, divided by the "
                f"{season.thrown * ROUNDS} fed matches. **The mean gain afterwards** is over the "
                f"{season.nights_after * ROUNDS} matches after that. Lower is better.",
            ]
        ),
        *_bridge_gains(found, part),
        f"![The gap error after each night in `{FIGURE_WORLDS[GAP_FIGURE]}`]({GAP_FIGURE})",
        f"The figure leaves out the tournament weight {MARK}. `{CURVES}` has it. {_LEGEND}",
        *_counts_of_bridges(found, part),
        *_connectivity(found),
        *_held(found, part, "the league itself, in `fed wins` the one with the fed wins"),
        *(block for world in part.worlds for block in _bridge_world(found, part, world)),
    ]


def _bridge_gains(found: _Found, part: Part) -> list[str]:
    linked = [world for world in part.worlds if _meeting(world) is Meeting.LINKED]
    loose = [world for world in part.worlds if _meeting(world) is Meeting.NEVER]
    prices = (ACROSS_OWN, INSIDE_OWN, ERROR_MAIN, RANK_MAIN, ERROR_GROUP, RANK_GROUP)

    def in_loose(name: str) -> str:
        verdicts = {
            measure.name: found.contrasts[
                part.name, world.name, name, PRESENT, measure.name
            ].verdict
            for world in loose
            for measure in LOOSE_MEASURES
        }
        worse = "; ".join(own for own, verdict in verdicts.items() if verdict is Verdict.WORSE)
        return _four(Counter(verdicts.values())) + (f" (worse: {worse})" if worse else "")

    return [
        "### Gains and prices together",
        "In how many linked worlds each setting is better or worse than at present: the gap "
        f"between the pools, then the main pool and the group by themselves. {_FOUR} The next "
        f"column counts the {len(LOOSE_MEASURES)} measures of the loose pool in the same way, and "
        "names those that are worse. The last two are for the fed player, "
        f"and there {Verdict.BETTER} means that being fed wins gains less.",
        _table(
            [
                "Setting",
                GAP.name,
                *(measure.name for measure in prices),
                "Loose pool",
                f"`fed wins`: {FED_GAIN.name}",
                f"`fed wins`: {FED_AFTER.name}",
            ],
            [
                [
                    setting_name(name),
                    *(found.tally(part, linked, name, measure) for measure in (GAP, *prices)),
                    in_loose(name),
                    *_fed(found, name),
                ]
                for name, against in part.contrasts
                if against == PRESENT
            ],
        ),
        found.fits_note(part, [*linked, *loose]),
        "The rule against its control. For each bridge the control gives the same extra weight to "
        "one later match inside a pool. What is left at the end of the season is never given.",
        _bullets(
            [
                "Matches inside a pool hardly move that pool's mean rating. So the control can "
                "hardly change the gap, and a gap error that is better than under the control "
                "says little more than one that is better than at present.",
                "What the comparison does show is what the extra weight costs inside the main "
                "pool.",
                "Once the pools meet, the matches between them come first in a round, and those of "
                "the main pool next. So the control then pays in the main pool, and the "
                "comparison says little about the group.",
            ]
        ),
        _table(
            [
                "Setting",
                "Control",
                GAP.name,
                *(measure.name for measure in prices),
                f"`fed wins`: {FED_GAIN.name}",
            ],
            [
                [
                    setting_name(name),
                    setting_name(against),
                    *(
                        found.tally(part, linked, name, measure, against)
                        for measure in (GAP, *prices)
                    ),
                    "; ".join(
                        found.cell(part, world, name, FED_GAIN, against)
                        for world in part.worlds
                        if _meeting(world) is Meeting.FED
                    )
                    or "not run",
                ]
                for name, against in part.contrasts
                if against != PRESENT
            ],
        ),
        found.fits_note(part, linked),
    ]


def _share(row: FlagRow) -> str:
    return "none" if not row.matches else f"{row.flagged / row.matches:.1%}"


def _counts_of_bridges(found: _Found, part: Part) -> list[str]:
    results = found.results
    blocks = list(dict.fromkeys((row.first, row.last) for row in results.flagged))
    flagged = {(row.world, row.place, row.first): row for row in results.flagged}
    extra = {(row.world, row.setting): row for row in results.extra}
    settings = [own for own in part.settings if own.extra is not Extra.NONE]

    def left(row: ExtraRow, setting: Setting) -> str:
        return f"{row.owed:.4f}" if setting.extra is Extra.CONTROL else "-"

    given: dict[str, Callable[[ExtraRow, Setting], str]] = {
        "weight across the pools": lambda row, _: f"{row.across:.4f}",
        "weight inside a pool": lambda row, _: f"{row.inside:.4f}",
        "bridges not paid back": left,
    }

    return [
        "### How often the rule applies",
        "The share of the matches that the rule flags, over the test leagues together. `none` "
        "means that there was no such match.",
        table(
            ["World", "Matches", *(f"Nights {first} to {last}" for first, last in blocks)],
            [
                [
                    f"`{world.name}`",
                    str(place),
                    *(_share(flagged[world.name, place, first]) for first, _ in blocks),
                ]
                for world in part.worlds
                for place in (Place.ACROSS, Place.INSIDE)
            ],
        ),
        "The extra weight that each setting gave in a league: the sum of the weights minus "
        f"{USUAL_WEIGHT:.2f} for each match, as the mean over the test leagues. The third row of a "
        "world is for the controls: the number of bridges that they had not paid back at the end.",
        "The rule can also flag early matches inside a pool, in nights when few players have met. "
        "That part of its extra weight stands in the second row.",
        _table(
            ["World", "What", *(setting_name(own.name) for own in settings)],
            [
                [
                    f"`{world.name}`",
                    what,
                    *(show(extra[world.name, own.name], own) for own in settings),
                ]
                for world in part.worlds
                for what, show in given.items()
            ],
        ),
    ]


def _connectivity(found: _Found) -> list[str]:
    apart = found.results.sizes.season.event - 1
    return [
        "### When the engine calls the group connected",
        "The engine's own `connected`, with its present settings. The first number is the share "
        f"of the group's players whom it calls connected after night {apart}, when the pools "
        "have never met. The second is the number of cross-pool matches until it first calls every "
        "player of the group connected, looked at after that night and after each later one: the "
        "median over the test leagues that get there. The last is the share of leagues that "
        "never do.",
        "**0 cross-pool matches means that the engine already called the isolated group "
        "connected.** The code of the engine can count a group as connected when it has at "
        "least half as many players as the largest one, also when it never met anybody else.",
        table(
            [
                "World",
                f"Connected after night {apart}",
                "Cross-pool matches until all are",
                "Never",
            ],
            [
                [
                    f"`{row.world}`",
                    f"{row.before:.1%}",
                    "none got there" if row.median is None else f"{row.median:g}",
                    f"{row.never:.1%}",
                ]
                for row in found.results.links
            ],
        ),
    ]


def _bridge_world(found: _Found, part: Part, world: World) -> list[str]:
    measures = {
        Meeting.LINKED: LINKED_MEASURES,
        Meeting.NEVER: LOOSE_MEASURES,
        Meeting.FED: FED_MEASURES,
        None: (),
    }[_meeting(world)]
    return [
        f"### In `{world.name}`",
        _FIRST_ROW.replace("from them", "from what it is compared with"),
        _table(
            ["Setting", "Compared with", *(measure.name for measure in measures)],
            [
                [f"`{PRESENT}`", "its own scores", *_own_scores(found, part, world, measures)],
                *(
                    [
                        setting_name(name),
                        setting_name(against),
                        *(found.cell(part, world, name, own, against) for own in measures),
                    ]
                    for name, against in part.contrasts
                ),
            ],
        ),
        *([] if _meeting(world) is Meeting.FED else [found.fits_note(part, [world])]),
    ]


# The fits, how to run it and the files


def _fits(found: _Found) -> list[str]:
    blocks = [
        "## The fits",
        "The calibration `a` and the stretch `b` of each setting, from the tuning leagues. "
        "`at its bound` marks an `a` at an end of the grid, where the best one can lie outside. "
        f"`unusable` marks a slope below {LEAST_SLOPE:g} or none at all, and the stretch is then "
        "1. `fed wins` needs neither.",
    ]
    for part in found.results.parts:
        worlds = [w for w in part.worlds if (part.name, w.name, PRESENT) in found.fits]
        blocks.append(
            _table(
                ["World", *(setting_name(own.name) for own in part.settings)],
                [
                    [
                        f"`{world.name}`",
                        *(
                            _fit(found.fits[part.name, world.name, own.name])
                            for own in part.settings
                        ),
                    ]
                    for world in worlds
                ],
            )
        )
    return blocks


def _fit(own: Fit) -> str:
    bound = " at its bound" if own.a_at_bound else ""
    unusable = "" if own.usable else " unusable"
    return f"a {own.a:.3f}{bound}, b {own.b:.3f}{unusable}"


def _how() -> list[str]:
    return [
        "## How to run it",
        f"`uv run open-eval study --name {NAME} --out <folder>`",
        "`--jobs` sets the number of processes, which changes no result. `--compare <folder>` "
        "compares every line of the text files with those of a published report.",
    ]


def _files() -> list[str]:
    return [
        "## Files",
        "In every file with a setting, `needs_exception` says whether it needs an approved one.",
        _bullets(
            [
                f"`{COMPARISONS}`: every comparison with its 95% interval, its corrected interval "
                "and its verdict (above 0 favours the setting).",
                f"`{SCORES}`: the mean score of every setting on every measure, also on those "
                "without a verdict.",
                f"`{FITS}`: the calibration and the stretch of every setting.",
                f"`{THROWING}`: every number about the thrower, by setting and way to throw.",
                f"`{ONE_MATCH}`: what one match between equal teams does at each `win_weight`.",
                f"`{BRIDGE_COUNTS}`: how many matches the rule flags, and the extra weight that "
                "each setting gave.",
                f"`{CONNECTED}`: when the engine calls the group connected.",
                f"`{CLAMPED}`: in what share of the test leagues the end of the engine's range "
                "cut the change of a rating short.",
                f"`{OUTCOMES}`: the outcomes of the reading rule, with what decided each.",
                f"`{CURVES}`: the thrower's mean gap after each match from the first thrown one "
                "on, with own stretch, and the mean gap error after each night from the first "
                "one with cross-pool matches on.",
            ]
        ),
    ]


# The CSV files


def _six(value: float | None) -> str:
    """Six digits, or an empty cell. A value that rounds to 0 has no sign."""
    return "" if value is None else _plain(value, 6)


def _yes(value: bool) -> str:
    return "yes" if value else "no"


def _tested(setting: str) -> list[str]:
    return [setting, _yes(setting in _EXCEPTIONS)]


_SETTING = ["setting", "needs_exception"]


def _bounds(interval: Interval) -> list[str]:
    return [_six(interval.low), _six(interval.high)]


def _comparison_rows(results: WinWeightResults) -> list[list[object]]:
    return [
        [
            row.part,
            row.world,
            *_tested(row.setting),
            *_tested(row.against),
            row.measure,
            row.leagues,
            _six(row.interval.estimate),
            *_bounds(row.interval),
            *_bounds(row.corrected),
            row.verdict,
        ]
        for row in results.contrasts
    ]


def _throwing_rows(found: _Found) -> list[list[object]]:
    part = found.part(WIN_WEIGHT)
    worlds = {world.name: world for world in part.worlds}
    rows: list[list[object]] = []
    for row in found.results.recovered:
        own = BY_WAY[row.way]
        picked = picked_ways(_drops(found, part, worlds[row.world], row.setting))
        names = [m.name for m in own.every]
        names += [points_drop(row.way), partners_loss(row.way)]
        rows.append(
            [
                row.world,
                *_tested(row.setting),
                row.way,
                *(_six(found.scores[part.name, row.world, row.setting, name]) for name in names),
                "" if row.median is None else f"{row.median:g}",
                _six(row.never),
                _yes(row.way in picked),
            ]
        )
    return rows


def _bridge_rows(results: WinWeightResults) -> list[list[object]]:
    flags: list[list[object]] = [
        [row.world, "flagged", f"{row.first}-{row.last}", row.place, row.matches, row.flagged]
        + [""] * 6
        for row in results.flagged
    ]
    extra = [
        [row.world, "extra weight", *[""] * 4, *_tested(row.setting)]
        + [_six(value) for value in (row.weight, row.across, row.inside, row.owed)]
        for row in results.extra
    ]
    return flags + extra


def _curve_rows(results: WinWeightResults) -> list[list[object]]:
    event = results.sizes.season.event
    return [
        [
            row.part,
            row.world,
            *_tested(row.setting),
            row.way or "",
            "night" if row.way is None else "match",
            at,
            _six(mean),
        ]
        for row in results.curves
        for at, mean in enumerate(row.means, event if row.way is None else 1)
    ]


def csv_files(results: WinWeightResults) -> dict[str, str]:
    """The text of every CSV file, by its name in CSV_NAMES."""
    found = _Found(results)

    def joined(counts: Sequence[Count]) -> str:
        return "; ".join(map(_count, counts))

    contents = (
        csv_text(
            [
                "part",
                "world",
                *_SETTING,
                "compared_with",
                "compared_with_needs_exception",
                "measure",
                "leagues",
                "difference",
                "low_95",
                "high_95",
                "low_corrected",
                "high_corrected",
                "verdict",
            ],
            _comparison_rows(results),
        ),
        csv_text(
            ["part", "world", *_SETTING, "measure", "has_verdict", "score"],
            [
                [r.part, r.world, *_tested(r.setting), r.measure, _yes(r.judged), _six(r.score)]
                for r in results.scores
            ],
        ),
        csv_text(
            ["part", "world", *_SETTING, "a", "a_at_bound", "slope", "stretch", "usable"],
            [
                [
                    r.part,
                    r.world,
                    *_tested(r.setting),
                    f"{r.a:.3f}",
                    _yes(r.a_at_bound),
                    _six(r.slope),
                    _six(r.b),
                    _yes(r.usable),
                ]
                for r in results.fits
            ],
        ),
        csv_text(
            [
                "world",
                *_SETTING,
                "way",
                "drop_own_stretch",
                "drop_present_stretch",
                "gap_afterwards_own_stretch",
                "gap_afterwards_present_stretch",
                "drop_in_rating_points",
                "loss_of_the_partners",
                "median_matches_to_recover",
                "share_never_recovered",
                "largest_drop",
            ],
            _throwing_rows(found),
        ),
        csv_text(
            [*_SETTING, "score", "result_minus_expected", "rating_change"],
            [
                [*_tested(name), _score(score), _six(surprise), _six(change)]
                for name, score, surprise, change in one_match()
            ],
        ),
        csv_text(
            [
                "world",
                "what",
                "nights",
                "place",
                "matches",
                "flagged",
                *_SETTING,
                "extra_weight",
                "extra_weight_across_the_pools",
                "extra_weight_inside_a_pool",
                "bridges_not_paid_back",
            ],
            _bridge_rows(results),
        ),
        csv_text(
            ["world", "connected_while_apart", "median_cross_pool_matches", "share_never"],
            [
                [
                    r.world,
                    _six(r.before),
                    "" if r.median is None else f"{r.median:g}",
                    _six(r.never),
                ]
                for r in results.links
            ],
        ),
        csv_text(
            ["part", "world", *_SETTING, "share_of_leagues"],
            [[r.part, r.world, *_tested(r.setting), _six(r.share)] for r in results.clamped],
        ),
        csv_text(
            [
                *_SETTING,
                "outcome",
                "both_held",
                "routes",
                "toward",
                "away",
                "worse_somewhere",
                "closed_by_k_controls_only",
                "not_settled",
                "verdicts",
            ],
            [
                [
                    *_tested(own.setting),
                    own.answer,
                    _yes(own.both),
                    *map(joined, (own.routes, own.held, own.against, own.worse)),
                    _by_k(own) if own.same_by_k else "",
                    own.not_settled,
                    own.verdicts,
                ]
                for own in found.outcomes
            ],
        ),
        csv_text(
            ["part", "world", *_SETTING, "way", "step", "number", "mean"], _curve_rows(results)
        ),
    )
    return dict(zip(CSV_NAMES, contents, strict=True))
