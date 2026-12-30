# SPDX-License-Identifier: AGPL-3.0-or-later
"""The report's section on singles and rally matches (METHOD.md section 11).

None of it is a criterion, and no number is over two groups.
"""

from collections.abc import Sequence

from .cycle_data import MIN_GROUP_MATCHES, MIN_GROUP_PLAYERS, CycleData
from .cycle_result import CycleResult
from .eligibility import BURN_IN, OTHER_GROUPS, Group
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
            "nothing."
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
    """Which groups have no result here, or nothing when each of them has one."""
    tested = {one.group for one in result.groups if one.table is not None}
    names = [group.name for group in OTHER_GROUPS if group not in tested]
    if not names:
        return ""
    return (
        f"This cycle has no result for {_either(names)}, so it does not test how accurate the "
        "predictions are there. The accuracy on such a group is untested until a cycle has scored "
        f"at least {MIN_GROUP_MATCHES} real matches of it."
    )


def _either(names: Sequence[str]) -> str:
    *most, last = names
    return f"{', '.join(most)} or {last}" if most else last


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
