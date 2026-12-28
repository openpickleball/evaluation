# SPDX-License-Identifier: AGPL-3.0-or-later
"""The running totals by longest break in score runs: what a run keeps, reads and says."""

import json
import logging
import re
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from break_places import (
    add_second_window,
    choose_breaks,
    counts_of,
    first_only_deviates,
    kept,
    report_of,
    scored_at,
    totals_of,
)
from cycle_ends import ended
from few_matches import make_parts
from lock_repo import FakeClock, at
from open_evaluation import score
from open_evaluation.break_totals import BREAKS_FILE, BreakRecord
from open_evaluation.breaks import GROUPS
from open_evaluation.records import Deletion
from open_evaluation.score import Scored
from open_evaluation.score_sources import ScoreError
from open_evaluation.typed_json import decode, encode
from score_repo import HISTORY, LATER, WINDOW, ScorePlace

type Damage = Callable[[Path], object]
NO_TOTALS = "the private record of cycle 1 is missing or damaged"
FAILED = "they could not be worked out"
IN_A_DEVIATION = "only in the official report"


def second(place: ScorePlace) -> Scored:
    return scored_at(place, 2, LATER)


def delete_the_first_cycle(place: ScorePlace) -> list[str]:
    """Delete the export of the first result with all that its run made from it."""
    folder = kept(place).parent
    [version] = {run.data_version for run in place.runs().values() if run.kind == "locked"}
    made = place.store.made_from(folder)
    names = sorted(place.store.exports()[version], key=lambda name: (name == "matches.csv", name))
    files = [*made, *(place.store.export_folder(version) / name for name in names)]
    relative = tuple(path.relative_to(place.store.root).as_posix() for path in files)
    digest = place.public_record().matches_sha256
    day = date(2028, 8, 28)
    place.store.delete_export(
        Deletion(version, digest, date(2027, 3, 1), at(day), "after-report", relative)
    )
    return [path.name for path in made]


def test_a_run_keeps_its_groups_and_nothing_that_names_a_match(scored_place: ScorePlace) -> None:
    path = kept(scored_place)
    record = decode(BreakRecord, path.read_bytes())
    public = scored_place.public_record()
    assert record.cycle == 1
    assert (record.engine_version, record.parameter_set) == (
        public.locked_release.engine_version,
        public.locked_release.parameter_set,
    )
    assert sum(one.matches for one in record.groups) == public.scored_matches
    text = path.read_text()
    assert encode(record).decode() == text
    # No code, date or name: the only words are the names of the fields, groups and release.
    words = {found for found in re.findall(r'"([^"]*)"', text)}
    fields = {"format", "cycle", "engine_version", "parameter_set", "groups", "cells"}
    fields |= {"run", "batches", "cycles", "sha256", record.sha256}
    fields |= {"name", "matches", "shown", "share_mae_sum", "brier_sum", "group", "size", "factors"}
    assert words <= fields | {*GROUPS, record.engine_version, record.parameter_set}
    for row in (*HISTORY, *WINDOW):
        assert row["match_id"] not in text
        assert row["played_on"] not in text


def test_the_totals_add_the_first_cycle_after_its_export_was_deleted(
    scored_place: ScorePlace,
) -> None:
    add_second_window(scored_place)
    before = kept(scored_place).read_bytes()
    gone = delete_the_first_cycle(scored_place)
    assert "predictions-locked.csv" in gone
    assert BREAKS_FILE not in gone
    assert not (kept(scored_place).parent / "predictions-locked.csv").exists()
    assert kept(scored_place).read_bytes() == before
    scored = second(scored_place)
    text = report_of(scored_place, scored)
    assert "missing or damaged" not in text
    assert FAILED not in text
    records = [decode(BreakRecord, kept(scored_place, cycle).read_bytes()) for cycle in (1, 2)]
    matches = {
        name: sum(one.matches for record in records for one in record.groups if one.name == name)
        for name in GROUPS
    }
    assert sum(matches.values()) > sum(one.matches for one in records[1].groups)
    found = dict.fromkeys(GROUPS, 0)
    for row in totals_of(scored_place, scored):
        # Both means have the same number of matches.
        if row["measure"] in ("brier", "waiting"):
            found[row["group"]] += int(row["count"])
    assert found == matches


