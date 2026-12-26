# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Markdown report and the CSV files of the study of self-reported matches.

Every sentence has to hold for every possible result, because nobody edits the report after
a run. A verdict is only ever named by its own words: "no material difference" says that a
difference is small, and "not settled" says that nobody knows.
"""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import fields

from open_engine import Config, MatchType, ScoringType
from open_engine import __version__ as engine_version

from ..intervals import Interval
from .gaming import COLLUSION_GROUP, ROUNDS
from .league import SKILL_MEAN, SKILL_RANGE, SKILL_SD, TRUTH_SCALE
from .noisy_league import JOINT_NIGHTS, LEAGUE_FORM_SD, SELF_REPORTED_SHARE, SETTLED_MATCHES
from .report import csv_text, table
from .self_reported import (
    CONTROLLED,
    COST_SEED,
    NAME,
    NO_MAXIMUM,
    PRESENT,
    REPEATS,
    SETTINGS,
    WEIGHTS,
    SelfReportedResults,
    control_name,
    noise_ratio,
    weight_name,
)
from .study import (
    A_GRID,
    BASES,
    FIRST_NIGHTS,
    MATERIAL,
    BestRow,
    ContrastRow,
    Means,
    ScoreRow,
    Verdict,
)
from .summary import Band

REPORT_NAME = "self-reported.md"
COMPARISONS = "comparisons.csv"
SCORES = "scores.csv"
BESTS = "best-settings.csv"
CALIBRATIONS = "calibrations.csv"
ERRORS = "rating-error.csv"
NOISE = "noise.csv"
COST = "fabricated-gain.csv"
CSV_NAMES = (COMPARISONS, SCORES, BESTS, CALIBRATIONS, ERRORS, NOISE, COST)

_PART_TITLES = {WEIGHTS: "Part 1: the weight", REPEATS: "Part 2: the repeat limit"}

type _Case = tuple[str, str]  # a world and a place


def _signed(value: float) -> str:
    """Five digits with a sign, but none for a value that rounds to 0."""
    text = f"{value:+.5f}"
    return text if text.strip("+-0.") else "0.00000"


def _interval(interval: Interval) -> str:
    return f"{_signed(interval.estimate)} [{_signed(interval.low)}, {_signed(interval.high)}]"


def _cell(row: ContrastRow) -> str:
    return f"{_signed(row.interval.estimate)} {row.verdict}"


class _Tables:
    """The rows of the results by what they are about."""

    def __init__(self, results: SelfReportedResults) -> None:
        self.contrasts = {
            (row.part, row.world, row.place, row.base, row.setting, row.second): row
            for row in results.study.contrasts
        }
        self.scores = {
            (row.part, row.world, row.place, row.base, row.setting): row
            for row in results.study.scores
        }
        self.bests = {
            (row.part, row.world, row.place, row.base): row for row in results.study.bests
        }

    def cases(self, part: str) -> list[_Case]:
        """The worlds and places in which the settings of a part are compared."""
        found = [(key[1], key[2]) for key in self.contrasts if key[0] == part]
        return list(dict.fromkeys(found))

    def settings(self, part: str) -> list[str]:
        """The settings that are compared with the present one."""
        return list(dict.fromkeys(key[4] for key in self.contrasts if key[0] == part))

    def rows(self, part: str, case: _Case, base: str, *, second: bool) -> list[ContrastRow]:
        return [
            self.contrasts[part, *case, base, setting, second] for setting in self.settings(part)
        ]


def markdown(results: SelfReportedResults) -> str:
    """The whole report."""
    tables = _Tables(results)
    blocks = [
        "# Self-reported weight and repeat limit on simulated leagues",
        *_limits(),
        *_run(results),
        *_summary(results, tables),
        *_settings(),
        *_method(results),
        *_weights(results, tables),
        *_controls(tables),
        *_repeats(results, tables),
        *_disagreements(tables),
        *_information(results, tables),
        *_cost(results),
        *_left_out(),
        *_files(),
    ]
    return "\n\n".join(blocks) + "\n"


def _bullets(lines: Iterable[str]) -> str:
    return "\n".join(f"- {line}" for line in lines)


def _limits() -> list[str]:
    return [
        "## What this study cannot say",
        _bullets(
            [
                "**It cannot say which weight is right.** The best weight in a simulated league "
                "follows from how noisy somebody assumed self-reported results to be. We chose "
                "that noise, the members of each league and who plays whom.",
                f"**Real leagues may differ.** The form noise of league play, {LEAGUE_FORM_SD:g}, "
                "was chosen so that simulated leagues roughly match numbers published on real "
                "play. That was checked at the present settings only.",
                "**It is no ship verdict.** `METHOD.md` section 9 decides on real matches, and "
                "this study has none.",
                "**No setting can go into a release from here.** The engine's change caps list "
                'the match weights and the repeat limit as "no move". So a candidate that '
                "changes one would need the maintainer's approval in a cycle plan.",
            ]
        ),
    ]


def _run(results: SelfReportedResults) -> list[str]:
    study = results.study
    sizes = study.sizes
    worlds = {(row.part, row.world) for row in study.fits}
    counts = Counter(part for part, _ in worlds)
    settings = {
        part: len({row.setting for row in study.fits if row.part == part}) for part in counts
    }
    bases = " and ".join(
        f"`{base.name}` (parameter fingerprint {base.cfg.parameter_fingerprint()})"
        for base in BASES
    )
    total = sizes.tuning + sizes.test
    return [
        "## What was run",
        f"`uv run open-eval study --name {NAME} --out <folder>`",
        _bullets(
            [
                f"Engine: openpickleball-engine {engine_version}.",
                f"Base settings: {bases}. `{BASES[0].name}` is the main one.",
                f"Seed: {study.seed}. It is part of the code, and no option changes it.",
                f"Leagues in each world: {total}. Leagues 0 to {sizes.tuning - 1} are the tuning "
                "leagues, which fit the win calibrations and pick the best setting. Leagues "
                f"{sizes.tuning} to {total - 1} are the test leagues, and every accuracy number "
                "here comes from them.",
                f"Weekly nights in each league: {sizes.nights}.",
                *(
                    f"{_PART_TITLES[part]}: settings with the present one: {settings[part]}; "
                    f"worlds: {counts[part]}."
                    for part in _PART_TITLES
                    if part in counts
                ),
                f"Comparisons with the present setting: {study.compared:,}. Each verdict is "
                "corrected for that number.",
            ]
        ),
    ]


def _of(number: int, total: int) -> str:
    return f"{number} of {total}"


def _summary(results: SelfReportedResults, tables: _Tables) -> list[str]:
    verdicts = Counter((row.second, row.verdict) for row in results.study.contrasts)
    blocks = [
        "## Summary",
        "Each setting is compared with the present one by its Brier score, the mean squared "
        "error of a predicted chance to win. Every difference is the score of the present "
        "setting minus that of the other one, so **a difference above 0 favours the other "
        "setting**. The verdict looks at the corrected interval of the difference:",
        _bullets(
            [
                f"**{Verdict.BETTER}**: the interval is above 0, and the difference is at least "
                f"{MATERIAL:g}.",
                f"**{Verdict.WORSE}**: the interval is below 0, and the difference is at most "
                f"-{MATERIAL:g}.",
                f"**{Verdict.NO_MATERIAL_DIFFERENCE}**: the whole interval lies within "
                f"-{MATERIAL:g} to {MATERIAL:g}. The study shows that the difference is small.",
                f"**{Verdict.NOT_SETTLED}**: anything else. The study does not show whether the "
                "setting is better, worse or neither.",
            ]
        ),
        f"The limit of {MATERIAL:g} is our assumption. It is about a fifth of the lead of `v1` "
        "over `Config()` in the first evaluation (0.0047), and far below the 0.014 that one "
        "cycle of about 400 matches can resolve.",
        "There are two measures. The main one gives each setting its own win calibration. The "
        "second one keeps the calibration of the present setting, and so asks what happens when "
        "only this setting changes. Both are under all comparisons here:",
        table(
            ["Measure", *Verdict],
            [
                [name, *(str(verdicts[second, verdict]) for verdict in Verdict)]
                for name, second in (("main", False), ("second", True))
            ],
        ),
        "The tables below count the verdicts of the main measure in each world. The best setting "
        "is the one with the lowest main measure on the tuning leagues, and the number of "
        "settings it was picked from, with the present one, stands beside it. Its difference is "
        "that of the test leagues, which had no part in the pick. The brackets hold the "
        "corrected interval. The last column counts the settings whose verdict differs between "
        'the two measures (see "Where the two measures disagree").',
    ]
    for part, title in _PART_TITLES.items():
        for base in BASES:
            blocks += [
                f"### {title}, `{base.name}`",
                _summary_table(tables, part, base.name),
                _reading(tables, part, base.name),
            ]
        if part == WEIGHTS:
            blocks += [
                "The controls, which change all four weights together, are among the settings "
                'that these tables count. "The controls" below compares them with the settings '
                "that they belong to.",
            ]
    return blocks


def _summary_table(tables: _Tables, part: str, base: str) -> str:
    rows = []
    for case in tables.cases(part):
        main, second = (tables.rows(part, case, base, second=which) for which in (False, True))
        verdicts = Counter(row.verdict for row in main)
        differing = sum(a.verdict != b.verdict for a, b in zip(main, second, strict=True))
        rows.append(
            [
                *case,
                *(str(verdicts[verdict]) for verdict in Verdict),
                *_best(tables, part, tables.bests[part, *case, base]),
                _of(differing, len(main)),
            ]
        )
    header = ["World", "Scored on", *(str(verdict) for verdict in Verdict)]
    header += ["Best setting", "Its difference", "Its verdict", "Measures disagree"]
    return table(header, rows)


def _best(tables: _Tables, part: str, best: BestRow) -> list[str]:
    name = f"{best.setting} (best of {best.settings})"
    if best.setting == PRESENT:
        return [name, "none, it is the present one", "none"]
    row = tables.contrasts[part, best.world, best.place, best.base, best.setting, False]
    return [name, _interval(row.corrected), str(row.verdict)]


def _case_name(part: str, case: _Case) -> str:
    # The settings of the first part are compared in one place only.
    world, place = case
    return world if part == WEIGHTS else f"{world}, {place}"


def _reading(tables: _Tables, part: str, base: str) -> str:
    """The worlds in three groups that read differently."""
    better, open_, settled = [], [], []
    cases = tables.cases(part)
    for case in cases:
        rows = tables.rows(part, case, base, second=False)
        name = _case_name(part, case)
        winners = [row.setting for row in rows if row.verdict is Verdict.BETTER]
        unknown = sum(row.verdict is Verdict.NOT_SETTLED for row in rows)
        if winners:
            better.append(f"{name} ({'; '.join(winners)})")
        elif unknown:
            open_.append(f"{name} ({_of(unknown, len(rows))} {Verdict.NOT_SETTLED})")
        else:
            settled.append(name)

    def group(heading: str, found: Sequence[str], meaning: str) -> str:
        what = "worlds" if part == WEIGHTS else "worlds and places"
        text = f"**{heading}** {_of(len(found), len(cases))} {what}."
        return f"{text} {meaning} {'. '.join(found)}." if found else text

    return _bullets(
        [
            group(
                "At least one setting was better than the present one:",
                better,
                "The settings that were better stand in brackets.",
            ),
            group(
                "No setting was better, and at least one was not settled:",
                open_,
                "A better setting is not ruled out here.",
            ),
            group(
                "No setting was better, and every one was settled:",
                settled,
                "Here each setting was worse or showed no material difference.",
            ),
        ]
    )


def _settings() -> list[str]:
    cfg = BASES[0].cfg
    rows = []
    for name, setting in SETTINGS.items():
        changed = setting.change(cfg)
        most = changed.self_reported_max_repeats
        rows.append(
            [
                name,
                *(f"{weight:.3f}" for weight in _weights_of(changed)),
                f"{changed.self_reported_repeat_factor:g}",
                "none" if most == NO_MAXIMUM else str(most),
                str(changed.self_reported_repeat_window_days),
            ]
        )
    return [
        "## The settings",
        "A match moves a rating in proportion to its match weight. For the same two teams, each "
        "self-reported match that counted within the window multiplies the weight of the next "
        "one by the repeat factor, and after the maximum no more of them count.",
        table(
            [
                "Setting",
                *(f"Weight {kind.value.replace('_', '-')}" for kind in _WEIGHT_ORDER),
                "Repeat factor",
                "Maximum",
                "Window (days)",
            ],
            rows,
        ),
        "Everything else stays as in the base settings. The three controls (all weights as at "
        + ", ".join(f"{weight:.2f}" for weight in CONTROLLED)
        + ") multiply all four weights by one factor, so that the mean match weight is the one "
        "that the league would have with that self-reported weight. That mean is over the match "
        f"types only, with {SELF_REPORTED_SHARE:.0%} self-reported.",
    ]


_WEIGHT_ORDER = (
    MatchType.SELF_REPORTED,
    MatchType.REC_VERIFIED,
    MatchType.LEAGUE,
    MatchType.TOURNAMENT,
)


def _weights_of(cfg: Config) -> list[float]:
    return [cfg.match_weights[kind] for kind in _WEIGHT_ORDER]


def _method(results: SelfReportedResults) -> list[str]:
    low, high = SKILL_RANGE
    published = " and ".join(
        f"{base.cfg.win_calibration_by_scoring[ScoringType.SIDE_OUT]:g} for `{base.name}`"
        for base in BASES
    )
    return [
        "## How the leagues work",
        _bullets(
            [
                f"A league has {results.study.sizes.nights} weekly nights with {ROUNDS} rounds "
                f"each. True skill is drawn with mean {SKILL_MEAN:g} and SD {SKILL_SD:g}, and "
                f"kept within {low:g} to {high:g}. Everybody starts new, and nobody joins "
                "during the season.",
                "A match is one game to 11, win by 2. A team's skill is the mean of its two "
                "players. A form term, drawn for each match, is added to the difference of the "
                "teams, and the sum gives the chance of each point through "
                f"`expected_point_share` on the scale {TRUTH_SCALE:g}. The SD of the form is "
                f"{LEAGUE_FORM_SD:g} for a league match.",
                "All four players confirm every self-reported match that is entered.",
                "Matches are rated live, in the order of play. All settings rate the same matches.",
            ]
        ),
        "How the settings are scored:",
        _bullets(
            [
                "Every match that is really played is predicted before it is rated, whether or "
                "not it is entered. A fabricated match is never scored, and a match with a "
                "wrong score is scored by what was played.",
                "The comparisons use settled matches: each of the four players has at least "
                f"{SETTLED_MATCHES} earlier entered matches. The others are called early.",
                "A number is the mean over the test leagues of the mean of each league. The "
                "intervals are t intervals of the differences, paired by league.",
                f"The win calibration `a` is searched from {A_GRID[0]:g} to {A_GRID[-1]:g} in "
                f"steps of {A_GRID[1] - A_GRID[0]:.3f}, for the lowest Brier score on the "
                "settled played matches of the tuning leagues. The published values are "
                f"{published}.",
            ]
        ),
    ]


def _noise_table(results: SelfReportedResults, part: str) -> str:
    return table(
        ["World", "Noise of self-reported entries, divided by that of league entries"],
        [
            [world, "n/a" if ratio is None else f"{ratio:.2f}"]
            for found, world, ratio in _noise(results)
            if found == part
        ],
    )


_NOISE_TEXT = (
    "How noisy the self-reported entries of each world are. The noise of an entry is the squared "
    "difference between its point share and the one that true skill gives. The table divides the "
    "mean over self-reported entries by the mean over league entries, so above 1 the "
    "self-reported entries are further from true skill."
)


def _noise(results: SelfReportedResults) -> list[tuple[str, str, float | None]]:
    return [
        (part, world, noise_ratio(looks)) for (part, world), looks in results.study.looks.items()
    ]


def _difference_tables(tables: _Tables, part: str) -> list[str]:
    settings = tables.settings(part)
    blocks = [
        "The main measure of each setting: the difference and its verdict. A difference above 0 "
        f"favours the setting. The intervals and the second measure are in `{COMPARISONS}`."
    ]
    for base in BASES:
        rows = []
        for case in tables.cases(part):
            found = tables.rows(part, case, base.name, second=False)
            rows.append([*case, *(_cell(row) for row in found)])
        blocks += [
            f"Base settings `{base.name}`:",
            table(["World", "Scored on", *settings], rows),
        ]
    return blocks


def _weights(results: SelfReportedResults, tables: _Tables) -> list[str]:
    return [
        f"## {_PART_TITLES[WEIGHTS]}",
        "32 players are there on every night and play every round, with random partners and "
        f"opponents. Each match is self-reported with a chance of {SELF_REPORTED_SHARE:.0%}, and "
        "is a league match otherwise. The worlds differ in what is wrong with a self-reported "
        "match:",
        _bullets(
            [
                f"`as league`: nothing. Its form has the SD of a league match, {LEAGUE_FORM_SD:g}.",
                "`noise x1.5`, `noise x2` and `noise x3`: its form has 1.5, 2 and 3 times that SD.",
                "`wrong scores`: with a chance of 10%, its score is entered for the wrong teams.",
                "`one-sided`: 8 of the players enter only their wins. One of the four players of "
                "a match, drawn at random, is the one to enter it. If that is one of the 8 and "
                "their team lost, nobody enters it.",
                "`fabricated`: four of the players also enter three matches a week that were "
                "never played. One of them wins each 11-0, each time with another partner.",
            ]
        ),
        "With fixed skill, true skill stays the same all season. With changing skill, it takes a "
        "random step with an SD of 0.05 before each night after the first.",
        _NOISE_TEXT,
        _noise_table(results, WEIGHTS),
        *_figures(WEIGHTS),
        *_difference_tables(tables, WEIGHTS),
    ]


def figure_name(part: str, at: int) -> str:
    """The file of a part's figure: one for each base in the first part, and for each place."""
    names = {
        WEIGHTS: ("weights-v1.png", "weights-defaults.png"),
        REPEATS: ("repeats-inside.png", "repeats-outsiders.png"),
    }
    return names[part][at]


