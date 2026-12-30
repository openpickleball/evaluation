# SPDX-License-Identifier: AGPL-3.0-or-later
"""The report's section on singles and rally matches (METHOD.md section 11).

None of it is a criterion, and no number is over two groups.
"""

from collections.abc import Sequence

from .cycle_data import MIN_GROUP_MATCHES, MIN_GROUP_PLAYERS, MIN_MATCHES, CycleData
from .cycle_result import CycleResult
from .eligibility import BURN_IN, OTHER_GROUPS, SIDE_OUT_DOUBLES, Group
from .group_results import GroupResult, basis, counts_by_group
from .report_numbers import (
    FEW_DATES,
    METRICS,
    SIGNED_METRICS,
    count,
    metric_table,
    percent,
    two_way,
)
from .report_text import bold, bullets, code, heading, paragraph, table
from .rows import LOCKED, SHARE_METRICS, WIN_METRICS
from .withheld import DEFAULTS

TITLE = "Singles and rally matches"
_WHY_COUNTS_ONLY = {
    "few": "their numbers would give the results of the few that they declined",
    "matches": f"a table on these alone would have fewer than {MIN_GROUP_MATCHES} matches",
    "players": f"these alone have fewer than {MIN_GROUP_PLAYERS} different players",
    "even": "the locked release called nearly all of these alone even, and its numbers on them "
    "would tell how the few others ended",
    "own_even": "they called nearly all of these even, and their numbers would tell how the few "
    "others ended",
    "same_chance": "they gave nearly all of these the same chance as the locked release, and the "
    "numbers of both together would tell how the few others ended",
    "same_share": "they gave nearly all of these the same share of the points as the locked "
    "release, and the numbers of both together would tell how the few others ended",
}


def singles_and_rally(result: CycleResult) -> list[str]:
    """The section. A report without any result has only plain_counts."""
    candidate = (
        ["The candidate is not scored on these matches."]
        if result.data.plan.candidate is not None
        else []
    )
    blocks = [
        heading(2, TITLE),
        paragraph(
            "These results are for information only. They decide nothing: no criterion, no alarm "
            "and no stopping date. No number here is over two groups, because each group is "
            "another kind of game.",
            *candidate,
        ),
        paragraph(
            f"A match is eligible when each of its players has at least {BURN_IN} earlier matches "
            "in singles, or in doubles for a doubles match, under either scoring. A group has "
            f"numbers from {MIN_GROUP_MATCHES} scored matches on, because fewer say almost "
            f"nothing. They also need at least {MIN_GROUP_PLAYERS} different players, because "
            "the results of fewer could point to single players. A group has no numbers either "
            "when the locked release called nearly all of its matches even, which here means a "
            "chance within one millionth of 50%. A call of exactly 50% adds the same to the "
            "accuracy, the Brier score and the log loss, whoever won. One that is only that close "
            "adds nearly the same to the last two. So the numbers could tell how the few others "
            "ended."
        ),
        group_counts(result.data),
    ]
    if text := untested(result):
        blocks.append(paragraph(text))
    shown = [one for one in result.groups if one.table is not None]
    if shown:
        blocks.append(
            paragraph(
                "The rows, the differences and the intervals below are to be read as those of the "
                "baseline tables above. Here too only the engine sees the points of each game. "
                f"{FEW_DATES} Every number is in {code('groups.csv')}, unrounded."
            )
        )
    for one in shown:
        blocks += _group(result, one)
    return blocks


def group_counts(data: CycleData) -> str:
    """The table of the counts of all four groups."""
    return table(
        ("Group", "Matches in the window", "Eligible", "Scored"),
        [
            (_title(one.group), str(one.in_window), str(one.eligible), str(one.scored))
            for one in counts_by_group(data)
        ],
    )


def plain_counts(data: CycleData) -> str:
    """The same counts as a list, for a report without a result, which has no table."""
    return bullets(
        f"{_title(one.group)}: {count(one.in_window, 'match', 'matches')} in the window, of which "
        f"{one.eligible} eligible and {one.scored} predicted by the locked release"
        for one in counts_by_group(data)
        if one.group in OTHER_GROUPS
    )


def untested(result: CycleResult) -> str:
    """Which groups have no result here and why, or nothing when each of them has one."""
    reasons = _without_result(result)
    if not reasons:
        return ""
    said = [
        f"{'It' if place else 'This cycle'} has no result for {one}."
        for place, one in enumerate(reasons)
    ]
    return (
        f"{' '.join(said)} So this report does not test how accurate the predictions are there. "
        "The accuracy on such a group is untested until a cycle has scored at least "
        f"{MIN_GROUP_MATCHES} real matches of it, with at least {MIN_GROUP_PLAYERS} different "
        "players, and its numbers give away no single results."
    )


