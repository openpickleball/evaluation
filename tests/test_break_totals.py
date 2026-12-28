# SPDX-License-Identifier: AGPL-3.0-or-later
"""The running totals by longest break over all cycles, by hand (METHOD.md, section 11)."""

import csv
import io
import math
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from open_evaluation.break_totals import (
    BreakRecord,
    BreakRecordError,
    BreakTotals,
    Cell,
    CycleRelease,
    GroupSums,
    GroupTotal,
    add_up,
    parse_record,
)
from open_evaluation.breaks import GROUPS
from open_evaluation.cycle_report import render
from open_evaluation.cycle_result import CycleResult
from open_evaluation.score_record import FORMAT, ScoreRecord
from open_evaluation.typed_json import encode
from report_data import deviation, result_of
from score_data import RELEASE

SHORT, WEEKS, MONTH = "0 to 7", "8 to 14", "15 to 30"


def record(cycle: int, sizes: Mapping[str, int], shown: Sequence[str] = ()) -> BreakRecord:
    """A cycle whose tables have all its matches, and each group that is shown.

    The error of every match is the number of its cycle, and its Brier score a tenth of it.
    """
    return BreakRecord(
        format=1,
        cycle=cycle,
        engine_version=RELEASE.engine_version,
        parameter_set=RELEASE.parameter_set,
        groups=tuple(
            GroupSums(
                name=name,
                matches=(many := sizes.get(name, 0)),
                shown=name in shown,
                share_mae_sum=float(cycle * many),
                brier_sum=cycle * many / 10,
            )
            for name in GROUPS
        ),
        cells=tuple(
            Cell(name, sizes[name], (1, *(int(name == one) for one in shown)))
            for name in GROUPS
            if sizes.get(name)
        ),
    )


def of(found: BreakTotals, name: str) -> GroupTotal:
    [one] = [one for one in found.groups if one.name == name]
    return one


def counts(found: BreakTotals, name: str) -> tuple[int, int]:
    """The matches in the total, and those that wait."""
    return of(found, name).matches, of(found, name).waiting


def test_a_shown_group_joins_at_once() -> None:
    first = record(1, {SHORT: 40, WEEKS: 20}, [SHORT, WEEKS])
    second = record(2, {SHORT: 60, WEEKS: 20}, [SHORT, WEEKS])
    found = add_up([first, second])
    assert [one.name for one in found.groups] == [*GROUPS]
    assert counts(found, SHORT) == (100, 0)
    assert of(found, SHORT).share_mae == pytest.approx((40 * 1 + 60 * 2) / 100)
    assert of(found, SHORT).brier == pytest.approx((40 * 0.1 + 60 * 0.2) / 100)
    assert of(found, MONTH) == GroupTotal(MONTH, 0, 0, None, None)
    assert [one.cycle for one in found.cycles] == [1, 2]
    assert {(one.engine_version, one.parameter_set) for one in found.cycles} == {("1.0.0", "v1")}


def test_small_groups_wait_until_they_are_twenty() -> None:
    """In each cycle the rest of the hidden ones are 20 or more."""
    records = [record(n, {SHORT: 60, WEEKS: 7, MONTH: 25}, [SHORT, MONTH]) for n in (1, 2, 3)]
    records = [replace(one, cells=(*one.cells, Cell(GROUPS[4], 40, (1, 0, 0)))) for one in records]
    assert [counts(add_up(records[:n]), WEEKS) for n in (1, 2, 3)] == [(0, 7), (0, 14), (21, 0)]
    assert of(add_up(records), WEEKS).share_mae == pytest.approx(2.0)
    assert of(add_up(records[:2]), WEEKS).share_mae is None


def test_those_who_wait_do_not_join_with_a_shown_group() -> None:
    """Five wait, and then thirty are shown. The total less those thirty would be the five."""
    records = [
        record(1, {SHORT: 40, WEEKS: 5, MONTH: 15}, [SHORT]),
        record(2, {SHORT: 40, WEEKS: 30}, [SHORT, WEEKS]),
        record(3, {SHORT: 40, WEEKS: 15, MONTH: 15}, [SHORT]),
    ]
    assert [counts(add_up(records[:n]), WEEKS) for n in (1, 2, 3)] == [(0, 5), (30, 5), (50, 0)]
    assert of(add_up(records), WEEKS).share_mae == pytest.approx((30 * 2 + 5 * 1 + 15 * 3) / 50)


