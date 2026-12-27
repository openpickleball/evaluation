# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Markdown report and the CSV files of the simulations.

The sections on the scenarios keep the text of the first evaluation's report, so
that a run at the published settings can be compared with it line by line. Their
text is written for the published kinds of sizes and variants: under others the
tables still hold, but a sentence that explains them may not.
"""

import csv
import io
from collections.abc import Iterable, Sequence

from open_engine import Config, ScoringType
from open_engine import __version__ as engine_version

from .. import __version__
from ..baselines import DEFAULT_ELO, ELO_START
from ..glicko2 import DEFAULT_GLICKO2
from ..trueskill import DEFAULT_TRUESKILL, START_MU
from .behavior import (
    CONVERGENCE_TOLERANCES,
    DRIFT_LEAVE,
    DRIFT_PLAYERS,
    DRIFT_ROUNDS,
    DRIFT_THRESHOLD,
    ESTABLISHED_MATCHES,
    ESTABLISHED_PLAYERS,
    ISOLATION_MEANS,
    ISOLATION_POOL,
    ISOLATION_ROUNDS,
    ISOLATION_SD,
    ISOLATION_TOLERANCE,
    NEWCOMERS,
    RECOVERY_BARS,
    SYSTEMS,
)
from .behavior import ROUNDS as BEHAVIOR_ROUNDS
from .gaming import (
    CARRY_SKILLS,
    CLOSED_SKILL,
    COLLUSION_GROUP,
    FARMER_SKILL,
    FIXED_SKILLS,
    GAP_EDGES,
    LOPSIDED_MEAN,
    LOPSIDED_SD,
    PARTNER_GAP_FILTER,
    SANDBAGGER_SKILL,
    SOFT_TANK,
)
from .gaming import ROUNDS as GAMING_ROUNDS
from .league import SKILL_MEAN, SKILL_RANGE, SKILL_SD, TRUTH_SCALE
from .rating import DEFAULTS, V1, from_truth_units, side_out_scale, to_truth_units
from .suite import Results
from .summary import Band, WithinSummary

REPORT_NAME = "behavior.md"
CSV_NAMES = (
    "ranking-recovery.csv",
    "convergence.csv",
    "drift.csv",
    "isolation.csv",
    "carrying.csv",
    "lopsided.csv",
    "sandbagging.csv",
    "farming.csv",
    "padding.csv",
)
_RECOVERY_CHECKPOINTS = (4, 12, 20, 40, 60)
_SKILLS = f"{SKILL_RANGE[0]} to {SKILL_RANGE[1]}"
_COLLUSION_BANDS = (
    "target_gain",
    "others_change",
    "group_sum_change",
    "reliability_before",
    "reliability_after",
    "variety_before",
    "variety_after",
)
_CLOSED_BANDS = (
    "offset_error",
    "true_offset",
    "reliability",
    "variety_count",
    "variety_factor",
)


def bin_label(index: int) -> str:
    edges = (0.0, *GAP_EDGES)
    if index + 1 < len(edges):
        return f"{edges[index]:g} to {edges[index + 1]:g}"
    return f"{edges[index]:g} and above"


def table(header: Sequence[str], rows: Iterable[Sequence[str]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join(f"| {' | '.join(cells)} |" for cells in lines)


def _band(value: Band | None, digits: int = 3) -> str:
    if value is None:
        return "n/a"
    return f"{value.median:.{digits}f} [{value.p10:.{digits}f}, {value.p90:.{digits}f}]"


def _signed(value: Band | None, digits: int = 3) -> str:
    if value is None:
        return "n/a"
    return f"{value.median:+.{digits}f} [{value.p10:+.{digits}f}, {value.p90:+.{digits}f}]"


def _percent(value: Band) -> str:
    return f"{value.median:.1%} [{value.p10:.1%}, {value.p90:.1%}]"


def _tag(results: Results) -> str:
    return f"seed {results.seed}, {results.replicates} replicates"


def markdown(results: Results) -> str:
    """The whole report."""
    blocks = [
        *_header(results),
        "## System behavior",
        *_recovery(results),
        *_convergence(results),
        *_drift(results),
        *_isolation(results),
        *_gaming_introduction(results),
        *_carrying(results),
        *_partner_gap_filter(results),
        *_lopsided(results),
        *_sandbagging(results),
        *_farming(results),
        *_collusion(results),
        *_closed_groups(results),
    ]
    return "\n\n".join(blocks) + "\n"


def _header(results: Results) -> list[str]:
    defaults = DEFAULTS.cfg
    return [
        "# System behavior on simulated leagues",
        "Every league here is simulated, so the true skill of every player is known. The "
        "numbers show how the ratings behave under the assumptions of each scenario, and say "
        "nothing about real play. They were not pre-registered, and nothing was tuned or "
        "chosen on them.",
        "## How to reproduce",
        f"`uv run open-eval simulate --out <folder> --seed {results.seed} "
        f"--replicates {results.replicates}`",
        f"- Seed: {results.seed}; replicates per scenario: {results.replicates}. Every random "
        'draw comes from `random.Random(f"{seed}-{scenario}-{replicate}")`, one generator per '
        "scenario replicate, or from a generator that it seeds.\n"
        f"- Evaluation package: open-evaluation {__version__}\n"
        f"- Engine: openpickleball-engine {engine_version}, with parameter fingerprint "
        f"{defaults.parameter_fingerprint()} for `Config()` and "
        f"{V1.cfg.parameter_fingerprint()} for `v1`\n"
        "- Games: one game to 11, win by 2, rallies won with "
        f"`expected_point_share(team A skill, team B skill, {TRUTH_SCALE:g})`, team skill the "
        "mean of its two players unless a scenario says otherwise.\n"
        "- Processing: live (`RatingEngine.record`, no `as_of`).\n"
        "- Rank correlations: Spearman and Kendall count as 0 when a system rates every player "
        "the same, because such ratings say nothing about the order.\n"
        "- Left out: the two parts of the first evaluation's report "
        "(`reports/behavior-2026-11/`) that need real league data, which are the drift of real "
        "ratings and the lopsided teams on real matches.",
        "Configs of the system-behavior sections, all at their defaults (nothing is tuned on "
        "the simulations):",
        f"- {SYSTEMS['engine']}: `Config()` (default rating {defaults.default_rating:g}, "
        f"side-out scale {side_out_scale(defaults):g})\n"
        f"- {SYSTEMS['elo']}: K {DEFAULT_ELO.k:g}, start {ELO_START:g}\n"
        f"- {SYSTEMS['glicko2']}: tau {DEFAULT_GLICKO2.tau:g}, initial RD "
        f"{DEFAULT_GLICKO2.initial_rd:g}, {DEFAULT_GLICKO2.period_days}-day periods\n"
        f"- {SYSTEMS['trueskill']}: beta {DEFAULT_TRUESKILL.beta:.4f}, tau "
        f"{DEFAULT_TRUESKILL.tau:.4f}, start {START_MU:g}",
    ]


def _recovery(results: Results) -> list[str]:
    recovery = results.recovery
    sizes = results.sizes.behavior
    most = recovery.max_matches
    checkpoints = sorted({most, *(m for m in _RECOVERY_CHECKPOINTS if m < most)})
    rows = {(row.n_players, row.system, row.matches): row for row in recovery.rows}
    bars = {(bar.n_players, bar.system, bar.bar): bar.matches for bar in recovery.bars}
    curves = [
        (size, system, [rows[size, system, matches] for matches in checkpoints])
        for size in sizes.pool_sizes
        for system in SYSTEMS
    ]
    header = ["Pool", "System", *(f"{matches} matches" for matches in checkpoints)]

    def bar_cell(size: int, system: str, bar: float) -> str:
        matches = bars[size, system, bar]
        return f"not reached by {most}" if matches is None else str(matches)

    return [
        "### Ranking recovery",
        f"Pools of {', '.join(map(str, sizes.pool_sizes))} players with fixed true skill "
        f"(normal, mean {SKILL_MEAN}, SD {SKILL_SD}, clipped to {_SKILLS}) play "
        f"{sizes.recovery_nights} weekly nights of {BEHAVIOR_ROUNDS} rounds, everyone in every "
        f"round with new random partners, so every player has {BEHAVIOR_ROUNDS}k matches after "
        "night k. After each night, each system's ratings of every player are compared with "
        "true skill by Spearman and Kendall tau-b. Cells are the median across "
        f"{results.replicates} leagues, with the 10th and 90th percentiles in brackets.",
        "Spearman with true skill, by matches per player:",
        table(
            header,
            [
                [str(size), SYSTEMS[system], *(_band(row.spearman, 2) for row in curve)]
                for size, system, curve in curves
            ],
        ),
        "Kendall tau-b with true skill, by matches per player:",
        table(
            header,
            [
                [str(size), SYSTEMS[system], *(_band(row.kendall, 2) for row in curve)]
                for size, system, curve in curves
            ],
        ),
        "Matches per player at which the median Spearman first reaches each bar:",
        table(
            ["Pool", "System", *(f"Spearman {bar:g}" for bar in RECOVERY_BARS)],
            [
                [str(size), SYSTEMS[system], *(bar_cell(size, system, b) for b in RECOVERY_BARS)]
                for size, system, _ in curves
            ],
        ),
        "Ratings read: the engine's doubles rating, the Elo rating, the Glicko-2 display "
        "rating with the current period's games applied, and TrueSkill mu. Every checkpoint is "
        "in `ranking-recovery.csv`; the median Spearman curves are in `ranking-recovery.png`.",
    ]


def _convergence(results: Results) -> list[str]:
    convergence = results.convergence
    levels = convergence.levels
    sizes = results.sizes.behavior
    total = convergence.newcomer_matches
    judged = total - convergence.settle_window
    start = DEFAULTS.cfg.default_rating
    nearest = CONVERGENCE_TOLERANCES[0]

    header = ["Newcomer", "True skill", "Settled minus true"]
    for tolerance in CONVERGENCE_TOLERANCES:
        header += [f"Matches to within {tolerance:g}", f"Never within {tolerance:g}"]
    rows = []
    for level in levels:
        cells = [level.level, f"{level.true_skill:g}", _signed(level.settled_minus_true)]
        for within in level.within:
            cells += [_band(within.matches, 1), f"{within.never} of {results.replicates}"]
        rows.append(cells)

    changes = "; ".join(f"{level.level} {_signed(level.late_change)}" for level in levels)
    reliabilities = ", ".join(f"{level.end_reliability:.1f} ({level.level})" for level in levels)
    distances = ", ".join(f"{level.end_minus_true.median:+.3f} ({level.level})" for level in levels)
    end = (
        f"Median reliability at match {total} is {reliabilities}; the median distance from "
        f"true skill at match {total} (rating minus true skill) is {distances}."
    )
    misleading = [
        level.level
        for level in levels
        if level.end_reliability >= 90 and abs(level.end_minus_true.median) >= 0.25
    ]
    if misleading:
        end += (
            " Reliability is at least 90 while the median rating is still 0.25 or more from "
            f"true skill for: {', '.join(misleading)}; high reliability there does not mean "
            "the rating has reached true skill."
        )
    started_there = [
        f"For {level.level}, matches to within {nearest:g} is 1 because its median settled "
        f"value ({level.settled.median:.3f}) is within {nearest:g} of the starting rating "
        f"{start:g}: this reflects where it started, not fast convergence."
        for level in levels
        if level.within[0].matches is not None
        and level.within[0].matches.median == 1
        and abs(level.settled.median - start) <= nearest
    ]
    newcomers = ", ".join(f"{skill:g} ({level})" for level, skill in NEWCOMERS.items())
    return [
        "### Convergence",
        f"An established pool of {ESTABLISHED_PLAYERS} players plays "
        f"{sizes.established_nights} nights of {BEHAVIOR_ROUNDS} rounds on "
        f"{ESTABLISHED_PLAYERS // 4} courts (one random player sits out each round). Then "
        f"three newcomers join with true skill {newcomers} and all "
        f"{ESTABLISHED_PLAYERS + len(NEWCOMERS)} players play {sizes.newcomer_nights} nights "
        f"with everyone in every round, so each newcomer plays {total} matches. A newcomer's "
        f"settled value is the mean of their engine rating over matches {judged + 1} to "
        f"{total}; matches to within t is the smallest n with every rating from match n "
        f"through match {judged} within t of it. Medians across {results.replicates} "
        "replicates, 10th and 90th percentiles in brackets; replicates that never stay within "
        "t are counted, not included in the median.",
        table(header, rows),
        "Median engine reliability (0 to 100) after match n:",
        table(
            ["Newcomer", *(f"Match {match}" for match, _ in levels[0].reliability)],
            [
                [level.level, *(f"{median:.1f}" for _, median in level.reliability)]
                for level in levels
            ],
        ),
        f"Median rating change from match {judged} to match {total} (from the last judged "
        f"match to the end of the {judged + 1} to {total} reference window, so a nonzero change "
        f"means the rating is still moving while the settled value is taken): {changes}.",
        end,
        *started_there,
        f"Every player starts at `Config().default_rating` ({start:g}) while the pool's true "
        f"mean is {SKILL_MEAN:g}, so the established pool's ratings sit below true skill as a "
        "whole (see Drift); read settled minus true against that pool-wide gap. Reliability is "
        "read after each of the newcomer's matches, with `as_of` the match date. Per level and "
        "match number, `convergence.csv` holds the median rating, its 10th and 90th "
        "percentiles and the median reliability; `convergence.png` plots them against matches "
        "played.",
    ]


def _drift(results: Results) -> list[str]:
    drift = results.drift
    last = drift.weekly[-1]
    week = f"at week {drift.weeks}"
    old = f"of players with {ESTABLISHED_MATCHES}+ matches {week}"
    direction = (
        f"Direction: **{drift.direction}** (inflation above +{DRIFT_THRESHOLD:g} per year, "
        f"deflation below -{DRIFT_THRESHOLD:g}, judged on the median slope)."
    )
    if drift.slope.p10 < 0 < drift.slope.p90:
        direction += (
            " The 10th to 90th percentile range of the slope spans zero, so the direction is "
            "not consistent across replicates."
        )
    return [
        "### Drift",
        f"{DRIFT_PLAYERS} active players play {drift.weeks} weekly nights of {DRIFT_ROUNDS} "
        f"rounds on {DRIFT_PLAYERS // 4} courts. After each night every active player leaves "
        f"with probability {DRIFT_LEAVE:g} and is replaced at once by a new player with a "
        "fresh true skill from the same distribution, so the pool stays at "
        f"{DRIFT_PLAYERS} and its true distribution is fixed. The gap is the mean engine "
        "rating minus the mean true skill over the active players after each night (before "
        "that night's leavers are replaced); inflation is the least-squares slope of the gap "
        f"against week, per year. Medians across {results.replicates} replicates, 10th and "
        "90th percentiles in brackets.",
        table(
            ["Measure", "Median [10th, 90th]"],
            [
                ["Gap trend (rating points per year)", _signed(drift.slope)],
                *([f"Gap at week {number}", _signed(gap)] for number, gap in drift.gaps),
                [f"Mean rating {old}", _band(last.established_mean)],
                [f"Gap {old} (over their own true skill)", _signed(last.established_gap)],
                [f"Mean true skill of the active pool {week}", _band(drift.true_mean)],
                [f"Rating SD {week}", _band(drift.rating_sd_end)],
                [f"True-skill SD {week}", _band(drift.true_sd_end)],
            ],
        ),
        f"{direction} Newcomers start at `Config().default_rating` "
        f"({DEFAULTS.cfg.default_rating:g}) while the true mean is {SKILL_MEAN:g}, so every "
        "replacement enters below the pool's true mean until their rating moves. Per week, "
        "`drift.csv` holds the median and percentiles of the mean rating, the rating SD, the "
        f"gap, and the mean rating and gap over players with {ESTABLISHED_MATCHES}+ matches; "
        "`drift.png` plots the gap and the SD.",
    ]


def _isolation(results: Results) -> list[str]:
    isolation = results.isolation
    mean_a, mean_b = ISOLATION_MEANS
    never = f"not within {isolation.nights} nights"
    rows = []
    for rate in isolation.rates:
        nights, matches = (
            never if value is None else f"{value:g}"
            for value in (rate.nights_to_within, rate.cross_matches_to_within)
        )
        rows.append(
            [
                str(rate.cross),
                _signed(rate.offset_end),
                nights,
                matches if rate.cross else "n/a (no cross matches)",
                f"{rate.never} of {results.replicates}",
                _band(rate.spearman_end),
            ]
        )
    return [
        "### Pool isolation",
        f"Pool A ({ISOLATION_POOL} players, true skill mean {mean_a:g}) and pool B "
        f"({ISOLATION_POOL}, mean {mean_b:g}), both SD {ISOLATION_SD:g}, play "
        f"{isolation.nights} nights of {ISOLATION_ROUNDS} rounds on their own "
        f"{ISOLATION_POOL // 4} courts with no cross-pool match (phase 1). Phase 2 is "
        f"{isolation.nights} more nights with c cross-pool matches a night (two random A "
        "players against two random B players, the k-th in round k mod 3); each pool's other "
        "players fill as many in-pool courts as they can, and the two left over in each pool "
        "when a round has an odd number of cross matches sit out. Every rate replays the same "
        "phase-1 matches. The offset is (mean engine rating of B minus A) minus (mean true "
        "skill of B minus A), so 0 is the true gap. Medians across "
        f"{results.replicates} replicates, 10th and 90th percentiles in brackets.",
        f"End of phase 1: offset {_signed(isolation.offset_phase1)}, Spearman with true skill "
        f"over all {2 * ISOLATION_POOL} players {_band(isolation.spearman_phase1)}. The true B "
        f"minus A gap is {_band(isolation.true_offset)}.",
        table(
            [
                "Cross matches per night",
                "Offset after phase 2",
                f"Phase-2 nights until within {ISOLATION_TOLERANCE:g} (median)",
                f"Cross matches until within {ISOLATION_TOLERANCE:g} (median)",
                "Never within",
                "Spearman after phase 2",
            ],
            rows,
        ),
        "Nights until within is the first phase-2 night from which the offset stays within "
        f"{ISOLATION_TOLERANCE:g} for the rest of phase 2 (0 when it already does at the end "
        "of phase 1); cross matches until within is the cumulative cross-pool matches by that "
        "night, not applicable at a rate of 0. Medians are over the replicates that got "
        "within; the others are counted under never within. Per rate and night, "
        "`isolation.csv` holds the median offset and its percentiles; `isolation.png` plots "
        "it.",
    ]


def _settings(cfg: Config) -> str:
    return (
        f"parameter fingerprint {cfg.parameter_fingerprint()}, side-out scale "
        f"{side_out_scale(cfg):g}, k_min {cfg.k_min:g}, k_max {cfg.k_max:g}, side-out win "
        f"calibration {cfg.win_calibration_by_scoring[ScoringType.SIDE_OUT]:g}"
    )


def _gaming_introduction(results: Results) -> list[str]:
    speed = to_truth_units(V1.cfg.k_max, V1.cfg) / DEFAULTS.cfg.k_max
    return [
        "## Doubles and gaming",
        "Doubles-specific and gaming scenarios on the same kind of simulated leagues. Every "
        "scenario runs under two configs, side by side:",
        f'- `v1`: the published parameter set, from `Config.published("v1")`; '
        f"{_settings(V1.cfg)}.\n"
        f"- `Config()`: the engine defaults; {_settings(DEFAULTS.cfg)}.",
        "Units. True skill is on the `Config()` unit: each rally goes to team A with "
        f"`expected_point_share(team A skill, team B skill, {TRUTH_SCALE:g})`. Under `v1` the "
        f"side-out scale is {side_out_scale(V1.cfg):.1f}, so a `v1` rating gap is "
        f"{TRUTH_SCALE:g} times smaller for the same expected share. Every rating quantity "
        f"below is converted to truth units (a `v1` difference times {TRUTH_SCALE:g}); divide "
        f"by {TRUTH_SCALE:g} for `v1` units. `v1`'s K is {speed:.1f} times `Config()`'s in "
        "truth units, so it moves faster and noisier. A player's error is relative: (their "
        "rating minus the pool's mean rating, in truth units) minus (their true skill minus "
        "the pool's mean true skill), with the pool every simulated player in that league. "
        "Positive means rated too high.",
        "Truth models. **Mean**: a team's true skill is the mean of its players' (as in the "
        "system-behavior sections above and as the engine assumes). **Weaker-weighted**: it is "
        "(2 * weaker + stronger) / 3, so the weaker player counts twice; it shows what the "
        "engine's mean-rating assumption gets wrong if real teams play that way. Both are our "
        "choices, not measured.",
        f"Every number is from {_tag(results)}: the median across replicates with the 10th and "
        "90th percentiles in brackets unless said otherwise. Each scenario draws from "
        '`random.Random(f"{seed}-{scenario}-{replicate}")`; a replicate\'s matches never '
        "depend on ratings, so the same matches go to both configs. The variants of a scenario "
        "(carry fractions, truth models, sandbagging modes, farming and control) share the "
        "replicate's skills and start their schedule and game generators from the same state, "
        "but their matches diverge once the variants draw differently. Nothing was tuned on "
        "these results.",
    ]


def _carrying(results: Results) -> list[str]:
    carrying = results.carrying
    background = results.sizes.gaming.carry_background
    weak, strong = CARRY_SKILLS
    fixed = FIXED_SKILLS[0]
    return [
        "### Carrying",
        f"A league of {background + 2}: {background} background players (true skill normal, "
        f"mean {SKILL_MEAN}, SD {SKILL_SD}, clipped to {_SKILLS}) plus W (true {weak:g}) and S "
        f"(true {strong:g}). {carrying.nights} weekly nights of {GAMING_ROUNDS} rounds on "
        f"{(background + 2) // 4} courts, everyone every round "
        f"({carrying.nights * GAMING_ROUNDS} matches each). In each round, with probability f "
        "(one draw per round), W and S are partners against two random background players; "
        "otherwise the round is a random shuffle. The carrying effect is a player's error "
        "minus their error at f = 0 in the same replicate. Errors and W's reliability are at "
        f"the end ({_tag(results)}).",
        table(
            [
                "Config",
                "Truth model",
                "f",
                "W error",
                "S error",
                "W carrying effect",
                "S carrying effect",
                "W reliability",
            ],
            [
                [
                    row.config,
                    row.model,
                    f"{row.fraction:g}",
                    _signed(row.w_error),
                    _signed(row.s_error),
                    _signed(row.w_effect),
                    _signed(row.s_effect),
                    _band(row.w_reliability, 1),
                ]
                for row in carrying.rows
            ],
        ),
        "At f = 1 W and S always share a team, start at the same rating with the same RD and "
        "so receive identical updates: the engine gives them the same rating, the mean of "
        "their true skills in effect, and their errors differ by exactly the true gap of "
        f"{strong - weak:g}.",
        f"Fixed equal pair: P and Q, both true {fixed:g}, are always partners against two "
        f"random background players, with the same {background} background players "
        f"({_tag(results)}). Under the mean truth model P + Q and W + S both have team skill "
        f"{fixed:g}, and the pair run uses the same schedule and game seeds as f = 1, so its "
        "matches are those of the f = 1 carrying run: P's error is W's error minus "
        f"{fixed - weak:g}, not independent evidence. The weaker-weighted row, where the two "
        "teams' true skills differ, is the informative one.",
        table(
            ["Config", "Truth model", "P error", "Q error", "Pair mean error"],
            [
                [
                    row.config,
                    row.model,
                    _signed(row.p_error),
                    _signed(row.q_error),
                    _signed(row.pair_error),
                ]
                for row in carrying.pairs
            ],
        ),
        "Per config, truth model, f and night, `carrying.csv` holds the median and percentiles "
        "of W's and S's error; `carrying.png` plots the medians under the mean truth model.",
    ]


def _partner_gap_filter(results: Results) -> list[str]:
    gap = PARTNER_GAP_FILTER
    return [
        "### Partner-gap filter",
        f"`max_doubles_partner_gap` set to {gap:g} in truth units "
        f"({from_truth_units(gap, V1.cfg):.3f} in `v1` units, {gap:g} in `Config()` units), "
        "rerun on the carrying league at f = 1 under the mean truth model. The engine rejects "
        "a match (`RejectionReason.DOUBLES_PARTNER_GAP`) when either team's partners' ratings "
        f"before it differ by more than the cap ({_tag(results)}).",
        table(
            ["Config", "Matches rejected", "W error with the filter", "W error without"],
            [
                [
                    row.config,
                    _percent(row.rejected),
                    _signed(row.w_error),
                    _signed(row.w_error_without),
                ]
                for row in results.carrying.filtered
            ],
        ),
        "The filter reads ratings, not true skill. W and S always hold the same rating, so "
        "their partnership is never rejected; only background pairs whose ratings have spread "
        "apart are. The filter's effect on the lopsided league is in the next subsection.",
    ]


def _lopsided(results: Results) -> list[str]:
    lopsided = results.lopsided
    players = results.sizes.gaming.lopsided_players
    mean, weaker = lopsided.analytic
    return [
        "### Lopsided against balanced teams",
        "Analytic check, no simulation: 4.5 + 2.5 against 3.5 + 3.5. Given correct ratings the "
        f"engine predicts the lopsided team {mean.engine_share:.3f} of the points. Its true "
        f"share is {mean.true_share:.3f} under the mean truth model and "
        f"{weaker.true_share:.3f} under the weaker-weighted one "
        f"(`expected_point_share(19/6, 3.5, {TRUTH_SCALE:g})`).",
        f"Simulation: a league of {players} (true skill normal, mean {LOPSIDED_MEAN:g}, SD "
        f"{LOPSIDED_SD:g}, clipped), {lopsided.nights} nights of {GAMING_ROUNDS} rounds on "
        f"{players // 4} courts, new random partners every round. For every match after night "
        f"{lopsided.burn_in}, team L is the team with the larger true partner gap (team A on a "
        "tie). The residual is L's actual point share minus the engine's expected share from "
        "the live ratings just before the match. Matches are binned by L's true partner gap "
        "minus the other team's, in truth units. Matches is the count summed over replicates; "
        "the residual is the median across replicates of each replicate's mean residual in the "
        f"bin. With the filter, `max_doubles_partner_gap` is {PARTNER_GAP_FILTER:g} truth unit "
        f"and only matches the engine counts enter ({_tag(results)}).",
        table(
            ["Config", "Truth model", "Filter", "Gap difference", "Matches", "Residual for L"],
            [
                [
                    row.config,
                    row.model,
                    "on" if row.filtered else "off",
                    bin_label(row.bin),
                    str(row.matches),
                    _signed(row.residual, 4),
                ]
                for row in lopsided.rows
            ],
        ),
        f"Share of all matches the filter rejects in this league ({_tag(results)}):",
        table(
            ["Config", "Truth model", "Matches rejected"],
            [[row.config, row.model, _percent(row.rejected)] for row in lopsided.filtered],
        ),
        "Per config, truth model, filter and bin, `lopsided.csv` holds the same numbers; "
        "`lopsided.png` plots the median residual without the filter.",
    ]


def _sandbagging(results: Results) -> list[str]:
    sandbagging = results.sandbagging
    after = sandbagging.after_matches
    background = results.sizes.gaming.sandbag_background
    courts, sitting = divmod(background + 1, 4)
    who = (
        f"X every round and {sitting} other player(s) sitting out each round"
        if sitting
        else "everyone every round"
    )

    def recovery(within: WithinSummary) -> str:
        never = f"not within {after}"
        if within.matches is None:
            return f"{never} ({within.never} of {results.replicates})"
        cell = _band(within.matches, 1)
        return (
            f"{cell}; {never} in {within.never} of {results.replicates}" if within.never else cell
        )

    return [
        "### Sandbagging",
        f"A league of {background + 1}: {background} background players plus X (true "
        f"{SANDBAGGER_SKILL:g}), {who} on {courts} courts. X plays "
        f"{sandbagging.established_matches} honest matches, then tanks "
        f"{sandbagging.tank_matches} matches, then plays {after} honest matches. **Soft**: "
        f"while tanking X plays at true skill minus {SOFT_TANK:g}. **Hard**: X's team loses "
        "every tanked game 0-11. Mean truth model. Before is X's error after the honest "
        "matches; the drop is before minus the lowest error reached; recovery is the number of "
        "matches after the tank until X's error is back within 0.25 (and 0.1) of before and "
        f"stays there to the end, over the replicates that recover ({_tag(results)}).",
        table(
            [
                "Config",
                "Mode",
                "Error before",
                "Lowest error",
                "Drop",
                "Drop per tanked match",
                "Matches to within 0.25",
                "Matches to within 0.1",
                "Error at end",
            ],
            [
                [
                    row.config,
                    row.mode,
                    _signed(row.before),
                    _signed(row.lowest),
                    _band(row.drop),
                    _band(row.drop_per_match, 4),
                    *map(recovery, row.within),
                    _signed(row.end),
                ]
                for row in sandbagging.rows
            ],
        ),
        'The engine does not expose K; it follows from RD (engine `docs/model.md`, "K"). X\'s '
        f"RD (the stored value, config units) and reliability ({_tag(results)}):",
        table(
            [
                "Config",
                "Mode",
                "RD before",
                "RD after the tank",
                "RD at end",
                "Reliability before",
                "Reliability at end",
            ],
            [
                [
                    row.config,
                    row.mode,
                    _band(row.rd_before, 4),
                    _band(row.rd_after_tank, 4),
                    _band(row.rd_end, 4),
                    _band(row.reliability_before, 1),
                    _band(row.reliability_end, 1),
                ]
                for row in sandbagging.rows
            ],
        ),
        "Per config, mode and X's match number, `sandbagging.csv` holds the median and "
        "percentiles of X's error; `sandbagging.png` plots the medians with the tank shaded.",
    ]


def _farming(results: Results) -> list[str]:
    farming = results.farming
    sizes = results.sizes.gaming
    return [
        "### Farming",
        f"A league of {sizes.farm_background} background players (true skill normal, mean "
        f"{SKILL_MEAN}, SD {SKILL_SD}, clipped) plus F (true {FARMER_SKILL:g}) on "
        f"{(sizes.farm_background + 1) // 4} courts: F plays every round and one other player "
        f"sits out at random. {farming.established} established nights of {GAMING_ROUNDS} "
        f"rounds, then {farming.farming} farming nights in which F's partner and both "
        f"opponents are drawn at random from the {sizes.farm_weak} background players of "
        "lowest true skill (the rest fill the other courts at random). The control replays the "
        "same league with F placed at random throughout. The farming gain is F's error at the "
        f"end of farming minus the control's, per replicate ({_tag(results)}).",
        table(
            ["Config", "Truth model", "F error, farming", "F error, control", "Farming gain"],
            [
                [
                    row.config,
                    row.model,
                    _signed(row.farming),
                    _signed(row.control),
                    _signed(row.gain),
                ]
                for row in farming.rows
            ],
        ),
        "Per config, truth model, arm and night, `farming.csv` holds the median and "
        "percentiles of F's error.",
    ]


def _collusion(results: Results) -> list[str]:
    padding = results.padding
    background = results.sizes.gaming.collusion_background
    target = V1.cfg.diversity_target
    lowest = min(min(row.variety_before.p10, row.variety_after.p10) for row in padding.collusion)
    variety = (
        f"The 10th percentile of T's count, before and after, is {lowest:g} or more in every "
        "row, so T's factor is 1 throughout: the fabricated matches cost T no reliability "
        "through variety."
        if padding.lowest_variety >= target
        else f"T's count falls below the target of {target} in some replicates."
    )
    return [
        "### Fixed-pair padding and closed groups",
        f"Collusion in an established league: {background} background players play "
        f"{padding.collusion_established} nights of {GAMING_ROUNDS} rounds, everyone every "
        f"round. Then {COLLUSION_GROUP} of them chosen at random record N fabricated matches "
        "among themselves, one a round from the next night on: the target T partners each of "
        "the other three in turn and T's team wins every game 11-0. The other "
        f"{background - COLLUSION_GROUP} keep playing honest rounds meanwhile. Each fabricated "
        "match is recorded as a league match, or as a self-reported one confirmed by a player "
        "from each team. T's gain and the others' change are changes in relative error from "
        "just before the collusion to its end; the group sum change is the change of the four "
        "ratings' sum (truth units). Counted is the mean share of fabricated matches the "
        "engine counted. Variety is T's unique partners plus unique opponents in the diversity "
        f"window ({_tag(results)}).",
        table(
            [
                "Config",
                "Recorded as",
                "N",
                "Counted",
                "T's gain",
                "Others' mean change",
                "Group sum change",
                "T reliability before",
                "T reliability after",
                "T variety before",
                "T variety after",
            ],
            [
                [
                    row.config,
                    row.match_type.replace("_", "-"),
                    str(row.fabricated),
                    f"{row.counted_share:.1%}",
                    _signed(row.target_gain),
                    _signed(row.others_change),
                    _signed(row.group_sum_change, 4),
                    _band(row.reliability_before, 1),
                    _band(row.reliability_after, 1),
                    _band(row.variety_before, 0),
                    _band(row.variety_after, 0),
                ]
                for row in padding.collusion
            ],
        ),
        f"The variety factor is `min(1, count / diversity_target)` with a target of {target}. "
        f"{variety}",
    ]


def _closed_groups(results: Results) -> list[str]:
    padding = results.padding
    return [
        f"Closed new group: an established league of {results.sizes.gaming.closed_league} "
        f"(true skill normal, mean {SKILL_MEAN}, SD {SKILL_SD}, clipped) plays "
        f"{padding.closed_established} nights, then {padding.closed_nights} more while a group "
        f"of new players, all true {CLOSED_SKILL:g}, plays only among itself, one court per 4 "
        "members every round, honest play, mean truth model. A group of 4 rotates so each "
        "member partners each other member in turn; a group of 8 is shuffled at random each "
        "round. The offset error is the engine's offset (mean group rating minus mean league "
        "rating, truth units) minus the true offset. Reliability and variety are the members' "
        "medians at the end; established is the share of members "
        "`player_summary(...).established` labels established, over members and replicates. "
        f"The variety factor is `min(1, count / diversity_target)` ({_tag(results)}).",
        table(
            [
                "Config",
                "Group size",
                "Offset error",
                "True offset",
                "Median reliability",
                "Established",
                "Variety count",
                "Variety factor",
            ],
            [
                [
                    row.config,
                    str(row.size),
                    _signed(row.offset_error),
                    _signed(row.true_offset),
                    _band(row.reliability, 1),
                    f"{row.established_share:.1%}",
                    _band(row.variety_count, 0),
                    _band(row.variety_factor, 2),
                ]
                for row in padding.closed
            ],
        ),
        "`padding.csv` holds every measure of both tables in long form.",
    ]


def _columns(*names: str) -> list[str]:
    return [f"{name}_{part}" for name in names for part in ("median", "p10", "p90")]


def _cells(*bands: Band | None) -> list[str]:
    """Three cells for each band, which are empty when there is none."""
    cells = []
    for band in bands:
        if band is None:
            cells += ["", "", ""]
        else:
            cells += [f"{value:.6f}" for value in (band.median, band.p10, band.p90)]
    return cells


def csv_text(header: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return text.getvalue()


def _padding_rows(results: Results) -> list[list[object]]:
    rows: list[list[object]] = []
    for arm in results.padding.collusion:
        start = ["collusion", arm.config, arm.match_type, arm.fabricated]
        rows.append([*start, "counted_share", f"{arm.counted_share:.6f}", "", ""])
        rows += [[*start, name, *_cells(getattr(arm, name))] for name in _COLLUSION_BANDS]
    for group in results.padding.closed:
        start = ["closed-group", group.config, "honest", group.size]
        rows.append([*start, "established_share", f"{group.established_share:.6f}", "", ""])
        rows += [[*start, name, *_cells(getattr(group, name))] for name in _CLOSED_BANDS]
    return rows


def csv_files(results: Results) -> dict[str, str]:
    """The text of every CSV file, by its name in CSV_NAMES."""
    contents = (
        csv_text(
            ["pool_size", "system", "matches_per_player", *_columns("spearman", "kendall")],
            [
                [row.n_players, row.system, row.matches, *_cells(row.spearman, row.kendall)]
                for row in results.recovery.rows
            ],
        ),
        csv_text(
            ["level", "true_skill", "match", *_columns("rating"), "reliability_median"],
            [
                [
                    row.level,
                    NEWCOMERS[row.level],
                    row.match,
                    *_cells(row.rating),
                    f"{row.reliability:.6f}",
                ]
                for row in results.convergence.curve
            ],
        ),
        csv_text(
            [
                "week",
                *_columns("mean_rating", "rating_sd", "gap", "mean_rating_10plus", "gap_10plus"),
            ],
            [
                [
                    week.week,
                    *_cells(
                        week.mean_rating,
                        week.rating_sd,
                        week.gap,
                        week.established_mean,
                        week.established_gap,
                    ),
                ]
                for week in results.drift.weekly
            ],
        ),
        csv_text(
            ["cross_per_night", "night", "phase", *_columns("offset")],
            [
                [
                    row.cross,
                    row.night,
                    1 if row.night <= results.isolation.nights else 2,
                    *_cells(row.offset),
                ]
                for row in results.isolation.curve
            ],
        ),
        csv_text(
            ["config", "model", "carry_fraction", "night", *_columns("w_error", "s_error")],
            [
                [
                    row.config,
                    row.model,
                    f"{row.fraction:g}",
                    row.night,
                    *_cells(row.w_error, row.s_error),
                ]
                for row in results.carrying.curve
            ],
        ),
        csv_text(
            [
                "config",
                "model",
                "partner_gap_filter",
                "gap_difference_bin",
                "matches",
                *_columns("residual"),
            ],
            [
                [
                    row.config,
                    row.model,
                    "on" if row.filtered else "off",
                    bin_label(row.bin),
                    row.matches,
                    *_cells(row.residual),
                ]
                for row in results.lopsided.rows
            ],
        ),
        csv_text(
            ["config", "mode", "x_match", *_columns("error")],
            [
                [row.config, row.mode, row.x_match, *_cells(row.error)]
                for row in results.sandbagging.curve
            ],
        ),
        csv_text(
            ["config", "model", "arm", "night", *_columns("f_error")],
            [
                [row.config, row.model, row.arm, row.night, *_cells(row.error)]
                for row in results.farming.curve
            ],
        ),
        csv_text(
            ["part", "config", "setting", "size", "measure", "median", "p10", "p90"],
            _padding_rows(results),
        ),
    )
    return dict(zip(CSV_NAMES, contents, strict=True))
