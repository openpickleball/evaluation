# SPDX-License-Identifier: AGPL-3.0-or-later
"""Correct a lock record that was wrong from the start (METHOD.md section 14).

The operator gives a reason and the wheels, and never a value. Each value comes from the
files that the lock fixed and from the engines, with the code of that lock. So a
correction can only say what was locked. The original record and its tag stay.
"""

import argparse
import hashlib
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

from . import OpenEvalError
from .candidate import CandidateError, candidate_lock, engine_lock, release_lock
from .clock import Clock, utc_now
from .commits import (
    CommitBuilder,
    adds_only,
    check_addresses,
    check_clean,
    fetch,
    remote_refs,
)
from .cycle_plan import EngineCandidate, InRepositoryCandidate
from .lock import cycle_number, lock_tags_fault, section_9_fault
from .lock_correction import (
    CorrectedLock,
    FirstScore,
    LockCorrection,
    changed_fields,
    check_correction,
    check_reason_form,
    correction_file,
    correction_tag,
    parse_correction,
    read_corrections,
    read_lock,
    render_correction,
)
from .output import say
from .paths import GitError, checkout_top, git
from .reason_rules import read_reason_rules
from .records import Records, open_records
from .run_record import RunRecord, read_run_records
from .score_sources import (
    MAIN,
    METHOD_FILE,
    RELEASE_FILE,
    Base,
    CycleNames,
    LockChain,
    differences,
    read_base,
    read_chain,
)
from .source import files_at
from .typed_json import encode

_REFS = (MAIN, "refs/tags/cycle-*", "refs/heads/lock/*")


class RelockError(OpenEvalError):
    """The lock record cannot be corrected, or not now."""


@dataclass(frozen=True)
class Relocked:
    """A correction that is public and recorded. commit is the one that its tag names.

    changed are the names of the values that it changed. finished says that an earlier run
    had pushed it, and this one only recorded it.
    """

    correction: LockCorrection
    changed: tuple[str, ...]
    commit: str
    finished: bool = False


def run_relock(
    repo: Path,
    records: Path,
    cycle: int,
    *,
    reason: str,
    release_wheel: Path,
    candidate_wheel: Path | None = None,
    clock: Clock = utc_now,
) -> Relocked:
    """Correct the lock record of a cycle, or finish a correction that was interrupted.

    It runs at the tag of the lock, on any day and at any time. A refusal leaves the
    checkout, its refs, the remote and the records as they were.
    """
    store = open_records(records)
    top = checkout_top(repo)
    names = CycleNames(cycle)
    refs = remote_refs(top, *_REFS)
    finished = _finish_interrupted(top, store, names, refs)
    if finished is not None:
        return finished

    now = time_of(clock())
    chain = _check_place(top, store, names, refs)
    log = read_run_records(store, cycle)
    number = len(chain.corrections) + 1
    check_reason_form(reason)
    rules = read_reason_rules(top, refs, store, cycle)
    rules.check(reason, "--reason")
    base = read_base(top, names, candidate_wheel)
    _check_base(top, base)
    _check_release_wheel(base, release_wheel)
    lock = replace(chain.in_force, **true_values(base, chain.taken_from, names))
    if not changed_fields(chain.in_force, lock):
        raise RelockError(
            f"nothing differs: the lock record of cycle {cycle} has the values of the files and "
            "engines that were locked"
        )
    # What a score asks of the record that it uses.
    if wrong := differences(base, lock):
        raise RelockError(f"the corrected record would still be wrong: {'; '.join(wrong)}")
    correction = LockCorrection(
        cycle=cycle,
        number=number,
        corrects=chain.tagged,
        corrected_at=now.replace(microsecond=0),
        reason=reason,
        first_score=_first_score(names, refs, log),
        lock=lock,
    )
    check_correction(correction, chain.original, chain.in_force)
    with tempfile.TemporaryDirectory() as folder:
        commit = CommitBuilder(top, Path(folder), rules.codes, rules.hashes).commit(
            chain.tagged,
            {correction_file(cycle, number): render_correction(correction, chain.in_force)},
            f"Correct the lock record of cycle {cycle}",
            "The record was wrong from the start. METHOD.md, section 14, allows this\n"
            "correction, which changes nothing that was tested.",
        )

    if remote_refs(top, *_REFS) != refs or read_run_records(store, cycle) != log:
        raise RelockError(
            "a branch or a tag moved on origin, or a run of the cycle was logged, while the "
            "correction was made. Nothing was pushed. Run relock again"
        )
    store.write_pending_correction(cycle, number, commit, encode(correction))
    _push(top, names, number, commit)
    try:
        step = _finish(top, store, names, number, commit)
    except (OpenEvalError, OSError) as error:
        raise RelockError(
            f"the correction is public on origin, but this machine could not record it: {error}. "
            "Run relock again to finish"
        ) from error
    return Relocked(step.correction, step.changed, commit)


def time_of(now: datetime) -> datetime:
    """The time in UTC. A correction can be made at any time, so only the zone is checked."""
    if now.utcoffset() is None:
        raise RelockError("the clock gives no time zone")
    return now.astimezone(UTC)