def test_two_groups_that_hide_each_other_wait_together() -> None:
    """All matches less the large group are 5 more in every cycle, and 20 after the fourth."""
    records = [record(n, {SHORT: 40, WEEKS: 5}) for n in (1, 2, 3, 4)]
    found = [add_up(records[:n]) for n in (1, 2, 3, 4)]
    assert [counts(one, SHORT) for one in found] == [(0, 40), (0, 80), (0, 120), (160, 0)]
    assert [counts(one, WEEKS) for one in found] == [(0, 5), (0, 10), (0, 15), (20, 0)]


def test_the_group_with_the_most_waiting_comes_first() -> None:
    """Either of the two could join alone, and both would leave the ten of the third."""
    one = record(1, {SHORT: 30, WEEKS: 40, MONTH: 10})
    found = add_up([one])
    assert (counts(found, WEEKS), counts(found, SHORT)) == ((40, 0), (0, 30))
    equal = add_up([record(1, {SHORT: 30, WEEKS: 30, MONTH: 10})])
    assert (counts(equal, SHORT), counts(equal, WEEKS)) == ((30, 0), (0, 30))


def test_a_later_cycle_changes_a_total_only_by_what_joins() -> None:
    sizes = ({SHORT: 40, WEEKS: 6, MONTH: 16}, {SHORT: 33, WEEKS: 9, MONTH: 12})
    records = [record(n + 1, sizes[n % 2], [SHORT]) for n in range(7)]
    # Thirds are no exact numbers, so another order of adding would show.
    records = [
        replace(
            one,
            groups=tuple(
                replace(each, share_mae_sum=each.share_mae_sum / 3, brier_sum=each.brier_sum / 7)
                for each in one.groups
            ),
        )
        for one in records
    ]
    joined = 0
    for last in range(1, len(records)):
        before, after = add_up(records[:last]), add_up(records[: last + 1])
        assert after.cycles[:last] == before.cycles
        for name in GROUPS:
            old, new = of(before, name), of(after, name)
            if old.matches == new.matches:
                assert (old.share_mae, old.brier) == (new.share_mae, new.brier)
            else:
                joined += 1
                assert new.matches - old.matches >= 20
            assert old.matches + old.waiting <= new.matches + new.waiting
        assert add_up(records[:last]) == before
    assert joined >= 8


def test_no_cycle_gives_empty_totals() -> None:
    assert add_up([]) == BreakTotals(
        tuple(GroupTotal(name, 0, 0, None, None) for name in GROUPS), ()
    )


# The reading of a record.

PUBLIC = ScoreRecord(
    format=FORMAT,
    cycle=1,
    lock_commit="4" * 40,
    decided_at=datetime(2027, 4, 13, 13, tzinfo=UTC),
    data_version="a" * 12,
    matches_sha256="a" * 64,
    scored_matches=45,
    candidate_predictions_sha256=None,
    criteria=(),
    outcome="no-candidate",
    locked_release=RELEASE,
    ship=None,
    files={},
)
GOOD = record(1, {SHORT: 40, WEEKS: 5}, [SHORT])


def first_group(**changes: object) -> BreakRecord:
    return replace(GOOD, groups=(replace(GOOD.groups[0], **changes), *GOOD.groups[1:]))


def first_cell(**changes: object) -> BreakRecord:
    return replace(GOOD, cells=(replace(GOOD.cells[0], **changes), *GOOD.cells[1:]))


def test_a_record_reads_back() -> None:
    assert parse_record(encode(GOOD), PUBLIC) == GOOD


@pytest.mark.parametrize(
    "damaged",
    [
        b"",
        b"{}",
        b"\xff\xfe",
        encode(GOOD)[:-20],
        encode(GOOD).replace(b'"brier_sum"', b'"brier"'),
        encode(GOOD).replace(b"4.0", b"1e999"),
        encode(replace(GOOD, format=2)),
        encode(replace(GOOD, cycle=2)),
        encode(replace(GOOD, engine_version="9.9.9")),
        encode(replace(GOOD, parameter_set="other")),
        encode(replace(GOOD, groups=GOOD.groups[::-1])),
        encode(replace(GOOD, groups=GOOD.groups[1:])),
        encode(replace(GOOD, cells=GOOD.cells[1:])),
        encode(first_group(matches=39)),
        encode(first_group(matches=-40)),
        encode(first_group(shown=False)),
        encode(first_group(share_mae_sum=-1.0)),
        encode(first_group(brier_sum=41.0)),
        encode(first_cell(size=39)),
        encode(first_cell(size=0)),
        encode(
            replace(GOOD, cells=(Cell(SHORT, 20, (1, 1)), Cell(SHORT, 20, (1, 1)), GOOD.cells[1]))
        ),
        encode(first_cell(group="no group")),
        encode(first_cell(factors=(1,))),
        encode(replace(GOOD, groups=(GOOD.groups[0], replace(GOOD.groups[1], shown=True)))),
    ],
)
def test_a_damaged_record_is_refused(damaged: bytes) -> None:
    with pytest.raises(BreakRecordError):
        parse_record(damaged, PUBLIC)


