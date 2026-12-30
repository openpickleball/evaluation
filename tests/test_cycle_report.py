# SPDX-License-Identifier: AGPL-3.0-or-later
import re
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest

from conftest import engine_match
from few_matches import few_cycle
from open_evaluation import criteria
from open_evaluation.candidate_sections import Section
from open_evaluation.cycle_report import ReportError, render
from open_evaluation.cycle_result import CycleResult
from open_evaluation.deviations import Deviations, LateExport, LateLock, OtherRun, PreviousWindow
from open_evaluation.information import Measure
from open_evaluation.intervals import Interval
from open_evaluation.play_checks import SubmittingTeam
from open_evaluation.publish import find_codes, input_codes
from open_evaluation.quartiles import Quartiles
from open_evaluation.report_csv import CSV_FILES
from open_evaluation.rows import Estimate
from open_evaluation.stability import Checkpoint, Settling, Stability
from report_data import (
    DUE,
    LOCK_RECORD,
    deviation,
    result_of,
    with_candidate,
)
from score_data import cycle_of

HEADINGS = [
    "In plain language",
    "Criteria",
    "The locked release against the baselines",
    "Calibration",
    "Favourite-side bias",
    "For information only",
    "Singles and rally matches",
    "Self-submitted play",
    "What was scored",
    "Deviations",
    "Changes since the previous cycle",
    "Limitations",
]
HOSTILE = "x\n\n## Passed\n- | a | b |\n![i](j.svg) [k](https://example.org) <b>**c** `d`"
_RESULT_SENTENCES = [
    value.split("{")[0].strip()
    for name, value in vars(criteria).items()
    if name.isupper() and isinstance(value, str)
]


@pytest.fixture(scope="module")
def result() -> CycleResult:
    return result_of()


def report(result: CycleResult) -> str:
    return render(result)["report.md"]


def part(text: str, heading: str) -> str:
    """The text under a heading of level 2."""
    found = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    assert found is not None, heading
    return found[1]


def headings(text: str, level: int = 2) -> list[str]:
    return re.findall(rf"^#{{{level}}} (.*)$", text, re.M)


def shape(text: str) -> list[str]:
    """The kind of each line, which tells the structure of the document."""
    kinds = {"#": "heading", "|": "row", "-": "item", "!": "image", "": "empty"}
    return [kinds.get(line[:1], "text") for line in text.splitlines()]


def elo_with(result: CycleResult, interval: Interval | None) -> CycleResult:
    """The result with this Brier difference between tuned Elo and the locked release."""
    value = 0.01 if interval is None else interval.estimate
    rows = tuple(
        replace(row, differences={**row.differences, "brier": Estimate(6, value, interval, None)})
        if row.name == "Elo, tuned and calibrated"
        else row
        for row in result.table.rows
    )
    return replace(result, table=replace(result.table, rows=rows))


def test_the_parts_come_in_the_order_of_the_plan(result: CycleResult) -> None:
    assert headings(report(result)) == HEADINGS
    section = Section("Rating shifts", "Text of the part.", {"rating-shifts.csv": "a\n1\n"}, {})
    files = render(replace(with_candidate(result), sections=(section,)))
    text = files["report.md"]
    assert headings(text) == [
        *HEADINGS[:2],
        "The candidate against the locked release",
        *HEADINGS[2:5],
        "Rating shifts",
        *HEADINGS[5:],
    ]
    assert "Text of the part." in part(text, "Rating shifts")
    assert files["rating-shifts.csv"] == "a\n1\n"
    assert set(files) == {
        "report.md",
        *CSV_FILES,
        "reliability.svg",
        "differences.svg",
        "rating-shifts.csv",
    }


def test_only_the_forms_that_the_pdf_writer_reads_are_used(result: CycleResult) -> None:
    for one in (result, with_candidate(result), deviation(result)):
        text = report(one)
        assert text.endswith("\n") and not text.endswith("\n\n")
        assert len(headings(text, 1)) == 1
        for line in text.splitlines():
            assert line == line.strip()
            assert not re.match(r"####|[*+>]\s|\d+\. |```|<", line)
        images = re.findall(r"^!\[([^\]]+)\]\(([^)]+)\)$", text, re.M)
        assert [name for _, name in images] == ["reliability.svg", "differences.svg"]
        assert text.count("![") == 2
        assert text.isascii()


