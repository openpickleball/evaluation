# SPDX-License-Identifier: AGPL-3.0-or-later
"""What an operator is stopped from publishing, and is told to do next."""

from pathlib import Path

import pytest

from lock_repo import Place
from open_evaluation.count import CountError
from open_evaluation.note import NoteError, add_note
from open_evaluation.notes import read_notes
from relock_repo import WRONG, build_wrong, everything, release_template
from score_repo import ScorePlace
from test_note import ready
from test_reasons_in_report import command, late
from test_unfinished_corrections import count_second

BY_HAND = "To give a reason in this report, edit report.md before you push it"

__all__ = ["ready", "release_template"]


def write(place: ScorePlace, about: str, text: str) -> int:
    place.assert_local()
    checkpoint = 100 if about == "alarm" else None
    return add_note(place.repo, place.records, 1, about=about, checkpoint=checkpoint, text=text)


@pytest.mark.parametrize(
    "text",
    [
        "The bias was -0.0412.",
        "The bias was .04 there.",
        "The bias was 0,04 there.",
        "Favourites won 61% of it.",
        "Favourites won 61 % of it.",
        "Favourites won 61 percent of it.",
    ],
)
def test_a_finding_cannot_hold_a_figure_of_monitoring(text: str, ready: ScorePlace) -> None:
    """METHOD.md, section 12, keeps monitoring private, and a report shows a finding as it is."""
    before = everything(ready)
    with pytest.raises(NoteError, match="--text.*decimal number or a percentage.*section 12"):
        write(ready, "alarm", text)
    assert everything(ready) == before


@pytest.mark.parametrize(
    ("about", "text"),
    [
        ("alarm", "Checkpoint 100, 2027-03-08: 2 clubs played to 15. Nothing else was found."),
        ("late-export", "The disk was 99.5% full."),
    ],
)
def test_other_numbers_can_be_in_a_note(about: str, text: str, ready: ScorePlace) -> None:
    write(ready, about, text)
    [found] = read_notes(ready.store, 1)
    assert found.text == text


def test_a_score_says_how_its_own_report_can_still_give_a_reason(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A published result gets no second locked report, so a note alone would come too late."""
    late(scoring)
    assert not [line for line in command(scoring, monkeypatch, capsys) if BY_HAND in line]
    lines = command(scoring, monkeypatch, capsys, "--submitter-check", "found")
    assert len([line for line in lines if BY_HAND in line]) == 1


def test_a_score_whose_report_lacks_no_reason_says_nothing_of_it(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    command(scoring, monkeypatch, capsys)
    lines = command(scoring, monkeypatch, capsys, "--submitter-check", "found")
    assert "Cycle 1 is scored, and its result is public." in lines
    assert not [line for line in lines if BY_HAND in line]


@pytest.mark.parametrize(
    "name", ["locked_release.parameter_fingerprint", "locked_release.parameter_set"]
)
def test_a_count_that_a_wrong_lock_record_stops_names_relock(
    name: str, release_template: Place, tmp_path: Path, no_flush: None
) -> None:
    """A checkout of the tag cannot help, and relock can."""
    place = build_wrong(release_template, tmp_path, {2: WRONG[name]})
    with pytest.raises(CountError, match="lock record is wrong.*open-eval relock corrects it"):
        count_second(place)