def _figures(part: str) -> list[str]:
    captions = {
        WEIGHTS: [f"The difference at each weight, base settings `{base.name}`" for base in BASES],
        REPEATS: [
            "The difference of each setting, on exhibitions inside the group or among all players",
            "The difference of each setting, on exhibitions against outsiders",
        ],
    }
    return [f"![{caption}]({figure_name(part, at)})" for at, caption in enumerate(captions[part])]


def _controls(tables: _Tables) -> list[str]:
    blocks = [
        "## The controls",
        "A lower self-reported weight also makes all ratings move more slowly, and a higher one "
        "makes them move faster. The controls separate the two: they change the speed of all "
        "matches alike, and keep the ratio between the match types. This table sets each weight "
        "beside its control (main measure, a difference above 0 favours the setting).",
    ]
    for base in BASES:
        rows = []
        pairs: dict[float, Counter[tuple[bool, bool]]] = {w: Counter() for w in CONTROLLED}
        cases = tables.cases(WEIGHTS)
        for case in cases:
            cells = [case[0]]
            for weight in CONTROLLED:
                own, control = (
                    tables.contrasts[WEIGHTS, *case, base.name, name, False]
                    for name in (weight_name(weight), control_name(weight))
                )
                cells += [_cell(own), _cell(control)]
                better = tuple(row.verdict is Verdict.BETTER for row in (own, control))
                pairs[weight][better] += 1
            rows.append(cells)
        header = ["World"]
        for weight in CONTROLLED:
            header += [weight_name(weight), f"its control ({control_name(weight)})"]
        kinds = (
            ("Both better", (True, True)),
            ("Only the weight better", (True, False)),
            ("Only the control better", (False, True)),
            ("Neither better", (False, False)),
        )
        blocks += [
            f"### Controls, `{base.name}`",
            table(header, rows),
            f"In how many of the {len(cases)} worlds each of the two was better than the present "
            "setting:",
            table(
                ["Weight", *(name for name, _ in kinds)],
                [
                    [f"{weight:.2f}", *(str(found[kind]) for _, kind in kinds)]
                    for weight, found in pairs.items()
                ],
            ),
        ]
    return [
        *blocks,
        "How to read this:",
        _bullets(
            [
                "Where both were better, changing the speed of every match also helped. Such a "
                "gain is no evidence that self-reported matches in particular deserve another "
                "weight.",
                "Where only the weight was better, the same change of speed for every match was "
                "not shown to help.",
                "Where only the control was better, changing the speed of every match helped, "
                "and changing the self-reported weight alone was not shown to help.",
                "Where neither was better, this pair shows no gain from another weight.",
                "A weight and its control were each compared with the present setting, and not "
                "with each other. Two different verdicts do not show that the two differ.",
            ]
        ),
    ]


