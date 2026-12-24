# SPDX-License-Identifier: AGPL-3.0-or-later
"""The exact JSON of a note, which the code of another cycle reads.

Once a cycle has locked, the expected texts in this file can never change, as in
test_fixed_forms.py. If a test here fails, change the code back and not the test.
"""

from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from open_evaluation.notes import Note, read_notes
from open_evaluation.records import Records
from open_evaluation.typed_json import decode, encode

MONDAYS = Note(
    cycle=12,
    noted_at=datetime(2027, 3, 18, 17, 5, 9, tzinfo=UTC),
    about="missed-monday",
    dates=(date(2027, 3, 8), date(2027, 3, 15)),
    checkpoint=None,
    text='The machine was "off".',
)
MONDAYS_JSON = """\
{
  "cycle": 12,
  "noted_at": "2027-03-18T17:05:09+00:00",
  "about": "missed-monday",
  "dates": [
    "2027-03-08",
    "2027-03-15"
  ],
  "checkpoint": null,
  "text": "The machine was \\"off\\"."
}
"""
ALARM = Note(
    cycle=12,
    noted_at=datetime(2027, 3, 18, 17, 5, 10, tzinfo=UTC),
    about="alarm",
    dates=(),
    checkpoint=200,
    text="Two events used short games.",
)
ALARM_JSON = """\
{
  "cycle": 12,
  "noted_at": "2027-03-18T17:05:10+00:00",
  "about": "alarm",
  "dates": [],
  "checkpoint": 200,
  "text": "Two events used short games."
}
"""
EXPORT = Note(
    cycle=12,
    noted_at=datetime(2027, 3, 18, 17, 5, 11, tzinfo=UTC),
    about="late-export",
    dates=(),
    checkpoint=None,
    text="The network was down.",
)
EXPORT_JSON = """\
{
  "cycle": 12,
  "noted_at": "2027-03-18T17:05:11+00:00",
  "about": "late-export",
  "dates": [],
  "checkpoint": null,
  "text": "The network was down."
}
"""
EXPIRY = Note(
    cycle=12,
    noted_at=datetime(2027, 3, 18, 17, 5, 12, tzinfo=UTC),
    about="missed-expiry",
    dates=(),
    checkpoint=None,
    text="The job was paused.",
)
EXPIRY_JSON = (
    EXPORT_JSON.replace("17:05:11", "17:05:12")
    .replace("late-export", "missed-expiry")
    .replace("The network was down.", "The job was paused.")
)
ALL = [(MONDAYS, MONDAYS_JSON), (ALARM, ALARM_JSON), (EXPORT, EXPORT_JSON), (EXPIRY, EXPIRY_JSON)]


@pytest.mark.parametrize(("note", "text"), ALL, ids=[note.about for note, _ in ALL])
def test_the_json_of_a_note_never_changes(note: Note, text: str) -> None:
    assert encode(note) == text.encode()
    assert decode(Note, text.encode()) == note


def test_the_reader_takes_these_files_by_these_names(tmp_path: Path) -> None:
    folder = tmp_path / "records/notes/cycle-12"
    folder.mkdir(parents=True)
    for number, (_, text) in enumerate(ALL, start=1):
        (folder / f"note-{number}.json").write_text(text)
    assert read_notes(Records(tmp_path / "records"), 12) == tuple(note for note, _ in ALL)