def test_a_record_of_other_matches_than_the_public_result_is_refused() -> None:
    with pytest.raises(BreakRecordError):
        parse_record(encode(GOOD), replace(PUBLIC, scored_matches=46))


def test_the_sums_are_exact_after_the_file() -> None:
    third = first_group(share_mae_sum=math.fsum([0.1] * 40))
    [found] = [add_up([parse_record(encode(third), PUBLIC)])]
    assert found == add_up([third])


# The report.


@pytest.fixture(scope="module")
def result() -> CycleResult:
    return result_of()


TOTALS = BreakTotals(
    groups=(
        GroupTotal(SHORT, 65, 0, 0.12345, 0.2),
        GroupTotal(WEEKS, 0, 7, None, None),
        *(GroupTotal(name, 0, 0, None, None) for name in GROUPS[2:]),
    ),
    cycles=(CycleRelease(1, "1.0.0", "v1"), CycleRelease(3, "1.1.0", "v2")),
)


def text_of(result: CycleResult) -> str:
    """The part of the report about breaks."""
    return render(result)["report.md"].split("\n### By longest break\n")[1].split("\n#")[0]


def lines_of(result: CycleResult) -> list[dict[str, str]]:
    rows = csv.DictReader(io.StringIO(render(result)["information.csv"]))
    return [one for one in rows if one["table"] == "break_total"]


def test_the_report_has_the_totals_and_the_release_of_each_cycle(result: CycleResult) -> None:
    text = text_of(replace(result, break_totals=TOTALS))
    assert "| 0 to 7 | 65 | 0.1235 | 0.2000 | 0 |" in text
    assert "| 8 to 14 | 0 | no matches | no matches | 7 |" in text
    assert "- Cycle 1: engine `1.0.0` with the settings `v1`" in text
    assert "- Cycle 3: engine `1.1.0` with the settings `v2`" in text
    assert "a total mixes them" in text
    assert "no interval, because that would need the matches of the earlier cycles" in text
    assert "wait" in text


def test_the_table_of_numbers_has_the_totals_with_every_digit(result: CycleResult) -> None:
    lines = lines_of(replace(result, break_totals=TOTALS))
    assert len(lines) == 3 * len(GROUPS)
    found = {(one["group"], one["measure"]): (one["count"], one["value"]) for one in lines}
    assert found[SHORT, "share_mae"] == ("65", "0.12345")
    assert found[SHORT, "brier"] == ("65", "0.2")
    assert found[SHORT, "waiting"] == ("0", "")
    assert found[WEEKS, "brier"] == ("0", "")
    assert found[WEEKS, "waiting"] == ("7", "")
    assert not any(one["two_way_low"] or one["by_date_low"] or one["hidden"] for one in lines)


@pytest.mark.parametrize(
    ("unread", "words"),
    [
        ((2,), "the private record of cycle 2 is missing or damaged"),
        ((1, 2, 4), "the private records of cycles 1, 2 and 4 are missing or damaged"),
    ],
)
def test_a_report_without_totals_names_the_cycles(
    unread: tuple[int, ...], words: str, result: CycleResult
) -> None:
    one = replace(result, break_totals=BreakTotals((), (), unread))
    assert words in text_of(one)
    assert "Matches that wait" not in text_of(one)
    assert not lines_of(one)


def test_a_report_says_when_the_totals_could_not_be_worked_out(result: CycleResult) -> None:
    assert result.break_totals is None
    assert "they could not be worked out" in text_of(result)
    assert not lines_of(result)


def test_a_deviation_names_the_official_report(result: CycleResult) -> None:
    one = deviation(result)
    assert "official report" in text_of(one)
    assert "could not be worked out" not in text_of(one)
    assert not lines_of(one)
    with pytest.raises(ValueError, match="totals"):
        deviation(result, break_totals=TOTALS)
