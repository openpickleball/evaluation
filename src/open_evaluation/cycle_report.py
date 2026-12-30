# SPDX-License-Identifier: AGPL-3.0-or-later
"""The public report of one score run: report.md with its tables, figures and CSV files.

A locked run reports the sentences of METHOD.md section 9 word for word. A deviation
has the same numbers, and no sentence that says what follows from them.
"""

import json
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from datetime import UTC, datetime

from . import OpenEvalError
from .candidate_sections import DESCRIPTIONS, RATING_SHIFTS, lacks_ratings
from .change_caps import list_moves
from .criteria import GAIN_BAR, NON_INFERIORITY_BAR, CapResult
from .cycle_figures import draw_figures
from .cycle_plan import (
    REASON_TEXTS,
    Candidate,
    EngineCandidate,
    InRepositoryCandidate,
    ParametersCandidate,
    cycle_label,
)
from .cycle_result import CycleResult
from .deviations import (
    Deviations,
    EndedBefore,
    FailedAttempt,
    OtherRun,
    PreviousWindow,
    ReportedCorrection,
    RunKind,
    UnpublishedDeviation,
)
from .eligibility import BURN_IN
from .ended import ENDED_FILE, ended_file
from .gap_comparison_report import no_gap_comparison
from .group_report import TITLE, plain_counts, singles_and_rally, untested, untuned
from .information import LOCKED, MIN_MATCHES, TUNED_ELO, window_play
from .information_report import (
    bias,
    calibration,
    information_only,
    self_submitted,
    self_submitted_counts,
)
from .intervals import LEAST_SHOWN_DATES, SINGLE_DATES
from .label_change import record_file
from .lock_correction import FirstScore, correction_file, correction_tag, is_correction_file
from .monitoring_report import ended_monitoring_blocks, monitoring_blocks
from .published_sets import Compared
from .records import RULES
from .release import Release
from .report_csv import csv_files
from .report_numbers import (
    FEW_DATES,
    METRICS,
    by_date,
    count,
    interval,
    metric_table,
    percent,
    two_way,
    value,
)
from .report_text import (
    bold,
    bullets,
    code,
    document,
    escape_outside,
    heading,
    paragraph,
    table,
)
from .rows import SHARE_METRICS, WIN_METRICS, Comparison, Estimate, Row
from .score_record import SCORE_FILE
from .window import TARGET
from .withheld import CANDIDATE, DEFAULTS, WHY_COUNTS_ONLY, why_counts_only

REPORT_FILE = "report.md"
# The other files that can be in a cycle's folder, beside the corrections of its lock.
_TAKEN = (
    SCORE_FILE,
    "plan.md",
    "cycle.json",
    "lock.md",
    ENDED_FILE,
    "report.pdf",
    "engine-release.json",
)
_CANDIDATE_METRICS = ("brier", "log_loss", "accuracy")
# METHOD.md section 14 asks for a reason, and open-eval note keeps the one of each of these.
_NO_REASON = "No reason is recorded"
_NO_FAVOURITES = (
    "The candidate's accuracy and favourite-side bias are withheld, because beside those of the "
    "locked release they would tell how a few matches ended. No criterion uses these two numbers."
)
_JUDGED = (
    "The criteria were still judged by the rule, on all the matches that both sides predicted."
)
_CAN_BE_MISSING = (
    "So matches of a scored window that were voided or corrected later can be missing here."
)
_MADE_LATER = "each export that it could be compared with was made after the one of this report"
# The export does not say why a match is gone, so this is said of all of them.
_UNDER_13 = (
    "The matches that no longer count or were removed include any that was left out because a "
    "player in it was removed for being under 13."
)
_RUNS: Mapping[RunKind, str] = {
    "submitters": "a look at the private list of matches per submitter, which computes no result",
    "locked": "a run on what the lock fixed",
    "deviation": "a deviation run",
    "refused": "a run on what the lock fixed that was refused before it computed anything",
}
_CORRECTION_ORDER: Mapping[FirstScore, str] = {
    "not_started": (
        "It was made before any locked score run of that cycle started. It changed nothing that "
        "was tested and nothing that a number depends on."
    ),
    "started": (
        "It was made after a locked score run of that cycle had started and while no locked "
        "result of that cycle was public. It changed nothing that was tested and nothing that a "
        "number depends on, and it makes no new result."
    ),
    "public": (
        "It was made after the locked result of that cycle was public. It makes no new result, "
        "and the published result stands."
    ),
}
# What code can show of the name of a tag, for which git allows much more.
_PLAIN_TAG = re.compile("[!-_a-~]+")
_REFUSALS: Mapping[str, str] = {
    "missing-parts": "it cannot make every part of the report that the plan needs",
    "unreadable-export": "it cannot read the export",
}


class ReportError(OpenEvalError):
    """The parts of a report do not fit together."""


def render(result: CycleResult) -> dict[str, str]:
    """Every file of the report by name. None is checked or written here."""
    if result.data.no_result is not None:
        return {REPORT_FILE: document(_blocks_without_results(result))}
    chances = result.information.reliability[0]
    status = (
        f"Deviation run {result.deviation_number}, evidence only" if result.is_deviation else None
    )
    files = {
        REPORT_FILE: document(_blocks(result)),
        **csv_files(result),
        **draw_figures(chances, result.table.rows, status),
    }
    # Some disks take two names that differ only in case for the same file.
    taken = {name.casefold() for name in (*files, *_TAKEN)}
    for section in result.sections:
        for name, text in section.files.items():
            if name.casefold() in taken or is_correction_file(name.casefold()):
                raise ReportError(
                    f"the section {section.title} gives the file {name}, and that name is taken"
                )
            taken.add(name.casefold())
            files[name] = text
    return files


def _blocks(result: CycleResult) -> list[str]:
    blocks = [
        *_status(result),
        *_privacy(result.compared),
        *_summary(result),
        *_criteria(result),
        *_candidate(result),
        *_baselines(result),
        *calibration(result),
        *bias(result),
    ]
    for section in result.sections:
        blocks += [heading(2, section.title), section.body.strip()]
    blocks += _unchecked_moves(result)
    return [
        *blocks,
        *information_only(result),
        *singles_and_rally(result),
        *self_submitted(result),
        *_scored(result),
        *_deviations(result),
        *_changes(result),
        *_limitations(result),
    ]