def change(field: str, value: object) -> Damage:
    def damage(path: Path) -> None:
        found = json.loads(path.read_text())
        path.write_text(json.dumps(found | {field: value}))

    return damage


@pytest.mark.parametrize(
    "damage",
    [
        Path.unlink,
        lambda path: path.write_bytes(b""),
        lambda path: path.write_bytes(b"\xff\x00{"),
        lambda path: path.write_bytes(path.read_bytes()[:-40]),
        lambda path: (path.unlink(), path.mkdir()),
        change("cycle", 2),
        change("run", 7),
        change("sha256", "0" * 64),
        change("batches", [{"group": "0 to 7", "cycles": [1]}]),
        change("format", 2),
        change("engine_version", "9.9.9"),
        change("groups", []),
        change("cells", []),
    ],
    ids=[
        "gone",
        "empty",
        "bytes",
        "cut",
        "folder",
        "cycle",
        "number",
        "sha256",
        "batches",
        "format",
        "release",
        "groups",
    ]
    + ["cells"],
)
def test_a_record_that_is_missing_or_damaged_is_named_and_stops_nothing(
    damage: Damage, scored_place: ScorePlace
) -> None:
    add_second_window(scored_place)
    path = kept(scored_place)
    scored_place.look(2, clock=FakeClock(LATER))
    damage(path)
    scored = second(scored_place)
    text = report_of(scored_place, scored)
    assert NO_TOTALS in text
    assert str(scored_place.records) not in text
    assert totals_of(scored_place, scored) == []
    # The table of the cycle itself is there, and so is its record for the next cycle.
    assert "By longest break" in text
    assert decode(BreakRecord, kept(scored_place, 2).read_bytes()).cycle == 2


