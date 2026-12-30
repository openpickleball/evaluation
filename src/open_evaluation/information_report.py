# SPDX-License-Identifier: AGPL-3.0-or-later
"""The report's calibration, bias, information-only and self-submitted play sections.

METHOD.md sections 5, 11 and 13. None of it is a criterion.
"""

from collections.abc import Iterable, Iterator, Mapping, Sequence

from .break_totals import BreakTotals
from .cycle_figures import DIFFERENCES_SVG, RELIABILITY_SVG
from .cycle_result import CycleResult
from .information import (
    ALL,
    DEFAULTS,
    LOCKED,
    MIN_MATCHES,
    BinTable,
    Declined,
    Measure,
)
from .intervals import Interval
from .play_checks import SubmittingTeam
from .quartiles import MIN_MEMBERS, Quartiles
from .report_numbers import (
    FEW_DATES,
    FEW_MATCHES,
    MATCH_TYPES,
    METRICS,
    NO_MATCHES,
    SIGNED_METRICS,
    by_date,
    interval,
    measure,
    number,
    percent,
    two_way,
)
from .report_text import bullets, code, heading, image, paragraph, table
from .rows import Estimate
from .stability import (
    SETTLE_LAST,
    SETTLE_MIN_MATCHES,
    SETTLE_WITHIN,
    STABLE_MIN_MATCHES,
    Settling,
    Stability,
)

_STATES = {
    "held_duplicate": "Held as a possible duplicate",
    "pending": "Pending",
    "disputed": "Disputed",
    "duplicate_voided": "Voided as a duplicate",
    "dispute_expired": "Voided because a dispute expired",
    "moderator_voided": "Voided by a moderator",
    "organizer_voided": "Voided by an organizer or partner app",
    "voided_other": "Voided for another cause",
}


def calibration(result: CycleResult) -> list[str]:
    chances, shares, *baselines = result.information.reliability
    blocks = [
        heading(2, "Calibration"),
        paragraph(
            "When the engine gives a team a 70% chance, that team should win about 70 times in "
            "100. Each table below puts the matches into bins by the predicted value and "
            "compares the mean prediction with what happened. Everything is seen from team A, "
            "the team that is listed first. The intervals resample the match dates, and they are "
            "too narrow, because players recur across dates. A bin with few matches says little. "
            f"{FEW_DATES}"
        ),
        image(_reliability_alt(chances), RELIABILITY_SVG),
        heading(3, "Win probability of the locked release"),
        _bin_table(chances, "share won"),
        heading(3, "Point share of the locked release"),
        paragraph("The same for the share of all the points of a match."),
        _bin_table(shares, "share of the points"),
    ]
    for one in baselines:
        blocks += [heading(3, f"Win probability of {one.side}"), _bin_table(one, "share won")]
    blocks += [
        heading(3, "All rows at a glance"),
        paragraph(
            "This figure shows the Brier score differences of the baseline table"
            f"{', with their two-way intervals' if _known_differences(result) else ''}."
        ),
        image(_differences_alt(result), DIFFERENCES_SVG),
    ]
    return blocks


def _bin_table(found: BinTable, observed: str) -> str:
    if not found.bins:
        return paragraph("There is no match to show.")
    return table(
        ("Predicted", "Matches", "Mean predicted", f"Observed {observed}", "Date interval"),
        [
            (
                f"{row.bin.lower:.1f} to {row.bin.lower + 0.1:.1f}",
                str(row.bin.count),
                number(row.bin.predicted),
                number(row.bin.observed),
                interval(row.interval),
            )
            for row in found.bins
        ],
    )