def _repeats(results: SelfReportedResults, tables: _Tables) -> list[str]:
    return [
        f"## {_PART_TITLES[REPEATS]}",
        "24 outsiders play each other in random doubles. Beside them there is a group:",
        _bullets(
            [
                "`foursome`: 4 players. On a night each of them partners each other one once.",
                "`foursome, no outside play`: the same, and they never meet anybody else.",
                "`fixed pairs`: 4 pairs. On a night each pair meets each other pair once.",
                "`eight rotating`: 8 players in random doubles among themselves.",
                "`mixed pool`: no group, and 32 players in random doubles.",
            ]
        ),
        f"On every night whose number is a multiple of {JOINT_NIGHTS}, a group with outside play "
        "joins the outsiders, and all of them play random doubles together. The matches of a "
        "group among itself are all self-reported. Every other match is self-reported with a "
        f"chance of {SELF_REPORTED_SHARE:.0%}. Each population is simulated under four "
        "assumptions:",
        _bullets(
            [
                "`steady`: skill does not change, and self-reported matches have the form of "
                "league matches.",
                "`changing skill`: skill takes a random step with an SD of 0.05 before each "
                "night after the first.",
                "`noisier`: the form of a self-reported match has twice the SD.",
                "`lasting edge`: each pair of opposing teams has its own lasting addition to the "
                "difference between them, with an SD of 0.3. It is the same whenever they meet.",
            ]
        ),
        "The settings are compared on exhibition matches. They are predicted and played before "
        "the matches of each night, and never entered: 12 inside the group, and 12 of two group "
        "members against two outsiders. The fixed pairs stay together in them. The mixed pool "
        "has 12 among all its players. Their form is that of a league match.",
        _NOISE_TEXT,
        _noise_table(results, REPEATS),
        *_figures(REPEATS),
        *_difference_tables(tables, REPEATS),
    ]


