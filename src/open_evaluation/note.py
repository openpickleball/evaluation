# SPDX-License-Identifier: AGPL-3.0-or-later
"""Keep a reason or a finding for the report of a cycle (METHOD.md sections 12 and 14).

A note only ever adds a record. A later one on the same thing counts instead, and the
earlier one stays.
"""

import argparse
import re
from collections.abc import Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import get_args

from . import OpenEvalError
from .clock import Clock, utc_now
from .commits import remote_refs
from .count import read_runs
from .lock import cycle_number
from .lock_correction import is_plain_line
from .monitor_record import CHECKPOINTS, read_monitoring
from .notes import About, Note, parse_note, read_notes
from .output import say
from .paths import checkout_top
from .reason_rules import read_reason_rules
from .records import Records, open_records
from .score_sources import MAIN, CycleNames
from .typed_json import encode

# The bias, its interval and every share have one of these forms: a decimal number, one with
# an exponent, or a percentage. No text needs a word for a percentage, so none can hold one,
# with a number or without. Another word with the same letters can stay.
_FIGURE = re.compile(
    r"[.,][0-9]|(?<![a-z0-9])[0-9]+e[+-]?[0-9]+(?![a-z0-9])"
    r"|%|(?<![a-z])(?:per[\s-]*cent(?:s|ages?)?|pcts?)(?![a-z])",
    re.IGNORECASE,
)


class NoteError(OpenEvalError):
    """The note does not fit the cycle, or cannot be kept."""


def add_note(
    repo: Path,
    records: Path,
    cycle: int,
    *,
    about: About,
    dates: Sequence[date] = (),
    checkpoint: int | None = None,
    text: str,
    clock: Clock = utc_now,
) -> int:
    """Add a note on a locked cycle, and give its number.

    It can be written at any time. The checkout only leads to origin, for the hash lists
    that the text is checked with. A refusal writes nothing.
    """
    store = open_records(records)
    if cycle not in store.locked_cycles():
        raise NoteError(f"cycle {cycle} has no finished lock record in {store.root}")
    if about == "missed-monday":
        _check_dates(store, cycle, dates)
    elif dates:
        raise NoteError("--date is only for a note about missed-monday")
    if about == "alarm":
        _check_alarm(store, cycle, checkpoint)
    elif checkpoint is not None:
        raise NoteError("--checkpoint is only for a note about an alarm")
    if not is_plain_line(text):
        raise NoteError("--text must be one line of printable ASCII, and not empty")
    if about == "alarm" and _FIGURE.search(text):
        raise NoteError(
            "--text of a finding cannot hold a number with an exponent, a decimal number or a "
            "percentage, because the figures of monitoring stay private (METHOD.md, section 12). "
            "Say it in words"
        )
    # A note after one that cannot be read could not be read either.
    read_notes(store, cycle)
    top = checkout_top(repo)
    refs = remote_refs(top, MAIN, CycleNames(cycle).lock_tag)
    read_reason_rules(top, refs, store, cycle).check(text, "--text")
    record = encode(
        Note(
            cycle=cycle,
            noted_at=_utc(clock()).replace(microsecond=0),
            about=about,
            dates=tuple(sorted(dates)),
            checkpoint=checkpoint,
            text=text,
        )
    )
    # Nothing can take a note back, so none is written that the reader would refuse.
    parse_note(record, cycle)
    return store.add_note(cycle, record)


def _check_dates(store: Records, cycle: int, dates: Sequence[date]) -> None:
    """Refuse a date that the report will not list. It lists those of the last count."""
    if not dates:
        raise NoteError("a note about missed-monday needs --date, once for each Monday")
    for day in dates:
        if dates.count(day) > 1:
            raise NoteError(f"--date {day} is given twice")
    counts = read_runs(store, cycle)
    if not counts:
        raise NoteError(
            f"cycle {cycle} has no count yet, and its last count says which Mondays were missed. "
            "Count first"
        )
    missed = counts[-1].missed_mondays
    for day in dates:
        if day not in missed:
            raise NoteError(
                f"{day} is not among the missed Mondays of the last count of cycle {cycle}, which "
                f"are those that its report lists: {', '.join(map(str, missed)) or 'none'}. "
                "A Monday is listed from the next count on"
            )


def _check_alarm(store: Records, cycle: int, checkpoint: int | None) -> None:
    if checkpoint is None:
        raise NoteError("a note about an alarm needs --checkpoint")
    looks = [
        look
        for run in read_monitoring(store, cycle)
        for look in run.checkpoints
        if look.matches == checkpoint
    ]
    if not looks:
        raise NoteError(
            f"no monitoring record of cycle {cycle} looked at checkpoint {checkpoint}. If a count "
            "is not monitored yet, run open-eval monitor first"
        )
    if not looks[0].alarm:
        raise NoteError(f"the alarm of checkpoint {checkpoint} of cycle {cycle} did not go off")


def _utc(now: datetime) -> datetime:
    if now.utcoffset() is None:
        raise NoteError("the clock gives no time zone")
    return now.astimezone(UTC)


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    parser = commands.add_parser(
        "note", help="keep the reason of a deviation, or the finding on an alarm, for the report"
    )
    parser.add_argument("--records", type=Path, required=True, help="the private records folder")
    parser.add_argument(
        "--repo", type=Path, required=True, help="a checkout whose origin has the cycle's lock"
    )
    parser.add_argument(
        "--cycle", type=cycle_number, required=True, help="the locked cycle that the note is on"
    )
    parser.add_argument(
        "--about", choices=get_args(About), required=True, help="what the note explains"
    )
    parser.add_argument(
        "--date",
        type=_day,
        action="append",
        default=[],
        metavar="YYYY-MM-DD",
        help="a missed Monday that the note explains. Give it again for each one",
    )
    parser.add_argument(
        "--checkpoint", type=int, choices=CHECKPOINTS, help="the checkpoint of the alarm"
    )
    parser.add_argument(
        "--text",
        required=True,
        help="the reason or the finding, as one line of printable ASCII (it becomes public). A "
        "finding repeats no figure of the monitoring record",
    )
    parser.set_defaults(run=_run)


def _day(text: str) -> date:
    try:
        day = date.fromisoformat(text)
    except ValueError:
        day = None
    # Python also reads other forms of a date.
    if day is None or day.isoformat() != text:
        raise argparse.ArgumentTypeError("must be a date written YYYY-MM-DD")
    return day


def _run(args: argparse.Namespace) -> int:
    number = add_note(
        args.repo,
        args.records,
        args.cycle,
        about=args.about,
        dates=args.date,
        checkpoint=args.checkpoint,
        text=args.text,
    )
    say(f"cycle {args.cycle}, note {number}: {_subject(args)} is recorded")
    say(f"record: {open_records(args.records).note_file(args.cycle, number)}")
    say(
        "A report of the cycle that is made after this can show this text to the public. A later "
        "note on the same thing counts instead of this one."
    )
    return 0


def _subject(args: argparse.Namespace) -> str:
    match args.about:
        case "missed-monday":
            return f"the reason of the missed Mondays {', '.join(map(str, sorted(args.date)))}"
        case "alarm":
            return f"the finding on the alarm of checkpoint {args.checkpoint}"
        case "late-export":
            return "the reason of the late export"
        case _:
            return "the reason of the missed expiry runs"