def _unchecked_moves(result: CycleResult) -> list[str]:
    """The moves that the plan approves, when no part of the report has compared them."""
    approved = result.data.plan.approved_moves
    if not approved or _caps(result) is not None:
        return []
    return [
        heading(2, "Approved moves past the change caps"),
        paragraph(
            "The plan in the lock approves these moves past a cap. This report has no check of "
            "the change caps, so it does not say whether the candidate made such a move:"
        ),
        list_moves(approved),
    ]


def _caps(result: CycleResult) -> CapResult | None:
    """The result of the change-cap check, or None without one."""
    return next((one.caps for one in result.sections if one.caps is not None), None)


def _blocks_without_results(result: CycleResult) -> list[str]:
    """The report of a cycle without a result (METHOD.md, section 3)."""
    return [
        *_status(result),
        *_privacy(result.compared),
        *_summary(result),
        *no_gap_comparison(result),
        *_unchecked_moves(result),
        *self_submitted_counts(result),
        *_scored(result),
        *_deviations(result),
        *_changes(result),
        *_limitations(result),
    ]


def _missing(result: CycleResult) -> list[str]:
    """Why each missing part is missing. Only the ratings can be up to the candidate."""
    plan, says = result.data.plan, []
    own = [RATING_SHIFTS] if lacks_ratings(plan) and RATING_SHIFTS in result.missing else []
    if parts := "; ".join(DESCRIPTIONS[part] for part in result.missing if part not in own):
        says.append(f"These parts are missing, because the code cannot make them yet: {parts}.")
    if own:
        says.append(
            "This part is missing, because the candidate's code gives no ratings: "
            f"{DESCRIPTIONS[RATING_SHIFTS]}."
        )
    return says


def _status(result: CycleResult) -> list[str]:
    label = cycle_label(result.lock.cycle)
    tag = code(f"cycle-{label}-lock")
    run = f", deviation run {result.deviation_number}" if result.is_deviation else ""
    blocks = [heading(1, f"Cycle {label}{run}: evaluation report")]
    if result.missing:
        blocks.append(paragraph(bold("This report is not complete."), *_missing(result)))
    if not result.is_deviation:
        return [
            *blocks,
            paragraph(
                bold("Status: locked result."),
                f"Cycle {label} was scored on {result.run_date}, from exactly what its lock fixed "
                f"before the window opened (the tag {tag}).",
                *_only_one(result),
            ),
        ]
    exists = (
        "The locked result of this cycle exists, and it stands. This run does not replace it."
        if result.locked_result_exists
        else "No locked result of this cycle exists."
    )
    blocks += [
        paragraph(
            bold("Status: deviation run, evidence only."),
            f"This run of {result.run_date} is not the cycle's locked result. It decides nothing, "
            f"and nothing ships because of it. {exists}",
        ),
        paragraph(
            f"The reason given for this run: {escape_outside(result.deviation_reason or '')}"
        ),
    ]
    if result.failed_attempt is not None and not result.locked_result_exists:
        blocks.append(paragraph(_failed_attempt(result.failed_attempt)))
    if _is_other_release(result):
        blocks.append(
            paragraph(
                "In this report, the locked release is the release that this run scored, and not "
                "the one that the lock fixed."
            )
        )
    if not result.differences:
        # A failed run that computed nothing is one too, because this one repeats it.
        repeats = result.locked_result_exists or any(
            run.kind == "locked" for run in result.deviations.other_runs
        )
        same = f"Nothing that the lock fixed was changed (the tag {tag})."
        return [*blocks, paragraph(f"{same} It is a rerun." if repeats else same)]
    return [
        *blocks,
        paragraph(f"What differs from the lock (the tag {tag}):"),
        bullets(escape_outside(one) for one in result.differences),
    ]


def _only_one(result: CycleResult) -> Iterator[str]:
    """What the locked run is the only one of.

    A report without a result cannot call itself the one result. It says nothing after a run
    that made its report too, or that was stopped, because nobody knows how that one ended.
    """
    others = [run for run in result.deviations.other_runs if run.kind in ("locked", "refused")]
    if result.data.no_result is None:
        yield "This is the cycle's one result."
    elif not others:
        yield "This is the cycle's one locked run."
    elif all(run.kind == "refused" or (run.ended and run.ended.error) for run in others):
        yield "This is the cycle's one finished locked run."


def _failed_attempt(found: FailedAttempt) -> str:
    """Why a deviation came before any locked result (METHOD.md, section 14)."""
    if found.refused:
        why = f"The locked code refused, because {_REFUSALS[found.cause]}."
    else:
        why = f"It started and ended without a report, by an error of the kind {code(found.cause)}."
    return (
        f"The locked code was tried first, in run {found.number} at {_time(found.started_at)} on "
        f"the data version {code(found.data_version)}. {why}"
    )


def _privacy(compared: Compared) -> list[str]:
    """The warning that two reports of a cycle can tell more than one. It gives no size."""
    if not (compared.differs or compared.unknown):
        return []
    found = []
    if compared.differs:
        found.append("This report and another one of this cycle are not built on the same matches.")
    if compared.unknown:
        found.append(
            "Another report of this cycle could not be compared with this one, so it is not known "
            "whether both are built on the same matches."
        )
    return [
        paragraph(
            bold("Privacy warning."),
            *found,
            "Read side by side, two such reports can show the results of matches that neither "
            "shows alone.",
        )
    ]


def _is_other_release(result: CycleResult) -> bool:
    """Whether the run scored another release than the lock's, by METHOD.md section 9."""
    ran, locked = result.release, result.lock.locked_release
    return (ran.engine_version, ran.wheel_sha256, ran.parameter_fingerprint) != (
        locked.version,
        locked.wheel_sha256,
        locked.parameter_fingerprint,
    )


def _summary(result: CycleResult) -> list[str]:
    data, release = result.data, result.release
    blocks = [
        heading(2, "In plain language"),
        paragraph(
            "OPEN gives every player a rating and uses it to predict who wins a match. This "
            "report checks those predictions on matches that players, organizers and "
            f"partner apps submitted and that were played from {data.window_start} to "
            f"{data.stop}. The engine that was checked is version "
            f"{code(release.engine_version)} with the settings {code(release.parameter_set)}. "
            "Every prediction for a match uses only matches played before it.",
        ),
        paragraph(
            "Where a part of this report does not say which matches it is about, they are doubles "
            "matches with side-out scoring, called side-out doubles.",
            "Singles and matches with rally scoring are only counted here."
            if data.no_result is not None
            else f'Singles and matches with rally scoring have the part "{TITLE}".',
        ),
    ]
    if result.is_deviation:
        blocks.append(
            paragraph(
                "This was not the planned run of the cycle. It decides nothing."
                if data.no_result is not None
                else "This was not the planned run of the cycle, so its numbers are evidence only. "
                "They decide nothing."
            )
        )
    if data.no_result is not None:
        return [*blocks, *_no_result(result)]
    accuracy = _row(result, LOCKED).metrics["accuracy"]
    return [*blocks, _favourites(result, accuracy), _against_elo(result), _tested(result)]


