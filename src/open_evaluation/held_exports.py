# SPDX-License-Identifier: AGPL-3.0-or-later
"""List the exports that are kept, and the records that still name each one.

METHOD.md section 14 keeps an export while any rule can still use it, and a rerun or
a later count of deviations can. That of a count is also needed until monitor has handled
the count. That is for a person to judge, so nothing here deletes an export or says that
one can go.
"""

import argparse
import contextlib
import os
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from .count import read_runs
from .cycle_plan import cycle_label, parse_cycle_plan
from .dataset import MATCHES_FILE
from .lock_record import LockRecord
from .output import say
from .paths import checkout_top, git
from .records import Records, RecordsError, counts_file, open_records, withheld_file
from .run_record import read_run_records
from .source import files_at
from .typed_json import decode

_LOCK_TAG = re.compile("refs/tags/cycle-([0-9]{2,})-lock")


@dataclass(frozen=True)
class Held:
    """The kept exports by data version, each with what names it.

    missing says which named export is not here in full, and what names it. unread
    are the locked cycles whose tag is not in the checkout that was given.
    """

    exports: Mapping[str, tuple[str, ...]]
    missing: tuple[str, ...]
    unread: tuple[int, ...] = ()


@dataclass(frozen=True)
class _Use:
    """A record that names an export, and the files of it that the record names."""

    name: str
    data_version: str
    files: tuple[str, ...]


def read_held(records: Records, repo: Path | None = None) -> Held:
    """What the records folder holds. With repo, the plans in its lock tags count too."""
    if not records.root.is_dir():
        raise RecordsError(f"{records.root} is not a folder")
    uses = list(_uses(records))
    unread: tuple[int, ...] = ()
    if repo is not None:
        plans = _locked_plans(checkout_top(repo))
        uses += _fits(plans)
        unread = tuple(cycle for cycle in records.locked_cycles() if cycle not in plans)
    kept = records.exports()
    return Held(
        exports={
            version: tuple(use.name for use in uses if use.data_version == version)
            for version in kept
        },
        missing=tuple(
            problem for use in uses if (problem := _missing(use, kept.get(use.data_version)))
        ),
        unread=unread,
    )


def _uses(records: Records) -> Iterator[_Use]:
    for cycle in records.cycles():
        for run in read_runs(records, cycle):
            files = _files(run.withheld_sha256)
            yield _Use(f"the count of cycle {cycle} on {run.run_date}", run.data_version, files)
        for name, data in _locks(records, cycle):
            lock = decode(LockRecord, data)
            files = _files(lock.withheld_sha256)
            yield _Use(f"{name} of cycle {cycle}", lock.data_version, files)
        for number, run in read_run_records(records, cycle).items():
            name = f"run {number} of cycle {cycle} ({run.kind}), {run.started_at.date()}"
            yield _Use(name, run.data_version, _files(run.withheld_sha256, run.counts_sha256))


def _locks(records: Records, cycle: int) -> Iterator[tuple[str, bytes]]:
    if cycle in records.locked_cycles():
        yield "the lock", records.lock(cycle)
    for commit in records.pending(cycle):
        # A lock can have stopped before its record was written.
        with contextlib.suppress(FileNotFoundError):
            yield "an unfinished lock", records.pending_lock(cycle, commit)


def _files(withheld_sha256: str | None, counts_sha256: str | None = None) -> tuple[str, ...]:
    """The files of an export whose record has these hashes."""
    withheld = () if withheld_sha256 is None else (withheld_file(withheld_sha256),)
    counts = () if counts_sha256 is None else (counts_file(counts_sha256),)
    return (MATCHES_FILE, *withheld, *counts)


def _locked_plans(top: Path) -> dict[int, bytes | None]:
    """The cycle.json of every lock tag in this repository. Nothing is asked of the remote."""
    listed = git(top, "for-each-ref", "--format=%(refname)", "refs/tags/cycle-*-lock")
    plans = {}
    for ref in os.fsdecode(listed).splitlines():
        tag = _LOCK_TAG.fullmatch(ref)
        if tag is not None:
            name = f"cycles/{tag[1]}/cycle.json"
            plans[int(tag[1])] = files_at(top, ref, name).get(name)
    return plans


def _fits(plans: Mapping[int, bytes | None]) -> Iterator[_Use]:
    for cycle, data in plans.items():
        if data is None:
            raise RecordsError(f"the tag cycle-{cycle_label(cycle)}-lock has no cycle.json")
        fitted = parse_cycle_plan(data, cycle).fitted_value
        if fitted is not None:
            name = f"the fitted value in the plan of cycle {cycle}"
            yield _Use(name, fitted.data_version, (MATCHES_FILE,))


def _missing(use: _Use, kept: frozenset[str] | None) -> str | None:
    named = f"export {use.data_version} is named by {use.name}, and it"
    if kept is None:
        return f"{named} is not here"
    gone = [name for name in use.files if name not in kept]
    return f"{named} has no {' and no '.join(gone)} here" if gone else None


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    parser = commands.add_parser(
        "exports", help="list the exports that are kept and the records that name each one"
    )
    parser.add_argument("--records", type=Path, required=True, help="the private records folder")
    parser.add_argument(
        "--repo",
        type=Path,
        help="a folder in the checkout, to read from its lock tags which export a fitted value "
        "was made on",
    )
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> int:
    held = read_held(open_records(args.records), args.repo)
    for version, names in held.exports.items():
        say(f"export {version}:")
        for name in names or ("no record here names it",):
            say(f"- {name}")
    for problem in held.missing:
        say(f"missing: {problem}")
    if args.repo is None:
        say("No plan was read, so an export that a value was fitted on is not marked. Give --repo.")
    else:
        say(
            "Plans that are merged and not locked were not read. The export that one of them was "
            "fitted on is still needed."
        )
    for cycle in held.unread:
        say(
            f"The plan of cycle {cycle} was not read, because the checkout has no tag "
            f"cycle-{cycle_label(cycle)}-lock. Run git fetch --tags there."
        )
    say(
        f"{len(held.exports)} kept. This list does not say which export can be deleted: a rerun "
        "or a later count of deviations can still need one (METHOD.md, section 14), and that of a "
        "count is needed until open-eval monitor has handled that count."
    )
    return 0