def _reliability_alt(found: BinTable) -> str:
    start = "Reliability of the locked release's win probabilities"
    if not found.bins:
        return f"{start}: an empty plot, because no match was scored."
    known = [(row.bin.predicted, row.interval) for row in found.bins if row.interval is not None]
    held = sum(one.low <= predicted <= one.high for predicted, one in known)
    return (
        f"{start}: predicted chance against the observed share of wins, with the matches of each "
        "bin and a dashed diagonal where both are equal. "
        f"Bins with matches: {len(found.bins)}. Bins with an interval: {len(known)}. Intervals "
        f"that reach the mean predicted chance: {held}."
    )


def _known_differences(result: CycleResult) -> list[Interval]:
    """The intervals that the figure of the differences has."""
    found = [row.differences["brier"] for row in result.table.rows if row.differences]
    return [one.two_way for one in found if one.two_way is not None]


def _differences_alt(result: CycleResult) -> str:
    start = "Paired Brier score difference of each row against the locked release"
    known = _known_differences(result)
    if not known:
        return f"{start}. There is no interval for any row."
    better = sum(one.low > 0 for one in known)
    worse = sum(one.high < 0 for one in known)
    return (
        f"{start}, with two-way intervals around a line at zero. The locked release did better, "
        f"with the whole interval above zero, against {better} of {len(known)} rows, and worse, "
        f"with the whole interval below zero, against {worse}."
    )


def bias(result: CycleResult) -> list[str]:
    locked, defaults = (
        next(row for row in result.table.rows if row.name == name).metrics["favourite_bias"]
        for name in (LOCKED, DEFAULTS)
    )
    exact = next(one for one in result.information.measures if one.table == "exact_share")
    rows = (
        ("Locked release, against its expected share", locked),
        ("Locked release, against the exact share", exact.estimate),
        ("Engine defaults, against their expected share", defaults),
    )
    return [
        heading(2, "Favourite-side bias"),
        paragraph(
            "This is the share of the points that the predicted favourite won, minus the share "
            "that was predicted. Below zero, favourites did worse than predicted and the "
            "engine was overconfident. Above zero, it was underconfident. "
            f"{FEW_DATES}"
        ),
        _estimates("Prediction", rows),
        *([paragraph(why)] if (why := _why_no_bias(result, defaults)) else []),
        paragraph(
            "The second row is a diagnostic. It takes the expected share as the chance to win "
            "each point and works out the exact share that the rules of the game then lead to, "
            "because a game stops when a team has won it."
        ),
    ]


_LIVE_WITHHELD = (
    "Withheld means that the live and the frozen chances differ in only a few matches of a group, "
    "or that the total less the other groups would give the result of a small group or of such a "
    "few matches. It can also mean that these numbers, together with the other Brier scores of "
    "this report, would give the results of a few matches. The live score less this difference is "
    "the frozen one, and a frozen chance for four new players is exactly even."
)


def _why_no_bias(result: CycleResult, defaults: Estimate) -> str:
    """Why the table has no bias of the engine's defaults, or nothing when it has one."""
    # A system that predicted none of the matches has no value either, and nothing is withheld.
    if defaults.value is not None:
        return ""
    row = next(row for row in result.table.rows if row.name == DEFAULTS)
    if row.metrics["brier"].value is None:
        return "The engine's defaults have counts only here, as in the tables of the baselines."
    comparison = result.comparison
    candidate = comparison is not None and comparison.candidate["accuracy"].value is not None
    beside = "the locked release" + (" and of the candidate" if candidate else "")
    return (
        f"The bias of the engine's defaults is withheld, because beside that of {beside} it "
        "would tell how a few matches ended."
    )


def _estimates(first: str, rows: Iterable[tuple[str, Estimate]]) -> str:
    return table(
        (first, "Matches", "Bias, two-way interval", "Date interval"),
        [
            (name, str(one.matches), two_way(one, signed=True), by_date(one, signed=True))
            for name, one in rows
        ],
    )