def _no_result(result: CycleResult) -> list[str]:
    """Why there is no result, and what that means for a candidate."""
    scored = len(result.data.scored)
    one, more = "match of side-out doubles was", "matches of side-out doubles were"
    many = count(scored, one, more) if scored else f"No {one}"
    nothing = "so this report gives no result, also not for other matches, and cannot say how good"
    if result.data.too_few:
        why = (
            f"That is fewer than {MIN_MATCHES}, {nothing} the predictions are. The "
            "numbers of so few matches say little about the engine and much about single matches."
        )
    else:
        why = (
            "The locked release called nearly all of them even, which here means a chance within "
            "one millionth of 50%. Its numbers would tell how the few others ended, "
            f"{nothing} the predictions are."
        )
    blocks = [paragraph(f"{many} scored. {why}")]
    if result.data.plan.candidate is None:
        return [*blocks, _tested(result)]
    start = "The plan of this cycle has a change to the engine to test, called the candidate."
    blocks += [paragraph(start), bullets(_facts(result))]
    if result.decision is not None and result.decision.outcome_sentence is not None:
        blocks.append(paragraph(bold(result.decision.outcome_sentence)))
    return blocks


def _favourites(result: CycleResult, accuracy: Estimate) -> str:
    assert accuracy.value is not None
    scored, common = len(result.data.scored), accuracy.matches
    sentences = [f"{count(scored, 'match was', 'matches were')} scored."]
    if common != scored:
        sentences.append(
            f"The numbers here are for the {common} that every method in the comparison predicted."
        )
    sentences.append(
        f"The favourite won {percent(accuracy.value)} of the time. A coin flip gets 50%."
    )
    if any(result.data.locked[one.match_id].win_probability == 0.5 for one in result.table.common):
        sentences.append("A match with no favourite counts as half.")
    if accuracy.two_way is not None:
        # The interval's formula can end outside what a share can be. The tables keep that.
        low, high = (
            percent(min(max(end, 0.0), 1.0))
            for end in (accuracy.two_way.low, accuracy.two_way.high)
        )
        sentences.append(
            f"With this many matches, the true figure could plausibly be from {low} to {high}."
        )
    return paragraph(*sentences)


def _against_elo(result: CycleResult) -> str:
    """The engine against Elo, in words that go no further than the interval does."""
    engine, elo = _row(result, LOCKED), _row(result, TUNED_ELO)
    found = elo.differences["brier"].two_way
    if found is None:
        everyone = len(result.table.common) == len(result.data.scored)
        matches = "scored matches" if everyone else "matches compared here"
        verdict = (
            f"The {matches} are on too few dates to show an interval, so this report does not say "
            "which of the two predicted better."
        )
    elif found.low > 0:
        verdict = "The engine was ahead of Elo, by more than chance alone would easily explain."
    elif found.high < 0:
        verdict = "The engine was behind Elo, by more than chance alone would easily explain."
    else:
        verdict = (
            "There is no clear difference between the two: a gap of this size, in either "
            "direction, can be chance."
        )
    setting = (
        "Elo was tuned on the side-out doubles before this cycle."
        if result.table.tuned["Elo"].fitted.tuned
        else "Elo ran at its default settings, because the cycle's history of side-out doubles "
        "is too small to tune it."
    )
    return paragraph(
        "The main measure is the Brier score. It says how far the predicted chances were from "
        "what happened, so lower is better, and always saying 50% scores 0.25. The engine "
        f"scored {value(engine.metrics['brier'])}. Elo, a well-known simpler rating method, "
        f"scored {value(elo.metrics['brier'])}. {verdict} {setting} The comparison is not fully "
        "even, because the engine also sees the points of each game and Elo sees only who won."
    )


def _tested(result: CycleResult) -> str:
    if result.data.plan.candidate is None:
        return paragraph("This cycle tested no change to the engine.")
    start = "This cycle also tested a change to the engine, called the candidate."
    if result.data.untested:
        start = "The plan of this cycle has a change to the engine to test, called the candidate."
    if result.is_deviation:
        if result.comparison is not None and result.comparison.withheld:
            common = result.comparison.common
            numbers = "Its numbers are withheld." if common else "It has no numbers."
            return paragraph(start, numbers, "The next section says why.")
        return paragraph(
            start, "Its numbers are below. A deviation run does not say what follows from them."
        )
    decision = result.decision
    assert decision is not None and decision.outcome_sentence is not None
    if result.data.untested:
        return paragraph(start, decision.outcome_sentence)
    return paragraph(
        start,
        decision.outcome_sentence,
        "The next section reports each criterion of that rule in its own sentence.",
    )


def _row(result: CycleResult, name: str) -> Row:
    return next(row for row in result.table.rows if row.name == name)


def _why_withheld(result: CycleResult, comparison: Comparison) -> str:
    """Why a candidate gets counts only (METHOD.md, section 7)."""
    predicted, declined = len(comparison.common), comparison.candidate_declined
    if not predicted:
        return "The candidate has no numbers, because it predicted none of the scored matches."
    if predicted < MIN_MATCHES:
        why = f"it predicted fewer than {MIN_MATCHES} of the scored matches"
    elif 0 < declined < MIN_MATCHES:
        why = f"it declined 1 to {MIN_MATCHES - 1} of the scored matches"
    else:
        why = WHY_COUNTS_ONLY[why_counts_only(result.data).get(CANDIDATE, "apart")]
    return (
        f"The numbers of the candidate are withheld, because {why}. Beside the other tables, "
        "they would give the results of those few matches."
    )


def _on_intervals(result: CycleResult, comparison: Comparison) -> str:
    """What became of the candidate's intervals, and what that means for the criteria.

    Every part on the candidate's numbers takes this sentence, so that no two of them disagree.
    """
    locked = not result.is_deviation
    if _shows_intervals(comparison):
        return f"The two-way interval {'decides and is' if locked else 'is'} conservative."
    if comparison.ends_hidden:
        said = (
            f"The matches that both sides predicted are on fewer than {LEAST_SHOWN_DATES} dates. "
            "So the ends of the two-way interval and of the date interval are withheld, because "
            "they could give away the results of single matches."
        )
        then = (
            "The criteria were judged on the two-way interval all the same. Nobody can check them "
            "from this report."
        )
    else:
        said = (
            f"The matches that both sides predicted are on {SINGLE_DATES} dates or fewer, so no "
            "interval was worked out."
        )
        then = "A criterion that needs one does not pass."
    return f"{said} {then}" if locked else said