def _disagreements(tables: _Tables) -> list[str]:
    rows = []
    for part in _PART_TITLES:
        for base in BASES:
            for case in tables.cases(part):
                main, second = (
                    tables.rows(part, case, base.name, second=which) for which in (False, True)
                )
                differing = [
                    f"{a.setting} ({a.verdict}, then {b.verdict})"
                    for a, b in zip(main, second, strict=True)
                    if a.verdict != b.verdict
                ]
                if differing:
                    rows.append([*case, f"`{base.name}`", "; ".join(differing)])
    text = (
        "The main measure gives each setting its own win calibration, and the second one keeps "
        "that of the present setting. The brackets hold the verdict of the main measure and then "
        "that of the second one."
    )
    if not rows:
        return [
            "## Where the two measures disagree",
            "Nowhere: each setting has the same verdict under both measures, in every world.",
        ]
    return [
        "## Where the two measures disagree",
        text,
        table(["World", "Scored on", "Base settings", "Settings"], rows),
    ]


def _number(value: float | None, digits: int = 4) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def _information(results: SelfReportedResults, tables: _Tables) -> list[str]:
    fits = results.study.fits
    bound = sum(row.at_bound for row in fits)
    present = {(r.part, r.world, r.base): r.a for r in fits if r.setting == PRESENT}
    errors = {(r.part, r.world, r.base): r for r in results.study.errors if r.setting == PRESENT}
    blocks = [
        "## For information",
        "These numbers have no verdict, and nothing should be read into a small difference "
        f"between two of them. The tables are for the present setting. `{SCORES}` and "
        f"`{ERRORS}` have the same numbers for every setting, with their differences.",
        f"- For every Brier score, log loss and rating error, lower is better.\n"
        f"- Everybody starts new. So a setting that moves ratings faster can do well on nights 1 "
        f"to {FIRST_NIGHTS} and badly later, or the other way round.\n"
        "- The rating error is the root mean square of rating minus true skill at the end of the "
        "season, each taken from the mean of the pool, or of the group for the group's error. "
        "The group's offset is how far its lead over the outsiders is from the true one.\n"
        f"- Win calibrations at an end of the grid ({A_GRID[0]:g} or {A_GRID[-1]:g}), where a "
        f"better value may lie beyond it: {_of(bound, len(fits))}. `{CALIBRATIONS}` marks them.",
    ]
    for part, title in _PART_TITLES.items():
        for base in BASES:
            rows = []
            for (found, world, place, name, setting), row in tables.scores.items():
                if (found, name, setting) != (part, base.name, PRESENT):
                    continue
                means = row.means
                error = errors[part, world, base.name]
                rows.append(
                    [
                        world,
                        place,
                        f"{present[part, world, base.name]:.3f}",
                        _number(means.brier_own_a),
                        _number(means.brier_published_a),
                        _number(means.log_loss_own_a),
                        _number(means.brier_nights_1_to_8),
                        _number(means.brier_later_nights),
                        _number(means.brier_early),
                        _number(error.pool, 3),
                        _number(error.group, 3),
                        _number(error.offset, 3),
                    ]
                )
            blocks += [
                f"### Present setting, {title[0].lower()}{title[1:]}, `{base.name}`",
                table(
                    [
                        "World",
                        "Scored on",
                        "Fitted `a`",
                        "Brier score",
                        "Brier score with the published `a`",
                        "Log loss",
                        f"Brier score, nights 1 to {FIRST_NIGHTS}",
                        "Brier score, later nights",
                        "Brier score, early matches",
                        "Rating error, pool",
                        "Rating error, group",
                        "Offset of the group",
                    ],
                    rows,
                ),
            ]
    return blocks