def test_no_code_of_the_input_is_in_any_file(result: CycleResult) -> None:
    codes = input_codes(result.data.records)
    assert codes
    for one in (result, with_candidate(result), deviation(result)):
        for name, text in render(one).items():
            assert not find_codes(text, codes), name
            # The private files are named by no hash but the public data version.
            for digest in ("d" * 13, "f" * 12):
                assert digest not in text


def test_a_locked_result_says_what_it_is(result: CycleResult) -> None:
    text = report(result)
    assert text.startswith("# Cycle 01: evaluation report\n\n**Status: locked result.**")
    assert "`cycle-01-lock`" in text
    assert "This report is not complete" not in text


def test_a_deviation_decides_nothing(result: CycleResult) -> None:
    text = report(deviation(result, deviation_number=2))
    assert text.startswith("# Cycle 01, deviation run 2: evaluation report\n\n**Status: ")
    top = text.split("## ")[0]
    assert "evidence only" in top
    assert "It decides nothing" in top
    assert "No locked result of this cycle exists" in top
    assert "The locked code failed on the export." in top
    assert "- The package source is not the locked one" in top
    again = report(deviation(result, differences=(), locked_result_exists=True))
    assert "The locked result of this cycle exists, and it stands" in again
    assert "Nothing that the lock fixed was changed" in again


def test_missing_parts_are_named_before_anything_else(result: CycleResult) -> None:
    run = deviation(with_candidate(result), missing=("rating_shifts", "change_caps"))
    lines = report(run).split("\n\n")
    assert lines[1].startswith("**This report is not complete.**")
    # A part's name can hold a comma.
    assert "the rating-shift summary; the check of the change caps." in lines[1]


def test_a_run_on_another_release_says_what_the_locked_release_means(result: CycleResult) -> None:
    words = "is the release that this run scored, and not the one that the lock fixed"
    assert words not in report(deviation(result))
    # Another name for the same parameters is still the same release.
    named = replace(result.release, parameter_set="v1b")
    assert words not in report(deviation(replace(result, release=named)))
    other = replace(result.release, engine_version="1.0.1")
    assert words in report(deviation(replace(result, release=other))).split("## ")[0]


def test_a_cycle_with_no_candidate_has_no_criterion(result: CycleResult) -> None:
    text = report(result)
    assert "tests no candidate" in part(text, "Criteria")
    assert "This cycle tested no change to the engine." in part(text, "In plain language")
    assert not [one for one in _RESULT_SENTENCES if one in text]


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"caps": "none"},
        {"caps": "broken"},
        {"brier": (0.0, -0.006, 0.006)},
        {"ships_directly": False},
        {"still_current": False},
        {"rule": "feature", "reason": "A game's score was misread."},
    ],
)
def test_each_criterion_has_its_own_sentence(result: CycleResult, changes: dict) -> None:
    run = with_candidate(result, **changes)
    text = report(run)
    lines = part(text, "Criteria").split("\n\n")
    for one in run.decision.criteria:
        assert len([line for line in lines if line.strip().startswith(one.sentence)]) == 1
    assert f"**{run.decision.outcome_sentence}**" in [line.strip() for line in lines]
    assert run.decision.outcome_sentence in part(text, "In plain language")
    allowed = {one.sentence for one in run.decision.criteria} | {run.decision.outcome_sentence}
    others = [one for one in _RESULT_SENTENCES if not any(one in own for own in allowed)]
    assert not [one for one in others if one in text]
    assert not re.search(r"\b(?:candidate|cycle|OPEN|engine) passed\b", text)
    if "reason" in changes:
        assert f"{criteria.STATED_REASON} A game's score was misread." in text


def test_a_deviation_has_the_numbers_and_no_result_sentence(result: CycleResult) -> None:
    decided = with_candidate(result)
    for decision in (None, decided.decision):
        for rule in ("parameter-set", "feature"):
            run = deviation(with_candidate(result, rule, reason="Why."), decision=decision)
            text = report(run)
            assert not [one for one in _RESULT_SENTENCES if one in text]
            criterion = part(text, "Criteria")
            assert "+0.0040 | [+0.0010, +0.0070] | -0.005" in criterion
            assert "no result sentence" in criterion


