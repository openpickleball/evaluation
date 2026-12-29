# SPDX-License-Identifier: AGPL-3.0-or-later
"""Show that an engine release changes only a label, so that it can ship without a cycle.

METHOD.md section 9, "A change of a label only". The new release and the current one have to
give exactly the same ratings and predictions, on made-up matches and on the newest export
that is still held.
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import NoReturn

import open_engine

from . import OpenEvalError
from .candidate import ENGINE_SCRIPT, unpack_engine
from .codes import HAS_CODE_FORM, looks_like_code
from .commits import CheckoutError, check_addresses, check_clean, fetch, remote_refs
from .count import read_runs
from .cycle_plan import EngineCandidate, cycle_label, parse_cycle_plan
from .dataset import MATCHES_FILE, InputError, MatchRecord, data_version, parse_matches
from .ended import read_ended
from .engine_run import without_codes
from .held_exports import export_times, locks_of
from .label_matches import made_up_matches
from .lock_correction import is_plain_line
from .lock_record import LockRecord
from .output import say
from .paths import PrivatePathError, checkout_top, git, private_path
from .publish import check_reason, input_codes, write_public_texts
from .records import Records, open_records
from .release import Release, same_release
from .releases import (
    RELEASE_FILE,
    current_release,
    is_final,
    read_score_records,
    unmerged_ships,
)
from .run_record import read_run_records
from .score_sources import MAIN, CycleNames, read_running
from .source import files_at
from .typed_json import JsonError, decode, encode, load, read

LABEL_CHANGES = "label-changes"
FORMAT = 1
_RECORD_FILE = re.compile(f"{LABEL_CHANGES}/([0-9]{{2,}})\\.json")
_LOCK_TAG = re.compile("refs/tags/cycle-([0-9]{2,})-lock")
_DATA_VERSION = re.compile("[0-9a-f]{12}")

# How long after the last match the shown RD of every player is compared. Nothing else shows
# how the RD of a player who never returns has grown.
DAYS_AWAY = (0, 90, 400)
# It prints whether each match counted, with a hash over every stored rating and RD after it.
# So no rating leaves the process, and none is rounded. Only the shown RDs are, to 4 places, by
# player_summary itself. The text of a float is exact too, and it is the same for every NaN.
_TRACE_SCRIPT = f"""\
{ENGINE_SCRIPT}
import hashlib, struct
from datetime import timedelta
from open_engine import RatingEngine, prequential_predictions
from open_evaluation.dataset import read_matches
found = cfg.parameter_fingerprint()
if found != sys.argv[4]:
    sys.exit(f"its parameters have the fingerprint {{found}}, not {{sys.argv[4]}}")
ledger = [record.match for record in read_matches(Path(sys.argv[5]))]
engine = RatingEngine(cfg)

def digest(numbers):
    found = hashlib.sha256()
    for name, player in sorted(engine.players.items()):
        for form, state in sorted(player.ratings.items(), key=lambda one: one[0].value):
            values = numbers(name, form, state)
            found.update(f"{{name}}|{{form.value}}|".encode() + struct.pack(">2d", *values))
    return found.hexdigest()

def shown(day):
    return digest(lambda name, form, _: (0.0, engine.player_summary(name, form, day).rd))

states = {{}}
for match in ledger:
    counted = engine.record(match).counted
    states[match.match_id] = [counted, digest(lambda name, form, one: (one.rating, one.rd))]