def _cost(results: SelfReportedResults) -> list[str]:
    sizes = results.sizes.cost
    counts = sizes.collusion_sizes
    header = ["Setting"]
    for measure in ("counted", "gain", "others"):
        header += [f"{measure}, {count} matches" for count in counts]
    blocks = [
        "## What fabricated matches gain",
        f"This part informs and decides nothing. It is the padding scenario of `open-eval "
        f"simulate`, under every setting: {sizes.collusion_background} players have played "
        f"{sizes.collusion_established} honest nights. Then {COLLUSION_GROUP} of them enter "
        "self-reported matches that were never played, and one of the four wins each 11-0. "
        f"Seed: {COST_SEED}. Leagues: {results.sizes.cost_replicates}.",
        "- Counted: the mean share of the fabricated matches that the engine counted.\n"
        "- Gain: how much the rating of the one who wins them rises against the pool, on the "
        "scale of true skill. A lower gain is a better protection.\n"
        "- Others: the mean change of the other three.",
        f"Gain and others are medians over the leagues. `{COST}` has the 10th and 90th "
        "percentiles too.",
    ]
    for base in BASES:
        found = {
            (row.setting, row.fabricated): row for row in results.cost if row.base == base.name
        }
        rows = []
        for setting in dict.fromkeys(setting for setting, _ in found):
            arms = [found[setting, count] for count in counts]
            rows.append(
                [
                    setting,
                    *(f"{row.counted_share:.1%}" for row in arms),
                    *(f"{row.target_gain.median:+.3f}" for row in arms),
                    *(f"{row.others_change.median:+.3f}" for row in arms),
                ]
            )
        blocks += [f"### Fabricated matches, `{base.name}`", table(header, rows)]
    return blocks


