# SPDX-License-Identifier: AGPL-3.0-or-later
"""The part of a report on monitoring (METHOD.md, section 12).

The public may know the counts that were monitored, the checkpoints, and whether each alarm
went off, with its finding. Every other field of a monitoring record stays private.
"""

from dataclasses import fields, replace
from datetime import UTC, date, datetime

import pytest

from notes_repo import OFF, QUIET, deviations_part, items, monitor_run
from open_evaluation.count import CountRun, GroupCounts
from open_evaluation.cycle_result import CycleResult
from open_evaluation.monitor_record import Checkpoint, MonitorRun
from open_evaluation.monitoring_report import Look, Monitoring, monitoring_blocks, summarize
from open_evaluation.notes import Note
from report_data import result_of
from test_cycle_report import HOSTILE, headings, part, report, shape

FIRST, SECOND, THIRD = date(2027, 3, 15), date(2027, 3, 22), date(2027, 3, 29)
TITLE = "Monitoring of the open window"
ABOUT = (
    "At each weekly count of an open window, the locked release is scored on the matches so far "
    "(`METHOD.md`, section 12). These interim scores stay private. So this part only says what "
    "was monitored and whether an alarm went off."
)
RULE = "The alarm is checked once at each of 100, 200 and 300 scored matches."
MEANING = (
    "An alarm means investigate. It ships nothing, closes no window early and changes no rule."
)


@pytest.fixture(scope="module")
def result() -> CycleResult:
    return result_of()


def count(day: date) -> CountRun:
    return CountRun(
        cycle=1,
        run_at=datetime(day.year, day.month, day.day, 8, tzinfo=UTC),
        data_version="a" * 12,
        matches_sha256="a" * 64,
        rows_after_run_date=0,
        eligible_in_window=0,
        eligible_by_group=GroupCounts(0, 0, 0, 0),
        missed_mondays=(),
        stop=None,
    )


def finding(checkpoint: int, text: str) -> Note:
    return Note(1, datetime(2027, 4, 1, tzinfo=UTC), "alarm", (), checkpoint, text)


COUNTS = tuple(map(count, (FIRST, SECOND, THIRD)))


# What the report is made from.


def test_only_what_may_be_public_has_a_field() -> None:
    assert {one.name for one in fields(Monitoring)} == {"monitored", "not_monitored", "looks"}
    assert {one.name for one in fields(Look)} == {"checkpoint", "count_date", "alarm", "finding"}


def test_each_count_and_each_look_is_told() -> None:
    runs = (monitor_run(COUNTS[0]), monitor_run(COUNTS[1], OFF, QUIET))
    notes = (finding(100, "An old one."), finding(200, "Of another."), finding(100, "Chance."))
    assert summarize(COUNTS, runs, notes) == Monitoring(
        monitored=(FIRST, SECOND),
        not_monitored=(THIRD,),
        looks=(Look(100, SECOND, True, "Chance."), Look(200, SECOND, False, None)),
    )


def test_an_alarm_without_a_note_has_no_finding() -> None:
    found = summarize(COUNTS[:1], (monitor_run(COUNTS[0], OFF),), (finding(200, "Other."),))
    assert found.looks == (Look(100, FIRST, True, None),)


def test_a_count_whose_export_was_gone_is_one_that_was_not_monitored() -> None:
    gone = replace(
        monitor_run(COUNTS[0]),
        export_kept=False,
        scored_matches=None,
        metrics=(),
        reliability=(),
        point_share=(),
    )
    found = summarize(COUNTS, (gone, monitor_run(COUNTS[1])), ())
    assert (found.monitored, found.not_monitored) == ((SECOND,), (FIRST, THIRD))


# Another value for every field of a record that must stay private.
OTHER = {
    "cycle": 7,
    "monitored_at": datetime(2028, 1, 1, tzinfo=UTC),
    "data_version": "f" * 12,
    "matches_sha256": "f" * 64,
    "scored_matches": 5,
    "metrics": (),
    "reliability": (),
    "point_share": (),
}
OTHER_LOOK = {"estimate": 0.5, "low": 0.4, "high": 0.6}


def test_no_other_field_of_a_record_changes_what_the_report_is_made_from() -> None:
    """A new field of a record has to be put on one side here."""
    public = {"count_date", "export_kept", "checkpoints"}
    assert {one.name for one in fields(MonitorRun)} == OTHER.keys() | public
    assert {one.name for one in fields(Checkpoint)} == OTHER_LOOK.keys() | {"matches", "alarm"}
    run = monitor_run(COUNTS[0], OFF, QUIET)
    expected = summarize(COUNTS, (run,), ())
    assert expected.monitored
    for name, value in OTHER.items():
        assert getattr(run, name) != value
        assert summarize(COUNTS, (replace(run, **{name: value}),), ()) == expected
    for name, value in OTHER_LOOK.items():
        looks = (replace(OFF, **{name: value}), QUIET)
        assert summarize(COUNTS, (replace(run, checkpoints=looks),), ()) == expected