@pytest.mark.parametrize("name", ["add_up", "record_of", "sealed", "_finished_elsewhere"])
def test_an_error_in_the_totals_does_not_end_a_locked_run(
    name: str,
    scoring: ScorePlace,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def fail(*args: object) -> None:
        raise ZeroDivisionError("M-TEST-0000-0201")

    monkeypatch.setattr(score, name, fail)
    with caplog.at_level(logging.WARNING):
        scored = scoring.score()
    assert isinstance(scored, Scored)
    assert FAILED in report_of(scoring, scored, 1)
    assert scoring.public_record().cycle == 1
    assert kept(scoring).exists() == (name in ("add_up", "_finished_elsewhere"))
    # An error can quote a code, so only its kind is told.
    assert "ZeroDivisionError" in caplog.text
    assert "M-TEST" not in caplog.text


def test_a_deviation_has_no_totals_and_keeps_no_record(scored_place: ScorePlace) -> None:
    scored = scored_place.score(deviation="A second look.")
    assert isinstance(scored, Scored)
    folder = "cycles/01/deviation-1"
    text = " ".join(scored_place.report(scored.commit, folder=folder).split())
    assert IN_A_DEVIATION in text
    assert not (scored_place.store.run_folder(1, scored.run) / BREAKS_FILE).exists()
    assert kept(scored_place).exists()


def test_a_cycle_with_few_scored_matches_adds_nothing(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It has no result, so it has no record, and no later report misses one."""
    make_parts(monkeypatch)
    scoring.write_export((*HISTORY, *WINDOW[:12]))
    scoring.score()
    assert scoring.public_record().scored_matches < 20
    assert not kept(scoring).exists()
    add_second_window(scoring)
    text = report_of(scoring, second(scoring))
    assert "missing or damaged" not in text
    assert FAILED not in text


# Cycles that are scored in another order, or at the same time.


def stop_before_the_push(place: ScorePlace, cycle: int, now: datetime) -> None:
    """A locked run that makes its report, and whose result never gets to origin."""

    def fail(*args: object) -> None:
        raise ScoreError("no connection")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(score, "_push", fail)
        with pytest.raises(ScoreError, match="no connection"):
            scored_at(place, cycle, now)


UNPUBLISHED = "cycle 2 has a finished run whose result is not published yet"


def test_a_finished_run_of_another_cycle_without_a_public_result_gives_no_totals(
    scoring: ScorePlace,
) -> None:
    """Somebody can have read its totals, which do not have this cycle."""
    back = first_only_deviates(scoring)
    add_second_window(scoring)
    stop_before_the_push(scoring, 2, LATER)
    back()
    first = scored_at(scoring, 1, LATER + timedelta(hours=1))
    assert UNPUBLISHED in report_of(scoring, first, 1)
    assert totals_of(scoring, first, 1) == []
    assert decode(BreakRecord, kept(scoring).read_bytes()).batches == ()


@pytest.mark.parametrize("damaged", [False, True])
def test_a_run_of_another_cycle_that_finishes_before_the_push_stops_it(
    damaged: bool, scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    back = first_only_deviates(scoring)
    add_second_window(scoring)
    stop_before_the_push(scoring, 2, LATER)
    folder = kept(scoring, 2).parent
    report, other = folder / "report/report.md", folder / "report/other.md"
    log = folder / "run.json"
    whole = log.read_bytes()
    report.rename(other)
    back()
    real = score._write_files

    def meanwhile(*args: object) -> None:
        real(*args)
        if damaged:
            log.write_bytes(b"{}")
        else:
            other.rename(report)

    with monkeypatch.context() as patch:
        patch.setattr(score, "_write_files", meanwhile)
        with pytest.raises(ScoreError, match="a run of cycle 2 .* Run score again"):
            scored_at(scoring, 1, LATER + timedelta(hours=1))
    assert "refs/tags/cycle-01-score" not in scoring.remote()
    # The next run knows of it from the start, so it goes on without totals.
    text = report_of(scoring, scored_at(scoring, 1, LATER + timedelta(hours=1)), 1)
    lost = "the private record of cycle 2 is missing or damaged"
    assert (lost if damaged else UNPUBLISHED) in text
    log.write_bytes(whole)


def test_a_clock_that_goes_back_changes_no_total(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cycle 1 comes second, and by the times in the two results it comes first."""
    choose_breaks(monkeypatch, (*range(101, 113), *range(301, 313)))
    times = iter([timedelta(minutes=50)])

    def clock() -> datetime:
        return LATER + next(times, timedelta(minutes=5))

    back = first_only_deviates(scoring)
    add_second_window(scoring)
    scoring.look(2, clock=lambda: LATER)
    late = scoring.score(2, clock=clock)
    assert isinstance(late, Scored)
    back()
    first = scored_at(scoring, 1, LATER)
    [started] = [run.started_at for run in scoring.runs(2).values() if run.kind == "locked"]
    decided = [scored.record.decided_at for scored in (first, late)]
    assert decided[0] < decided[1] < started
    found = counts_of(scoring, first, 1)
    records = [decode(BreakRecord, kept(scoring, cycle).read_bytes()) for cycle in (1, 2)]
    many = sum(one.matches for record in records for one in record.groups)
    assert sum(map(sum, found.values())) == many
    # Both groups waited in the report of cycle 2, and join in this one.
    assert [waiting for _, waiting in found.values()] == [0, 0]
    assert {batch.cycles for batch in records[0].batches} == {(1, 2)}


def test_a_cycle_that_was_declared_ended_adds_nothing(scoring: ScorePlace) -> None:
    scoring.fail_locked()
    add_second_window(scoring)
    scoring.merge(ended(1, "The locked code cannot read the export."), pull=False)
    scored = second(scoring)
    text = report_of(scoring, scored)
    assert "- Cycle 2: engine" in text and "- Cycle 1: engine" not in text
    record = decode(BreakRecord, kept(scoring, 2).read_bytes())
    assert sum(map(sum, counts_of(scoring, scored).values())) == sum(
        one.matches for one in record.groups
    )