def _shows_intervals(comparison: Comparison) -> bool:
    return comparison.differences["brier"].two_way is not None


def _criteria(result: CycleResult) -> list[str]:
    plan, comparison = result.data.plan, result.comparison
    title = heading(2, "Criteria")
    if comparison is None:
        return [
            title,
            paragraph(
                f"The rule of this cycle is {code(plan.rule)}. It tests no candidate, so there is "
                "no criterion and nothing is decided."
            ),
        ]
    blocks = [title, paragraph(f"The rule of this cycle is {code(plan.rule)}.")]
    if result.is_deviation:
        blocks.append(
            paragraph(
                "This is a deviation run. It gives no result sentence."
                if comparison.withheld or not _shows_intervals(comparison)
                else "This is a deviation run. It gives the numbers that the criteria use and no "
                "result sentence."
            )
        )
    else:
        assert result.decision is not None and result.decision.outcome_sentence is not None
        for one in result.decision.criteria:
            outside = () if one.outside is None else (escape_outside(one.outside),)
            blocks.append(paragraph(one.sentence, *outside))
        blocks += [
            paragraph("The outcome under the rule:"),
            paragraph(bold(result.decision.outcome_sentence)),
        ]
    if comparison.withheld:
        judged = not (result.is_deviation or result.data.untested)
        blocks.append(paragraph(_why_withheld(result, comparison), *([_JUDGED] if judged else [])))
        facts = result.is_deviation and not result.data.untested
        return [*blocks, *(_plain_facts(result) if facts else ())]
    tests = [("Not worse, in Brier score", "brier", NON_INFERIORITY_BAR)]
    if plan.rule == "parameter-set":
        tests = [
            ("Better, in Brier score", "brier", GAIN_BAR),
            ("Better, in log loss", "log_loss", GAIN_BAR),
            *tests,
        ]
    if result.is_deviation:
        bar = (
            "In a locked run the lower end of the two-way 95% interval would have to be above the "
            "bar, and an end exactly at the bar would not be enough."
        )
        gain = "would be enough for the gain criterion, and the third row would have to pass too."
    else:
        bar = (
            "The lower end of the two-way 95% interval must be above the bar. An end exactly at "
            "the bar is not enough."
        )
        gain = "is enough for the gain criterion, and the third row must pass too."
    blocks += [
        paragraph(_on_intervals(result, comparison)),
        paragraph(
            "The numbers are the locked release minus the candidate. "
            f"{bar} The unrounded numbers count, not the ones shown.",
            *([f"One of the first two rows {gain}"] if len(tests) > 1 else []),
        ),
        table(
            ("Test", "Difference", "Two-way interval", "Bar for the lower end"),
            [
                (
                    name,
                    value(comparison.differences[metric], signed=True),
                    interval(comparison.differences[metric].two_way, signed=True),
                    f"{bar:g}",
                )
                for name, metric, bar in tests
            ],
        ),
    ]
    if result.is_deviation:
        blocks += _plain_facts(result)
    return blocks


def _plain_facts(result: CycleResult) -> list[str]:
    """What the criteria without a number rest on, for a run that has no sentence for them."""
    plan = result.data.plan
    if plan.rule == "feature":
        return [paragraph(f"The reason in the plan: {escape_outside(plan.reason or '')}")]
    texts = {
        "within": "within",
        "approved": "past the caps, only by moves that the maintainer approved before the lock",
        "broken": "broken",
        "none": "none, because there were no caps at the lock",
        None: "none, because this code cannot make that check yet",
    }
    return [paragraph(f"Result of the change-cap check: {texts[_caps(result)]}.")]


def _facts(result: CycleResult) -> list[str]:
    """What the plan says of the candidate."""
    plan = result.data.plan
    facts = _describe(plan.candidate)
    if plan.fitted_value is not None:
        fitted = plan.fitted_value
        facts.append(
            f"Value fitted before the lock: {escape_outside(fitted.name)} = {fitted.value:g}, on "
            f"the export {escape_outside(fitted.data_version)} of {fitted.cutoff}"
        )
    # The reason for a feature stands with the criteria, when there are any.
    if plan.reason is not None and (plan.rule != "feature" or result.data.untested):
        facts.append(f"The plan's reason: {escape_outside(plan.reason)}")
    return facts


def _candidate(result: CycleResult) -> list[str]:
    comparison = result.comparison
    if comparison is None:
        return []
    return [
        heading(2, "The candidate against the locked release"),
        bullets(_facts(result)),
        *(
            [paragraph(_why_withheld(result, comparison))]
            if comparison.withheld
            else _candidate_numbers(result, comparison)
        ),
        bullets(
            (
                f"Scored matches that both predicted: {len(comparison.common)}",
                f"Scored matches that the candidate declined: {comparison.candidate_declined}",
                "Eligible matches of the window that the candidate predicted and the locked "
                f"release declined: {comparison.locked_declined}",
            )
        ),
        paragraph(
            "A candidate that declines many matches could look better by leaving out hard ones, "
            "so these counts belong to the comparison."
        ),
    ]


def _candidate_numbers(result: CycleResult, comparison: Comparison) -> list[str]:
    return [
        paragraph(
            "Both sides are compared on the same matches, match by match. The difference is the "
            "locked release minus the candidate, so a positive difference favours the candidate.",
            _on_intervals(result, comparison),
            *(
                ["The date interval is too narrow, because players recur across dates."]
                if _shows_intervals(comparison)
                else []
            ),
        ),
        *([paragraph(_NO_FAVOURITES)] if comparison.favourites_withheld else []),
        table(
            ("Measure", "Locked release", "Candidate"),
            [
                (METRICS[one], two_way(comparison.locked[one]), two_way(comparison.candidate[one]))
                for one in _CANDIDATE_METRICS
            ],
        ),
        table(
            ("Difference", "Locked release minus candidate", "Two-way interval", "Date interval"),
            [
                (
                    METRICS[name],
                    value(one, signed=True),
                    interval(one.two_way, signed=True),
                    by_date(one, signed=True),
                )
                for name, one in comparison.differences.items()
            ],
        ),
    ]