# The words.


def test_a_cycle_without_a_count_is_told_so() -> None:
    assert monitoring_blocks(Monitoring()) == [
        f"### {TITLE}",
        ABOUT,
        "No weekly count of this cycle is recorded, so nothing was monitored.",
    ]


def test_counts_with_no_checkpoint() -> None:
    assert monitoring_blocks(Monitoring((FIRST, SECOND))) == [
        f"### {TITLE}",
        ABOUT,
        "Counts that were monitored: 2027-03-15, 2027-03-22.",
        f"{RULE} None of these was reached at a monitored count.",
    ]


def test_checkpoints_with_no_alarm() -> None:
    looks = (Look(100, FIRST, False), Look(200, THIRD, False), Look(300, THIRD, False))
    assert monitoring_blocks(Monitoring((FIRST, SECOND, THIRD), (), looks)) == [
        f"### {TITLE}",
        ABOUT,
        "Counts that were monitored: 2027-03-15, 2027-03-22, 2027-03-29.",
        f"{RULE} It was checked at 100 (the count of 2027-03-15), 200 (the count of 2027-03-29) "
        "and 300 (the count of 2027-03-29). No alarm went off.",
    ]


def test_alarms_with_their_findings_and_a_count_that_was_not_monitored() -> None:
    looks = (Look(100, FIRST, True, "It was chance."), Look(200, THIRD, True, "A `new` ball."))
    assert monitoring_blocks(Monitoring((FIRST, THIRD), (SECOND,), looks)) == [
        f"### {TITLE}",
        ABOUT,
        "Counts that were monitored: 2027-03-15, 2027-03-29.",
        f"{RULE} It was checked at 100 (the count of 2027-03-15) and 200 (the count of "
        f"2027-03-29). The alarm went off at 100 and 200. {MEANING}",
        "- The alarm at 100 scored matches, at the count of 2027-03-15. What the investigation "
        "found: It was chance.\n"
        "- The alarm at 200 scored matches, at the count of 2027-03-29. What the investigation "
        "found: A \\`new\\` ball.\n"
        "- Counts that were not monitored: 2027-03-22",
    ]


def test_one_alarm_among_other_looks() -> None:
    looks = (Look(100, FIRST, False), Look(200, FIRST, True, "Chance."), Look(300, FIRST, False))
    blocks = monitoring_blocks(Monitoring((FIRST,), (), looks))
    assert f"The alarm went off at 200. {MEANING}" in blocks[3]
    assert items(blocks[4]) == [
        "The alarm at 200 scored matches, at the count of 2027-03-15. What the investigation "
        "found: Chance."
    ]


def test_an_alarm_without_a_finding_says_so() -> None:
    blocks = monitoring_blocks(Monitoring((FIRST,), (), (Look(100, FIRST, True),)))
    assert items(blocks[4]) == [
        "The alarm at 100 scored matches, at the count of 2027-03-15. No finding is recorded"
    ]


def test_no_count_was_monitored() -> None:
    assert monitoring_blocks(Monitoring((), (FIRST, SECOND))) == [
        f"### {TITLE}",
        ABOUT,
        "No count of this cycle was monitored, so no alarm was checked.",
        "- Counts that were not monitored: 2027-03-15, 2027-03-22",
    ]


# The report.


def test_the_part_stands_before_the_other_runs(result: CycleResult) -> None:
    text = report(result)
    assert headings(deviations_part(text), 3) == [TITLE, "Other runs of this cycle"]
    assert items(part(text, "Deviations")) == []
    looks = (Look(100, FIRST, True, "Chance."),)
    text = report(replace(result, monitoring=Monitoring((FIRST,), (SECOND,), looks)))
    assert headings(deviations_part(text), 3) == [TITLE, "Other runs of this cycle"]
    assert len(items(part(text, "Deviations"))) == 2


def test_a_hostile_finding_cannot_change_the_document(result: CycleResult) -> None:
    plain, hostile = (
        report(replace(result, monitoring=Monitoring((FIRST,), (), (Look(100, FIRST, True, one),))))
        for one in ("Plain.", HOSTILE)
    )
    assert shape(hostile) == shape(plain)
    assert headings(hostile) == headings(plain)
    assert "\\#\\# Passed" in hostile
    assert "https://example" not in hostile