def information_only(result: CycleResult) -> list[str]:
    found = result.information
    live = _of(result, "live_frozen")
    blocks = [
        heading(2, "For information only"),
        paragraph(
            "None of these results decides anything. The method fixed the list before the cycle, "
            "so that nothing here was chosen after the fact. The intervals are the conservative "
            f"two-way ones. The date intervals are in `information.csv`. {FEW_DATES}"
        ),
        paragraph(
            f"A group with 1 to {MIN_MEMBERS - 1} matches shows its count and no result, because "
            "the score of one match can point to that match. Where a table says that a "
            "result is withheld, it is left out so that a smaller group cannot be worked out from "
            "it, or a few matches in which the predictions stand out."
        ),
        heading(3, "By match type"),
        paragraph("The locked release on the scored matches."),
        _by_group(
            _of(result, "match_type"),
            "Match type",
            ("brier", "log_loss", "accuracy", "favourite_bias"),
            MATCH_TYPES,
        ),
        heading(3, "By experience"),
        paragraph(
            "These are the side-out doubles of the window with no minimum of earlier matches, by "
            "the fewest earlier matches among the four players."
        ),
        *_experience(result),
        heading(3, "Live against frozen on tournament days"),
        paragraph(
            "Live ratings learn from each match of a day. Frozen ratings stay as they were on "
            "the day before. The table gives the Brier score of live minus frozen, so a positive "
            "number means that learning within the day predicted worse. The tournament matches of "
            f"side-out doubles are from {found.tournament_days} "
            f"{'date' if found.tournament_days == 1 else 'dates'}."
        ),
        _by_group(
            live,
            "Fewest earlier matches",
            ("brier",),
            {ALL: "All tournament matches"},
            signed=True,
        ),
        *([paragraph(_LIVE_WITHHELD)] if any(one.withheld for one in live) else []),
        heading(3, "By month"),
        paragraph(
            "The locked release on the scored matches. Months before the window are left out. "
            "An earlier cycle's report can have them too, and the two together could give away "
            "the results of a few matches."
        ),
        _by_group(_of(result, "month"), "Month", ("brier", "accuracy"), {})
        if result.data.scored
        else paragraph("There is no scored match."),
        *_longest_break(result),
    ]
    no_burn_in = _of(result, "no_burn_in")
    if no_burn_in:
        blocks += [
            heading(3, "The candidate with no minimum of earlier matches"),
            paragraph(
                "The comparison of the candidate on every match of side-out doubles in the "
                "window that both predicted, also of players with fewer than 5 earlier matches. A "
                "positive difference favours the candidate."
            ),
            _sides(no_burn_in, ("brier", "log_loss"), signed="Locked release minus candidate"),
        ]
    if no_burn_in and found.no_burn_in_declined is not None:
        blocks.append(_declined(found.no_burn_in_declined))
    return [*blocks, *_settling(found.settling), *_stability(found.stability)]


def _longest_break(result: CycleResult) -> list[str]:
    found = _of(result, "break")
    blocks = [
        heading(3, "By longest break"),
        paragraph(
            "The locked release on the scored matches, by the longest break among the four players "
            "of a match. A player's break is the number of days since the player's last earlier "
            "match in the rating format of the match. A second match on the same day has a break "
            "of 0 days. For both numbers, lower is better."
        ),
        _by_group(found, "Longest break, in days", ("share_mae", "brier"), {}),
    ]
    if any(one.withheld for one in found):
        blocks.append(
            paragraph(
                f"Withheld means that the group has {MIN_MATCHES} matches or more. Its result, "
                "together with other numbers of this report, would give those of fewer than "
                f"{MIN_MATCHES} matches."
            )
        )
    blocks.append(
        paragraph(
            "Only players who came back are seen, and they may differ from those who did not. So "
            "the table does not show how accurate the rating of a player who is still away is."
        )
    )
    return [*blocks, *_running_totals(result)]