def _without_result(result: CycleResult) -> list[str]:
    """The groups without a result, those with the same reason together."""
    if result.data.no_result is not None:
        names = _either([group.name for group in OTHER_GROUPS])
        why = (
            f"fewer than {MIN_MATCHES} matches of side-out doubles were scored"
            if result.data.too_few
            else "the locked release called nearly all of the scored side-out doubles even, and "
            "then the report gives no result for any group"
        )
        return [f"{names}, because {why}"]
    lacking = {one.group.name: basis(one).lacking for one in result.data.groups}
    few, alone, even = (
        [name for name, why in lacking.items() if why == reason]
        for reason in ("matches", "players", "even")
    )
    reasons = []
    if few:
        each = "it" if len(few) == 1 else "each"
        reasons.append(
            f"{_either(few)}, because fewer than {MIN_GROUP_MATCHES} matches of {each} were scored"
        )
    if alone:
        its = "its scored matches" if len(alone) == 1 else "the scored matches of each"
        reasons.append(
            f"{_either(alone)}, because fewer than {MIN_GROUP_PLAYERS} different players played "
            f"{its}"
        )
    if even:
        its = "its matches" if len(even) == 1 else "the matches of each"
        reasons.append(
            f"{_either(even)}, because the locked release called nearly all of {its} even, and "
            "its numbers would tell how the few others ended"
        )
    return reasons


def untuned(result: CycleResult) -> str:
    """For which tables the baselines ran at their defaults, or nothing when each was tuned."""
    tables = [(SIDE_OUT_DOUBLES, result.table), *((one.group, one.table) for one in result.groups)]
    names = [
        group.name for group, one in tables if one is not None and not one.tuned["Elo"].fitted.tuned
    ]
    if not names:
        return ""
    return (
        f"The baselines ran at their default settings for {_and(names)}, because the history has "
        "too few of these matches to tune them. A tuned baseline might do better."
    )


def _either(names: Sequence[str]) -> str:
    *most, last = names
    return f"{', '.join(most)} or {last}" if most else last


def _and(names: Sequence[str]) -> str:
    *most, last = names
    return f"{', '.join(most)} and {last}" if most else last


def _title(group: Group) -> str:
    return group.name[0].upper() + group.name[1:]


def _matches(result: CycleResult, one: GroupResult) -> str:
    """How many matches the table has, and what becomes of the engine's defaults."""
    many = len(one.table.common)
    matches = next(each for each in result.data.groups if each.group is one.group)
    scored = matches.scored
    if many < len(scored):
        return (
            f"Matches: {many} of the {len(scored)} scored ones, because the engine's defaults "
            "declined the others."
        )
    why = basis(matches).counts_only
    if why is None:
        return f"Matches: {many}."
    if why == "none":
        return (
            f"Matches: {many}. The engine's defaults predicted none of them, so they have no "
            "numbers."
        )
    predicted = sum(match.match_id in matches.default for match in scored)
    return (
        f"Matches: {many}. The engine's defaults predicted {predicted} of them and have counts "
        f"only, because {_WHY_COUNTS_ONLY[why]}."
    )


def _group(result: CycleResult, one: GroupResult) -> list[str]:
    rows = one.table.rows
    locked, defaults = (
        next(row for row in rows if row.name == name) for name in (LOCKED, DEFAULTS)
    )
    accuracy = locked.metrics["accuracy"]
    a = result.data.cfg.win_calibration_by_scoring[one.group.scoring]
    scoring = one.group.scoring.value.replace("_", "-")
    shares = [*SHARE_METRICS]
    blocks = [
        heading(3, _title(one.group)),
        paragraph(
            f"{_matches(result, one)} The locked release gave its favourite a mean "
            f"chance of {percent(one.favourite_chance)}, and the favourite won "
            f"{percent(accuracy.value)} of these matches. When the chance is clearly the higher "
            "of the two, the predictions are too bold for this group. When it is clearly the lower "
            "one, they are too careful."
        ),
        paragraph(
            f"The predicted chances use the factor a = {a}, which the settings have for "
            f"{scoring} scoring."
        ),
        table(
            ("Row", "Settings", "Note"),
            [(row.name, row.settings or "none", row.note or "none") for row in rows],
        ),
    ]
    for metric in WIN_METRICS:
        blocks += [paragraph(bold(f"{METRICS[metric]}.")), metric_table(rows, metric)]
    return [
        *blocks,
        paragraph(bold("Share of the points.")),
        table(
            ("Row", *(METRICS[name] for name in shares)),
            [
                (
                    row.name,
                    *(two_way(row.metrics[name], signed=name in SIGNED_METRICS) for name in shares),
                )
                for row in (locked, defaults)
            ],
        ),
    ]
