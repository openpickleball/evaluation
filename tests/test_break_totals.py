# SPDX-License-Identifier: AGPL-3.0-or-later
"""The running totals by longest break over all cycles, by hand (METHOD.md, section 11)."""

import csv
import io
import itertools
import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from open_evaluation import break_totals, few_batches, few_sums
from open_evaluation.break_totals import (
    BreakRecord,
    BreakRecordError,
    BreakTotals,
    Cell,
    CycleRelease,
    GroupSums,
    GroupTotal,
    JoinedBatch,
    add_up,
    parse_record,
    sealed,
)
from open_evaluation.breaks import GROUPS
from open_evaluation.cycle_report import render
from open_evaluation.cycle_result import CycleResult
from open_evaluation.score_record import FORMAT, ScoreRecord
from open_evaluation.typed_json import encode
from report_data import deviation, result_of
from score_data import RELEASE

SHORT, WEEKS, MONTH = "0 to 7", "8 to 14", "15 to 30"


def record(
    cycle: int,
    sizes: Mapping[str, int],
    shown: Sequence[str] = (),
    batches: Sequence[JoinedBatch] = (),
) -> BreakRecord:
    """A cycle whose tables have all its matches, and each group that is shown.

    The error of every match is the number of its cycle, and its Brier score a tenth of it.
    """
    return BreakRecord(
        format=1,
        cycle=cycle,
        run=2,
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
        batches=tuple(batches),
        sha256="",
    )


def in_turn(records: Sequence[BreakRecord]) -> tuple[list[BreakTotals], list[BreakRecord]]:
    """The totals of these cycles, scored in this order, and the records that they leave."""
    found, left = [], []
    for one in records:
        found.append(add_up(left, one))
        left.append(replace(one, batches=found[-1].batches))
    return found, left


def of(found: BreakTotals, name: str) -> GroupTotal:
    [one] = [one for one in found.groups if one.name == name]
    return one


def counts(found: BreakTotals, name: str) -> tuple[int, int]:
    """The matches in the total, and those that wait."""
    return of(found, name).matches, of(found, name).waiting


def test_a_shown_group_joins_at_once() -> None:
    first = record(1, {SHORT: 40, WEEKS: 20}, [SHORT, WEEKS])
    second = record(2, {SHORT: 60, WEEKS: 20}, [SHORT, WEEKS])
    found = add_up([first], second)
    assert [one.name for one in found.groups] == [*GROUPS]
    assert counts(found, SHORT) == (100, 0)
    assert of(found, SHORT).share_mae == pytest.approx((40 * 1 + 60 * 2) / 100)
    assert of(found, SHORT).brier == pytest.approx((40 * 0.1 + 60 * 0.2) / 100)
    assert of(found, MONTH) == GroupTotal(MONTH, 0, 0, None, None)
    assert [one.cycle for one in found.cycles] == [1, 2]
    assert {(one.engine_version, one.parameter_set) for one in found.cycles} == {
        ("1.0.0", RELEASE.parameter_set)
    }


def test_small_groups_wait_until_they_are_twenty() -> None:
    """In each cycle the rest of the hidden ones are 20 or more."""
    records = [record(n, {SHORT: 60, WEEKS: 7, MONTH: 25}, [SHORT, MONTH]) for n in (1, 2, 3)]
    records = [replace(one, cells=(*one.cells, Cell(GROUPS[4], 40, (1, 0, 0)))) for one in records]
    found, left = in_turn(records)
    assert [counts(one, WEEKS) for one in found] == [(0, 7), (0, 14), (21, 0)]
    assert [one.batches for one in left] == [(), (), (JoinedBatch(WEEKS, (1, 2, 3)),)]
    assert of(found[2], WEEKS).share_mae == pytest.approx(2.0)
    assert of(found[1], WEEKS).share_mae is None


def test_those_who_wait_do_not_join_with_a_shown_group() -> None:
    """Five wait, and then thirty are shown. The total less those thirty would be the five."""
    records = [
        record(1, {SHORT: 40, WEEKS: 5, MONTH: 15}, [SHORT]),
        record(2, {SHORT: 40, WEEKS: 30}, [SHORT, WEEKS]),
        record(3, {SHORT: 40, WEEKS: 15, MONTH: 15}, [SHORT]),
    ]
    found, _ = in_turn(records)
    assert [counts(one, WEEKS) for one in found] == [(0, 5), (30, 5), (50, 0)]
    assert of(found[2], WEEKS).share_mae == pytest.approx((30 * 2 + 5 * 1 + 15 * 3) / 50)