# Before the correction: what is refused.


def _check_place(
    top: Path, store: Records, names: CycleNames, refs: Mapping[str, str]
) -> LockChain:
    """The lock so far, once the checkout is at its tag and the next names are free."""
    cycle, tag = names.cycle, correction_tag(names.cycle, 0)
    check_clean(top)
    check_addresses(top)
    if names.lock_tag not in refs:
        raise RelockError(f"cycle {cycle} is not locked on origin, so there is nothing to correct")
    if fault := lock_tags_fault(refs):
        raise RelockError(fault)
    head = git(top, "rev-parse", "HEAD").decode().strip()
    if head != refs[names.lock_tag]:
        raise RelockError(
            f"check out the tag {tag}, because only the code of a lock can correct it: {top} is "
            f"at {head}, and the tag is at {refs[names.lock_tag]}"
        )
    chain = read_chain(top, refs, store, cycle)
    lock_file = f"{names.folder}/lock.md"
    if not adds_only(top, chain.taken_from, refs[names.lock_tag], lock_file):
        raise RelockError(f"the commit of the tag {tag} does more than to add {lock_file}")
    number = len(chain.corrections) + 1
    branch, following = names.correction_branch(number), names.correction_tag(number)
    if branch in refs:
        raise RelockError(
            f"origin already has a branch {branch.removeprefix('refs/heads/')}. See what is on "
            "it, then delete it"
        )
    if git(top, "for-each-ref", following):
        raise RelockError(
            f"{top} has a tag {following.removeprefix('refs/tags/')} that origin does not have"
        )
    if MAIN not in refs:
        raise RelockError("the remote origin has no branch main")
    fetch(top, MAIN)
    name = correction_file(cycle, number)
    if files_at(top, refs[MAIN], name):
        raise RelockError(f"main already has {name}")
    return chain


def _first_score(
    names: CycleNames, refs: Mapping[str, str], log: Mapping[int, RunRecord]
) -> FirstScore:
    """How far the first locked score run was. Its tag on origin makes a result public."""
    if names.score_tag in refs:
        return "public"
    return "started" if any(run.kind == "locked" for run in log.values()) else "not_started"


def _check_base(top: Path, base: Base) -> None:
    """What a lock asks of its base, and read_base does not, because a score reports it."""
    method = files_at(top, base.commit, METHOD_FILE).get(METHOD_FILE, b"")
    if fault := section_9_fault(method):
        raise RelockError(fault)
    if isinstance(base.plan.candidate, InRepositoryCandidate):
        candidate_lock(base.plan.candidate, base.engine, base.package, None)


def _check_release_wheel(base: Base, wheel: Path) -> None:
    """Refuse a wheel that is not the locked release, or an installed engine that is not from it.

    The installed engine was checked against its own installer only.
    """
    release = base.engine.release
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    if digest != release.wheel_sha256:
        raise RelockError(
            f"{wheel} has the sha256 {digest}, not {release.wheel_sha256} as in {RELEASE_FILE}"
        )
    # A wheel is unpacked and asked in one way, whichever engine it holds. So a release that
    # needs another package is refused, as such a candidate is.
    engine = EngineCandidate(
        kind="engine",
        source=RELEASE_FILE,
        engine_version=release.engine_version,
        wheel_sha256=release.wheel_sha256,
        parameter_set=release.parameter_set,
        parameters=None,
        parameter_fingerprint=release.parameter_fingerprint,
        built_on=release,
    )
    try:
        found = engine_lock(engine, wheel, RELEASE_FILE)
    except CandidateError as error:
        raise RelockError(f"{wheel} does not hold the release of {RELEASE_FILE}: {error}") from None
    if found.installed_files_sha256 != base.engine.installed_files_sha256:
        raise RelockError(
            f"the files of the installed engine have the digest "
            f"{base.engine.installed_files_sha256}, and that is not those of {wheel}, which have "
            f"{found.installed_files_sha256}"
        )


def true_values(base: Base, taken_from: str, names: CycleNames) -> dict[str, object]:
    """Every value that a correction can set, as the lock should have recorded it."""
    return {
        "commit": taken_from,
        "rule": base.plan.rule,
        "standard_plan_reason": base.plan.standard_plan_reason,
        "method_sha256": base.files[METHOD_FILE],
        "plan_sha256": base.files[f"{names.folder}/plan.md"],
        "cycle_json_sha256": base.files[f"{names.folder}/cycle.json"],
        "release_json_sha256": base.files[RELEASE_FILE],
        "package_sha256": base.package.sha256,
        "locked_release": release_lock(base.engine),
        "candidate": base.candidate,
    }


# The push, and what a second run can finish.