def _describe(candidate: Candidate) -> list[str]:
    """What the plan says that the candidate is. All of it is text from outside."""
    match candidate:
        case EngineCandidate():
            facts = {
                "Engine": candidate.source,
                "Engine version": candidate.engine_version,
                "Parameter set": candidate.parameter_set,
                "Changed parameters": _json(candidate.parameters),
                "Parameter fingerprint": candidate.parameter_fingerprint,
            }
        case ParametersCandidate():
            facts = {
                "Engine": "the locked release, with other parameter values",
                "Parameter set": candidate.parameter_set,
                "Changed parameters": _json(candidate.parameters),
                "Parameter fingerprint": candidate.parameter_fingerprint,
            }
        case InRepositoryCandidate():
            facts = {
                "Code in this repository": candidate.name,
                "Setting": _json(candidate.setting),
                "Package version": candidate.package_version,
            }
    return [f"{name}: {escape_outside(text)}" for name, text in facts.items()]


def _json(values: Mapping[str, object] | None) -> str:
    return "none, the set as published" if values is None else json.dumps(values, sort_keys=True)


def _matches_of_the_rows(result: CycleResult) -> list[str]:
    """The matches of the table, and why the engine's defaults have counts only if they do."""
    row, many = _row(result, DEFAULTS), len(result.table.common)
    predicted = row.metrics["brier"].matches
    if row.metrics["brier"].value is not None:
        return [
            paragraph(
                f"Matches: {many}. Every row is scored on the same ones, which are "
                "the scored matches that every row could predict."
            )
        ]
    why = "Its numbers, beside those of the other tables, would give the results of a few matches."
    return [
        paragraph(
            f"Matches: {many}, all the scored matches. Every row is scored on them but {row.name}, "
            "which has counts only."
        ),
        paragraph(
            f"{row.name}: {'numbers withheld' if predicted else 'no numbers'}. {row.note} Its row "
            "takes no match out of the others.",
            *([why] if predicted else []),
        ),
    ]


def _baselines(result: CycleResult) -> list[str]:
    rows = result.table.rows
    blocks = [
        heading(2, "The locked release against the baselines"),
        *_matches_of_the_rows(result),
        paragraph(
            bold("Not a fully even comparison."),
            "Only the engine sees the points of each game. The baselines see who won and nothing "
            "else, so a lead of the engine can come partly from that. The other way round, "
            "the tuned baselines are fitted on this cycle's own history when it is large enough, "
            f"while the engine's settings ({code(result.release.parameter_set)}) were fitted once "
            "and are never refitted in a cycle.",
        ),
        paragraph(
            bold("How to read the tables."),
            "Lower is better for the Brier score and log loss, and higher is better for accuracy. "
            "A difference is the row minus the locked release, match by match. In Brier score and "
            "log loss a positive difference favours the locked release. In accuracy a positive "
            "difference favours the row. When an interval holds zero, the data show no "
            "clear difference.",
        ),
        paragraph(
            "There are two 95% intervals. The two-way interval resamples dates and players. It is "
            "conservative, so it is more often too wide than too narrow. The date interval "
            "resamples dates only. It is too narrow, because players recur across dates. "
            f"{FEW_DATES} A coin flip scores the same on every match, so its "
            "own intervals have no width."
        ),
        paragraph(
            "The numbers in the tables are rounded. Where this report says ahead, behind or no "
            "clear difference, it goes by the unrounded ones, which are in "
            f"{code('differences.csv')}."
        ),
        paragraph(
            "The settings are the values that a method ran with. Tuned means that they were "
            "chosen because they predicted the cycle's history best, and calibrated means that "
            "the predicted chances were then made bolder or more careful, by the factor a, to fit "
            "that history. The note says so when the history was too small for either."
        ),
        table(
            ("Row", "Settings", "Note"),
            [(row.name, row.settings or "none", row.note or "none") for row in rows],
        ),
    ]
    for metric in WIN_METRICS:
        blocks += [heading(3, METRICS[metric]), metric_table(rows, metric)]
        if metric == "log_loss":
            blocks.append(
                paragraph("Log loss is not defined for a call of 1 or 0, which can be fully wrong.")
            )
    shares = [name for name in SHARE_METRICS if name != "favourite_bias"]
    return [
        *blocks,
        heading(3, "Share of the points"),
        paragraph(
            "The engine also predicts which share of a match's points each team wins. The "
            "baselines do not. Lower is better."
        ),
        table(
            ("Row", *(METRICS[name] for name in shares)),
            [
                (row.name, *(two_way(row.metrics[name]) for name in shares))
                for row in rows
                if set(shares) <= row.metrics.keys()
            ],
        ),
    ]


def _time(moment: datetime) -> str:
    return f"{moment.astimezone(UTC):%Y-%m-%d %H:%M} UTC"


def _scored(result: CycleResult) -> list[str]:
    data, release, stopped = result.data, result.release, result.stopped
    play = window_play(data)
    if stopped.reached:
        cause = f"the count reached {TARGET} eligible matches of side-out doubles on that date"
    else:
        cause = (
            f"12 months had passed with fewer than {TARGET} eligible matches of side-out doubles"
        )
    baselines, others, by_group = "", [], []
    if result.table is None:
        by_group = [
            paragraph("Singles and rally matches are counted by group, and have no result here."),
            plain_counts(data),
        ]
    else:
        many = sum(len(one.window) for one in data.groups)
        others = [f'Singles and rally matches of the window: {many}, in the part "{TITLE}"']
        tuned = result.table.tuned["Elo"].fitted.tuned
        baselines = f". The baselines {'were' if tuned else 'were not'} tuned on them"
    return [
        heading(2, "What was scored"),
        bullets(
            (
                f"Engine version: {code(release.engine_version)}",
                f"Wheel sha256: {code(release.wheel_sha256)}",
                f"Parameter set: {code(release.parameter_set)}, fingerprint "
                f"{code(release.parameter_fingerprint)}",
                f"Window: {data.window_start} to {data.stop}, both days included. It ended "
                f"because {cause}, as the run of {stopped.set_on} on data version "
                f"{code(stopped.data_version)} found",
                f"Export: {_time(result.counts.exported_at)}, data version "
                f"{code(result.counts.matches_sha256[:12])}. It was due at "
                f"{_time(result.export_due)}",
                f"Matches of any kind up to the stopping date: {len(data.records)}. Matches after "
                f"it, which nothing here has read: {data.rows_after_stop}",
                f"Matches of any kind in the window: {len(data.window)}",
                *others,
                f"Tournaments in the window: {play.tournaments}, with "
                f"{count(play.tournament_matches, 'match', 'matches')} of any kind",
            )
        ),
        paragraph(
            "The next counts are of side-out doubles alone. Such a match is eligible when each of "
            f"its four players has at least {BURN_IN} earlier matches in doubles, under either "
            "scoring."
        ),
        bullets(
            (
                f"Eligible matches in the window: {len(data.eligible_window)}",
                "Flag: eligible matches of the window that the locked release declined: "
                f"{data.disagreements}",
                f"Scored matches: {len(data.scored)}",
                f"Eligible matches of the history: {data.history_eligible}{baselines}",
            )
        ),
        *by_group,
    ]