def test_two_groups_that_hide_each_other_wait_together() -> None:
    """All matches less the large group are 5 more in every cycle, and 20 after the fourth."""
    records = [record(n, {SHORT: 40, WEEKS: 5}) for n in (1, 2, 3, 4)]
    found, _ = in_turn(records)
    assert [counts(one, SHORT) for one in found] == [(0, 40), (0, 80), (0, 120), (160, 0)]
    assert [counts(one, WEEKS) for one in found] == [(0, 5), (0, 10), (0, 15), (20, 0)]


def test_the_group_with_the_most_waiting_comes_first() -> None:
    """Either of the two could join alone, and both would leave the ten of the third."""
    one = record(1, {SHORT: 30, WEEKS: 40, MONTH: 10})
    found = add_up([], one)
    assert (counts(found, WEEKS), counts(found, SHORT)) == ((40, 0), (0, 30))
    equal = add_up([], record(1, {SHORT: 30, WEEKS: 30, MONTH: 10}))
    assert (counts(equal, SHORT), counts(equal, WEEKS)) == ((30, 0), (0, 30))


def test_old_waiting_matches_join_while_their_group_is_shown() -> None:
    """Fifteen and ten wait, and the third cycle shows forty of the group itself."""
    records = [
        record(1, {SHORT: 40, WEEKS: 15, MONTH: 19}, [SHORT]),
        record(2, {SHORT: 40, WEEKS: 4, MONTH: 19}, [SHORT]),
        record(3, {SHORT: 40, WEEKS: 40}, [SHORT, WEEKS]),
        record(4, {SHORT: 40, WEEKS: 6, MONTH: 19}, [SHORT]),
        record(5, {SHORT: 45}, [SHORT]),
    ]
    # Cycle 4 had no totals, so it left nothing joined. Cycle 5 has no match of the group.
    found, left = in_turn(records[:3])
    assert counts(found[2], WEEKS) == (40, 19)
    last = add_up([*left, records[3]], records[4])
    assert counts(last, WEEKS) == (65, 0)
    assert JoinedBatch(WEEKS, (1, 2, 4)) in last.batches
    # And while the group is shown in the very report in which they join.
    showing = replace(records[2], cycle=5)
    last = add_up([*left[:2], records[3]], showing)
    assert counts(last, WEEKS) == (65, 0)


def test_a_group_shown_in_a_report_without_totals_joins_with_the_next() -> None:
    first = record(1, {SHORT: 40, WEEKS: 25}, [SHORT, WEEKS])
    found = add_up([first], record(2, {SHORT: 30}, [SHORT]))
    assert (counts(found, SHORT), counts(found, WEEKS)) == ((70, 0), (25, 0))
    assert found.batches == ()


SIZES = ({SHORT: 40, WEEKS: 6, MONTH: 16}, {SHORT: 33, WEEKS: 9, MONTH: 12})


def in_thirds(one: BreakRecord) -> BreakRecord:
    """Thirds are no exact numbers, so another order of adding would show."""
    groups = tuple(
        replace(each, share_mae_sum=each.share_mae_sum / 3, brier_sum=each.brier_sum / 7)
        for each in one.groups
    )
    return replace(one, groups=groups)


@pytest.mark.parametrize("seed", range(4))
def test_a_total_changes_only_by_what_joins_in_any_order(seed: int) -> None:
    records = [in_thirds(record(n + 1, SIZES[n % 2], [SHORT])) for n in range(7)]
    if seed:
        random.Random(seed).shuffle(records)
    found, _ = in_turn(records)
    joined = 0
    for before, after in itertools.pairwise(found):
        assert {one.cycle for one in before.cycles} < {one.cycle for one in after.cycles}
        assert [one.cycle for one in after.cycles] == sorted(one.cycle for one in after.cycles)
        for name in GROUPS:
            old, new = of(before, name), of(after, name)
            if old.matches == new.matches:
                assert (old.share_mae, old.brier) == (new.share_mae, new.brier)
            else:
                joined += 1
                assert new.matches - old.matches >= 20
            assert old.matches + old.waiting <= new.matches + new.waiting
    assert joined >= 8


# Records as three old reports left them, and the totals that each of these had.
OLD = (
    record(2, {SHORT: 30, WEEKS: 12, MONTH: 8}),
    record(1, {SHORT: 22, WEEKS: 12, MONTH: 12}, batches=[JoinedBatch(SHORT, (1, 2))]),
    record(3, {SHORT: 45}, [SHORT], [JoinedBatch(WEEKS, (1, 2)), JoinedBatch(MONTH, (1, 2))]),
)
OLD_TOTALS = (
    {SHORT: (0, 30), WEEKS: (0, 12), MONTH: (0, 8)},
    {SHORT: (52, 0), WEEKS: (0, 24), MONTH: (0, 20)},
    {SHORT: (97, 0), WEEKS: (24, 0), MONTH: (20, 0)},
)