def _running_totals(result: CycleResult) -> list[str]:
    """The same groups over all cycles, or why this report does not have them."""
    if result.is_deviation:
        return [
            paragraph(
                "The running totals of these groups over all cycles are only in the official "
                "report of a cycle, and never in that of a deviation."
            )
        ]
    found, without = result.break_totals, "This report has no running totals over all cycles, "
    if found is None:
        return [paragraph(f"{without}because they could not be worked out.")]
    if reasons := _why_none(found):
        return [paragraph(f"{without}because {', and because '.join(reasons)}.")]
    return [
        paragraph(
            "The next table has the same groups over all cycles that have an official result so "
            "far, also one with a higher number that was scored first. Each match counts as the "
            "release that its cycle locked predicted it, and nothing was predicted again. A "
            "deviation, a cycle that was declared ended and a cycle with fewer than "
            f"{MIN_MATCHES} scored matches add nothing. Neither does a cycle whose locked release "
            "called nearly all of its scored matches even."
        ),
        _totals_table(found),
        paragraph("These cycles are in the totals, each with the release that it locked:"),
        bullets(
            f"Cycle {one.cycle}: engine {code(one.engine_version)} with the settings "
            f"{code(one.parameter_set)}"
            for one in found.cycles
        ),
        paragraph(
            "When the cycles locked different releases, a total mixes them. The totals have no "
            "interval, because that would need the matches of the other cycles."
        ),
        paragraph(
            "A group that its cycle's report shows joins the total at once, or with the next "
            "totals when that report has none. All other matches wait. Those of a group join "
            f"together once they are at least {MIN_MATCHES} and their "
            "sum, together with the other numbers of the cycles' official reports, gives no "
            f"results of fewer than {MIN_MATCHES} matches. Matches that have joined stay in every "
            "later total."
        ),
    ]


def _why_none(found: BreakTotals) -> list[str]:
    """The reasons why there are no totals, each with its cycles."""
    reasons = [
        (found.unread, "the private {record} of {cycles} {be} missing or damaged"),
        (
            found.disagreeing,
            "the private {record} of {cycles} {do} not fit with the others on which matches joined",
        ),
        (found.unpublished, "{cycles} {have} a finished run whose result is not published yet"),
    ]
    one = {"record": "record", "be": "is", "do": "does", "have": "has"}
    more = {"record": "records", "be": "are", "do": "do", "have": "have"}
    return [
        text.format(cycles=_named(cycles), **(one if len(cycles) == 1 else more))
        for cycles, text in reasons
        if cycles
    ]


def _named(cycles: Sequence[int]) -> str:
    if len(cycles) == 1:
        return f"cycle {cycles[0]}"
    *most, last = map(str, cycles)
    return f"cycles {', '.join(most)} and {last}"


def _totals_table(found: BreakTotals) -> str:
    return table(
        (
            *("Longest break, in days", "Matches in the total"),
            *(METRICS[name] for name in ("share_mae", "brier")),
            "Matches that wait",
        ),
        [
            (
                one.name,
                str(one.matches),
                *(
                    NO_MATCHES if mean is None else number(mean)
                    for mean in (one.share_mae, one.brier)
                ),
                str(one.waiting),
            )
            for one in found.groups
        ],
    )


def _declined(found: Declined) -> str:
    return bullets(
        (
            "Side-out doubles of the window, with no minimum of earlier matches, that the locked "
            "release "
            f"predicted and that the candidate declined: {found.candidate}",
            "Matches of the same kind that the candidate predicted and the locked release "
            f"declined: {found.locked}",
        )
    )


def _of(result: CycleResult, name: str) -> list[Measure]:
    return [one for one in result.information.measures if one.table == name]


def _lines(found: Iterable[Measure]) -> dict[tuple[str, str], dict[str, Measure]]:
    """The measures of each group and side, in their order."""
    lines: dict[tuple[str, str], dict[str, Measure]] = {}
    for one in found:
        lines.setdefault((one.group, one.side), {})[one.measure] = one
    return lines


def _matches(line: Mapping[str, Measure]) -> str:
    return str(next(iter(line.values())).estimate.matches)