def _deviations(result: CycleResult) -> list[str]:
    found = _found_deviations(result.deviations, tables=result.data.no_result is None)
    corrections = list(_corrections(result.deviations))
    present = [
        *(text for text in found.values() if text is not None),
        *map(_ended, result.deviations.ended_before),
        *corrections,
    ]
    missing = [name for name, text in found.items() if text is None]
    absent = ", ".join(missing if corrections else [*missing, "corrections of a lock record"])
    if result.is_deviation:
        about = (
            "These are the departures from the schedule and changes in the data. What differs "
            "from the lock is listed at the top. This run is evidence only."
        )
        none = "No other deviation was found."
    else:
        about = (
            "These depart from the schedule or touch the data. They leave what the lock fixed as "
            "it was, so the result stands with them."
        )
        none = "No deviation was found."
    blocks = [heading(2, "Deviations"), paragraph(about)]
    if present:
        blocks.append(bullets(present))
        if _some_are_gone(result.deviations):
            blocks.append(paragraph(_UNDER_13))
        if absent:
            blocks.append(paragraph(f"Looked for and not found: {absent}."))
    else:
        blocks.append(paragraph(f"{none} Looked for: {absent}."))
    found_changes = result.deviations
    apart = found_changes.windows_not_compared
    if found_changes.previous_window is None:
        blocks.append(paragraph(_not_compared(result)))
        apart = _for_another_reason(result)
    blocks += [paragraph(_older_not_compared(found_changes, cycle)) for cycle in apart]
    windows = [found_changes.previous_window, *found_changes.older_windows]
    if any(windows) and found_changes.windows_left_out:
        blocks.append(paragraph(_windows_left_out(found_changes.windows_left_out)))
    blocks += [
        paragraph(_part_not_compared(one))
        for one in windows
        if one is not None and one.instead_of is not None
    ]
    runs = result.deviations.other_runs
    blocks += [
        *monitoring_blocks(result.monitoring),
        *ended_monitoring_blocks(result.ended_monitoring),
        *_unpublished(found_changes.unpublished),
        heading(3, "Other runs of this cycle"),
    ]
    if not runs:
        return [*blocks, paragraph("The private log holds no other run of this cycle.")]
    # The log has only runs that started before this one.
    before = [] if result.is_deviation else [one for one in runs if one.kind == "deviation"]
    return [
        *blocks,
        bullets(
            f"Run {one.number}, {_time(one.started_at)}: {_RUNS[one.kind]}{_end(one)}"
            + ("" if one.reason is None else f". Reason: {escape_outside(one.reason)}")
            for one in runs
        ),
        *(
            paragraph(f"Run {one.number} was a deviation that came before this result.")
            for one in before
        ),
    ]


def _unpublished(found: Sequence[UnpublishedDeviation]) -> list[str]:
    """The deviations of earlier cycles whose report somebody can have seen and nobody published."""
    if not found:
        return []
    return [
        heading(3, "Deviations of earlier cycles that are not public"),
        bullets(
            f"Cycle {cycle_label(one.cycle)}, {_named(one)}, {_time(one.started_at)}: "
            f"{_RUNS['deviation']}. It made its report, and that report is not public"
            for one in found
        ),
    ]


def _named(one: UnpublishedDeviation) -> str:
    return f"run {one.run}" if one.number is None else f"deviation {one.number} (run {one.run})"


def _end(run: OtherRun) -> str:
    """How a locked run ended, when that is not with a report alone."""
    if run.ended is None:
        return ""
    if run.ended.error is None:
        return " that had no report and no recorded error when this run started"
    return f" that failed with an error of the kind {code(run.ended.error)}"


def _ended(one: EndedBefore) -> str:
    """A cycle that has no result and gets none."""
    file = code(ended_file(one.cycle))
    if one.reason is None:
        reason = f"Its reason is in the file {file}"
    else:
        reason = f"Reason, from {file}: {escape_outside(one.reason)}"
    return (
        f"Cycle {cycle_label(one.cycle)} was declared ended without a result. It gets no official "
        f"result any more. {reason}"
    )


def _corrections(found: Deviations) -> Iterator[str]:
    """Every correction of a lock record, and those that this run could not use."""
    yield from map(_correction, found.corrections)
    original = "it goes by the original record"
    if found.unread_corrections:
        yield (
            "Corrections of the lock record of an earlier cycle that this run could not use, "
            "because that lock and its corrections are not one right chain: "
            f"{_tags(found.unread_corrections)}. Where this report compares with such a lock, "
            f"{original}"
        )
    for cycle in found.untagged_corrections:
        yield (
            f"The private records hold a correction of the lock record of cycle "
            f"{cycle_label(cycle)} that origin does not have. It was not used. Where this report "
            f"compares with that lock, {original}"
        )


def _correction(one: ReportedCorrection) -> str:
    if one.reason is None:
        reason = (
            f"Its reason is in the file {code(correction_file(one.cycle, one.number))} of that tag"
        )
    else:
        reason = f"Reason: {escape_outside(one.reason)}"
    return (
        f"Correction {one.number} of the lock record of cycle {cycle_label(one.cycle)}, made at "
        f"{_time(one.corrected_at)} (the tag {code(correction_tag(one.cycle, one.number))}). It "
        f"changed these values: {', '.join(map(code, one.changed))}. "
        f"{_CORRECTION_ORDER[one.first_score]} {reason}"
    )


def _tags(names: Iterable[str]) -> str:
    """Tags of origin, whose names are text from outside."""
    return ", ".join(
        code(name) if _PLAIN_TAG.fullmatch(name) else escape_outside(name) for name in names
    )


def _with_reason(text: str | None) -> str:
    return _NO_REASON if text is None else f"Reason: {escape_outside(text)}"


