# SPDX-License-Identifier: AGPL-3.0-or-later
"""The running totals by longest break in score runs: what a run keeps, reads and says."""

import csv
import json
import logging
import re
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

import pytest

from few_matches import make_parts
from lock_repo import FakeClock, at
from open_evaluation import score
from open_evaluation.break_totals import BREAKS_FILE, BreakRecord
from open_evaluation.breaks import GROUPS
from open_evaluation.records import Deletion
from open_evaluation.score import Scored
from open_evaluation.typed_json import decode, encode
from score_repo import (
    AFTER,
    HISTORY,
    LATER,
    SECOND_LOCK,
    SECOND_STOP,
    WINDOW,
    ScorePlace,
    _doubles,
    add_third_lock,
)

type Damage = Callable[[Path], object]
NO_TOTALS = "the private record of cycle 1 is missing or damaged"
FAILED = "they could not be worked out"
IN_A_DEVIATION = "only in the official report"


def kept(place: ScorePlace, cycle: int = 1) -> Path:
    """The private record of the only locked run of a cycle."""
    [number] = [number for number, run in place.runs(cycle).items() if run.kind == "locked"]
    return place.store.run_folder(cycle, number) / BREAKS_FILE


def add_second_window(place: ScorePlace) -> None:
    """The second cycle can be scored, with 20 matches more than add_third_lock gives it."""
    add_third_lock(place)
    more = [
        _doubles(600 + n, SECOND_LOCK + timedelta(days=1 + n % 10), 4 * (n % 2)) for n in range(20)
    ]
    place.write_export(
        (*HISTORY, *WINDOW, *AFTER, *more),
        window=(SECOND_LOCK + timedelta(days=1), SECOND_STOP),
        exported_at=LATER,
    )


def second(place: ScorePlace) -> Scored:
    scored = place.score(2, clock=FakeClock(LATER))
    assert isinstance(scored, Scored)
    return scored


def report_of(place: ScorePlace, scored: Scored, cycle: int = 2) -> str:
    return " ".join(place.report(scored.commit, folder=f"cycles/{cycle:02d}").split())


def totals_of(place: ScorePlace, scored: Scored, cycle: int = 2) -> list[dict[str, str]]:
    """The lines of the totals in information.csv."""
    text = place.report(scored.commit, "information.csv", f"cycles/{cycle:02d}")
    return [row for row in csv.DictReader(text.splitlines()) if row["table"] == "break_total"]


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
        change("format", 2),
        change("engine_version", "9.9.9"),
        change("groups", []),
        change("cells", []),
    ],
    ids=["gone", "empty", "bytes", "cut", "folder", "cycle", "format", "release", "groups"]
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


@pytest.mark.parametrize("name", ["add_up", "record_of"])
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
    assert kept(scoring).exists() == (name == "add_up")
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