def _left_out() -> list[str]:
    return [
        "## What was left out",
        _bullets(
            [
                "The weights of tournament, league and club matches were not varied on their "
                "own. In a simulation a match type is only a level of noise, so a grid for them "
                "would answer the same question again.",
                "A pool in which every match is self-reported has no world of its own. There, "
                "another self-reported weight changes the speed of all matches alike, as a "
                "control does.",
                "Nobody joins during the season, so the study says nothing about newcomers in an "
                "established league.",
            ]
        ),
    ]


def _files() -> list[str]:
    difference = "present minus setting, so a value above 0 favours the setting"
    return [
        "## Files",
        _bullets(
            [
                f"`{COMPARISONS}`: every comparison, with its 95% interval, its corrected "
                f"interval and its verdict ({difference}).",
                f"`{SCORES}`: every score of every setting, and its difference from the present "
                f"one ({difference}). It also has the numbers of leagues with a settled match, "
                "of settled matches and of early ones.",
                f"`{BESTS}`: the best setting on the tuning leagues, and how many it was picked "
                "from.",
                f"`{CALIBRATIONS}`: the fitted win calibration of every setting.",
                f"`{ERRORS}`: the rating error of every setting at the end ({difference}).",
                f"`{NOISE}`: how noisy the self-reported entries of each world are.",
                f"`{COST}`: what fabricated matches gain under every setting.",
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


def _less(first: float | None, second: float | None) -> float | None:
    return None if first is None or second is None else first - second


def _band_cells(band: Band) -> list[str]:
    return [_six(value) for value in (band.median, band.p10, band.p90)]


def _comparison_rows(results: SelfReportedResults) -> list[list[object]]:
    return [
        [
            row.part,
            row.world,
            row.base,
            row.place,
            row.setting,
            "second" if row.second else "main",
            _six(row.interval.estimate),
            *(_six(x) for x in (row.interval.low, row.interval.high)),
            *(_six(x) for x in (row.corrected.low, row.corrected.high)),
            row.verdict,
        ]
        for row in results.study.contrasts
    ]


def _score_rows(results: SelfReportedResults) -> list[list[object]]:
    scores: Mapping[tuple[str, ...], ScoreRow] = {
        (row.part, row.world, row.base, row.place): row
        for row in results.study.scores
        if row.setting == PRESENT
    }
    rows = []
    for row in results.study.scores:
        present = scores[row.part, row.world, row.base, row.place].means
        cells: list[object] = [row.part, row.world, row.base, row.place, row.setting]
        cells += [row.leagues, row.settled, row.early]
        for field in fields(Means):
            value = getattr(row.means, field.name)
            # The second measure is compared with the present setting's own score, which is the
            # same as its score under its own calibration.
            cells += [_six(value), _six(_less(getattr(present, field.name), value))]
        rows.append(cells)
    return rows


def _error_rows(results: SelfReportedResults) -> list[list[object]]:
    present = {
        (row.part, row.world, row.base): row
        for row in results.study.errors
        if row.setting == PRESENT
    }
    rows = []
    for row in results.study.errors:
        base = present[row.part, row.world, row.base]
        cells: list[object] = [row.part, row.world, row.base, row.setting]
        for name in ("pool", "group", "offset"):
            value = getattr(row, name)
            cells += [_six(value), _six(_less(getattr(base, name), value))]
        rows.append(cells)
    return rows


def _with_differences(names: Iterable[str]) -> list[str]:
    return [column for name in names for column in (name, f"{name}_difference")]


def csv_files(results: SelfReportedResults) -> dict[str, str]:
    """The text of every CSV file, by its name in CSV_NAMES."""
    study = results.study
    where = ["part", "world", "base", "scored_on"]
    contents = (
        csv_text(
            [
                *where,
                "setting",
                "measure",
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
            [
                *where,
                "setting",
                "leagues",
                "settled_matches",
                "early_matches",
                *_with_differences(field.name for field in fields(Means)),
            ],
            _score_rows(results),
        ),
        csv_text(
            [*where, "best_setting", "settings_compared"],
            [[r.part, r.world, r.base, r.place, r.setting, r.settings] for r in study.bests],
        ),
        csv_text(
            ["part", "world", "base", "setting", "a", "at_an_end_of_the_grid"],
            [
                [r.part, r.world, r.base, r.setting, f"{r.a:.3f}", "yes" if r.at_bound else "no"]
                for r in study.fits
            ],
        ),
        csv_text(
            [
                "part",
                "world",
                "base",
                "setting",
                *_with_differences(["pool_error", "group_error", "group_offset"]),
            ],
            _error_rows(results),
        ),
        csv_text(
            ["part", "world", "self_reported_noise_divided_by_league_noise"],
            [[part, world, _six(ratio)] for part, world, ratio in _noise(results)],
        ),
        csv_text(
            [
                "base",
                "setting",
                "fabricated_matches",
                "counted_share",
                *(
                    f"{name}_{part}"
                    for name in ("target_gain", "others_change")
                    for part in ("median", "p10", "p90")
                ),
            ],
            [
                [
                    row.base,
                    row.setting,
                    row.fabricated,
                    _six(row.counted_share),
                    *_band_cells(row.target_gain),
                    *_band_cells(row.others_change),
                ]
                for row in results.cost
            ],
        ),
    )
    return dict(zip(CSV_NAMES, contents, strict=True))