def _monday_reasons(found: Deviations) -> str:
    """The reasons of the missed Mondays, by their dates when they do not share one."""
    reasons, left = found.reasons.missed_mondays, found.unexplained_mondays
    if not reasons:
        return _NO_REASON
    if len(reasons) == 1 and not left:
        return _with_reason(reasons[0].text)
    parts = [
        f"Reason for {', '.join(map(str, one.dates))}: {escape_outside(one.text)}"
        for one in reasons
    ]
    if left:
        parts.append(f"{_NO_REASON} for {', '.join(map(str, left))}")
    *most, last = parts
    return " ".join([*(one if one.endswith((".", "!", "?")) else f"{one}." for one in most), last])


def _not_compared(result: CycleResult) -> str:
    before = result.previous_lock
    if before is None:
        return "There is no earlier window to look back at."
    found = result.deviations
    older = ""
    apart = _for_another_reason(result)
    missing = [one for one in found.windows_not_compared if one not in apart]
    if found.older_windows or apart:
        if missing:
            labels = " and ".join(map(cycle_label, missing))
            older = f", and neither was that of cycle {labels}"
    elif missing or found.windows_left_out:
        older = ", and neither were the older ones"
    if found.previous_unreadable:
        why = "this version cannot read the export that it was scored on"
    elif before.cycle in found.made_later:
        why = _MADE_LATER
    elif any(one.cycle == before.cycle for one in found.ended_before):
        why = "no export that a run of it read is there"
    else:
        why = "no export that it was scored on is there"
    return (
        f"The window of the previous cycle was not compared{older}, because {why}. "
        f"{_CAN_BE_MISSING}"
    )


def _for_another_reason(result: CycleResult) -> tuple[int, ...]:
    """The older windows that were not compared for another reason than the previous one."""
    found, before = result.deviations, result.previous_lock
    later = before is not None and before.cycle in found.made_later
    return tuple(one for one in found.windows_not_compared if (one in found.made_later) != later)


def _older_not_compared(found: Deviations, cycle: int) -> str:
    gone = "the export that it would be compared with is not there or cannot be read"
    why = _MADE_LATER if cycle in found.made_later else gone
    return (
        f"The window of cycle {cycle_label(cycle)} was not compared, because {why}. "
        f"{_CAN_BE_MISSING}"
    )


def _part_not_compared(found: PreviousWindow) -> str:
    """Which changes no report has, because the export that they would show against is gone."""
    first, second = cycle_label(found.instead_of), cycle_label(found.since)
    return (
        f"The changes to the window of cycle {cycle_label(found.cycle)} between the export of "
        f"cycle {first} and that of cycle {second} were not compared, because the first is not "
        f"there or cannot be read. {_CAN_BE_MISSING}"
    )


def _windows_left_out(cycles: tuple[int, ...]) -> str:
    """Which older windows have no days to compare."""
    labels = " and ".join(map(cycle_label, cycles))
    subject = (
        f"The window of cycle {labels} was"
        if len(cycles) == 1
        else f"The windows of cycles {labels} were"
    )
    return (
        f"{subject} not compared, because a lock record that gives its days is missing or cannot "
        f"be used. {_CAN_BE_MISSING}"
    )


def _some_are_gone(found: Deviations) -> bool:
    windows = [found.previous_window, *found.older_windows]
    return bool(found.history_removed) or any(one and one.no_longer_counted for one in windows)


def _found_deviations(found: Deviations, *, tables: bool) -> dict[str, str | None]:
    """What to say of each kind of deviation, by its name. None when there was none."""
    texts: dict[str, str | None] = {
        "missed Monday counts": None,
        "a late lock": None,
        "the standard plan": None,
        "rows dated after the lock date at the lock": None,
        "a late export": None,
        "missed runs of the daily expiry job": None,
        "history matches added or removed since the lock": None,
    }
    if found.missed_mondays:
        days = ", ".join(map(str, found.missed_mondays))
        texts["missed Monday counts"] = (
            f"Missed Monday counts: {len(found.missed_mondays)} ({days}). The next scheduled "
            f"count applied. {_monday_reasons(found)}"
        )
    if found.late_lock is not None:
        late = found.late_lock
        reason = "none was recorded" if late.reason is None else escape_outside(late.reason)
        texts["a late lock"] = (
            f"Late lock: the count of {late.stop_set_on} ended the previous cycle, and this cycle "
            f"locked on {late.lock_date}. Play between the previous window and the lock is "
            f"history that no cycle tests. Reason: {reason}"
        )
    if found.standard_plan_reason is not None:
        texts["the standard plan"] = (
            "The cycle locked with the standard plan, which tests no candidate, because "
            f"{REASON_TEXTS[found.standard_plan_reason]}"
        )
    if found.rows_after_lock_date:
        texts["rows dated after the lock date at the lock"] = (
            "Rows dated after the lock date in the lock's data, which the lock left out: "
            f"{found.rows_after_lock_date}"
        )
    if found.late_export is not None:
        late = found.late_export
        texts["a late export"] = (
            f"Late export: it was due at {_time(late.due)} and made at "
            f"{_time(late.exported_at)}. {_with_reason(found.reasons.late_export)}"
        )
    if found.missed_expiry_days:
        days = ", ".join(map(str, found.missed_expiry_days))
        texts["missed runs of the daily expiry job"] = (
            f"The daily job that ends old disputes and duplicate holds did not run on {days}. "
            f"Matches of the window that it would have settled: {found.overdue_window_matches}. "
            f"{_with_reason(found.reasons.missed_expiry)}"
        )
    if found.history_deleted is not None:
        texts["history matches added or removed since the lock"] = (
            "The history matches added or removed since the lock were not counted, because the "
            "export of the lock and the history made from it were deleted: "
            f"{RULES[found.history_deleted]} (`METHOD.md`, section 14)"
        )
    elif found.history_added or found.history_removed:
        used = "Ratings and tuned baselines use" if tables else "The locked release used"
        texts["history matches added or removed since the lock"] = (
            f"History matches since the lock: {found.history_added} added and "
            f"{found.history_removed} removed. {used} the history of the final export"
        )
    previous = found.previous_window
    if previous is not None:
        name = "changes to the previous window after its export"
        texts[name] = _window_changes(previous, "its export")
    for one in found.older_windows:
        since = one.since if previous is None or one.since is not None else previous.cycle
        after = "its export" if since == one.cycle else f"the export of cycle {cycle_label(since)}"
        name = f"changes to the window of cycle {cycle_label(one.cycle)} after {after}"
        texts[name] = _window_changes(one, after)
    return texts


