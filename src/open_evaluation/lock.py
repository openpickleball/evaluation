# SPDX-License-Identifier: AGPL-3.0-or-later
"""Lock a cycle, as METHOD.md sections 8 and 14 define it.

The lock is one push of a branch and a tag. Everything before it can be thrown
away: the commits are built without touching the checkout, and the private
record waits in a folder of its own. Everything after it can be done again by a
second run.
"""

import argparse
import hashlib
import json
import re
import tempfile
import time
from collections.abc import Mapping
from contextlib import suppress
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, date, timedelta
from pathlib import Path
from typing import Any

from open_engine import Config, Match

from . import OpenEvalError
from .candidate import (
    CandidateError,
    candidate_lock,
    check_approved_moves,
    check_candidate_rule,
    check_caps_known,
    check_fitted_value,
    check_new_settings,
    check_not_on_hold,
    is_stale,
    parity_holds,
    refreshed_fingerprint,
    release_lock,
)
from .candidate_caps import check_can_be_shown, public_texts, uncovered_moves
from .clock import CLOSING_HOUR, Clock, seconds_left, session_date, utc_now
from .commits import (
    CheckoutError,
    CommitBuilder,
    check_addresses,
    check_clean,
    parse_refs,
)
from .count import read_runs
from .cycle_data import candidate_settings
from .cycle_plan import (
    Candidate,
    CyclePlanError,
    EngineCandidate,
    InRepositoryCandidate,
    ParametersCandidate,
    Rule,
    StandardReason,
    cycle_label,
    parse_cycle_plan,
    standard_plan,
)
from .ended import LOCKED_LATE, ended_file, late_cycles, read_ended
from .lock_correction import read_lock
from .lock_record import EngineLock, History, LockRecord, render_lock
from .lock_times import (
    ANSWER_WAIT,
    LockTimeError,
    LockTimes,
    NotOnGitHubError,
    UncountedLockError,
    ask_github,
    published_in_time,
    within,
)
from .output import say
from .paths import GitError, checkout_top, git
from .publish import check_reason
from .records import Export, Records, open_records, read_export
from .release import EngineRecord, Release, check_engine_against, parse_release
from .schedule import codes_in, parse_schedule, schedule_csv
from .score_sources import LockChain, planned_at, read_public_lock
from .source import Package, files_at, package_at, running_package
from .terms import HASH_LIST, MissingHashListError, parse_hashes
from .typed_json import JsonError, decode, encode, load
from .window import Stop, twelve_month_date

MAIN = "refs/heads/main"
_HASHES = HASH_LIST.as_posix()
_LOCK_TAG = re.compile("refs/tags/cycle-([0-9]{2,})-lock")
_SECTION_9 = re.compile(r"^## 9\. .*?(?=^## |\Z)", re.MULTILINE | re.DOTALL)
_WAIT = ANSWER_WAIT  # for a question to GitHub, which must not use up the session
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
    """The rule that the cycle locks with. A standard reason means the standard plan.

    reason is the one that the plan gives for its change, and moves are the texts of the
    moves that it approves. public_texts are what the report will say on the change caps.
    uncovered says which moves go past a cap with no approval.
    """

    rule: Rule
    candidate: EngineLock | None
    standard_reason: StandardReason | None
    reason: str | None = None
    moves: Mapping[str, str] = field(default_factory=dict)
    public_texts: tuple[str, ...] = ()
    uncovered: tuple[str, ...] = ()