@pytest.mark.parametrize(
    ("module", "name", "value"),
    [
        (break_totals, "MIN_MATCHES", 20),
        (break_totals, "MIN_MATCHES", 25),
        (few_batches, "_MOST_CHOICES", 0),
        (few_sums, "_MOST_STEPS", 0),
        (few_sums, "_MOST_STEPS", 1),
        (break_totals, "_most_first", sorted),
        (break_totals, "leaves_a_few", lambda *given: True),
    ],
)
def test_what_has_joined_does_not_depend_on_the_search_of_the_day(
    module: object, name: str, value: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The next cycle has a small group only, which can only wait."""
    monkeypatch.setattr(module, name, value)
    for many, expected in enumerate(OLD_TOTALS, start=1):
        found = add_up(OLD[:many], record(4, {GROUPS[7]: 45}, [GROUPS[7]]))
        for group, (matches, _) in expected.items():
            assert counts(found, group)[0] >= matches
            assert sum(counts(found, group)) == sum(expected[group])
    # Everything has joined by the third report, so nothing is left to the search.
    assert {name: counts(found, name) for name in OLD_TOTALS[2]} == OLD_TOTALS[2]
    assert of(found, SHORT).share_mae == pytest.approx((30 * 2 + 22 * 1 + 45 * 3) / 97)
    assert of(found, MONTH).share_mae == pytest.approx((8 * 2 + 12 * 1) / 20)
    assert found.batches == ()


@pytest.mark.parametrize(
    ("batches", "named"),
    [
        # A group and a cycle in two batches.
        ({1: [JoinedBatch(WEEKS, (1, 2))], 2: [JoinedBatch(WEEKS, (1, 2))]}, (1, 2)),
        ({2: [JoinedBatch(WEEKS, (1, 2))], 3: [JoinedBatch(WEEKS, (2, 3))]}, (2, 3)),
        # A shown group, a cycle without a record, that of the report itself, and an empty group.
        ({2: [JoinedBatch(SHORT, (1, 2))]}, (2,)),
        ({3: [JoinedBatch(WEEKS, (1, 2, 7))]}, (3,)),
        ({3: [JoinedBatch(WEEKS, (1, 2, 4))]}, (3,)),
        ({3: [JoinedBatch(GROUPS[5], (1, 2))]}, (3,)),
        # Too few matches.
        ({1: [JoinedBatch(WEEKS, (1,))]}, (1,)),
    ],
)
def test_batches_that_cannot_be_give_no_totals(
    batches: Mapping[int, Sequence[JoinedBatch]], named: tuple[int, ...]
) -> None:
    sizes = {SHORT: 40, WEEKS: 12, MONTH: 19}
    records = [record(n, sizes, [SHORT], batches.get(n, ())) for n in (1, 2, 3)]
    assert add_up(records, record(4, sizes, [SHORT])) == BreakTotals(disagreeing=named)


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
RUN = 2
GOOD = sealed(record(1, {SHORT: 40, WEEKS: 5}, [SHORT]), RUN, [JoinedBatch(MONTH, (2, 3))])


def written(damaged: BreakRecord) -> bytes:
    """The file of a wrong record whose sha256 is right, so that only its other faults count."""
    return encode(replace(damaged, sha256=break_totals._digest(damaged)))


def first_group(**changes: object) -> BreakRecord:
    return replace(GOOD, groups=(replace(GOOD.groups[0], **changes), *GOOD.groups[1:]))


def first_cell(**changes: object) -> BreakRecord:
    return replace(GOOD, cells=(replace(GOOD.cells[0], **changes), *GOOD.cells[1:]))


def small_shown() -> tuple[GroupSums, ...]:
    return (replace(GOOD.groups[1], shown=True), *GOOD.groups[2:])


def test_a_record_reads_back() -> None:
    assert parse_record(encode(GOOD), PUBLIC, RUN) == GOOD


@pytest.mark.parametrize(
    "damaged",
    [
        b"",
        b"{}",
        b"\xff\xfe",
        encode(GOOD)[:-20],
        encode(GOOD).replace(b'"brier_sum"', b'"brier"'),
        encode(GOOD).replace(b"4.0", b"1e999"),
        # These only the sha256 can tell.
        encode(GOOD).replace(b"4.0", b"4.1"),
        encode(replace(GOOD, sha256="")),
        encode(replace(GOOD, sha256="0" * 64)),
        encode(replace(GOOD, batches=())),
        encode(replace(GOOD, batches=(JoinedBatch(MONTH, (2, 4)),))),
    ],
)
def test_a_damaged_file_is_refused(damaged: bytes) -> None:
    with pytest.raises(BreakRecordError):
        parse_record(damaged, PUBLIC, RUN)


TWICE = (Cell(SHORT, 20, (1, 1)), Cell(SHORT, 20, (1, 1)), GOOD.cells[1])


@pytest.mark.parametrize(
    ("damaged", "words"),
    [
        (replace(GOOD, format=2), "format"),
        (replace(GOOD, cycle=2), "of cycle 2"),
        (replace(GOOD, run=3), "of run 3"),
        (replace(GOOD, engine_version="9.9.9"), "release"),
        (replace(GOOD, parameter_set="other"), "release"),
        (replace(GOOD, groups=GOOD.groups[::-1]), "groups"),
        (replace(GOOD, groups=GOOD.groups[1:]), "groups"),
        (replace(GOOD, cells=GOOD.cells[1:]), "make up"),
        (replace(GOOD, cells=()), "same sums"),
        (first_group(matches=39), "make up"),
        (first_group(matches=-40), "make up"),
        (first_group(shown=False), "just the groups"),
        (first_group(share_mae_sum=-1.0), "so many errors"),
        (first_group(brier_sum=41.0), "so many errors"),
        (first_cell(size=39), "make up"),
        (first_cell(size=0), "no match"),
        (replace(GOOD, cells=TWICE), "alike"),
        (first_cell(group="no group"), "make up"),
        (first_cell(factors=(1,)), "same sums"),
        (first_cell(factors=(1, 0)), "just the groups"),
        (first_cell(factors=(-1, 1)), "range"),
        (first_cell(factors=(2_147_483_647, 1)), "range"),
        (replace(GOOD, groups=(GOOD.groups[0], *small_shown())), "too small"),
        (replace(GOOD, batches=(JoinedBatch("no group", (2, 3)),)), "batches"),
        (replace(GOOD, batches=(JoinedBatch(MONTH, (2, 3)), JoinedBatch(MONTH, (4,)))), "batches"),
        (replace(GOOD, batches=(JoinedBatch(MONTH, ()),)), "in order"),
        (replace(GOOD, batches=(JoinedBatch(MONTH, (3, 2)),)), "in order"),
        (replace(GOOD, batches=(JoinedBatch(MONTH, (2, 2)),)), "in order"),
    ],
)
def test_a_wrong_record_is_refused(damaged: BreakRecord, words: str) -> None:
    with pytest.raises(BreakRecordError, match=words):
        parse_record(written(damaged), PUBLIC, RUN)


def test_the_largest_factor_reads_back_and_is_added_up() -> None:
    cells = (Cell(SHORT, 40, (1, 2_147_483_646)), Cell(WEEKS, 5, (1, 0)))
    large = replace(GOOD, groups=(replace(GOOD.groups[0], shown=False), *GOOD.groups[1:]))
    found = parse_record(written(replace(large, cells=cells, batches=())), PUBLIC, RUN)
    # The second sum is over the group alone, so it gives it already.
    assert counts(add_up([], found), SHORT) == (40, 0)


def test_a_run_does_not_keep_a_record_that_nobody_could_read() -> None:
    with pytest.raises(BreakRecordError, match="too small"):
        sealed(replace(GOOD, groups=(GOOD.groups[0], *small_shown())), RUN, ())


def test_a_record_of_other_matches_than_the_public_result_is_refused() -> None:
    with pytest.raises(BreakRecordError):
        parse_record(encode(GOOD), replace(PUBLIC, scored_matches=46), RUN)


def test_an_old_record_is_read_whatever_the_smallest_table_is(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    old = sealed(record(1, {SHORT: 21, WEEKS: 24}, [SHORT, WEEKS]), RUN, ())
    for many in (10, 25):
        monkeypatch.setattr(break_totals, "MIN_MATCHES", many)
        assert parse_record(encode(old), PUBLIC, RUN) == old


def test_the_sums_are_exact_after_the_file() -> None:
    third = sealed(first_group(share_mae_sum=math.fsum([0.1] * 40)), RUN, ())
    assert add_up([], parse_record(encode(third), PUBLIC, RUN)) == add_up([], third)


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
    assert "no interval, because that would need the matches of the other cycles" in text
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
    ("none", "words"),
    [
        ({"unread": (2,)}, "because the private record of cycle 2 is missing or damaged."),
        (
            {"unread": (1, 2, 4)},
            "because the private records of cycles 1, 2 and 4 are missing or damaged.",
        ),
        (
            {"disagreeing": (3,)},
            "because the private record of cycle 3 does not fit with the others on which matches "
            "joined.",
        ),
        (
            {"unread": (1,), "unpublished": (4,)},
            "because the private record of cycle 1 is missing or damaged, and because cycle 4 has "
            "a finished run whose result is not published yet.",
        ),
        (
            {"unpublished": (4, 5)},
            "because cycles 4 and 5 have a finished run whose result is not published yet.",
        ),
    ],
)
def test_a_report_without_totals_names_the_cycles(
    none: Mapping[str, tuple[int, ...]], words: str, result: CycleResult
) -> None:
    one = replace(result, break_totals=BreakTotals(**none))
    assert words in " ".join(text_of(one).split())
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