def _by_group(
    found: Iterable[Measure],
    first: str,
    metrics: Sequence[str],
    names: Mapping[str, str],
    *,
    signed: bool = False,
) -> str:
    return table(
        (first, "Matches", *(METRICS[name] for name in metrics)),
        [
            (
                names.get(group, group),
                _matches(line),
                *(measure(line[name], signed=signed or name in SIGNED_METRICS) for name in metrics),
            )
            for (group, _), line in _lines(found).items()
        ],
    )


def _experience(result: CycleResult) -> list[str]:
    lines = _lines(_of(result, "experience"))
    first = ("Fewest earlier matches", "Matches")
    return [
        table(
            (*first, "Side", "Brier score", "Accuracy"),
            [
                (group, _matches(line), side, measure(line["brier"]), measure(line["accuracy"]))
                for (group, side), line in lines.items()
                if "accuracy" in line
            ],
        ),
        paragraph("The paired differences. A positive one favours the locked release."),
        table(
            (*first, "Difference", "Brier score"),
            [
                (group, _matches(line), side, measure(line["brier"], signed=True))
                for (group, side), line in lines.items()
                if "accuracy" not in line
            ],
        ),
        *(paragraph(one) for one in _why_no_experience(result, lines)),
    ]


def _why_no_experience(
    result: CycleResult, lines: Mapping[tuple[str, str], Mapping[str, Measure]]
) -> Iterator[str]:
    """Why sides and accuracies of the experience groups are withheld."""
    row = next(row for row in result.table.rows if row.name == DEFAULTS)
    everywhere = row.metrics["brier"].value is None
    if everywhere:
        yield "The engine's defaults have counts only here, as in the tables of the baselines."
    even, close, accuracy = [], [], []
    for group in dict.fromkeys(group for group, _ in lines):
        locked, defaults = lines[group, LOCKED], lines[group, DEFAULTS]
        if locked["brier"].withheld:
            even.append(group)
        elif defaults["brier"].withheld and not everywhere:
            close.append(group)
        elif defaults["accuracy"].withheld and not everywhere:
            accuracy.append(group)
    if even:
        yield (
            f"{_in_groups(even)}, every number is withheld, because the locked release called "
            "nearly all of these matches even. The numbers would tell how the few others ended."
        )
    if close:
        yield (
            f"{_in_groups(close)}, the numbers of the engine's defaults are withheld. The defaults "
            "called nearly all of these matches even, or gave nearly all of them the same chance "
            "or the same share of the points as the locked release, and their numbers would tell "
            "how the few others ended."
        )
    if accuracy:
        yield (
            f"{_in_groups(accuracy)}, the accuracy of the engine's defaults is withheld, because "
            "beside the other accuracies of this report it would tell how a few matches ended."
        )


def _in_groups(names: Sequence[str]) -> str:
    *most, last = [f'"{name}"' for name in names]
    return f"In the groups {', '.join(most)} and {last}" if most else f"In the group {last}"


def _sides(found: Iterable[Measure], metrics: Sequence[str], *, signed: str) -> str:
    return table(
        ("Side", "Matches", *(METRICS[name] for name in metrics)),
        [
            (
                side,
                _matches(line),
                *(measure(line[name], signed=side == signed) for name in metrics),
            )
            for (_, side), line in _lines(found).items()
        ],
    )


def _spread(found: Quartiles, *, whole: bool = False) -> tuple[str, str]:
    """The median and the quartiles, as two cells."""
    if whole:
        return f"{found.median:g}", f"{found.q1:g} to {found.q3:g}"
    return number(found.median), f"{number(found.q1)} to {number(found.q3)}"