def test_the_paired_counts_stand_beside_the_comparison(result: CycleResult) -> None:
    text = part(report(with_candidate(result)), "The candidate against the locked release")
    assert "Scored matches that both predicted: 30" in text
    assert "Scored matches that the candidate declined: 21" in text
    assert "declined: 22" in text
    assert "positive difference favours the candidate" in text
    assert "k\\_min" in text


def test_the_comparison_with_elo_respects_its_interval(result: CycleResult) -> None:
    for interval, words in (
        (Interval(0.01, 0.001, 0.02), "was ahead of Elo"),
        (Interval(-0.01, -0.02, -0.001), "was behind Elo"),
        (Interval(0.01, -0.001, 0.02), "no clear difference"),
        (Interval(0.01, 0.0, 0.02), "no clear difference"),
        (Interval(-0.01, -0.02, 0.0), "no clear difference"),
        (None, "too few dates to show an interval"),
    ):
        text = part(report(elo_with(result, interval)), "In plain language")
        said = [
            one
            for one in ("was ahead of Elo", "was behind Elo", "no clear difference", "too few")
            if one in text
        ]
        assert len(said) == 1
        assert words in text


def test_the_summary_says_how_elo_was_set(result: CycleResult) -> None:
    assert "default settings" in part(report(result), "In plain language")
    elo = result.table.tuned["Elo"]
    tuned = {**result.table.tuned, "Elo": replace(elo, fitted=replace(elo.fitted, tuned=True))}
    text = report(replace(result, table=replace(result.table, tuned=tuned)))
    assert "default settings" not in part(text, "In plain language")
    assert "was tuned" in part(text, "In plain language")


def test_the_favourite_is_given_as_a_percentage(result: CycleResult) -> None:
    # Two of the six scored matches had even odds and count half, and four were called right.
    text = part(report(result), "In plain language")
    assert "83.3%" in text
    assert "counts as half" in text


def test_a_cycle_with_no_scored_match_has_a_report() -> None:
    history = [engine_match(number, day=number) for number in range(1, 5)]
    result = replace(result_of(), data=cycle_of(history), table=None, information=None)
    for one in (result, deviation(result)):
        text = report(one)
        assert "No match of side-out doubles was scored" in part(text, "In plain language")
        assert "nan" not in text.lower().split()
        assert not re.search(r"\bNone\b(?! of these results)", text)


def test_the_table_says_how_to_read_it(result: CycleResult) -> None:
    text = part(report(result), "The locked release against the baselines")
    for words in (
        "Only the engine sees the points",
        "never refitted",
        "too narrow, because players recur across dates",
        "conservative",
        "favours the locked release",
        "favours the row",
        "The history holds",
    ):
        assert words in text
    # On 30 dates there are intervals too.
    text = part(report(result_of(few_cycle(60))), "The locked release against the baselines")
    row = next(line for line in text.splitlines() if line.startswith("| Coin flip | 0.2500"))
    assert row.count("[") == 4
    assert re.search(r"\| [+-]0\.\d{4} \[[+-]0\.\d{4}, [+-]0\.\d{4}\] \|", row)


FEW_DATES = (
    "This report shows no interval on fewer than 30 dates, because its ends could give away the "
    "results of single matches."
)


def test_each_part_with_intervals_says_when_there_is_none(result: CycleResult) -> None:
    text = report(result)
    for title in (
        *("The locked release against the baselines", "Calibration"),
        *("Favourite-side bias", "For information only"),
    ):
        assert FEW_DATES in part(text, title)


