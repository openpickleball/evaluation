# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Markdown report and the CSV files of the study of the team weight.

Every sentence has to hold for every possible result, because nobody edits the report after a
run. What follows from the bar for false alarms was fixed in the plan, and is printed here.
"""

from collections.abc import Iterable, Sequence
from operator import attrgetter

from open_engine import __version__ as engine_version

from ..eligibility import BURN_IN
from ..intervals import Interval
from .league import SKILL_MEAN, TRUTH_SCALE
from .noisy_league import LEAGUE_FORM_SD
from .rating import to_truth_units
from .report import csv_text, table
from .weight_leagues import BASE, PAIR_STAYS, ROUNDS, SKILL_RANGE, SKILL_SD, WORLDS
from .weight_study import (
    BIAS_BAR,
    COVERED,
    ENOUGH_WORLDS,
    FALSE_ALARM_BAR,
    FOUND_BAR,
    HALVES,
    LEAST_VALUES,
    MISSED_BAR,
    NAME,
    NO_FIT_REASONS,
    BiasRow,
    Coverage,
    Decider,
    Finding,
    Kind,
    Lean,
    OfferRow,
    Rate,
    WeightResults,
    bias_rows,
    coverage_rows,
    failing_cells,
    false_alarm_rows,
    finding_rows,
    last_bias,
    lasting_bias,
    no_fit_rows,
    offer_rows,
    repeated_rows,
    stretch_rows,
)

REPORT_NAME = "team-weight.md"
OFFERS = "offers.csv"
BIAS = "bias.csv"
COVERAGE = "coverage.csv"
NO_FIT = "no-fit.csv"
STRETCH = "stretch.csv"
LEAGUES = "leagues.csv"
CSV_NAMES = (OFFERS, BIAS, COVERAGE, NO_FIT, STRETCH, LEAGUES)
FIGURE = "offered-values.png"
ANY = "any"  # one of the sizes at least

# As fit-team-weight said it when the study was planned. The command may say something else now.
_WARNING = "How often this rule offers a value by mistake has not been measured yet."
_WORLD_TEXTS = {
    "random partners, wide skills": "nothing. New partners are drawn in every round",
    "random partners, narrow skills": "the SD of true skill is 0.3",
    "mostly fixed partners": "96 of the 120 players are in 48 pairs, drawn at random. In each "
    f"round each pair stays together with a chance of {PAIR_STAYS:g}. The players of a pair that "
    "splits join the other 24 for that round, and these all draw new partners. 20 of the 60 teams "
    "play in it",
    "skewed skills": "true skill is 3.0 plus a gamma draw with shape 2 and scale 0.4: many weaker "
    "players and a long tail of strong ones",
    "changing skill": "before each night after the first, the skill of every player takes a "
    "normal step with SD 0.03",
    "uneven noise": "no form for the team. Each player has a form of their own in each match, and "
    "that of a team is the mean of its partners' form. Its SD is 1.2 for a true skill of 3.0 or "
    "less, 0.4 for 4.6 or more, and on a straight line between. That is more noise on average than "
    "in the first world, and by the formula it compresses the ratings of the weaker players only "
    "slightly",
    "compressed weak end": "the difference of the two strengths is multiplied by a factor before "
    "form is added: 0.5 when the mean true skill of the four players is 3.4 or less, 1 when it is "
    "4.2 or more, and on a straight line between. So skills count for less in play at a lower "
    "level, which by the formula brings the ratings of the weaker players closer together than "
    "their skills",
}
_REASON_TEXTS = {
    "too_few_matches": "Too few matches",
    "flat": "Losses that point to no weight",
    "grid_end": "Best weight at an end of the grid",
}
# Between sizes that rise and fall together and cells that are all independent, for 35 cells.
_LUCK = "16% and 57%"
_NOISE_HIDES = (
    "The fit looks for the weight that predicts best from estimated ratings. Where noise hides "
    "which partner is weaker, that weight can lie closer to 0.5 than the true one. So at 0.58 and "
    "2/3 a mean that is too low, or a low coverage, can come from that and need not be a fault of "
    "the interval."
)
_EXTREMES = (
    "Those whose best weight is an end of the grid are the most extreme. So leaving them out can "
    "move a mean toward the middle and change the coverage."
)
_NUMBERS = {2: "two", 5: "five", 7: "seven"}


# Words and numbers


def _bullets(lines: Iterable[str]) -> str:
    return "\n".join(f"- {line}" for line in lines)


def _listed(names: Sequence[str]) -> str:
    """Names in a sentence: a, b and c."""
    if len(names) < 2:
        return "".join(names)
    return f"{', '.join(names[:-1])} and {names[-1]}"


def _number(count: int) -> str:
    return _NUMBERS.get(count, str(count))


def _signed(value: float, digits: int = 3) -> str:
    """With a sign, but none for a value that rounds to 0."""
    text = f"{value:+.{digits}f}"
    return text if text.strip("+-0.") else f"{0:.{digits}f}"


def _plain(value: float | None, digits: int = 6) -> str:
    """A number for a file, or an empty cell. A value that rounds to 0 has no sign."""
    if value is None:
        return ""
    text = f"{value:.{digits}f}"
    return text if text.strip("-0.") else f"{0:.{digits}f}"


def _bounds(interval: Interval | None) -> list[str]:
    return ["", ""] if interval is None else [_plain(interval.low), _plain(interval.high)]


def _rate(rate: Rate) -> str:
    interval = rate.interval
    if interval is None:
        return "n/a"
    return f"{rate.share:.1%} [{interval.low:.1%}, {interval.high:.1%}]"


def _mean(row: BiasRow) -> str:
    if row.mean is None:
        return "n/a"
    if row.interval is None:
        return f"{_signed(row.mean)} [n/a]"
    return f"{_signed(row.mean)} [{_signed(row.interval.low)}, {_signed(row.interval.high)}]"


def _matches(sizes: Iterable[int]) -> str:
    return _listed([f"{size:,}" for size in sizes])


def _headers(results: WeightResults) -> list[str]:
    return [f"{size:,}" for size in results.sizes.matches]


def _highest(rows: Iterable[OfferRow]) -> list[OfferRow]:
    """The row with the highest rate, or all of them that share it."""
    found = list(rows)
    most = max(row.rate.count for row in found)
    return [row for row in found if row.rate.count == most]


def _of(rows: Iterable[OfferRow], decider: Decider) -> list[OfferRow]:
    return [row for row in rows if row.decider is decider]


def markdown(results: WeightResults) -> str:
    """The whole report."""
    blocks = [
        "# How often the fit of the team weight is right, on simulated leagues",
        *_outcome(results),
        *_limits(results),
        *_run(results),
        *_summary(results),
        *_false_alarms(results),
        *_repeated(results),
        *_findings(results),
        *_bias(results),
        *_coverage(results),
        *_no_fit(results),
        *_stretch(results),
        *_how(),
        *_files(),
    ]
    return "\n\n".join(blocks) + "\n"


# The frame


def _outcome(results: WeightResults) -> list[str]:
    failing = failing_cells(results)
    looks = _number(len(results.sizes.matches))
    blocks = [
        "## The outcome",
        "`fit-team-weight` fits how much the weaker player of a doubles team counts, and offers a "
        "value for a cycle plan when the fit is clearly above 0.5. This study asks how often it "
        "does so where the true weight is 0.5, so by mistake.",
        "**No simulated result is a reason to choose a candidate or a weight for real play.**",
        f"The bar: no world and size may have a rate of false alarms whose 95% interval lies "
        f"wholly above {FALSE_ALARM_BAR:.0%}.",
    ]
    if failing:
        return [
            *blocks,
            "**The bar fails.** The whole interval of the measured rate is above the bar in:",
            table(
                ["World", "Matches", "Values offered", "Rate"],
                [
                    [
                        f"`{row.world}`",
                        f"{row.size:,}",
                        f"{row.rate.count} of {row.rate.of}",
                        _rate(row.rate),
                    ]
                    for row in failing
                ],
            ),
            "This can also be bad luck. If every cell had a true rate of exactly 5%, the bar "
            f"would fail with a chance between {_LUCK}.",
            "What follows, as it was fixed before the study was run: the maintainer is asked, and "
            "the bar is not changed. Until the maintainer has decided, `fit-team-weight` offers no "
            "value for a plan, and says so.",
        ]
    one = _highest(false_alarm_rows(results))[0]
    several = _highest(_of(repeated_rows(results), Decider.TWO_WAY))[0]
    return [
        *blocks,
        "**The bar holds.** The study found no world and size whose rate is clearly above "
        f"{FALSE_ALARM_BAR:.0%}. That does not say that all rates are below it. In one cell, a "
        "true rate of 8% is missed with a chance of 57%, one of 10% with 21%, and one of 12% with "
        "5%.",
        "What follows, as it was fixed before the study was run:",
        _bullets(
            [
                f'The warning of `fit-team-weight` that says "{_WARNING}" is replaced by the '
                "measured rates, with a link to this report. They are the highest among the "
                f"worlds: {_rate(one.rate)} for a single fit, and {_rate(several.rate)} for "
                f"{looks} looks, each at double the matches of the one before.",
                "The warning on look-alikes stays, whatever this study found.",
            ]
        ),
    ]


def _limits(results: WeightResults) -> list[str]:
    alarms = len(false_alarm_rows(results))
    return [
        "## What this study cannot say",
        _bullets(
            [
                "**Every number describes leagues that we made up.** We chose the worlds, the "
                "noise and the skills.",
                f"**{_number(len(WORLDS)).capitalize()} worlds are not all worlds.** A real "
                "league can differ in a way that none of them has.",
                "**There is one true weight for all teams.** Real teams may differ in it.",
                "**Every league has 120 players, one place and one format.**",
                f"**Only `{BASE.name}` was studied.**",
                "**The sizes are nested.** A larger size holds the matches of the smaller ones, "
                "so the sizes are not separate confirmations.",
                "**The largest size is larger than real data can be.** In such a league, 6,400 "
                "matches take longer than the 18 months that an export may hold.",
                f"**The best weight need not be the true one.** {_NOISE_HIDES}",
                f"**The intervals are not corrected** for the number of cells. There are "
                f"{len(results.cells)} cells, each a world, a true weight and a size, and the bar "
                f"for false alarms reads {alarms} of them. Each has several intervals.",
                "**The bars are our assumptions.**",
                "**It is no ship verdict, and no reason to choose a weight.** Only a cycle on "
                "real matches gives a verdict (`METHOD.md`, section 9).",
            ]
        ),
    ]


def _run(results: WeightResults) -> list[str]:
    sizes = results.sizes
    low, high = SKILL_RANGE
    leagues = len(results.worlds) * len(results.weights) * sizes.leagues
    plain = WORLDS[0]
    return [
        "## What was run",
        _bullets(
            [
                f"Engine: openpickleball-engine {engine_version}, settings `{BASE.name}` "
                f"(parameter fingerprint {BASE.cfg.parameter_fingerprint()}).",
                f"Seed: {results.seed}. It is part of the code, and no option changes it.",
                f"Leagues: {sizes.leagues} in each world with each true weight, so "
                f"{leagues:,} leagues. Each is independent of every other.",
                f"True weights of the weaker player: {_listed(list(results.weights))}. At 0.50 "
                "both partners count the same, as in the engine.",
                f"Sizes: {_matches(sizes.matches)} matches that can be scored, so matches in "
                f"which every player has {BURN_IN} earlier ones. The matches before that are in "
                "the ledger too.",
                "The fit and the rule that offers a value are those of `fit-team-weight`. It "
                "reads the two-way interval, which resamples dates and players. The date interval "
                "resamples only dates, and is here for information.",
                "The unrounded ends of the intervals decide every reading.",
                "The seed, the sizes, the worlds, the true weights, the bars and the rules were "
                "fixed before the study was run.",
            ]
        ),
        "### What all worlds have in common",
        _bullets(
            [
                f"{plain.players} players, who all start new at {BASE.cfg.default_rating:g}. Two "
                f"league nights a week, with {ROUNDS} rounds on {plain.courts} courts. In each "
                "round 20 teams play, and the others sit out.",
                f"True skill is normal with mean {SKILL_MEAN:g} and SD {SKILL_SD:g}, unless a "
                f"world says otherwise. It is always kept within {low:g} to {high:g}.",
                "The strength of a team is `w * weaker + (1 - w) * stronger`, from the true skills "
                "and the true weight `w`.",
                f"A form term, normal with SD {LEAGUE_FORM_SD:g}, is drawn for each match and "
                "added to the difference of the two strengths, unless a world says otherwise. The "
                "sum gives the chance of each point through `expected_point_share` on the scale "
                f"{TRUTH_SCALE:g}.",
                "A match is one game to 11, win by 2, entered as a league match.",
            ]
        ),
        "### The worlds",
        table(
            ["World", "What differs from the first"],
            [[f"`{world.name}`", _WORLD_TEXTS[world.name]] for world in results.worlds],
        ),
        "`mostly fixed partners`, `skewed skills` and `compressed weak end` are the look-alikes. "
        "They are there because the command warns of what they have.",
        "In `compressed weak end` the factor changes neither who is stronger nor how the strength "
        "of a team comes about, so the true weight is still defined. By the formula alone, two "
        "partners 0.68 apart around 3.8, who play with others at the mean, have ratings that "
        "stand for a weight of about 0.535 where the truth is 0.50. That is a rough first-order "
        "value, and no result of a run.",
        "The size of the factor is our choice, and it decides how hard this world is.",
        "The engine's model knows of no form, so every world breaks what it assumes. `uneven "
        "noise`, `changing skill` and `compressed weak end` do so further.",
    ]


# The summary


def _summary(results: WeightResults) -> list[str]:
    looks = _number(len(results.sizes.matches))
    truth = _listed(list(results.nothing))
    one = _highest(false_alarm_rows(results))
    several = _highest(_of(repeated_rows(results), Decider.TWO_WAY))
    answers = [
        [
            f"{truth}: the highest rate of a false alarm for one fit",
            _where(one, "cell", [f"`{row.world}` at {row.size:,}" for row in one]),
        ],
        [
            f"{truth}: the highest rate of a false alarm for {looks} looks",
            _where(several, "world", [f"`{row.world}`" for row in several]),
        ],
    ]
    for weight in results.something:
        parts = []
        for finding in Finding:
            sizes = [
                row.size
                for row in finding_rows(results)
                if (row.weight, row.finding) == (weight, finding)
            ]
            if sizes:
                parts.append(f"{finding} at {_matches(sizes)} matches")
        answers.append([weight, "; ".join(parts)])
    return [
        "## Summary",
        "The first rows say how often the rule offers a value where there is nothing to find. The "
        "others say at which sizes it finds a weight that is there.",
        table(["Question", "Answer"], answers),
        f'"Usually found" means that the 95% interval of the rate lies wholly above '
        f"{FOUND_BAR:.0%} in at least {ENOUGH_WORLDS} of the {len(WORLDS)} worlds, and "
        f'"usually missed" that it lies wholly below {MISSED_BAR:.0%} in at least '
        f'{ENOUGH_WORLDS}. Everything else is "neither".',
        *_lasting(results),
    ]


def _where(rows: Sequence[OfferRow], what: str, places: Sequence[str]) -> str:
    """The highest rate, and where it was measured."""
    rate = _rate(rows[0].rate)
    if rows[0].rate.count == 0:
        return f"{rate} in every {what}"
    return f"{rate} in {', '.join(places)}"


def _lasting(results: WeightResults) -> list[str]:
    most = f"{results.sizes.matches[-1]:,}"
    rows = lasting_bias(results)
    heading = f"### Bias at {most} matches"
    if not rows:
        means = last_bias(results)
        unsettled = sum(row.mean is not None and row.lean is Lean.NOT_SETTLED for row in means)
        missing = sum(row.mean is None for row in means)
        counted = {0: "none is", 1: "1 is"}.get(unsettled, f"{unsettled} are")
        text = (
            f"At {most} matches the rule calls no mean of the fits too high or too low. Of the "
            f'{len(means)} means, {counted} "{Lean.NOT_SETTLED}".'
        )
        if missing:
            verb = "does" if missing == 1 else "do"
            text += f" Another {missing} {verb} not exist, because no league had a fit there."
        return [heading, text]
    return [
        heading,
        "In each cell of this table the mean of the fits is too high or too low, so it is still "
        f"there at {most} matches.",
        table(
            ["World", "True weight", "Leagues", "Mean", "Reading"],
            [
                [f"`{row.world}`", row.weight, str(row.leagues), _mean(row), row.lean]
                for row in rows
            ],
        ),
    ]


# A section for each question


def _offers_table(results: WeightResults, weight: str, mark: bool = False) -> str:
    rates = {
        (row.world, row.size): row
        for row in _of(offer_rows(results), Decider.TWO_WAY)
        if row.weight == weight
    }
    failing = failing_cells(results) if mark else []

    def cell(world: str, size: int) -> str:
        row = rates[world, size]
        return f"{_rate(row.rate)}{' fails' if row in failing else ''}"

    return table(
        ["World", *_headers(results)],
        [
            [f"`{world.name}`", *(cell(world.name, size) for size in results.sizes.matches)]
            for world in results.worlds
        ],
    )


def _false_alarms(results: WeightResults) -> list[str]:
    return [
        "## False alarms",
        "How often a value was offered at a true weight of 0.50, for each number of matches. The "
        "brackets hold the 95% Wilson interval, over all leagues of the cell. A league without a "
        "fit counts as one in which nothing was offered.",
        *(_offers_table(results, weight, mark=True) for weight in results.nothing),
        f'A cell "fails" when its whole interval is above {FALSE_ALARM_BAR:.0%}. With 200 leagues '
        "that takes 17 false alarms.",
        "### What the bar can and cannot see",
        _bullets(
            [
                "These chances were worked out from the binomial distribution, for 200 leagues in "
                "each cell. They do not depend on any result.",
                "**Failing by bad luck.** A cell with a true rate of exactly 5% fails with a "
                "chance of 2.4%. If all 35 cells had exactly 5%, the bar would fail with a chance "
                f"between {_LUCK}. The first is for sizes that rise and fall together, and the "
                "second for cells that are all independent.",
                "**Missing a high rate.** A cell with a true rate of 8% fails with a chance of "
                "43%, one of 10% with 79%, and one of 12% with 95%.",
            ]
        ),
        "### The figure",
        f"![How often a value was offered, by the number of matches]({FIGURE})",
        "The first panel has a scale of its own, because its rates are to be compared with the "
        "line at 5%.",
    ]


def _repeated(results: WeightResults) -> list[str]:
    looks = _number(len(results.sizes.matches))
    alarms = [row for row in offer_rows(results) if row.weight in results.nothing]
    repeated = repeated_rows(results)

    def cells(world: str) -> list[str]:
        found = []
        for decider in Decider:
            one = _highest(row for row in _of(alarms, decider) if row.world == world)
            (several,) = (row for row in _of(repeated, decider) if row.world == world)
            found += [_rate(one[0].rate), _rate(several.rate)]
        return found

    several = f"{looks.capitalize()} looks"
    return [
        "## Repeated looks",
        "Someone who fits again whenever there are more matches has more chances to be offered a "
        f"value by mistake. These are exactly {looks} looks, each at double the matches of the "
        "one before. A league counts when at least one of them offers a value. The true weight is "
        "0.50, and there is no bar for this.",
        "Someone who also looks in between has this rate or a higher one.",
        "The last two columns show the same rates if the date interval decided. They show what "
        "the choice of the two-way interval changes.",
        table(
            [
                "World",
                "One fit, highest",
                several,
                "One fit, highest, date interval",
                f"{several}, date interval",
            ],
            [[f"`{world.name}`", *cells(world.name)] for world in results.worlds],
        ),
    ]


def _findings(results: WeightResults) -> list[str]:
    blocks = [
        "## Finding a weight that is there",
        "How often a value was offered where the true weight is above 0.5, for each number of "
        "matches. An offer counts whether or not its value is near the true weight.",
    ]
    worlds = len(results.worlds)
    for weight in results.something:
        blocks += [
            f"### True weight {weight}",
            _offers_table(results, weight),
            table(
                [
                    "Matches",
                    f"Worlds above {FOUND_BAR:.0%}",
                    f"Worlds below {MISSED_BAR:.0%}",
                    "Reading",
                ],
                [
                    [
                        f"{row.size:,}",
                        f"{row.above} of {worlds}",
                        f"{row.below} of {worlds}",
                        row.finding,
                    ]
                    for row in finding_rows(results)
                    if row.weight == weight
                ],
            ),
        ]
    return [*blocks, "A world counts as above or below when its whole interval is."]


def _bias(results: WeightResults) -> list[str]:
    rows = {(row.world, row.weight, row.size, row.kind): row for row in bias_rows(results)}
    blocks = [
        "## How far the fit is off",
        "The mean of the fit minus the true weight, over all leagues with a fit, with its 95% t "
        "interval. Beside it stands the same mean for the offered values alone.",
        "**The offered values are selected.** At a small size only a high fit can be offered, so "
        "their mean can be too high where that of all fits is not. At a true weight of 0.50, "
        "every offered value is above 0.5 by the rule itself. So wherever they have a mean "
        "there, it is above the truth, also for a perfect fit.",
        f"**Leagues without a fit are left out.** {_EXTREMES}",
        f"**The best weight need not be the true one.** {_NOISE_HIDES}",
        _bullets(
            [
                f'"{Lean.HIGH}" or "{Lean.LOW}": the whole interval is more than {BIAS_BAR:g} '
                "above or below 0.",
                f'"{Lean.SMALL}": the whole interval is within {BIAS_BAR:g} of 0.',
                f'"{Lean.NOT_SETTLED}": anything else, also when fewer than {LEAST_VALUES} '
                "leagues have a value.",
            ]
        ),
        f"The {BIAS_BAR:g} is a quarter of the way from 0.50 to 0.58, and is our assumption.",
    ]
    for weight in results.weights:
        lines = []
        for world in results.worlds:
            for size in results.sizes.matches:
                fits, offered = (rows[world.name, weight, size, kind] for kind in Kind)
                lines.append(
                    [
                        f"`{world.name}`",
                        f"{size:,}",
                        str(fits.leagues),
                        _read(fits),
                        "n/a" if fits.sd is None else f"{fits.sd:.3f}",
                        str(offered.leagues),
                        _read(offered),
                    ]
                )
        blocks += [
            f"### Bias at a true weight of {weight}",
            table(
                [
                    "World",
                    "Matches",
                    "Fits",
                    "Mean of the fits",
                    "SD of the fits",
                    "Offered",
                    "Mean of the offered",
                ],
                lines,
            ),
        ]
    return blocks


def _read(row: BiasRow) -> str:
    return "n/a" if row.mean is None else f"{_mean(row)} {row.lean}"


def _coverage(results: WeightResults) -> list[str]:
    rows = {(row.world, row.weight, row.size, row.decider): row for row in coverage_rows(results)}

    def cell(world: str, weight: str, size: int, decider: Decider) -> str:
        row = rows[world, weight, size, decider]
        return f"{_rate(row.rate)} {row.coverage}" if row.rate.of else "n/a"

    blocks = [
        "## How often an interval has the true weight in it",
        f"A 95% interval should have it in {COVERED:.0%} of the leagues. The rate is among the "
        "leagues that have an interval, so not over all leagues.",
        f'The words are "{Coverage.LESS}" or "{Coverage.MORE}" when the whole interval of the '
        f'rate is below or above {COVERED:.0%}, and "{Coverage.UNCLEAR}" otherwise.',
    ]
    for weight in results.weights:
        blocks += [
            f"### Coverage at a true weight of {weight}",
            table(
                ["World", "Matches", "Intervals", "Two-way", "Date"],
                [
                    [
                        f"`{world.name}`",
                        f"{size:,}",
                        str(rows[world.name, weight, size, Decider.TWO_WAY].rate.of),
                        *(cell(world.name, weight, size, decider) for decider in Decider),
                    ]
                    for world in results.worlds
                    for size in results.sizes.matches
                ],
            ),
        ]
    return blocks


def _no_fit(results: WeightResults) -> list[str]:
    rows = [row for row in no_fit_rows(results) if row.without]
    blocks = [
        "## Leagues without a fit",
        "A league has no fit when the losses point to no weight, or when the best weight is an end "
        "of the grid. It counts as one without an offer in every rate of an offer. The means and "
        "the coverage leave it out.",
        _EXTREMES,
    ]
    if not rows:
        return [*blocks, "Every league had a fit at every size."]
    return [
        *blocks,
        "A world, true weight and size that is not in the table has no such league.",
        table(
            ["World", "True weight", "Matches", "Without a fit", *_REASON_TEXTS.values()],
            [
                [
                    f"`{row.world}`",
                    row.weight,
                    f"{row.size:,}",
                    f"{row.without} of {row.leagues}",
                    *(str(dict(row.reasons)[reason]) for reason in _REASON_TEXTS),
                ]
                for row in rows
            ],
        ),
    ]


def _stretch(results: WeightResults) -> list[str]:
    slopes = {
        (row.world, row.weight, row.size, row.half): row.interval.estimate
        for row in stretch_rows(results)
    }

    def cell(world: str, weight: str, size: int) -> str:
        return " / ".join(_plain(slopes[world, weight, size, half], 2) for half in HALVES)

    return [
        "## How compressed the ratings are",
        f"Compressed ratings are one of the look-alikes. The table has the slope of the ratings "
        f"under `{BASE.name}` on the true skill of that night: first among the weaker half of the "
        "players by true skill, then among the stronger half. It is the mean over the leagues.",
        "The ratings are first moved to the scale of true skill, by a known factor and without a "
        f"fit: a difference of 1 rating point under `{BASE.name}` is "
        f"{to_truth_units(1, BASE.cfg):g} there.",
        "1 means that the ratings are as far apart as the true skills, and less than 1 that they "
        "are closer together. Everybody starts at the same rating, so all ratings start out "
        "compressed.",
        "In `compressed weak end` skills count for less among weaker players by construction.",
        table(
            ["World", "True weight", *_headers(results)],
            [
                [
                    f"`{world.name}`",
                    weight,
                    *(cell(world.name, weight, size) for size in results.sizes.matches),
                ]
                for world in results.worlds
                for weight in results.weights
            ],
        ),
    ]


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
        _bullets(
            [
                f"`{OFFERS}`: every rate of an offer, by question: a for false alarms, b for "
                f"repeated looks (with `{ANY}` for the matches) and c for a weight that is there. "
                "`interval` is the one that decides.",
                f"`{BIAS}`: every mean of the fits and of the offered values minus the true "
                "weight.",
                f"`{COVERAGE}`: how often each interval has the true weight in it.",
                f"`{NO_FIT}`: the leagues without a fit, by reason.",
                f"`{STRETCH}`: the mean slope of the ratings on true skill, for each half.",
                f"`{LEAGUES}`: one row for each league and size, from which every other number "
                "can be worked out again. `reason` says why no value was offered.",
            ]
        ),
    ]


# The CSV files

_CELL = ["world", "true_weight", "matches"]
_ENDS = ["low_95", "high_95"]


def _offer_file(results: WeightResults) -> str:
    offers = offer_rows(results)
    questions = [
        ("a", [row for row in offers if row.weight in results.nothing]),
        ("b", repeated_rows(results)),
        ("c", [row for row in offers if row.weight in results.something]),
    ]
    return csv_text(
        ["question", *_CELL, "interval", "offered", "leagues", "rate", *_ENDS],
        [
            [
                question,
                row.world,
                row.weight,
                ANY if row.size is None else row.size,
                row.decider,
                row.rate.count,
                row.rate.of,
                _plain(row.rate.share),
                *_bounds(row.rate.interval),
            ]
            for question, rows in questions
            for row in rows
        ],
    )


def _bias_file(results: WeightResults) -> str:
    return csv_text(
        [*_CELL, "of", "leagues", "mean", *_ENDS, "sd", "reading"],
        [
            [
                row.world,
                row.weight,
                row.size,
                row.kind,
                row.leagues,
                _plain(row.mean),
                *_bounds(row.interval),
                _plain(row.sd),
                row.lean,
            ]
            for row in bias_rows(results)
        ],
    )


def _coverage_file(results: WeightResults) -> str:
    return csv_text(
        [*_CELL, "interval", "covered", "leagues", "rate", *_ENDS, "reading"],
        [
            [
                row.world,
                row.weight,
                row.size,
                row.decider,
                row.rate.count,
                row.rate.of,
                _plain(row.rate.share),
                *_bounds(row.rate.interval),
                row.coverage,
            ]
            for row in coverage_rows(results)
        ],
    )


def _no_fit_file(results: WeightResults) -> str:
    return csv_text(
        [*_CELL, "leagues", "without_fit", *NO_FIT_REASONS],
        [
            [
                row.world,
                row.weight,
                row.size,
                row.leagues,
                row.without,
                *(count for _, count in row.reasons),
            ]
            for row in no_fit_rows(results)
        ],
    )


def _stretch_file(results: WeightResults) -> str:
    return csv_text(
        [*_CELL, "half", "leagues", "mean", *_ENDS],
        [
            [
                row.world,
                row.weight,
                row.size,
                row.half,
                row.leagues,
                _plain(row.interval.estimate),
                *_bounds(row.interval),
            ]
            for row in stretch_rows(results)
        ],
    )


def _league_file(results: WeightResults) -> str:
    rows = []
    for look in results.looks:
        found = look.found
        ends = [
            None if interval is None else end(interval)
            for interval in (found.two_way, found.by_date)
            for end in (attrgetter("low"), attrgetter("high"))
        ]
        rows.append(
            [
                look.world,
                look.weight,
                look.league,
                look.size,
                found.matches,
                found.dates,
                # More digits than elsewhere: a count of the other files must not turn on them.
                *(_plain(value, 9) for value in (found.best, found.fit, *ends)),
                _plain(found.offered, 2),
                _plain(look.offered_by_date, 2),
                found.reason or "",
                *(_plain(value, 9) for value in (look.weaker, look.stronger)),
            ]
        )
    return csv_text(
        [
            "world",
            "true_weight",
            "league",
            "matches",
            "scored",
            "dates",
            "best",
            "fit",
            "two_way_low",
            "two_way_high",
            "date_low",
            "date_high",
            "offered",
            "offered_by_date",
            "reason",
            "weaker_half",
            "stronger_half",
        ],
        rows,
    )


def csv_files(results: WeightResults) -> dict[str, str]:
    """The text of every CSV file, by its name in CSV_NAMES."""
    return {
        OFFERS: _offer_file(results),
        BIAS: _bias_file(results),
        COVERAGE: _coverage_file(results),
        NO_FIT: _no_fit_file(results),
        STRETCH: _stretch_file(results),
        LEAGUES: _league_file(results),
    }
