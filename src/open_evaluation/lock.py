# SPDX-License-Identifier: AGPL-3.0-or-later
"""Lock a cycle, as METHOD.md sections 8 and 14 define it.

The lock is one push of a branch and a tag. Everything before it can be thrown
away: the commits are built without touching the checkout, and the private
record waits in a folder of its own. Everything after it can be done again by a
second run.
"""

import argparse
import hashlib
import re
import tempfile
import time
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, timedelta
from pathlib import Path

from open_engine import Match

from . import OpenEvalError
from .candidate import candidate_lock, check_candidate_rule, is_stale, parity_holds, release_lock
from .clock import CLOSING_HOUR, Clock, seconds_left, session_date, utc_now
from .count import read_runs
from .cycle_plan import (
    CyclePlanError,
    EngineCandidate,
    InRepositoryCandidate,
    Rule,
    StandardReason,
    cycle_label,
    parse_cycle_plan,
    standard_plan,
)
from .lock_record import EngineLock, History, LockRecord, render_lock
from .output import say
from .paths import GitError, checkout_top, git
from .publish import write_public_texts
from .records import Export, Records, open_records, read_export
from .release import EngineRecord, check_engine_against, parse_release
from .schedule import codes_in, parse_schedule, schedule_csv
from .source import Package, files_at, package_at, running_package
from .terms import HASH_LIST, MissingHashListError, parse_hashes
from .typed_json import decode, encode
from .window import Stop, twelve_month_date
from .withheld import WITHHELD_FILE, parse_withheld

MAIN = "refs/heads/main"
_HASHES = HASH_LIST.as_posix()
_LOCK_TAG = re.compile("refs/tags/cycle-([0-9]{2,})-lock")
_SECTION_9 = re.compile(r"^## 9\. .*?(?=^## |\Z)", re.MULTILINE | re.DOTALL)
_FLAG = "flagged for the owner to confirm"


class LockError(OpenEvalError):
    """The cycle cannot be locked."""


@dataclass(frozen=True)
class Locked:
    """A lock that is public and recorded. commit is the one that its tag names."""

    record: LockRecord
    commit: str


@dataclass(frozen=True)
class _Names:
    """What a cycle's files and refs are called."""

    cycle: int

    @property
    def label(self) -> str:
        return cycle_label(self.cycle)

    @property
    def branch(self) -> str:
        return f"refs/heads/lock/cycle-{self.label}"

    @property
    def tag(self) -> str:
        return f"refs/tags/cycle-{self.label}-lock"

    @property
    def plan(self) -> str:
        return f"cycles/{self.label}/plan.md"

    @property
    def cycle_json(self) -> str:
        return f"cycles/{self.label}/cycle.json"

    @property
    def lock(self) -> str:
        return f"cycles/{self.label}/lock.md"


@dataclass(frozen=True)
class _Base:
    """The merged state that the lock is taken from."""

    commit: str
    package: Package
    engine: EngineRecord
    hashes: frozenset[str]


@dataclass(frozen=True)
class _Data:
    """The export, split at the lock date, with every code that no public text may hold."""

    export: Export
    history: list[Match]
    rows_after: int
    codes: frozenset[str]


@dataclass(frozen=True)
class _Choice:
    """The rule that the cycle locks with. A standard reason means the standard plan."""

    rule: Rule
    candidate: EngineLock | None
    standard_reason: StandardReason | None