def _settling(found: Settling | None) -> list[str]:
    blocks = [
        heading(3, "How fast ratings settle"),
        paragraph(
            f"For players with at least {SETTLE_MIN_MATCHES} matches in overall doubles, under "
            "either scoring, this is how far a rating is from its later level, which is the mean "
            f"over the player's last {SETTLE_LAST} matches."
        ),
    ]
    if found is None:
        return [*blocks, paragraph(f"There are fewer than {MIN_MEMBERS} players to show.")]
    blocks.append(
        table(
            ("After match", "Median distance", "Quartiles"),
            [(str(one.after), *_spread(one.distance)) for one in found.checkpoints],
        )
    )
    if found.matches_to_settle is None:
        settled = f"The ratings of fewer than {MIN_MEMBERS} players settled."
    else:
        median, quarters = _spread(found.matches_to_settle, whole=True)
        settled = (
            f"The match from which on a rating stayed within {SETTLE_WITHIN} of its later level: "
            f"median {median}, quartiles {quarters}. A player whose rating did not before their "
            f"last {SETTLE_LAST} matches is left out of this. How many are left out is not said, "
            "because the numbers of two reports could tell it of a single player."
        )
    return [*blocks, paragraph(f"The table covers {found.players} players.", settled)]


def _stability(found: Stability) -> list[str]:
    rows = []
    for name, group, spread in (
        ("Change of a rating in a week", "players", found.weekly_change),
        ("Rank correlation with the week before", "weeks", found.rank_correlation),
    ):
        few = f"fewer than {MIN_MEMBERS} {group}"
        cells = (few, few, few) if spread is None else (str(spread.members), *_spread(spread))
        rows.append((name, *cells))
    return [
        heading(3, "How much ratings move"),
        paragraph(
            f"For players with at least {STABLE_MIN_MATCHES} doubles matches before the week, "
            "under either scoring: how much a rating changed in a week in which the player "
            "played, and how alike the order of the players was from one week to the next (1 is "
            "the same order)."
        ),
        table(("Measure", "Players or weeks", "Median", "Quartiles"), rows),
    ]


def _submitter_look(result: CycleResult) -> str:
    unusual = (
        "something unusual. What it is stays private, because it would describe one submitter"
        if result.submitter_check == "found"
        else "nothing unusual"
    )
    return (
        f"The maintainer looked at the private list of matches per submitter and found {unusual}."
    )


def self_submitted_counts(result: CycleResult) -> list[str]:
    """What a report with no result still says of submitted play, with no table."""
    counts = result.counts
    withheld = [
        f"Withheld, {_STATES[state].lower()}: {many}"
        for state, many in result.checks.withheld_chains.items()
    ]
    unconfirmed = [
        f"Never confirmed, {_STATES[one.state].lower()}, submitted by "
        f"{'a user' if one.submitted_via == 'user' else 'a partner app'}, "
        f"{'with an' if one.has_event else 'with no'} event: {one.chains}"
        for one in counts.unconfirmed_window_matches
    ]
    disputed = [
        f"Had a dispute and do not count, {_STATES[one.state].lower()}: {one.chains}"
        for one in counts.disputed_window_chains
    ]
    return [
        heading(2, "Self-submitted play"),
        paragraph(_submitter_look(result)),
        paragraph(
            "A match and all its corrections are counted once here, as one chain. A chain is "
            "withheld when it was confirmed at some point and does not count at the export. A "
            "chain with a dispute is also in one of the two other counts."
        ),
        bullets(
            (
                *withheld,
                *(unconfirmed or ["Never confirmed: 0"]),
                *(disputed or ["Had a dispute and do not count: 0"]),
                f"Corrected at least once and do count: {counts.corrected_window_chains}",
            )
        ),
    ]


