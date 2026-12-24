# SPDX-License-Identifier: AGPL-3.0-or-later
"""An export whose disk is away is not a deleted one, so no text is published without it."""

from collections.abc import Callable
from pathlib import Path

import pytest

from conftest import match_id
from open_evaluation.count import read_runs
from open_evaluation.publish import IdentifierError
from open_evaluation.records import RecordsError
from relock_repo import correct, everything, release_template, wrong_template
from score_repo import ScorePlace
from test_note import ready, write
from test_reason_rules import add_count, export_with, spaced, wrong

__all__ = ["ready", "release_template", "wrong", "wrong_template"]  # fixtures

type Away = Callable[[Path], tuple[Path, Path]]


def unplug(part: Path) -> tuple[Path, Path]:
    """Take a part of the records away. It gives its name and where it is now."""
    kept = part.with_name(f"{part.name}-away")
    part.rename(kept)
    return part, kept


def broken_link(part: Path) -> tuple[Path, Path]:
    """The same, with a link to a disk that is not there in its place."""
    unplug(part)
    part.symlink_to(part.parent / "no-disk" / part.name)
    return part, part.with_name(f"{part.name}-away")


def no_exports(export: Path) -> tuple[Path, Path]:
    return unplug(export.parent)


def link_of_exports(export: Path) -> tuple[Path, Path]:
    return broken_link(export.parent)


def link_of_matches(export: Path) -> tuple[Path, Path]:
    return broken_link(export / "matches.csv")


def link_of_withheld(export: Path) -> tuple[Path, Path]:
    [part] = export.glob("withheld-*")
    return broken_link(part)


PARTS: list[Away] = [no_exports, link_of_exports, broken_link, link_of_matches, link_of_withheld]


@pytest.mark.parametrize("away", PARTS)
def test_no_correction_is_published_while_an_export_is_away(away: Away, wrong: ScorePlace) -> None:
    part, kept = away(add_count(wrong, export_with(555)))
    # Only the export of the count holds these two codes, the second among its withheld matches.
    reason = f"It was {spaced(555)} or {spaced(556)} here."
    before, refs = everything(wrong), wrong.remote()
    with pytest.raises(RecordsError, match="Is its disk there"):
        correct(wrong, reason=reason)
    assert everything(wrong) == before
    assert wrong.remote() == refs
    assert wrong.store.pending_corrections(1) == []
    assert wrong.store.corrections(1) == {}
    # With the disk there, the codes are known.
    part.unlink(missing_ok=True)
    kept.rename(part)
    with pytest.raises(IdentifierError, match="holds 2 codes"):
        correct(wrong, reason=reason)


@pytest.mark.parametrize("away", PARTS)
def test_no_note_is_written_while_an_export_is_away(away: Away, ready: ScorePlace) -> None:
    [run] = read_runs(ready.store, 1)
    part, kept = away(ready.records / "exports" / run.data_version)
    before, refs = everything(ready), ready.remote()
    with pytest.raises(RecordsError, match="Is its disk there"):
        write(ready)
    assert everything(ready) == before
    assert ready.remote() == refs
    assert ready.store.notes(1) == {}
    part.unlink(missing_ok=True)
    kept.rename(part)
    assert write(ready) == 1


def test_a_deleted_export_still_stops_no_correction(wrong: ScorePlace) -> None:
    folder = add_count(wrong, export_with(555))
    for part in folder.iterdir():
        part.unlink()
    folder.rmdir()
    with pytest.raises(IdentifierError, match="form of a code"):
        correct(wrong, reason=f"It was {match_id(555)}.")
    assert correct(wrong).correction.number == 1