def run_lock(
    repo: Path,
    data: Path,
    records: Path,
    cycle: int,
    *,
    candidate_wheel: Path | None = None,
    late_reason: str | None = None,
    clock: Clock = utc_now,
) -> Locked:
    """Lock the cycle, or finish a lock of it that was interrupted after its push.

    Any refusal leaves the checkout and the remote as they were.
    """
    store = open_records(records, data)
    top = checkout_top(repo)
    names = _Names(cycle)
    finished = _finish_interrupted(top, store, names)
    if finished is not None:
        return finished

    today = session_date(clock())
    _check_clean(top)
    _check_addresses(top)
    refs = _remote_refs(top)
    commit = _checked_commit(top, refs)
    _check_next(top, refs, store, names, commit)
    base = _read_base(top, commit)
    found = _read_data(data, today)
    previous = _previous_stop(store, cycle, today, found.export, late_reason)
    choice = _choose_plan(top, base, names, candidate_wheel)

    history = schedule_csv(found.history)
    with tempfile.TemporaryDirectory() as folder:
        builder = _Builder(top, Path(folder), found.codes, base.hashes)
        parent = _commit_plan(builder, names, commit, choice.standard_reason)
        start = today + timedelta(days=1)
        record = LockRecord(
            cycle=cycle,
            rule=choice.rule,
            standard_plan_reason=choice.standard_reason,
            commit=parent,
            locked_at=clock().astimezone(UTC).replace(microsecond=0),
            lock_date=today,
            window_start=start,
            twelve_month_date=twelve_month_date(start),
            **_file_hashes(top, parent, names),
            package_sha256=base.package.sha256,
            locked_release=release_lock(base.engine),
            candidate=choice.candidate,
            data_version=found.export.data_version,
            matches_sha256=found.export.matches_sha256,
            withheld_sha256=found.export.withheld_sha256,
            history=History(
                matches=len(found.history),
                first=found.history[0].played_on,
                last=found.history[-1].played_on,
                sha256=_sha256(history),
            ),
            rows_after_lock_date=found.rows_after,
            previous=previous,
            late_reason=late_reason,
        )
        tagged = builder.commit(
            parent,
            {names.lock: render_lock(record)},
            f"Lock cycle {cycle}",
            "This records what the lock fixed before the window opened, as METHOD.md,\n"
            "section 14, asks.",
        )

    store.keep_export(found.export)
    _check_unmoved(top, refs)
    # The push must end before the session does. Its time runs from this reading of the clock.
    read_at, now = time.monotonic(), clock()
    if session_date(now) != today:
        raise LockError(f"the lock began on {today}, and it is now another date")
    store.write_pending(cycle, tagged, encode(record), history)
    _push(top, names, tagged, read_at + seconds_left(now))
    try:
        return _finish(top, store, names, tagged)
    except (OpenEvalError, OSError) as error:
        raise LockError(
            f"cycle {cycle} is locked on origin, but this machine could not record it: {error}. "
            "Run lock again to finish."
        ) from error


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# Before the lock: what is refused.


def _check_clean(top: Path) -> None:
    if git(top, "status", "--porcelain", "--untracked-files=all"):
        raise LockError(f"{top} has uncommitted changes or new files")


def _check_addresses(top: Path) -> None:
    """Refuse a remote whose push would not go where the guards look.

    No message shows an address, because one can hold a token.
    """
    fetched, pushed = (
        git(top, "remote", "get-url", *push, "--all", "origin").splitlines()
        for push in ((), ("--push",))
    )
    if len(fetched) != 1 or fetched != pushed:
        raise LockError("origin must have one address, for both fetch and push. See git remote -v.")


def _remote_refs(top: Path) -> dict[str, str]:
    """The commit of main and of every lock tag and lock branch on the remote."""
    listed = git(
        top, "ls-remote", "origin", MAIN, "refs/tags/cycle-*", "refs/heads/lock/*"
    ).decode()
    pairs = (line.split("\t") for line in listed.splitlines())
    # An annotated tag is listed twice, and the second line names its commit.
    return {name.removesuffix("^{}"): commit for commit, name in pairs}


def _checked_commit(top: Path, refs: Mapping[str, str]) -> str:
    """The commit that is checked out, once it is main's latest one on the remote."""
    head = git(top, "rev-parse", "HEAD").decode().strip()
    if MAIN not in refs:
        raise LockError("the remote origin has no branch main")
    if head != refs[MAIN]:
        raise LockError(
            f"{top} is at {head}, and the latest commit of main on origin is {refs[MAIN]}"
        )
    return head