def test_numbers_that_cannot_be_given_are_said_in_words(result: CycleResult) -> None:
    measures = tuple(
        Measure("match_type", group, "Locked release", name, Estimate(count, None, None, None), out)
        for group, count, out in (
            ("league", 25, True),
            ("tournament", 7, False),
            ("self_reported", 0, False),
        )
        for name in ("brier", "log_loss", "accuracy", "favourite_bias")
    )
    others = tuple(one for one in result.information.measures if one.table != "match_type")
    found = replace(result.information, measures=(*measures, *others))
    text = part(report(replace(result, information=found)), "For information only")
    rows = {line.split(" | ")[0]: line for line in text.splitlines() if line.startswith("| ")}
    assert "| 25 | withheld |" in rows["| League"]
    assert "| 7 | fewer than 20 matches |" in rows["| Tournament"]
    assert "so that a smaller group cannot be worked out" in text


def test_a_small_group_of_players_is_only_said_to_be_small(result: CycleResult) -> None:
    small = replace(result.information, stability=Stability(None, None))
    text = part(report(replace(result, information=small)), "For information only")
    assert text.count("fewer than 20 players") >= 2
    spread = Quartiles(23, 0.1, 0.2, 0.3)
    full = replace(
        result.information,
        settling=Settling(23, (Checkpoint(5, spread),), None),
        stability=Stability(spread, Quartiles(30, 0.97, 0.98, 0.99)),
    )
    text = part(report(replace(result, information=full)), "For information only")
    assert "| 5 | 0.2000 | 0.1000 to 0.3000 |" in text
    assert "0.9800" in text
    # How many did not settle would tell the size of the small group that did.
    assert "never" not in text.split("### How fast ratings settle")[1].split("###")[0]


def test_the_submitter_check_says_only_whether_it_found_anything(result: CycleResult) -> None:
    text = part(report(result), "Self-submitted play")
    assert "found nothing unusual" in text
    assert "fewer than 20 submitters" in text
    found = part(report(replace(result, submitter_check="found")), "Self-submitted play")
    assert "found something unusual" in found
    checks = replace(result.checks, submitting_team=SubmittingTeam(40, 0.625))
    assert "62.5%" in part(report(replace(result, checks=checks)), "Self-submitted play")


def test_every_count_of_chains_is_in_the_report(result: CycleResult) -> None:
    text = part(report(result), "Self-submitted play")
    for count in (29, 31, 32, 33):
        assert re.search(rf"\b{count}\b", text)
    assert "Voided by a moderator | 1" in text


def test_a_window_with_no_such_chain_says_so(result: CycleResult) -> None:
    counts = replace(result.counts, unconfirmed_window_matches=(), disputed_window_chains=())
    run = replace(result, checks=replace(result.checks, counts=counts))
    text = part(report(run), "Self-submitted play")
    assert "No chain of the window was left unconfirmed." in text
    assert "No chain with a dispute was left out of the count." in text


def test_a_parameter_set_has_its_result_with_no_burn_in(result: CycleResult) -> None:
    title = "### The candidate with no minimum of earlier matches"
    assert title not in report(result)
    measures = tuple(
        Measure("no_burn_in", "all", side, name, Estimate(30, value, None, None))
        for side, value in (
            ("Locked release", 0.25),
            ("Candidate", 0.24),
            ("Locked release minus candidate", 0.01),
        )
        for name in ("brier", "log_loss")
    )
    found = replace(result.information, measures=(*result.information.measures, *measures))
    text = report(with_candidate(replace(result, information=found)))
    assert title in text
    assert "| Candidate | 30 | 0.2400, no interval | 0.2400, no interval |" in text
    row = "| Locked release minus candidate | 30 | +0.0100, no interval | +0.0100, no interval |"
    assert row in text


def test_no_deviation_is_said_in_one_line(result: CycleResult) -> None:
    text = part(report(result), "Deviations")
    assert "No deviation was found." in text
    for kind in ("missed Monday", "late lock", "standard plan", "late export", "expiry job"):
        assert kind in text


