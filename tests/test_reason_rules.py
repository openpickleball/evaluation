# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a reason is checked with: the codes of every export still kept, and two hash lists.

An export can be deleted once no rule needs it, and that must not block a correction.
"""

import shutil
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from conftest import csv_bytes, git, match_id, match_row, player, withheld_row
from lock_repo import TERM, at
from open_evaluation.lock_correction import read_lock
from open_evaluation.publish import IdentifierError
from open_evaluation.reason_rules import read_reason_rules
from open_evaluation.records import Export, RecordsError
from open_evaluation.run_record import RunRecord
from open_evaluation.score_export import known_codes
from open_evaluation.score_sources import ScoreError
from open_evaluation.terms import HASH_LIST, ForbiddenTermError, MissingHashListError, term_hash
from open_evaluation.typed_json import encode
from relock_repo import REASON, correct, everything, release_template, wrong_template
from score_repo import HISTORY, LOCK_TAG, MAIN, ScorePlace, copy_scoring

__all__ = ["release_template", "wrong_template"]  # fixtures

COUNTED = date(2027, 3, 8)


@pytest.fixture
def wrong(wrong_template: ScorePlace, tmp_path: Path, no_flush: None) -> ScorePlace:
    return copy_scoring(wrong_template, tmp_path)


def export_with(number: int) -> Export:
    """An export that holds match number, with match number + 1 withheld."""
    rows = (*HISTORY, match_row(number, played_on="2027-03-05"))
    return Export(csv_bytes(*rows), csv_bytes(withheld_row(number + 1, number + 1)), b"{}")


def add_count(place: ScorePlace, export: Export, cycle: int = 1) -> Path:
    """Record a count of this export and keep it. It gives the folder of the export."""
    run = place.write_run(COUNTED, None, cycle)
    named = replace(
        run,
        data_version=export.data_version,
        matches_sha256=export.matches_sha256,
        withheld_sha256=export.withheld_sha256,
    )
    path = place.records / f"counts/cycle-{cycle:02d}/{COUNTED}.json"
    path.write_bytes(encode(named))
    place.store.keep_export(replace(export, counts=None))
    return place.records / "exports" / export.data_version


def add_run(place: ScorePlace, export: Export, cycle: int = 1) -> Path:
    """Log a look of a deviation at this export and keep it."""
    record = RunRecord(
        kind="submitters",
        started_at=at(COUNTED),
        reason="Why.",
        deviation_number=None,
        commit="a" * 40,
        package_version="0.1.0",
        package_sha256="b" * 64,
        data_version=export.data_version,
        matches_sha256=export.matches_sha256,
        withheld_sha256=export.withheld_sha256,
        counts_sha256=export.counts_sha256,
        submitter_check=None,
        resamples=None,
    )
    place.store.add_run(cycle, encode(record))
    place.store.keep_export(export)
    return place.records / "exports" / export.data_version


def lock_export(place: ScorePlace, cycle: int = 1) -> Path:
    return place.records / "exports" / read_lock(place.store, cycle).data_version


def spaced(number: int) -> str:
    """The code of a match in a form that only a known code can be told by."""
    return f"MTEST 0000 {number:04d}"


def check_known(place: ScorePlace, number: int) -> None:
    before = everything(place)
    with pytest.raises(IdentifierError, match="--reason: holds 1 code"):
        correct(place, reason=f"The match {spaced(number)} was wrong.")
    assert everything(place) == before


# Which exports are read.


@pytest.mark.parametrize("number", [555, 556])
def test_a_code_that_only_the_export_of_a_count_has_is_refused(
    number: int, wrong: ScorePlace
) -> None:
    add_count(wrong, export_with(555))
    check_known(wrong, number)


def test_every_code_of_every_named_export_is_known(wrong: ScorePlace) -> None:
    add_run(wrong, export_with(610))
    add_run(wrong, export_with(620))
    add_count(wrong, export_with(630))
    add_run(wrong, export_with(640), 2)
    add_count(wrong, export_with(650), 2)
    ids = {match_id(one + more) for one in (610, 620, 630, 640, 650) for more in (0, 1)}
    # Cycle 1 has nothing of cycle 2. Cycle 2 knows the runs of the cycle before.
    assert known_codes(wrong.store, 1) & ids == {
        match_id(one) for one in (610, 611, 620, 621, 630, 631)
    }
    assert known_codes(wrong.store, 2) & ids == {
        match_id(one) for one in (610, 611, 620, 621, 640, 641, 650, 651)
    }
    for cycle in (1, 2):
        # The history, and what the lock's own export withheld.
        assert {match_id(1), match_id(9001), player(1)} <= known_codes(wrong.store, cycle)


def test_the_columns_beside_the_players_are_known_too(wrong: ScorePlace) -> None:
    row = match_row(
        700,
        played_on="2027-03-05",
        match_type="tournament",
        event="E-TEST-0077",
        club="C-TEST-0077",
        submitted_via="app",
        submitter="S-invented-app-7",
        submitter_team="",
    )
    add_count(wrong, Export(csv_bytes(row), None))
    assert {"E-TEST-0077", "C-TEST-0077", "S-invented-app-7"} <= known_codes(wrong.store, 1)


def test_a_count_without_withheld_matches_gives_its_codes(wrong: ScorePlace) -> None:
    add_count(wrong, replace(export_with(555), withheld=None))
    check_known(wrong, 555)


# An export that is gone.


def test_a_deleted_export_of_the_lock_does_not_stop_a_correction(wrong: ScorePlace) -> None:
    shutil.rmtree(lock_export(wrong))
    # The history of the lock is a file of its own.
    check_known(wrong, 1)
    assert correct(wrong).correction.reason == REASON


def test_a_correction_needs_no_export_at_all(wrong: ScorePlace) -> None:
    for folder in (wrong.records / "exports").iterdir():
        shutil.rmtree(folder)
    assert match_id(9001) not in known_codes(wrong.store, 1)
    check_known(wrong, 1)
    correct(wrong)


def test_a_deleted_export_of_one_run_does_not_hide_the_others(wrong: ScorePlace) -> None:
    gone = add_run(wrong, export_with(610))
    add_run(wrong, export_with(620))
    shutil.rmtree(gone)
    assert match_id(610) not in known_codes(wrong.store, 1)
    check_known(wrong, 620)
    correct(wrong)


def test_a_code_of_a_deleted_export_is_refused_by_its_form(wrong: ScorePlace) -> None:
    for folder in (wrong.records / "exports").iterdir():
        shutil.rmtree(folder)
    with pytest.raises(IdentifierError, match="form of a code"):
        correct(wrong, reason=f"The match {match_id(9001)} was wrong.")


def test_the_file_that_is_left_of_an_export_is_read(wrong: ScorePlace) -> None:
    folder = add_count(wrong, export_with(555))
    (folder / "matches.csv").unlink()
    check_known(wrong, 556)
    # Its other half alone.
    folder = add_run(wrong, export_with(610))
    [withheld] = folder.glob("withheld-*")
    withheld.unlink()
    check_known(wrong, 610)


# An export that is there and is wrong.


@pytest.mark.parametrize("name", ["matches.csv", "withheld-*"])
@pytest.mark.parametrize("whose", ["lock", "run", "count"])
def test_a_kept_file_with_other_bytes_is_refused(name: str, whose: str, wrong: ScorePlace) -> None:
    folders = {
        "lock": lambda: lock_export(wrong),
        "run": lambda: add_run(wrong, export_with(610)),
        "count": lambda: add_count(wrong, export_with(610)),
    }
    for path in folders[whose]().glob(name):
        path.write_bytes(path.read_bytes() + b"\n")
    before = everything(wrong)
    with pytest.raises(RecordsError, match="is not the file that the record names"):
        correct(wrong)
    assert everything(wrong) == before


def test_other_bytes_are_refused_when_the_matches_are_gone(wrong: ScorePlace) -> None:
    folder = add_run(wrong, export_with(610))
    (folder / "matches.csv").unlink()
    [counts] = folder.glob("window_counts-*")
    counts.write_bytes(b"[]")
    with pytest.raises(RecordsError, match="window_counts.*is not the file"):
        correct(wrong)


def test_a_history_that_is_not_the_locked_one_is_refused(wrong: ScorePlace) -> None:
    path = wrong.records / "locks/cycle-01/history.csv"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ScoreError, match="the history of cycle 1.*not the locked one"):
        correct(wrong)
    path.unlink()
    with pytest.raises(RecordsError, match="no history of cycle 1"):
        correct(wrong)


def test_an_export_that_cannot_be_read_gives_its_codes_by_their_form(wrong: ScorePlace) -> None:
    """Newer code can have counted an export with other columns."""
    matches = f"match,note\n{match_id(777)},{player(77)}\n".encode()
    withheld = f"match,note\n{match_id(778)},x\n".encode()
    add_count(wrong, Export(matches, withheld))
    assert {match_id(777), player(77), match_id(778)} <= known_codes(wrong.store, 1)
    check_known(wrong, 777)
    correct(wrong)


# With the hash lists.


def rules_of(place: ScorePlace, hashes: Sequence[str]) -> None:
    place.merge({str(HASH_LIST): "".join(f"{one}\n" for one in hashes)}, pull=False)


def test_the_rules_join_the_lists_of_the_lock_and_of_main(wrong: ScorePlace) -> None:
    rules_of(wrong, [term_hash("purple giraffe")])
    # The commit of main is on origin only.
    refs: Mapping[str, str] = wrong.remote()
    rules = read_reason_rules(wrong.repo, refs, wrong.store, 1)
    assert rules.hashes == {term_hash(TERM), term_hash("purple giraffe")}
    assert rules.codes == known_codes(wrong.store, 1)
    rules.check("The digest was of another folder.", "--text")
    for text in (f"A {TERM}.", "A purple giraffe."):
        with pytest.raises(ForbiddenTermError, match="--text"):
            rules.check(text, "--text")
    with pytest.raises(IdentifierError, match="--text"):
        rules.check(spaced(1), "--text")


@pytest.mark.parametrize("ref", [LOCK_TAG, MAIN])
def test_the_rules_need_both_commits(ref: str, wrong: ScorePlace) -> None:
    refs = wrong.remote()
    del refs[ref]
    with pytest.raises(ScoreError, match=f"origin has no {ref.split('/', 2)[2]}"):
        read_reason_rules(wrong.repo, refs, wrong.store, 1)


def test_a_missing_list_is_refused(wrong: ScorePlace) -> None:
    wrong.merge({str(HASH_LIST): None}, pull=False)
    with pytest.raises(MissingHashListError):
        read_reason_rules(wrong.repo, wrong.remote(), wrong.store, 1)


def test_reading_the_rules_changes_no_ref(wrong: ScorePlace) -> None:
    rules_of(wrong, [term_hash("purple giraffe")])
    before = git(wrong.repo, "for-each-ref")
    read_reason_rules(wrong.repo, wrong.remote(), wrong.store, 1)
    assert git(wrong.repo, "for-each-ref") == before