def _check_next(
    top: Path, refs: Mapping[str, str], store: Records, names: _Names, commit: str
) -> None:
    """Refuse a cycle that is locked in any place, or that is not the next one."""
    cycle = names.cycle
    if names.tag in refs:
        raise LockError(f"cycle {cycle} is already locked, at {refs[names.tag]}")
    locked = sorted(int(found[1]) for found in map(_LOCK_TAG.fullmatch, refs) if found)
    following = len(locked) + 1
    if locked != list(range(1, following)):
        raise LockError(f"the lock tags on origin skip a cycle: they are for {locked}")
    if cycle != following:
        raise LockError(f"the next cycle to lock is {following}, not {cycle}")
    if names.branch in refs:
        raise LockError(f"origin already has a branch {names.branch.removeprefix('refs/heads/')}")
    if git(top, "for-each-ref", names.tag):
        raise LockError(
            f"{top} has a tag {names.tag.removeprefix('refs/tags/')} that origin does not have"
        )
    if files_at(top, commit, names.lock):
        raise LockError(f"main already has {names.lock}")
    if cycle in store.locked_cycles():
        raise LockError(f"{store.root} already has a lock record of cycle {cycle}")


def _read_base(top: Path, commit: str) -> _Base:
    """The conditions of METHOD.md section 8 on what is merged."""
    package = package_at(top, commit)
    if running_package() != package:
        raise LockError(f"the running package is not the one that is merged at {commit}")
    # Never from the checkout, where git can be told to ignore a change.
    files = files_at(top, commit, "METHOD.md", _HASHES, "release.json", "uv.lock")
    if _HASHES not in files:
        raise MissingHashListError(f"there is no hash list at {_HASHES} in commit {commit}")
    hashes = parse_hashes(files[_HASHES], _HASHES)
    section = _SECTION_9.search(files.get("METHOD.md", b"").decode())
    if section is None:
        raise LockError("METHOD.md has no section 9, so its rules cannot be checked")
    if _FLAG in " ".join(section[0].split()).lower():
        raise LockError(f'a rule in section 9 of METHOD.md is still "{_FLAG}"')
    for name in ("release.json", "uv.lock"):
        if name not in files:
            raise LockError(f"commit {commit} has no {name}")
    release = parse_release(files["release.json"], "release.json")
    engine = check_engine_against(release, files["uv.lock"], "uv.lock")
    return _Base(commit, package, engine, hashes)


def _read_data(data: Path, today: date) -> _Data:
    export = read_export(data)
    if export.withheld is None:
        raise LockError(f"{data} has no {WITHHELD_FILE}, so the export is not complete")
    matches = parse_schedule(export.matches)
    withheld = parse_withheld(export.withheld, {match.match_id for match in matches})
    history = [match for match in matches if match.played_on <= today]
    if not history:
        raise LockError(f"the export has no match dated on or before {today}")
    codes = codes_in(export.matches).union(*((row.match_id, row.chain_id) for row in withheld))
    return _Data(export, history, len(matches) - len(history), codes)


def _previous_stop(
    store: Records, cycle: int, today: date, export: Export, late_reason: str | None
) -> Stop | None:
    """The previous cycle's stop, as today's count of the same export gives it."""
    stop = None
    if cycle > 1:
        store.lock(cycle - 1)
        runs = read_runs(store, cycle - 1)
        if not runs or runs[-1].run_date != today:
            raise LockError(f"cycle {cycle - 1} has no count of {today}. Run count first.")
        if runs[-1].matches_sha256 != export.matches_sha256:
            raise LockError("the count of today read other data. Use the same export for both.")
        stop = runs[-1].stop
        if stop is None:
            raise LockError(f"cycle {cycle - 1} has no stopping date yet")
    late = stop is not None and stop.set_on != today
    if late and not (late_reason or "").strip():
        raise LockError(
            f"the count of {stop.set_on} set the stopping date, so this lock is late. "
            "Give the reason with --late-reason."
        )
    if late_reason is not None and not late:
        raise LockError("this lock is not late, so it takes no --late-reason")
    return stop


def _choose_plan(top: Path, base: _Base, names: _Names, wheel: Path | None) -> _Choice:
    """The merged plan, or the standard plan in the three cases of METHOD.md section 8."""
    files = files_at(top, base.commit, names.plan, names.cycle_json)
    plan = None
    if len(files) == 2:
        try:
            plan = parse_cycle_plan(files[names.cycle_json], names.cycle)
        except CyclePlanError as error:
            raise LockError(f"{names.cycle_json}: {error}") from None
        if plan.standard_plan:
            raise LockError(f"{names.cycle_json}: only a lock writes the standard plan")
    candidate = None if plan is None else plan.candidate
    if wheel is not None and not isinstance(candidate, EngineCandidate):
        raise LockError("no merged plan has an engine candidate, so it takes no --candidate-wheel")
    if plan is None:
        return _Choice("none", None, "no_plan_merged")
    if candidate is None:
        return _Choice(plan.rule, None, None)
    release = base.engine.release
    if is_stale(candidate, release):
        return _Choice("none", None, "stale_plan")
    try:
        check_candidate_rule(candidate, plan.rule)
    except CyclePlanError as error:
        raise LockError(f"{names.cycle_json}: {error}") from None
    record = candidate_lock(candidate, base.engine, base.package, wheel)
    if isinstance(candidate, InRepositoryCandidate) and not parity_holds(candidate, release):
        return _Choice("none", None, "parity_failed")
    return _Choice(plan.rule, record, None)