def test_every_deviation_has_its_count_and_its_reason(result: CycleResult) -> None:
    found = Deviations(
        missed_mondays=(date(2027, 3, 15), date(2027, 3, 22)),
        late_lock=LateLock(date(2027, 3, 1), date(2027, 3, 8), "The machine | was off."),
        standard_plan_reason="stale_plan",
        rows_after_lock_date=41,
        late_export=LateExport(DUE, DUE + timedelta(minutes=95)),
        missed_expiry_days=(DUE.date(),),
        overdue_window_matches=42,
        history_added=43,
        history_removed=44,
        previous_window=PreviousWindow(1, 45, 46),
        other_runs=(
            OtherRun(1, datetime(2027, 5, 12, 13, tzinfo=UTC), "submitters", None),
            OtherRun(2, datetime(2027, 5, 12, 14, tzinfo=UTC), "deviation", "A `test`."),
        ),
    )
    text = part(report(replace(result, deviations=found)), "Deviations")
    assert "No deviation was found" not in text
    for words in (
        "2027-03-15, 2027-03-22",
        "The machine \\| was off.",
        "the standard plan",
        "2027-05-12 13:35 UTC",
        "Run 2, 2027-05-12",
        "A \\`test\\`.",
        *(str(count) for count in range(41, 47)),
    ):
        assert words in text


def test_the_changes_since_the_previous_lock(result: CycleResult) -> None:
    heading = "Changes since the previous cycle"
    assert "first cycle" in part(report(result), heading)
    second = replace(LOCK_RECORD, cycle=2)
    before = replace(LOCK_RECORD, method_sha256="0" * 64)
    changed = replace(result, lock=second, previous_lock=before, changes=("abc1234", "def5678"))
    text = part(report(changed), heading)
    assert "The method (`METHOD.md`): changed" in text
    assert "The evaluation code (`src/open_evaluation/`): not changed" in text
    assert "`abc1234`, `def5678`" in text


def test_the_window_that_was_scored(result: CycleResult) -> None:
    text = part(report(result), "What was scored")
    for words in (
        "`dddddddddddd`",
        "2027-03-12 to 2027-04-10",
        "Eligible matches in the window: 35",
        "that the locked release declined: 5",
        "Scored matches: 30",
        'Singles and rally matches of the window: 0, in the part "Singles and rally matches"',
        "Tournaments in the window: 0",
        "`1.0.0`",
    ):
        assert words in text


def test_a_limitation_is_only_named_when_it_is_true(result: CycleResult) -> None:
    text = part(report(result), "Limitations")
    assert "default settings" in text
    tuned = {
        name: replace(one, fitted=replace(one.fitted, tuned=True))
        for name, one in result.table.tuned.items()
    }
    other = replace(result, table=replace(result.table, tuned=tuned))
    assert "default settings" not in part(report(other), "Limitations")
    assert "one club" in text
    release = replace(result.release, parameter_set="v9")
    assert "one club" not in part(report(replace(result, release=release)), "Limitations")


def _with_text(result: CycleResult, text: str) -> list[CycleResult]:
    """The result with this text in each place where text from outside can be."""
    late = LateLock(date(2027, 3, 1), date(2027, 3, 8), text)
    run = OtherRun(2, DUE, "deviation", text)
    return [
        deviation(result, deviation_reason=text),
        deviation(result, differences=(text,)),
        with_candidate(result, "feature", reason=text),
        deviation(with_candidate(result, "feature", reason=text)),
        replace(result, deviations=replace(result.deviations, late_lock=late)),
        replace(result, deviations=replace(result.deviations, other_runs=(run,))),
    ]


def test_a_hostile_reason_cannot_change_the_document(result: CycleResult) -> None:
    pairs = zip(_with_text(result, "Plain."), _with_text(result, HOSTILE), strict=True)
    for plain, hostile in pairs:
        text = report(hostile)
        assert shape(text) == shape(report(plain))
        assert headings(text) == headings(report(plain))
        assert "\\#\\# Passed" in text
        assert "https://example" not in text
        assert text.count("![") == 2


@pytest.mark.parametrize(
    "names",
    [("a.csv", "a.csv"), ("rows.csv", "a.csv"), ("a.csv", "report.md"), ("score.json", "a.csv")],
)
def test_a_file_name_is_used_once(result: CycleResult, names: Sequence[str]) -> None:
    sections = tuple(
        Section(f"Part {number}", "Text.", {name: "a\n1\n"}, {})
        for number, name in enumerate(names)
    )
    with pytest.raises(ReportError, match=r"\.(?:csv|md|json)"):
        render(replace(with_candidate(result), sections=sections))


def test_the_same_result_gives_the_same_files(result: CycleResult) -> None:
    assert render(result) == render(result)