def run_lock(
    repo: Path,
    data: Path,
    records: Path,
    cycle: int,
    *,
    candidate_wheel: Path | None = None,
    late_reason: str | None = None,
    clock: Clock = utc_now,
    lock_times: LockTimes = ask_github,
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
    _check_checkout(top)
    refs = _remote_refs(top)
    commit = _checked_commit(top, refs)
    _check_next(top, refs, store, names, commit)
    base = _read_base(top, commit)
    replaced = _late_before(top, refs, store, names, commit, within(_WAIT, lock_times))
    if replaced is not None:
        _check_same_plan(top, commit, replaced, names)
    found = _read_data(data, today)
    previous = _previous_stop(store, cycle, today, found.export, late_reason, replaced)
    if late_reason is not None:
        # The lock would fix it for good, and no score of the cycle could then show it.
        check_reason(late_reason, found.codes, base.hashes, "--late-reason")
    choice = _choose_plan(top, base, names, candidate_wheel, replaced, found.codes)
    if choice.reason is not None:
        # An export does not hold the codes of withheld matches, so the form of a code is
        # refused too. A plan can still be reworded here, and after the lock it cannot.
        check_reason(choice.reason, found.codes, base.hashes, f"the reason in {names.cycle_json}")
    for where, text in choice.moves.items():
        check_reason(text, found.codes, base.hashes, f"{where} in {names.cycle_json}")
    for text in choice.public_texts:
        # Each text in it has passed alone. A term or a code can run from one into the next.
        where = "the report on the moves of the candidate and their reasons, one after another,"
        check_reason(text, found.codes, base.hashes, f"{where} in {names.cycle_json}")
    for one in choice.uncovered:
        # It stops nothing: the maintainer may want this result. Nothing is written yet.
        say(
            f"WARNING: {names.cycle_json}: {one}. So the report will say that the candidate broke "
            "the change caps, and the candidate does not ship. This cannot be changed after the "
            "lock"
        )

    history = schedule_csv(found.history)
    with tempfile.TemporaryDirectory() as folder:
        builder = CommitBuilder(top, Path(folder), found.codes, base.hashes)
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


def _check_checkout(top: Path) -> None:
    try:
        check_clean(top)
        check_addresses(top)
    except CheckoutError as error:
        raise LockError(str(error)) from None


def _remote_refs(top: Path) -> dict[str, str]:
    """The commit of main and of every lock tag and lock branch on the remote."""
    listed = git(top, "ls-remote", "origin", MAIN, "refs/tags/cycle-*", "refs/heads/lock/*")
    return parse_refs(listed)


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
    if fault := lock_tags_fault(refs):
        raise LockError(fault)
    following = len(_locks_on_origin(refs)) + 1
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


def _locks_on_origin(refs: Mapping[str, str]) -> list[int]:
    """The cycles that have a lock tag, in order."""
    return sorted(int(found[1]) for found in map(_LOCK_TAG.fullmatch, refs) if found)


def lock_tags_fault(refs: Mapping[str, str]) -> str | None:
    """What is wrong when the lock tags on origin skip a cycle. A correction asks it too."""
    locked = _locks_on_origin(refs)
    if locked == list(range(1, len(locked) + 1)):
        return None
    return f"the lock tags on origin skip a cycle: they are for {locked}"


def section_9_fault(method: bytes) -> str | None:
    """What is wrong when a METHOD.md still has a flag of section 9. A correction asks it too."""
    section = _SECTION_9.search(method.decode())
    if section is None:
        return "METHOD.md has no section 9, so its rules cannot be checked"
    if _FLAG in " ".join(section[0].split()).lower():
        return f'a rule in section 9 of METHOD.md is still "{_FLAG}"'
    return None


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
    if fault := section_9_fault(files.get("METHOD.md", b"")):
        raise LockError(fault)
    for name in ("release.json", "uv.lock"):
        if name not in files:
            raise LockError(f"commit {commit} has no {name}")
    release = parse_release(files["release.json"], "release.json")
    engine = check_engine_against(release, files["uv.lock"], "uv.lock")
    return _Base(commit, package, engine, hashes)


def _read_data(data: Path, today: date) -> _Data:
    export = read_export(data)
    matches = parse_schedule(export.matches)
    history = [match for match in matches if match.played_on <= today]
    if not history:
        raise LockError(f"the export has no match dated on or before {today}")
    return _Data(export, history, len(matches) - len(history), codes_in(export.matches))


def _late_before(
    top: Path,
    refs: Mapping[str, str],
    store: Records,
    names: _Names,
    commit: str,
    ask: LockTimes,
) -> LockChain | None:
    """The lock of the cycle before when it never counts, which main has to declare.

    GitHub has to show it too, because this lock then skips the count of that cycle. A cycle
    that is declared ended for another reason gets no question, so that one whose time GitHub
    never shows has a way out.
    """
    before = names.cycle - 1
    ended = read_ended(top, commit, refs, store)
    is_late = before in late_cycles(ended)
    if before == 0 or (before in ended and not is_late):
        return None
    chain = read_public_lock(top, refs, store, read_lock(store, before))
    declared = f'{ended_file(before)} says "{LOCKED_LATE}"'
    try:
        published = published_in_time(top, before, chain.tagged, chain.original.lock_date, ask)
    except UncountedLockError as error:
        if is_late:
            return chain
        raise LockError(
            f"{error}. {_never_counts(before)} Merge it, and then lock again"
        ) from error
    except LockTimeError as error:
        if is_late:
            raise LockError(f"{declared}, and nothing shows it: {error}") from error
        unknown = f"nothing shows that the lock of cycle {before} was published in time: {error}"
        if isinstance(error, NotOnGitHubError):
            say(f"WARNING: {unknown}. That cycle can never be scored")
            return None
        raise LockError(
            f"{unknown}. If it was late, this cycle must not lock on its count. Run lock again "
            "(cycles/README.md)"
        ) from error
    if is_late:
        raise LockError(
            f"{declared}, and GitHub shows that the lock was in time: it was published at "
            f"{published:%Y-%m-%d %H:%M:%S} UTC. Ask the maintainer"
        )
    return None


def _never_counts(cycle: int) -> str:
    """What to do about a lock that never counts."""
    return (
        f"So the lock of cycle {cycle} never counts. Declare the cycle ended with "
        f'{ended_file(cycle)} and the reason "{LOCKED_LATE}" (cycles/README.md).'
    )


def _check_same_plan(top: Path, commit: str, replaced: LockChain, names: _Names) -> None:
    """Refuse another plan than the one that was merged for the cycle whose place this takes."""
    before = _Names(replaced.original.cycle)
    source = planned_at(top, replaced.tagged, before.cycle)
    planned, now = _merged_plan(top, source, before), _merged_plan(top, commit, names)
    if planned is None and now is not None:
        raise LockError(
            f"cycle {before.cycle} had no merged plan and locked too late, so cycle {names.cycle} "
            f"takes its place without one. Take {names.plan} and {names.cycle_json} off main. "
            "That plan can be the one of a later cycle"
        )
    if planned is not None and (now is None or not _is_same_plan(planned, now)):
        raise LockError(
            f"cycle {before.cycle} locked too late, so cycle {names.cycle} takes its place with "
            f"the same plan. {names.cycle_json} on main must be there, with {names.plan}, and "
            f"differ from {before.cycle_json} at {source} only in cycle and, in the candidate, in "
            "built_on, package_version and package_sha256, and in parameter_fingerprint when "
            "built_on differs"
        )


def _merged_plan(top: Path, commit: str, names: _Names) -> dict[str, Any] | None:
    """The fields of a merged cycle.json, or None without a whole plan."""
    files = files_at(top, commit, names.plan, names.cycle_json)
    try:
        return load(files[names.cycle_json]) if len(files) == 2 else None
    except JsonError as error:
        raise LockError(f"{names.cycle_json}: {error}") from None


def _is_same_plan(planned: Mapping[str, Any], now: Mapping[str, Any]) -> bool:
    """Whether two plans differ only in the cycle and in what names the release and the code."""
    before, after = planned["candidate"], now.get("candidate")
    if isinstance(before, dict) and isinstance(after, dict):
        can_differ = {"built_on", "package_version", "package_sha256"}
        if before["built_on"] != after.get("built_on"):
            # The same values have another fingerprint in another release.
            can_differ.add("parameter_fingerprint")
        before, after = (
            {name: value for name, value in one.items() if name not in can_differ}
            for one in (before, after)
        )
    own = {"cycle": None, "candidate": None}
    return before == after and dict(planned) | own == dict(now) | own


def _previous_stop(
    store: Records,
    cycle: int,
    today: date,
    export: Export,
    late_reason: str | None,
    replaced: LockChain | None,
) -> Stop | None:
    """The previous cycle's stop, as today's count of the same export gives it.

    A lock that takes the place of a late one keeps the stop that the late one had.
    """
    stop = None
    if replaced is not None:
        stop = replaced.original.previous
    elif cycle > 1:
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


def _choose_plan(
    top: Path,
    base: _Base,
    names: _Names,
    wheel: Path | None,
    replaced: LockChain | None,
    codes: frozenset[str],
) -> _Choice:
    """The merged plan, or the standard plan in the three cases of METHOD.md section 8.

    The names that the plan and the candidate give to settings are checked here, because the
    messages of the other checks show them.
    """

    def check(text: str, where: str) -> None:
        check_reason(text, codes, base.hashes, f"{where} in {names.cycle_json}")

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
        return _Choice(plan.rule, None, None, plan.reason)
    release = base.engine.release
    if is_stale(candidate, release):
        if replaced is not None and replaced.original.standard_plan_reason != "stale_plan":
            _check_no_refresh(files[names.cycle_json], candidate, release, names, wheel)
        return _Choice("none", None, "stale_plan")
    for where, text in plan.move_names.items():
        check(text, where)
    try:
        check_candidate_rule(candidate, plan.rule)
        check_fitted_value(plan)
        check_caps_known(plan.rule, release.engine_version)
        check_approved_moves(plan.approved_moves, candidate, release)
        record = candidate_lock(candidate, base.engine, base.package, wheel)
        check_new_settings(plan, release, wheel)
        check_not_on_hold(candidate)
    except CyclePlanError as error:
        raise LockError(f"{names.cycle_json}: {error}") from None
    if isinstance(candidate, InRepositoryCandidate) and not parity_holds(candidate, release):
        return _Choice("none", None, "parity_failed")
    settings = candidate_settings(plan, Config.published(release.parameter_set), wheel)
    choice = _Choice(plan.rule, record, None, plan.reason, plan.move_texts)
    if settings is None:
        return choice
    check_can_be_shown(plan, release, settings, check)
    return replace(
        choice,
        public_texts=public_texts(plan, release, settings),
        uncovered=uncovered_moves(plan, release, settings),
    )


def _check_no_refresh(
    data: bytes, candidate: Candidate, release: Release, names: _Names, wheel: Path | None
) -> None:
    """Refuse a plan that only became stale after the late lock, while it can be refreshed.

    This lock takes the place of the late one with the same plan, and the standard plan would
    drop it. When the same plan is not valid with the present release, there is no way to refresh
    it, and the standard plan locks as for every stale plan. A copy of the change caps that is
    missing, or a wheel that cannot be read, says nothing on the plan, so neither of them leads
    to the standard plan.
    """
    changed: dict[str, Any] = {"built_on": asdict(release)}
    try:
        if isinstance(candidate, ParametersCandidate):
            changed["parameter_fingerprint"] = refreshed_fingerprint(candidate)
        fields = load(data)
        fields["candidate"] |= changed
        plan = parse_cycle_plan(json.dumps(fields).encode(), names.cycle)
        if plan.candidate is not None:
            check_candidate_rule(plan.candidate, plan.rule)
            check_fitted_value(plan)
        check_approved_moves(plan.approved_moves, plan.candidate, release)
        with suppress(CandidateError, OSError):
            check_new_settings(plan, release, wheel)
    except OpenEvalError:
        return
    raise LockError(
        f"{names.cycle_json} was built on another release than the one in release.json now, and "
        "the late lock had not found it stale. Merge the same plan with these values in its "
        f"candidate, and lock again: {json.dumps(changed)}"
    )


# The lock itself.


def _commit_plan(
    builder: CommitBuilder, names: _Names, commit: str, reason: StandardReason | None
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


def cycle_number(text: str) -> int:
    """The number of a cycle as a command takes it."""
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
    parser.add_argument("--cycle", type=cycle_number, required=True, help="the cycle to lock")
    parser.add_argument(
        "--candidate-wheel", type=Path, metavar="PATH", help="the wheel of an engine candidate"
    )
    parser.add_argument(
        "--late-reason",
        metavar="TEXT",
        help="why the lock was not taken in the session that set the stopping date "
        "(the cycle's report shows it)",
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
    say(_time_shown(args.repo, locked))
    say(
        f"Next, open the pull request: gh pr create --base main --head {branch} "
        f'--title "Lock cycle {record.cycle}" --body "Refs #9"'
    )
    return 0


def _time_shown(repo: Path, locked: Locked) -> str:
    """What GitHub shows of this lock. The lock is there, so this never fails."""
    record = locked.record
    ask = within(_WAIT, ask_github)
    try:
        published = published_in_time(repo, record.cycle, locked.commit, record.lock_date, ask)
    except UncountedLockError as error:
        return f"WARNING: {error}. {_never_counts(record.cycle)}"
    except OpenEvalError as error:
        return (
            f"WARNING: nothing shows yet that this lock was published in time: {error}. It does "
            "not count until GitHub shows it (cycles/README.md)"
        )
    return (
        f"GitHub shows that the lock was published at {published:%Y-%m-%d %H:%M:%S} UTC, which "
        "is in time"
    )