# The lock itself.


@dataclass(frozen=True)
class _Builder:
    """Makes commits from checked texts, without the checkout, its index or its branches.

    Nothing leads to these commits until they are pushed.
    """

    top: Path
    folder: Path
    codes: frozenset[str]
    hashes: frozenset[str]

    def commit(self, parent: str, texts: Mapping[str, str], subject: str, body: str) -> str:
        """A signed-off commit that adds the texts to parent, or replaces them there."""
        out = self.folder / parent
        write_public_texts(out, texts, codes=self.codes, hashes=self.hashes)
        index = self.folder / f"{parent}.index"
        git(self.top, "read-tree", parent, index=index)
        for name in texts:
            blob = self._ask("hash-object", "-w", "--no-filters", "--", str(out / name))
            entry = f"100644,{blob},{name}"
            git(self.top, "update-index", "--add", "--cacheinfo", entry, index=index)
        tree = self._ask("write-tree", index=index)
        # The identity is followed by a time, which a sign-off does not have.
        who = self._ask("var", "GIT_COMMITTER_IDENT").rpartition(">")[0]
        message = f"{subject}\n\n{body}\n\nSigned-off-by: {who}>\n"
        return self._ask("commit-tree", tree, "-p", parent, stdin=message.encode())

    def _ask(self, *args: str, stdin: bytes | None = None, index: Path | None = None) -> str:
        return git(self.top, *args, stdin=stdin, index=index).decode().strip()


def _commit_plan(
    builder: _Builder, names: _Names, commit: str, reason: StandardReason | None
) -> str:
    """The commit that the hashes of the lock cover: with the standard plan, if that is used."""
    if reason is None:
        return commit
    plan, cycle_json = standard_plan(names.cycle, reason)
    return builder.commit(
        commit,
        {names.plan: plan, names.cycle_json: cycle_json},
        f"Use the standard plan for cycle {names.cycle}",
        "METHOD.md, section 8, gives a cycle this plan when it has no merged plan that\n"
        f"can be locked. The reason here is {reason}.",
    )


def _file_hashes(top: Path, commit: str, names: _Names) -> dict[str, str]:
    """The sha256 of each file that a lock fixes by itself, by its field of LockRecord."""
    fixed = {
        "method_sha256": "METHOD.md",
        "plan_sha256": names.plan,
        "cycle_json_sha256": names.cycle_json,
        "release_json_sha256": "release.json",
    }
    files = files_at(top, commit, *fixed.values())
    return {field: _sha256(files[name]) for field, name in fixed.items()}


def _check_unmoved(top: Path, refs: Mapping[str, str]) -> None:
    """Refuse when a merge or another lock reached the remote since the start."""
    now = _remote_refs(top)
    if now.get(MAIN) != refs[MAIN]:
        raise LockError(
            "main moved on origin while the lock ran. Update the checkout and lock again."
        )
    if now != refs:
        raise LockError("another lock reached origin while this one ran")


def _push(top: Path, names: _Names, commit: str, deadline: float) -> None:
    """Push the branch and the tag together. This is the moment of the lock.

    When it fails, the private record stays, because the remote can still
    complete a push that this machine gave up on. At the deadline, a value of
    time.monotonic(), the push is stopped while this process runs. No hook runs,
    since a slow one would use up that time.
    """
    try:
        git(
            top,
            "push",
            "--atomic",
            "--no-verify",
            "--no-follow-tags",
            "origin",
            f"{commit}:{names.branch}",
            f"{commit}:{names.tag}",
            timeout=deadline - time.monotonic(),
        )
    except GitError as error:
        try:
            landed = _remote_refs(top).get(names.tag)
        except GitError:
            raise LockError(
                f"the push failed, and origin cannot say whether the lock reached it: {error}. "
                "Run lock again."
            ) from error
        if landed is None:
            raise LockError(
                f"the push failed, and origin does not show the lock: {error}. Run lock again."
            ) from error
        if landed != commit:
            raise LockError(
                f"the push failed, because origin already has a lock of cycle {names.cycle} "
                f"at {landed}: {error}"
            ) from error