predictions = prequential_predictions(ledger, cfg=cfg, burn_in_matches=0, mode="scheduled")
last = max(match.played_on for match in ledger)
print(json.dumps({{
    "states": states,
    "predictions": {{
        one.match_id: [float(one.expected).hex(), float(one.win_probability).hex()]
        for one in predictions
    }},
    "shown": [shown(last + timedelta(days=days)) for days in json.loads(sys.argv[6])],
}}))
"""


class LabelChangeError(OpenEvalError):
    """The release cannot ship this way, or the check of it cannot be made here."""


class LabelDifferenceError(OpenEvalError):
    """The release changes more than a label."""

    exit_code = 1


@dataclass(frozen=True)
class MadeUp:
    """The made-up matches that were compared, and how many of them both engines predicted."""

    sha256: str
    matches: int
    players: int
    predicted: int


@dataclass(frozen=True)
class OfExport:
    """The same of the newest export that was held."""

    data_version: str
    matches: int
    players: int
    predicted: int


@dataclass(frozen=True)
class LabelChangeRecord:
    """The public label-changes/NN.json of a check that found everything equal.

    replaces is the release that was current. export is None when no export with matches was
    held.
    """

    format: int
    number: int
    release: Release
    replaces: Release
    reason: str
    made_up: MadeUp
    export: OfExport | None


def record_file(number: int) -> str:
    return f"{LABEL_CHANGES}/{cycle_label(number)}.json"


def record_number(name: str) -> int | None:
    """The number of the record with this file name, or None when no record has that name."""
    found = _RECORD_FILE.fullmatch(name)
    number = 0 if found is None else int(found[1])
    return number if number and name == record_file(number) else None


def parse_label_change(data: bytes, number: int) -> LabelChangeRecord:
    """The record in the file with this number, once it shows a check that passed."""
    record = read_label_change(data)
    if record.number != number:
        _refuse(f"number must be {number}, that of its file")
    _check_reason_form(record.reason, "reason")
    if looks_like_code(record.reason):
        _refuse(f"reason {HAS_CODE_FORM}")
    check_can_replace(record.release, record.replaces)
    for name, one in (("made_up", record.made_up), ("export", record.export)):
        if one is None:
            continue
        for field in ("matches", "players"):
            if getattr(one, field) < 1:
                _refuse(f"{name}.{field} must be 1 or more")
        # An export can be so small that the engine predicts nothing in it.
        least = 1 if name == "made_up" else 0
        if not least <= one.predicted <= one.matches:
            _refuse(f"{name}.predicted must be from {least} to {name}.matches")
    if record.export is not None and not _DATA_VERSION.fullmatch(record.export.data_version):
        _refuse("export.data_version must be the first 12 characters of a sha256")
    return record


def records_between(top: Path, before: str | None, after: str) -> tuple[LabelChangeRecord, ...]:
    """The records that the commit after has and the one before does not, by their numbers.

    Without a commit before they are all that after has.
    """
    old = {} if before is None else files_at(top, before, LABEL_CHANGES)
    new = files_at(top, after, LABEL_CHANGES)
    found = {
        number: name
        for name in new.keys() - old.keys()
        if (number := record_number(name)) is not None
    }
    records = []
    for _, name in sorted(found.items()):
        try:
            records.append(read_label_change(new[name]))
        except LabelChangeError as error:
            _refuse(f"{name}: {error}")
    return tuple(records)


def sets_like(parameter_set: str, records: Iterable[LabelChangeRecord]) -> frozenset[str]:
    """This parameter set and those that label changes made from it, given in their order.

    They all have its rating settings. A set that was fitted anew comes from no record.
    """
    found = {parameter_set}
    for one in records:
        if one.replaces.parameter_set in found:
            found.add(one.release.parameter_set)
    return frozenset(found)


def read_label_change(data: bytes) -> LabelChangeRecord:
    """The fields of a record. This is enough for one that is published, which was checked."""
    try:
        found = load(data)
        # Another format has other fields, so it is named before they are looked at.
        if found.get("format", FORMAT) != FORMAT:
            _refuse(f"format must be {FORMAT}")
        return read(LabelChangeRecord, found)
    except JsonError as error:
        _refuse(str(error))


def check_can_replace(release: Release, current: Release) -> None:
    """Raise LabelChangeError unless the release can take the place of the current one."""
    if same_release(release, current):
        _refuse("the release is the current one, so there is no change to check")
    if not is_final(release.engine_version):
        _refuse("the release does not have a final version number, so it is not a published one")


def check_no_candidate_waits(plans: Mapping[int, bytes | None], over: Collection[int]) -> None:
    """Raise LabelChangeError while a locked candidate can still be scored.

    plans has the cycle.json in the lock tag of each cycle, and over the cycles that have their
    result or are declared ended on main. A new release would replace the one that the candidate
    is tested against.
    """
    for cycle, data in sorted(plans.items()):
        if cycle not in over and _has_candidate(data, cycle):
            _refuse(
                f"cycle {cycle} has a candidate that is locked, and neither a result nor a "
                "declaration on main that it ended. Until then no label change ships"
            )


def _has_candidate(data: bytes | None, cycle: int) -> bool:
    """Whether a locked plan has a candidate. One that cannot be read counts as if it had."""
    try:
        return data is None or parse_cycle_plan(data, cycle).candidate is not None
    except OpenEvalError:
        return True


def _check_reason_form(reason: str, called: str) -> None:
    if not is_plain_line(reason):
        _refuse(f"{called} must be one line of printable ASCII, and not empty")


# The comparison.


@dataclass(frozen=True)
class Trace:
    """What one engine makes of a ledger, in a form that only shows whether another does the same.

    states has whether each match counted and a hash of all ratings and RDs after it, and
    predictions the share and the win probability of each predicted match. Both are by match id.
    shown has a hash of the shown RDs for each of DAYS_AWAY.
    """

    states: Mapping[str, tuple[bool, str]]
    predictions: Mapping[str, tuple[str, str]]
    shown: tuple[str, ...]


@dataclass(frozen=True)
class Differences:
    """In how many matches two engines differ. All of it has to be exactly equal.

    counted and predicted are the matches that only one of them counted or predicted, and states
    those after which any rating or RD differs. shares and win_probabilities are among the
    matches that both predicted. shown_after are those of DAYS_AWAY at which a shown RD differs.
    """

    matches: int
    counted: int
    states: int
    predicted: int
    shares: int
    win_probabilities: int
    shown_after: tuple[int, ...]

    @property
    def any(self) -> bool:
        numbers = (self.counted, self.states, self.predicted, self.shares, self.win_probabilities)
        return any(numbers) or bool(self.shown_after)

    @property
    def in_words(self) -> str:
        """Each kind of difference that there is, with its number of matches."""
        kinds = {
            "with another rating or RD after it": self.states,
            "that only one engine counts": self.counted,
            "that only one predicts": self.predicted,
            "with another expected share": self.shares,
            "with another win probability": self.win_probabilities,
        }
        found = [f"{number} {kind}" for kind, number in kinds.items() if number]
        if self.shown_after:
            days = " and ".join(map(str, self.shown_after))
            also = "and " if found else ""
            found.append(f"{also}another shown RD {days} days after the last match")
        return ", ".join(found)


def run_engine(folder: Path, release: Release, matches: bytes, called: str) -> Trace:
    """What the engine in folder makes of a matches.csv, in a process of its own.

    called names the engine in a message. Raises LabelChangeError when it is not one with the
    parameters of the release, or cannot run this package's code.
    """
    # Only this user can read the folder, and it is gone afterwards.
    with tempfile.TemporaryDirectory() as name:
        path = Path(name) / MATCHES_FILE
        path.write_bytes(matches)
        # -I keeps the current folder and the environment out, and -B writes nothing.
        command = [sys.executable, "-I", "-B", "-c", _TRACE_SCRIPT]
        arguments = [
            str(folder),
            release.parameter_set,
            "null",
            release.parameter_fingerprint,
            str(path),
            json.dumps(DAYS_AWAY),
        ]
        result = subprocess.run([*command, *arguments], capture_output=True, text=True)
    if result.returncode != 0:
        last = (result.stderr.strip().splitlines() or ["no message"])[-1]
        _refuse(f"{called} failed: {without_codes(last)}")
    try:
        found = json.loads(result.stdout)
        return Trace(
            states={one: (counted, sha256) for one, (counted, sha256) in found["states"].items()},
            predictions={one: (share, win) for one, (share, win) in found["predictions"].items()},
            shown=tuple(found["shown"]),
        )
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        _refuse(f"{called} printed something other than what the comparison needs")


def _refuse(problem: str) -> NoReturn:
    raise LabelChangeError(problem) from None


def compare(one: Trace, other: Trace) -> Differences:
    """How two traces of the same matches differ."""
    ids = one.states.keys() | other.states.keys()
    states = [(one.states.get(name), other.states.get(name)) for name in ids]
    both = one.predictions.keys() & other.predictions.keys()
    predictions = [(one.predictions[name], other.predictions[name]) for name in both]
    pairs = zip(DAYS_AWAY, one.shown, other.shown, strict=True)
    return Differences(
        matches=len(ids),
        counted=sum(first is None or last is None or first[0] != last[0] for first, last in states),
        states=sum(first is None or last is None or first[1] != last[1] for first, last in states),
        predicted=len(one.predictions.keys() ^ other.predictions.keys()),
        shares=sum(first[0] != last[0] for first, last in predictions),
        win_probabilities=sum(first[1] != last[1] for first, last in predictions),
        shown_after=tuple(days for days, first, last in pairs if first != last),
    )


# The command.


@dataclass(frozen=True)
class _Engine:
    """An engine that can run from its folder."""

    folder: Path
    release: Release
    called: str


@dataclass(frozen=True)
class _Compared:
    """How the two engines compare on one set of matches, and what a record says of that set."""

    differences: Differences
    matches: int
    players: int
    predicted: int


def check_label_change(repo: Path, records: Path, *, wheel: Path, reason: str) -> LabelChangeRecord:
    """Write the next label-changes/NN.json if the release of this checkout changes only a label.

    That is when the installed engine, which must be that release, gives exactly the ratings and
    predictions of the current release on origin's main, whose wheel this is. Otherwise nothing
    is written.
    """
    _check_reason_form(reason, "--reason")
    _check_temporary_folder()
    store = open_records(records)
    if not store.root.is_dir():
        _refuse(f"{store.root} is not a folder. Give the right one with --records")
    top = checkout_top(repo)
    _check_checkout(top)
    refs = remote_refs(top, MAIN, "refs/tags/cycle-*")
    if MAIN not in refs:
        _refuse("the remote origin has no branch main")
    fetch(top, MAIN)
    main = refs[MAIN]
    _check_nothing_waits(top, refs, store)
    commit = git(top, "rev-parse", "HEAD").decode().strip()
    running = read_running(top, commit)
    release, current = running.engine.release, current_release(top, main)
    check_can_replace(release, current)
    number = _next_number(top, main, commit)

    data = newest_export(store)
    rows = () if data is None else _read_export(data)
    codes = input_codes(rows)
    check_reason(reason, codes, running.hashes, "--reason")
    made_up = made_up_matches()
    with tempfile.TemporaryDirectory() as folder:
        unpack_engine(_as_candidate(current), wheel, Path(folder), f"{RELEASE_FILE} on main")
        engines = (
            _Engine(Path(folder), current, "the current engine"),
            _Engine(Path(open_engine.__file__).parent.parent, release, "the installed engine"),
        )
        invented = _compare_on(made_up, parse_matches(made_up), *engines)
        held = None if data is None else _compare_on(data, rows, *engines)
    _check_equal({"made-up matches": invented, "matches of the export": held})
    record = LabelChangeRecord(
        format=FORMAT,
        number=number,
        release=release,
        replaces=current,
        reason=reason,
        made_up=MadeUp(
            hashlib.sha256(made_up).hexdigest(),
            invented.matches,
            invented.players,
            invented.predicted,
        ),
        export=None
        if held is None
        else OfExport(data_version(data), held.matches, held.players, held.predicted),
    )
    text = encode(record)
    # CI reads the file the same way.
    parse_label_change(text, number)
    texts = {record_file(number): text.decode()}
    write_public_texts(top, texts, codes=codes, hashes=running.hashes)
    return record


def _check_temporary_folder() -> None:
    """The engines get the export in a temporary file, so that is private data too."""
    try:
        private_path(Path(tempfile.gettempdir()))
    except PrivatePathError as error:
        _refuse(f"{error} Set TMPDIR to a folder outside every checkout.")


def _check_checkout(top: Path) -> None:
    try:
        check_clean(top)
        check_addresses(top)
    except CheckoutError as error:
        _refuse(str(error))


def _check_nothing_waits(top: Path, refs: Mapping[str, str], store: Records) -> None:
    """Refuse while a ship waits for its pin, or a locked candidate for its result.

    refs are those of origin, whose main is here.
    """
    main = refs[MAIN]
    scored = read_score_records(top, refs)
    if waiting := unmerged_ships(top, main, scored):
        _refuse(
            f"the ship that cycle {waiting[0]} decided is not merged, and no other release can "
            "come before it"
        )
    locks = {int(tag[1]): name for name in refs if (tag := _LOCK_TAG.fullmatch(name))}
    plans = {}
    for cycle, name in locks.items():
        # Else a wrong folder would look like one whose exports were all deleted.
        if cycle not in store.locked_cycles() and refs[name] not in store.pending(cycle):
            _refuse(
                f"{store.root} has no lock of cycle {cycle}, and origin has one. Give the right "
                "folder with --records"
            )
        fetch(top, name)
        plan = f"{CycleNames(cycle).folder}/cycle.json"
        plans[cycle] = files_at(top, refs[name], plan).get(plan)
    check_no_candidate_waits(plans, scored.keys() | read_ended(top, main, refs, store).keys())


def _next_number(top: Path, main: str, commit: str) -> int:
    """The number after the last one on main, once the commit adds no record of its own."""
    published = files_at(top, main, LABEL_CHANGES)
    for name in files_at(top, commit, LABEL_CHANGES).keys() - published.keys():
        _refuse(
            f"the checkout has {name} already, and main does not. Delete it in a commit, then run "
            "this again"
        )
    return max(filter(None, map(record_number, published)), default=0) + 1


def newest_export(store: Records) -> bytes | None:
    """The matches.csv of the newest export that is still held.

    A count or a lock reads the export of its day, so the last of them to read one gives its
    time. A score run can come long after its export, so there the time is when it was made. An
    export without matches shows nothing, so it is passed over. None when no other is held. Raises
    RecordsError when one may only be away, or is not the file that its record names.
    """
    for _, version, sha256 in sorted(set(_times(store)), reverse=True):
        data = store.kept_files(version, sha256, None)
        if data is not None and _has_matches(data):
            return data
    return None


def _has_matches(data: bytes) -> bool:
    """Whether there is a match in an export. One that cannot be read is refused later."""
    try:
        return bool(parse_matches(data))
    except InputError:
        return True


def _times(store: Records) -> Iterator[tuple[datetime, str, str]]:
    """The times that say how new an export is, with its data version and its sha256.

    These are each read by a count or a lock, and the exported_at of what a score run read. When
    only score runs read an export and no exported_at can be read, the first run gives the time.
    The export can be older, but not newer, and a later run never makes it new.
    """
    read = set()
    first_runs: dict[tuple[str, str], datetime] = {}
    for cycle in store.cycles():
        for count in read_runs(store, cycle):
            read.add((count.run_at, count.data_version, count.matches_sha256))
        for _, _, data in locks_of(store, cycle):
            lock = decode(LockRecord, data)
            read.add((lock.locked_at, lock.data_version, lock.matches_sha256))
        for run in read_run_records(store, cycle).values():
            export = run.data_version, run.matches_sha256
            first_runs[export] = min(run.started_at, first_runs.get(export, run.started_at))
    yield from read
    dated = {(version, sha256) for _, version, sha256 in read}
    for (version, sha256), first_run in first_runs.items():
        made = list(export_times(store, version))
        if not made and (version, sha256) not in dated:
            made = [first_run]
        yield from ((moment, version, sha256) for moment in made)


def _read_export(data: bytes) -> tuple[MatchRecord, ...]:
    try:
        return tuple(parse_matches(data))
    except InputError:
        # Its message can hold the code of a match.
        _refuse(
            f"the newest export that is held, {data_version(data)}, cannot be read by this "
            "version, so nothing can be compared on it"
        )


def _as_candidate(release: Release) -> EngineCandidate:
    """The release in the form in which a wheel is checked and unpacked."""
    return EngineCandidate(
        kind="engine",
        source=RELEASE_FILE,
        engine_version=release.engine_version,
        wheel_sha256=release.wheel_sha256,
        parameter_set=release.parameter_set,
        parameters=None,
        parameter_fingerprint=release.parameter_fingerprint,
        built_on=release,
    )


def _compare_on(
    data: bytes, rows: Iterable[MatchRecord], current: _Engine, new: _Engine
) -> _Compared:
    """Compare the engines on the matches of data, which are these rows."""
    one, other = (
        run_engine(each.folder, each.release, data, each.called) for each in (current, new)
    )
    ledger = [row.match for row in rows]
    return _Compared(
        differences=compare(one, other),
        matches=len(ledger),
        players=len({player for match in ledger for player in (*match.team_a, *match.team_b)}),
        predicted=len(other.predictions),
    )


def _check_equal(compared: Mapping[str, _Compared | None]) -> None:
    found = [
        f"Of the {one.differences.matches} {name}: {one.differences.in_words}."
        for name, one in compared.items()
        if one is not None and one.differences.any
    ]
    if found:
        raise LabelDifferenceError(
            f"the release changes more than a label. {' '.join(found)} Nothing was written. Test "
            "this release as the candidate of a cycle"
        )


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    parser = commands.add_parser(
        "check-label-change",
        help="check that a new engine release changes only a label, so that it can ship without "
        "a cycle",
    )
    parser.add_argument(
        "--repo",
        type=Path,
        required=True,
        help="a clean checkout of the pull request that moves the pin and release.json",
    )
    parser.add_argument("--records", type=Path, required=True, help="the private records folder")
    parser.add_argument(
        "--current-wheel",
        type=Path,
        required=True,
        metavar="PATH",
        help="the wheel of the release that release.json on main names",
    )
    parser.add_argument(
        "--reason",
        required=True,
        help="the reason for the change, as one line of printable ASCII (it becomes public)",
    )
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> int:
    record = check_label_change(
        args.repo, args.records, wheel=args.current_wheel, reason=args.reason
    )
    new, old = record.release, record.replaces
    say(
        f"Engine {new.engine_version} with {new.parameter_set} gives exactly the ratings and "
        f"predictions of engine {old.engine_version} with {old.parameter_set}."
    )
    say(f"made-up matches: {record.made_up.matches}, with {record.made_up.players} players")
    if record.export is None:
        say("No export with matches is held, so only the made-up matches were compared.")
    else:
        say(
            f"export {record.export.data_version}: {record.export.matches} matches, with "
            f"{record.export.players} players"
        )
    say(f"The record is in {record_file(record.number)}. Commit it in this pull request.")
    say(
        "Run open-eval check-cycles again just before the merge, because a lock or a ship since "
        "now can stop this pull request."
    )
    return 0