def _push(top: Path, names: CycleNames, number: int, commit: str) -> None:
    """Push the branch and the tag together. A push can land although git reports a failure."""
    branch, tag = names.correction_branch(number), names.correction_tag(number)
    try:
        git(
            top,
            "push",
            "--atomic",
            "--no-verify",
            "--no-follow-tags",
            "origin",
            f"{commit}:{branch}",
            f"{commit}:{tag}",
        )
    except GitError as error:
        try:
            landed = remote_refs(top, *_REFS).get(tag)
        except GitError:
            raise RelockError(
                "the push failed, and origin cannot say whether the correction reached it: "
                f"{error}. Run relock again"
            ) from error
        if landed is None:
            raise RelockError(
                f"the push failed, and origin does not show the correction: {error}. Run relock "
                "again"
            ) from error
        if landed != commit:
            raise RelockError(
                f"the push failed, because origin already has a correction {number} of cycle "
                f"{names.cycle} at {landed}: {error}"
            ) from error


def _finish_interrupted(
    top: Path, store: Records, names: CycleNames, refs: Mapping[str, str]
) -> Relocked | None:
    """Finish a correction whose push worked. The tag fixed it, so nothing else is asked."""
    for number, commit in store.pending_corrections(names.cycle):
        tag = names.correction_tag(number)
        if refs.get(tag) == commit:
            fetch(top, tag)
            step = _finish(top, store, names, number, commit)
            return Relocked(step.correction, step.changed, commit, finished=True)
    return None


def _finish(
    top: Path, store: Records, names: CycleNames, number: int, commit: str
) -> CorrectedLock:
    """Make the private record of a public correction final."""
    cycle = names.cycle
    original = read_lock(store, cycle)
    earlier = read_corrections(store, cycle)[: number - 1]
    if len(earlier) != number - 1:
        raise RelockError(f"{store.root} has no record of {correction_tag(cycle, number - 1)}")
    before = earlier[-1].lock if earlier else original
    # Another run can have made it final meanwhile.
    data = store.correction_at(cycle, number, commit)
    if data is None:
        raise RelockError(f"{store.root} has no record of {correction_tag(cycle, number)}")
    correction = parse_correction(data, number, original, before)
    name, tag = correction_file(cycle, number), names.correction_tag(number)
    if files_at(top, commit, name) != {name: render_correction(correction, before).encode()}:
        raise RelockError(f"the record in {store.root} does not match {name} of the tag")
    local = git(top, "for-each-ref", "--format=%(objectname)", tag).decode().strip()
    if not local:
        # The empty value is what git expects there now, so it never replaces a tag.
        git(top, "update-ref", tag, commit, "")
    elif local != commit:
        raise RelockError(
            f"{top} has a tag {tag.removeprefix('refs/tags/')} at {local}, and on origin it is "
            f"at {commit}. Delete the local one"
        )
    store.finish_correction(cycle, number, commit)
    return CorrectedLock(correction, before)


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    parser = commands.add_parser(
        "relock",
        help="correct a lock record that was wrong from the start, without changing what was "
        "locked",
    )
    parser.add_argument(
        "--repo", type=Path, required=True, help="a clean checkout of the cycle's lock tag"
    )
    parser.add_argument("--records", type=Path, required=True, help="the private records folder")
    parser.add_argument(
        "--cycle", type=cycle_number, required=True, help="the cycle whose lock record is wrong"
    )
    parser.add_argument(
        "--reason",
        metavar="TEXT",
        required=True,
        help="why the record was wrong, as one line of printable ASCII. It becomes public "
        "at once, and nothing checks it for a figure of the monitoring, so give none",
    )
    parser.add_argument(
        "--release-wheel",
        type=Path,
        metavar="PATH",
        required=True,
        help="the wheel of the locked release",
    )
    parser.add_argument(
        "--candidate-wheel", type=Path, metavar="PATH", help="the wheel of an engine candidate"
    )
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> int:
    done = run_relock(
        args.repo,
        args.records,
        args.cycle,
        reason=args.reason,
        release_wheel=args.release_wheel,
        candidate_wheel=args.candidate_wheel,
    )
    cycle, number = done.correction.cycle, done.correction.number
    names = CycleNames(cycle)
    branch = names.correction_branch(number).removeprefix("refs/heads/")
    say(f"The lock record of cycle {cycle} is corrected.")
    if done.finished:
        say("An earlier run had pushed this correction, with its own reason. It is recorded now.")
    say(f"corrected: {', '.join(done.changed)}")
    say(f"tag: {correction_tag(cycle, number)} at {done.commit}")
    file = correction_file(cycle, number)
    if number == 1:
        say(f"The branch {branch} goes to main by a pull request that adds the one file {file}.")
        say(f"If the pull request of lock/cycle-{names.label} is still open, merge that one first.")
    else:
        # The branch holds the file of the correction before it too.
        before = names.correction_branch(number - 1).removeprefix("refs/heads/")
        say(f"The branch {branch} stands on {before}. Merge the pull request of {before} first.")
        say(f"Then the pull request of {branch} adds the one file {file}.")
    say(
        f"Next, open the pull request: gh pr create --base main --head {branch} "
        f'--title "Correct the lock record of cycle {cycle}" --body "Refs #9"'
    )
    return 0