# After the lock: what a second run can finish.


def _finish_interrupted(top: Path, store: Records, names: _Names) -> Locked | None:
    """Finish a lock whose push worked. This needs no session, because the tag fixed the lock."""
    pending = store.pending(names.cycle)
    if not pending:
        return None
    commit = _remote_refs(top).get(names.tag)
    if commit not in pending:
        return None
    git(top, "fetch", "--no-tags", "origin", names.tag)
    return _finish(top, store, names, commit)


def _finish(top: Path, store: Records, names: _Names, commit: str) -> Locked:
    """Make the private record of a public lock final, unless another run already did."""
    unfinished = commit in store.pending(names.cycle)
    data = store.pending_lock(names.cycle, commit) if unfinished else store.lock(names.cycle)
    record = decode(LockRecord, data)
    if files_at(top, commit, names.lock) != {names.lock: render_lock(record).encode()}:
        raise LockError(f"the record in {store.root} does not match {names.lock} of the tag")
    local = git(top, "for-each-ref", "--format=%(objectname)", names.tag).decode().strip()
    if not local:
        git(top, "update-ref", names.tag, commit, "")
    elif local != commit:
        raise LockError(
            f"{top} has a tag {names.tag.removeprefix('refs/tags/')} at {local}, and on origin "
            f"it is at {commit}. Delete the local one."
        )
    if unfinished:
        store.finish(names.cycle, commit)
    # The cycle has its one lock now, so no other record of it can become public.
    for other in store.pending(names.cycle):
        store.drop_pending(names.cycle, other)
    return Locked(record, commit)


def _cycle_number(text: str) -> int:
    if not re.fullmatch("[1-9][0-9]{0,3}", text):
        raise argparse.ArgumentTypeError("must be a whole number from 1")
    return int(text)


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    parser = commands.add_parser(
        "lock", help=f"lock the next cycle for good, on a Monday before {CLOSING_HOUR}:00 UTC"
    )
    parser.add_argument("--repo", type=Path, required=True, help="a clean checkout of main")
    parser.add_argument("--data", type=Path, required=True, help="the folder with the export")
    parser.add_argument("--records", type=Path, required=True, help="the private records folder")
    parser.add_argument("--cycle", type=_cycle_number, required=True, help="the cycle to lock")
    parser.add_argument(
        "--candidate-wheel", type=Path, metavar="PATH", help="the wheel of an engine candidate"
    )
    parser.add_argument(
        "--late-reason",
        metavar="TEXT",
        help="why the lock was not taken in the session that set the stopping date (kept private)",
    )
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> int:
    locked = run_lock(
        args.repo,
        args.data,
        args.records,
        args.cycle,
        candidate_wheel=args.candidate_wheel,
        late_reason=args.late_reason,
    )
    record = locked.record
    names = _Names(record.cycle)
    branch = names.branch.removeprefix("refs/heads/")
    say(f"Cycle {record.cycle} is locked.")
    say(f"tag: {names.tag.removeprefix('refs/tags/')} at {locked.commit}")
    say(f"lock date: {record.lock_date}, window start: {record.window_start}")
    say(f"rule: {record.rule}")
    if record.standard_plan_reason is not None:
        say(f"reported deviation: the standard plan was used ({record.standard_plan_reason})")
    if record.late_reason is not None:
        say("reported deviation: the lock is later than the session that set the stopping date")
    say(f"data_version: {record.data_version}")
    say(f"history matches: {record.history.matches}")
    say(f"rows dated after the lock date, left out: {record.rows_after_lock_date}")
    say(
        f"Next, open the pull request: gh pr create --base main --head {branch} "
        f'--title "Lock cycle {record.cycle}" --body "Refs #9"'
    )
    return 0