def _window_changes(found: PreviousWindow, since: str) -> str | None:
    if not (found.no_longer_counted or found.newly_counted):
        return None
    result = (
        "That cycle's result stays as it was"
        if found.has_result
        else "That cycle has no locked result. Any report of a deviation run of it stays as it was"
    )
    return (
        f"The window of cycle {cycle_label(found.cycle)} since {since}: "
        f"{found.no_longer_counted} of its matches no longer count and {found.newly_counted} "
        f"count only now. A corrected match is in both numbers. {result}"
    )


def _changes(result: CycleResult) -> list[str]:
    now, before = result.lock, result.previous_lock
    title = heading(2, "Changes since the previous cycle")
    if before is None:
        first = now.cycle == 1
        return [
            title,
            paragraph(
                "This is the first cycle, so there is no earlier lock."
                if first
                else "No lock before this one counts, so there is none to compare with."
            ),
            *_label_changes(result),
        ]
    hashes = {
        f"The method ({code('METHOD.md')})": (now.method_sha256, before.method_sha256),
        f"The evaluation code ({code('src/open_evaluation/')})": (
            now.package_sha256,
            before.package_sha256,
        ),
        f"The engine release ({code('release.json')})": (
            now.release_json_sha256,
            before.release_json_sha256,
        ),
    }
    blocks = [
        title,
        paragraph(
            f"Between the lock of cycle {cycle_label(before.cycle)} and the lock of cycle "
            f"{cycle_label(now.cycle)}:"
        ),
        bullets(
            f"{name}: {'changed' if new != old else 'not changed'}"
            for name, (new, old) in hashes.items()
        ),
    ]
    label, original = cycle_label(before.cycle), code(correction_tag(before.cycle, 0))
    used = [
        correction_tag(one.cycle, one.number)
        for one in result.deviations.corrections
        if one.cycle == before.cycle
    ]
    if result.previous_corrected:
        blocks.append(
            paragraph(
                f"The lock of cycle {label} was corrected ({_tags(result.previous_corrected)}). "
                f"The comparison here is with its original record, {original}."
            )
        )
    elif used:
        blocks.append(
            paragraph(
                f"The lock of cycle {label} was corrected ({_tags(used)}). The comparison here is "
                "with the corrected record."
            )
        )
    elif before.cycle in result.deviations.untagged_corrections:
        blocks.append(
            paragraph(
                f"The private records hold a correction of the lock of cycle {label} that origin "
                f"does not have. The comparison here is with the original record, {original}."
            )
        )
    if result.changes:
        commits = ", ".join(map(code, result.changes))
        blocks.append(paragraph(f"Commits that touched the method or the code: {commits}."))
    else:
        blocks.append(paragraph("No commit touched the method or the code."))
    return [*blocks, *_label_changes(result)]


def _label_changes(result: CycleResult) -> list[str]:
    """The releases that changed only a label, each with its reason (METHOD.md section 9)."""
    before = result.previous_lock
    says = []
    for one in result.label_changes:
        file = code(record_file(one.number))
        sentences = [
            f"The move from {_engine_and_set(one.replaces)} to {_engine_and_set(one.release)} is a "
            "change of a label only. It changes no rating and no prediction."
        ]
        if one.before_previous and before is not None:
            sentences.append(f"It came before the lock of cycle {cycle_label(before.cycle)}.")
        sentences.append(
            f"Its reason is in the file {file}."
            if one.reason is None
            else f"Reason, from {file}: {escape_outside(one.reason)}"
        )
        says.append(paragraph(*sentences))
    return says


def _engine_and_set(release: Release) -> str:
    return f"engine {release.engine_version} with {code(release.parameter_set)}"


_FITTED = (
    "were fitted on the league and tournament play of one club, not on matches submitted through "
    "OPEN."
)


def _limitations(result: CycleResult) -> list[str]:
    """METHOD.md, "Limitations first", in short. A line that this cycle makes untrue is left out."""
    about_data = [
        "Players, organizers and partner apps choose what they submit, so the matches are not a "
        "random sample of play. Some matches count with no player's confirmation. Fabricated or "
        "one-sided submissions can get through, and no check here can prove that a match was "
        "played as it was reported.",
        "A match with an open or expired dispute is not scored, and a match that nobody confirmed "
        "never counts. So a match can be missing for a reason that is tied to its result.",
    ]
    between = "Play between a stopping date and the next lock is history that no cycle tests."
    groups = [text] if (text := untested(result)) else []
    if result.data.no_result is not None:
        return [heading(2, "Limitations"), bullets([*about_data, between, *groups])]
    items = [
        *about_data,
        "Groups of players who rarely meet others are rated against each other only. A closed "
        "group is rated level with everyone else, whatever its strength.",
        f"Every player starts at the same rating, {result.data.cfg.default_rating} in this "
        "release, so the engine predicts worst for new players.",
        "The win probability treats every point as independent, which fits side-out scoring only "
        "roughly. One calibration value for each scoring corrects the overall sharpness and "
        "nothing else.",
        "Within a day, the order of play comes from what was submitted and can be wrong.",
        "The same players recur across dates, so matches are not independent. The two-way "
        "interval allows for this and errs wide. Neither interval is exact.",
        "This is a replay of the final list of matches. Players saw ratings from the matches that "
        "were submitted at the time, and those can differ.",
        between,
        *groups,
        f"A cycle of about {TARGET} matches cannot show a small difference. In an earlier "
        "simulation of that size, the interval of a Brier score difference reached about 0.014 to "
        "each side.",
    ]
    if text := untuned(result):
        items.append(text)
    if (ran := result.release.parameter_set) in result.like_v1:
        same = "" if ran == "v1" else f"have the rating settings of {code('v1')}, which "
        items.append(f"The settings {code(ran)} {same}{_FITTED}")
    if ran in result.like_v2:
        same = "are" if ran == "v2" else f"have the rating settings of {code('v2')}, which are"
        items.append(
            f"The settings {code(ran)} {same} those of {code('v1')} in other rating units. "
            f"They {_FITTED}"
        )
    if ran in result.like_v1 | result.like_v2:
        items.append(
            f"The settings {code(ran)} were never fitted on singles or on rally matches. In "
            "singles the calibration value is the one from doubles, and the one for rally scoring "
            "is a chosen start and no fit."
        )
    if result.comparison is not None and not result.data.untested:
        items.append(
            "When the data do not show that a candidate is good enough, that does not show that "
            "it is worse. With this few matches, a candidate has to look clearly better to be "
            "shown not to be worse."
        )
    return [heading(2, "Limitations"), bullets(items)]