def self_submitted(result: CycleResult) -> list[str]:
    checks, counts = result.checks, result.counts
    team, groups = checks.submitting_team, checks.connectivity
    blocks = [
        heading(2, "Self-submitted play"),
        paragraph(
            "Players, organizers and partner apps choose which matches they submit. These totals "
            "can show that the data look unusual. They cannot show that a match was played as it "
            "was reported, and none of them is about a single person, event or club."
        ),
        heading(3, "Who submits, and what"),
        table(
            ("Match type", "Matches in the window, of any format"),
            [(MATCH_TYPES[kind], str(many)) for kind, many in checks.match_types.items()],
        ),
        bullets(
            (
                f"Matches submitted by a user who played in them: {team.matches}, of any kind. "
                f"Share won by the submitting team: {_share_won(team)}.",
                _submitters(result),
                _submitter_look(result),
                f"Players in all the matches so far: {groups.players}. Groups that no match "
                f"connects with each other: {groups.groups}. Players outside the largest group: "
                f"{groups.outside_largest}.",
            )
        ),
        heading(3, "Matches that do not count"),
        paragraph(
            "A match and all its corrections are counted once here, as one chain. A chain is "
            "withheld when it was confirmed at some point and does not count at the export."
        ),
        table(
            ("Withheld chains, by state", "Chains"),
            [(_STATES[state], str(many)) for state, many in checks.withheld_chains.items()],
        ),
    ]
    if counts.unconfirmed_window_matches:
        blocks += [
            paragraph("These chains were never confirmed."),
            table(
                ("Never confirmed, by state", "Submitted by", "Event", "Chains"),
                [
                    (
                        _STATES[row.state],
                        "a user" if row.submitted_via == "user" else "a partner app",
                        "yes" if row.has_event else "no",
                        str(row.chains),
                    )
                    for row in counts.unconfirmed_window_matches
                ],
            ),
        ]
    else:
        blocks.append(paragraph("No chain of the window was left unconfirmed."))
    if counts.disputed_window_chains:
        both = bool(counts.unconfirmed_window_matches)
        tables = "one of the two tables" if both else "the table"
        blocks += [
            paragraph(
                f"These chains had a dispute and do not count. They are also in {tables} "
                "above. A losing team can dispute a match, so this is how often a result "
                "could have kept a match out. An honest dispute looks the same."
            ),
            table(
                ("Disputed, by state", "Chains"),
                [(_STATES[one.state], str(one.chains)) for one in counts.disputed_window_chains],
            ),
        ]
    else:
        blocks.append(paragraph("No chain with a dispute was left out of the count."))
    blocks.append(
        paragraph(
            "Chains that were corrected at least once and do count: "
            f"{counts.corrected_window_chains}."
        )
    )
    return blocks


def _share_won(team: SubmittingTeam) -> str:
    """The share with what it means, or why it is left out."""
    if team.share_won is not None:
        share = percent(team.share_won)
        return f"{share}. Well above one half means that winners submit more often than losers"
    if team.withheld == "submitters":
        return (
            f"withheld, because fewer than {MIN_MATCHES} different players submitted them, and "
            "the share could show how often one of them wins"
        )
    if team.withheld == "few_apart":
        return (
            "withheld, because these are almost the same matches as those of a table above, or of "
            "several tables together. The share and the tables could then give away who won a few "
            "matches"
        )
    if team.withheld == "few_declined":
        return (
            "withheld, because these are almost the same matches as those that the engine's "
            "defaults declined. The share and the tables above could then give away who won a "
            "few matches"
        )
    if team.withheld == "few_together":
        return (
            "withheld, because the share and the tables above could together give away who won a "
            "few matches"
        )
    return FEW_MATCHES


def _submitters(result: CycleResult) -> str:
    spread = result.checks.submitters
    if spread is None:
        return f"Matches per submitter: fewer than {MIN_MEMBERS} submitters."
    median, quarters = _spread(spread.matches, whole=True)
    share = spread.share
    return (
        f"Matches per submitter, over {spread.matches.members} submitters: median {median}, "
        f"quartiles {quarters}. As a share of all matches: median {percent(share.median)}, "
        f"quartiles {percent(share.q1)} to {percent(share.q3)}."
    )
