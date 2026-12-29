# SPDX-License-Identifier: AGPL-3.0-or-later
"""Check the cycle folders of a pull request before it merges.

A plan that is not valid would stop its lock, and a change to what a cycle
locked would show another plan than the one that ran (METHOD.md section 8). A
report that changed after its score would show another result than the one that
counts, and a release that no cycle tested must not become the current one
(section 9), unless a record shows that it changes only a label. All this is
read from the commits and tags of this repository. Only a new declaration that a
cycle ended is also compared with what GitHub shows, because it is final once it
is merged (section 14).
"""

import argparse
import hashlib
import os
import re
from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from open_engine import Config

from . import OpenEvalError
from .candidate import (
    candidate_lock,
    check_approved_moves,
    check_candidate_rule,
    check_caps_known,
    check_fitted_value,
    check_not_on_hold,
    is_stale,
)
from .candidate_caps import names_can_be_shown, uncovered_moves
from .candidate_sections import DESCRIPTIONS, lacks_ratings, missing
from .codes import HAS_CODE_FORM, looks_like_code
from .cycle_data import candidate_settings
from .cycle_plan import (
    CyclePlan,
    CyclePlanError,
    EngineCandidate,
    cycle_label,
    parse_cycle_plan,
)
from .dataset import parse_matches
from .ended import ENDED_FILE, LOCKED_LATE, EndedCycle, EndedError, ended_file, parse_ended
from .engine_release import (
    ENGINE_RELEASE_FILE,
    EngineReleaseError,
    check_can_follow,
    parse_engine_release,
)
from .label_change import (
    LABEL_CHANGES,
    LabelChangeError,
    check_no_candidate_waits,
    parse_label_change,
    record_file,
    record_number,
)
from .label_matches import made_up_matches
from .lock_correction import is_correction_file
from .lock_record import lock_date_in
from .lock_times import (
    ANSWER_WAIT,
    LockTimeError,
    LockTimes,
    UncountedLockError,
    ask_github,
    published_in_time,
    within,
)
from .output import complain, say
from .paths import checkout_top, git
from .release import Release, ReleaseFileError, check_engine, parse_release, read_release
from .releases import (
    RELEASE_FILE,
    ReleasesError,
    ScoredCycle,
    local_score_records,
    unmerged_ships,
)
from .score_record import SCORE_FILE
from .source import files_at, package_at
from .terms import in_github

CYCLES = "cycles"
PROBLEM_FOUND = 1
_PLAN_FILES = ("plan.md", "cycle.json")
_LOCKED_FILES = (*_PLAN_FILES, "lock.md")
_REPORT_FILE = "report.md"
_PDF_FILE = "report.pdf"
# What a scored cycle can have beside the files that its score.json names.
_OTHER_FILES = (SCORE_FILE, _PDF_FILE, ENGINE_RELEASE_FILE)
_DEVIATION_FILE = re.compile("(deviation-[1-9][0-9]*)/.+")
_REGULAR_MODES = ("100644", "100755")
_LOCK_TAG = re.compile("refs/tags/cycle-([0-9]{2,})-lock")
_CYCLE_FILE = re.compile(f"{CYCLES}/([0-9]{{2,}})/.+")


def check_cycles(repo: Path, base: str) -> list[str]:
    """The problems of the cycle folders at the checked-out commit, against the commit base."""
    top = checkout_top(repo)
    files = files_at(top, "HEAD", CYCLES)
    base_commit = _commit(top, base)
    published = files_at(top, base_commit, CYCLES)
    changed = _changed_files(top, base)
    problems = [*_entry_problems(top)]
    problems += [
        f"{name}: only README.md and the cycle folders 01, 02 and so on belong in {CYCLES}"
        for name in files
        if name != f"{CYCLES}/README.md" and _cycle_of(name) is None
    ]
    # A deleted folder is in no commit's files, so the changed names count too.
    for cycle in sorted({cycle for name in (*files, *changed) if (cycle := _cycle_of(name))}):
        locked = _is_locked(top, cycle)
        if locked:
            problems += _changes_after_lock(top, _lock_tag(cycle), cycle, files, changed)
        problems += _plan_problems(top, cycle, files, locked)
        problems += _correction_problems(top, cycle, files, published)
        problems += _ended_problems(top, cycle, files, published, locked)
        problems += _report_problems(top, cycle, files)
        problems += _changes_after_publishing(cycle, files, published)
    new_records = {
        cycle: data
        for name, data in files.items()
        if name not in published
        and (cycle := _cycle_of(name)) is not None
        and name == _engine_release_name(cycle)
    }
    records, published_records = (
        files_at(top, commit, LABEL_CHANGES) for commit in ("HEAD", base_commit)
    )
    problems += _label_file_problems(records, published_records)
    new_labels = {
        number: data
        for name, data in sorted(records.items())
        if name not in published_records and (number := record_number(name)) is not None
    }
    problems += _release_problems(top, base_commit, new_records, new_labels)
    return problems


@dataclass(frozen=True)
class Compared:
    """What a comparison with something outside the commit found.

    A warning is no problem. A notice says what was not compared, or need not be.
    """

    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)


def compare_with_github(repo: Path, base: str, ask: LockTimes = ask_github) -> Compared:
    """Compare each new declaration that can count with the time of its lock on GitHub.

    After the merge nobody can undo one. A wrong "locked late" would stop every later lock,
    and a late lock that is declared in other words would count as one that was in time.
    """
    top = checkout_top(repo)
    files = files_at(top, "HEAD", CYCLES)
    published = files_at(top, _commit(top, base), CYCLES)
    found = Compared()
    for name in sorted(files.keys() - published.keys()):
        cycle = _cycle_of(name)
        if cycle is None or name != ended_file(cycle):
            continue
        if not _is_locked(top, cycle) or _is_scored(top, cycle):
            continue
        try:
            declared = parse_ended(files[name], cycle)
        except EndedError:
            continue  # check_cycles names it
        _compare_with_github(top, declared, within(ANSWER_WAIT, ask), found)
    return found


def _compare_with_github(top: Path, declared: EndedCycle, ask: LockTimes, found: Compared) -> None:
    cycle = declared.cycle
    name, tag = ended_file(cycle), _lock_tag(cycle)
    late = declared.locked_late
    try:
        lock = files_at(top, tag, f"{CYCLES}/{cycle_label(cycle)}/lock.md")
        lock_date = lock_date_in(b"".join(lock.values()).decode())
        published = published_in_time(top, cycle, _commit(top, tag), lock_date, ask)
    except UncountedLockError as error:
        if not late:
            found.problems.append(
                f'{name}: {error}. So the reason has to be exactly "{LOCKED_LATE}"'
            )
    except (LockTimeError, ValueError) as error:
        unknown = f"{name}: nothing shows when the lock of cycle {cycle} was published: {error}."
        if late:
            found.problems.append(
                f'{unknown} "{LOCKED_LATE}" needs that proof. Run this check again, because '
                "GitHub may answer later"
            )
        else:
            found.warnings.append(
                f"{unknown} If it was too late, this reason is wrong, and the declaration is "
                "final once it is merged. So run this check again before you merge"
            )
    else:
        if late:
            found.problems.append(
                f"{name}: GitHub shows that the lock of cycle {cycle} was in time: it was "
                f"published at {published:%Y-%m-%d %H:%M:%S} UTC"
            )


def _entry_problems(top: Path) -> Iterator[str]:
    """What is wrong with the names and kinds of the entries that this check reads.

    The text of a link or a submodule can change with no change of the entry itself, so
    neither can hold something that was published. Some disks take two names that differ
    only in case for the same file, and a checkout there has only one of them.
    """
    owned = (CYCLES, RELEASE_FILE, LABEL_CHANGES)
    listed = _tree(top, "-r", "HEAD", "--", *owned)
    for name, mode in listed.items():
        if mode not in _REGULAR_MODES:
            yield f"{name}: only a regular file can be here, and no link or submodule"
    for name in _tree(top, "HEAD"):
        for own in owned:
            if name != own and name.casefold() == own.casefold():
                yield f"{name}: this name differs only in case from {own}"
    for name, other in _alike(listed):
        yield f"{name}: this name differs only in case from {other}"


def _tree(top: Path, *args: str) -> dict[str, str]:
    """The mode of each entry that git ls-tree lists, by its name."""
    listed = git(top, "ls-tree", "-z", "--full-tree", *args)
    entries = (entry.partition(b"\t") for entry in listed.split(b"\0") if entry)
    return {os.fsdecode(name): os.fsdecode(info.split()[0]) for info, _, name in entries}


def _alike(names: Iterable[str]) -> Iterator[tuple[str, str]]:
    """The names and the folders in them that differ only in case from one before them."""
    first: dict[str, str] = {}
    for name in names:
        parts = name.split("/")
        for end in range(1, len(parts) + 1):
            path = "/".join(parts[:end])
            other = first.setdefault(path.casefold(), path)
            if other != path:
                yield path, other
                break


def _commit(top: Path, revision: str) -> str:
    name = f"{revision}^{{commit}}"
    return git(top, "rev-parse", "--verify", "--end-of-options", name).decode().strip()


def _is_locked(top: Path, cycle: int) -> bool:
    return bool(git(top, "for-each-ref", _lock_tag(cycle)))


def _is_scored(top: Path, cycle: int) -> bool:
    return bool(git(top, "for-each-ref", f"refs/tags/cycle-{cycle_label(cycle)}-score"))


def _lock_tag(cycle: int) -> str:
    return f"refs/tags/cycle-{cycle_label(cycle)}-lock"


def _cycle_of(name: str) -> int | None:
    """The cycle whose folder holds a file, or None when it is in no valid one."""
    found = _CYCLE_FILE.fullmatch(name)
    if found is None or found[1] != cycle_label(int(found[1])) or int(found[1]) == 0:
        return None
    return int(found[1])


def _changed_files(top: Path, base: str) -> set[str]:
    listed = git(top, "diff", "--name-only", "--no-renames", "-z", "--end-of-options", base, "HEAD")
    return {os.fsdecode(name) for name in listed.split(b"\0") if name}


def _changes_after_lock(
    top: Path, tag: str, cycle: int, files: Mapping[str, bytes], changed: set[str]
) -> Iterator[str]:
    names = [f"{CYCLES}/{cycle_label(cycle)}/{name}" for name in _LOCKED_FILES]
    locked = files_at(top, tag, *names)
    for name in sorted(changed.intersection(names)):
        if files.get(name) != locked.get(name):
            yield (
                f"{name}: cycle {cycle} is locked, and this is not the file that its tag holds. "
                "A candidate can wait for a later cycle's plan."
            )


def _plan_problems(
    top: Path, cycle: int, files: Mapping[str, bytes], locked: bool
) -> Iterator[str]:
    folder = f"{CYCLES}/{cycle_label(cycle)}"
    present = [name for name in _PLAN_FILES if f"{folder}/{name}" in files]
    if len(present) == 1:
        [missing] = set(_PLAN_FILES) - set(present)
        yield f"{folder}: has {present[0]} and no {missing}"
    if not locked and f"{folder}/lock.md" in files:
        yield f"{folder}/lock.md: there is no tag cycle-{cycle_label(cycle)}-lock"
    name = f"{folder}/cycle.json"
    if name not in files:
        return
    try:
        plan = parse_cycle_plan(files[name], cycle)
        if not locked and plan.standard_plan:
            raise CyclePlanError("only a lock writes the standard plan")
        # The names go first, because the other messages show them.
        for where, text in () if locked else plan.move_names.items():
            if looks_like_code(text):
                raise CyclePlanError(f"{where} {HAS_CODE_FORM}")
        if not locked and plan.candidate is not None:
            _check_candidate(top, plan)
        if not locked and plan.reason is not None and looks_like_code(plan.reason):
            raise CyclePlanError(f"the reason {HAS_CODE_FORM}")
        for where, text in () if locked else plan.move_texts.items():
            if looks_like_code(text):
                raise CyclePlanError(f"{where} {HAS_CODE_FORM}")
        # The hold goes last, so that it hides no other fault, least of all a code in a text.
        if not locked and plan.candidate is not None:
            release = read_release(top / RELEASE_FILE)
            if not is_stale(plan.candidate, release):
                check_not_on_hold(plan.candidate)
    except OpenEvalError as error:
        yield f"{name}: {error}"


def _in_folder(cycle: int, files: Mapping[str, bytes]) -> dict[str, bytes]:
    """The files of a cycle by their names in its folder, without those of its lock.

    The files of a lock and of its corrections have checks of their own, and so has the
    declaration that the cycle ended without a result.
    """
    own = (*_LOCKED_FILES, ENDED_FILE)
    return {
        short: data
        for short, data in _short_names(cycle, files).items()
        if short not in own and not is_correction_file(short)
    }


def _short_names(cycle: int, files: Mapping[str, bytes]) -> dict[str, bytes]:
    prefix = f"{CYCLES}/{cycle_label(cycle)}/"
    return {
        name.removeprefix(prefix): data for name, data in files.items() if name.startswith(prefix)
    }


def _correction_problems(
    top: Path, cycle: int, files: Mapping[str, bytes], published: Mapping[str, bytes]
) -> Iterator[str]:
    """What is wrong with the public corrections of a cycle's lock record."""
    now, before = _short_names(cycle, files), _short_names(cycle, published)
    for short in sorted(name for name in now.keys() | before if is_correction_file(name)):
        name = f"{CYCLES}/{cycle_label(cycle)}/{short}"
        tag = f"cycle-{cycle_label(cycle)}-{short.removesuffix('.md')}"
        if short in before and now.get(short) != before[short]:
            yield (
                f"{name}: this correction is published, so it can neither change nor go away. "
                "Another correction gets the next number"
            )
        elif not git(top, "for-each-ref", f"refs/tags/{tag}"):
            yield (
                f"{name}: there is no tag {tag}. Only open-eval relock corrects a lock. If it "
                "made this file, git fetch --tags gets the tag"
            )
        elif files_at(top, f"refs/tags/{tag}", name).get(name) != now[short]:
            yield f"{name}: this is not the file that the tag {tag} holds"


def _ended_problems(
    top: Path,
    cycle: int,
    files: Mapping[str, bytes],
    published: Mapping[str, bytes],
    locked: bool,
) -> Iterator[str]:
    """What is wrong with the declaration that a cycle ended without a result."""
    label = cycle_label(cycle)
    name = f"{CYCLES}/{label}/{ENDED_FILE}"
    if name in published:
        # The check of a new one is done, and a result that came at the same moment stands.
        if files.get(name) != published[name]:
            yield f"{name}: this declaration is published, so it can neither change nor go away"
        return
    if name not in files:
        return
    if not locked:
        yield (
            f"{name}: there is no tag cycle-{label}-lock, and only a cycle that locked can end. "
            "If it did, git fetch --tags gets the tag"
        )
    if _is_scored(top, cycle):
        yield f"{name}: the cycle has its result, so it cannot be declared ended without one"
    try:
        parse_ended(files[name], cycle)
    except EndedError as error:
        yield f"{name}: {error}"


def _changes_after_publishing(
    cycle: int, files: Mapping[str, bytes], published: Mapping[str, bytes]
) -> Iterator[str]:
    now, before = _in_folder(cycle, files), _in_folder(cycle, published)
    folder = f"{CYCLES}/{cycle_label(cycle)}"
    for name, data in before.items():
        if now.get(name) != data:
            yield (
                f"{folder}/{name}: this file is published, so it can neither "
                "change nor go away. A later run is a deviation in a folder of its own"
            )
    deviations = {found[1] for name in before if (found := _DEVIATION_FILE.fullmatch(name))}
    for name in sorted(now.keys() - before.keys()):
        found = _DEVIATION_FILE.fullmatch(name)
        if found and found[1] in deviations and name != f"{found[1]}/{_PDF_FILE}":
            yield (
                f"{folder}/{name}: the report of this deviation is published, so its folder can "
                f"only gain {_PDF_FILE}"
            )


def _report_problems(top: Path, cycle: int, files: Mapping[str, bytes]) -> Iterator[str]:
    """What the folder holds of a score that its score tag does not have in the same form."""
    label = cycle_label(cycle)
    folder = f"{CYCLES}/{label}"
    found = {
        name: data
        for name, data in _in_folder(cycle, files).items()
        if not _DEVIATION_FILE.fullmatch(name)
    }
    if not found:
        return
    try:
        scored = local_score_records(top, cycle).get(cycle)
    except ReleasesError as error:
        yield f"{folder}: {error}"
        return
    if scored is None:
        for name in found:
            yield (
                f"{folder}/{name}: there is no tag cycle-{label}-score, so the folder can only "
                f"have the plan, the lock, its corrections, {ENDED_FILE} and folders "
                "deviation-1, deviation-2 and so on. If the cycle was scored, git fetch --tags "
                "gets the tag"
            )
        return
    record = f"{folder}/{SCORE_FILE}"
    if SCORE_FILE not in found:
        yield f"{folder}: has files of a report and no {SCORE_FILE}"
    elif files[record] != files_at(top, scored.commit, record)[record]:
        yield f"{record}: this is not the file that the tag cycle-{label}-score holds"
    named = scored.record.files
    for name in sorted(found.keys() - named.keys() - set(_OTHER_FILES)):
        yield f"{folder}/{name}: the {SCORE_FILE} of the cycle does not name this file"
    if found.keys().isdisjoint(named):
        return
    for name, digest in named.items():
        if name not in found:
            yield f"{folder}/{name}: {SCORE_FILE} names it, and it is not there"
        # Reading the report through can lead to other words, and the pull request shows them.
        elif name != _REPORT_FILE and hashlib.sha256(found[name]).hexdigest() != digest:
            yield f"{folder}/{name}: the sha256 is not the one that {SCORE_FILE} names"


def _engine_release_name(cycle: int) -> str:
    return f"{CYCLES}/{cycle_label(cycle)}/{ENGINE_RELEASE_FILE}"


def _label_file_problems(
    files: Mapping[str, bytes], published: Mapping[str, bytes]
) -> Iterator[str]:
    """What is wrong with the names in label-changes/, or with a change of a published record."""
    for name in sorted(files.keys() | published.keys()):
        if name in published:
            if files.get(name) != published[name]:
                yield f"{name}: this record is published, so it can neither change nor go away"
        elif record_number(name) is None:
            yield f"{name}: only the records 01.json, 02.json and so on belong in {LABEL_CHANGES}"


def _release_problems(
    top: Path, base: str, new_records: Mapping[int, bytes], new_labels: Mapping[int, bytes]
) -> Iterator[str]:
    """What is wrong with a change of the release after the first lock (METHOD.md section 9).

    new_records has each engine-release.json that base does not have, by its cycle, and
    new_labels each record of a label change, by its number. Before the first lock the release is
    free, but such a record has to be right all the same: the first report names its change.
    """
    locked = bool(git(top, "for-each-ref", "refs/tags/cycle-*-lock"))
    if not locked and not new_labels:
        return
    before, after = (files_at(top, commit, RELEASE_FILE) for commit in (base, "HEAD"))
    current, release = _release_in(before), _release_in(after)
    changed = before != after and (release is None or release != current)
    if locked and changed and release is None:
        yield f"{RELEASE_FILE}: this holds no release, and a cycle is locked"
        return
    if not changed and not new_records and not new_labels:
        return
    try:
        records = local_score_records(top)
    except ReleasesError as error:
        yield f"{RELEASE_FILE}: {error}"
        return
    # The check of the folder names a record whose cycle has no score.
    new_records = {cycle: data for cycle, data in new_records.items() if cycle in records}
    waiting = unmerged_ships(top, base, records)
    if not changed or release in [records[cycle].record.ship for cycle in waiting]:
        reason = "is the pin of a ship" if changed else "does not change"
        for cycle in new_records:
            yield (
                f"{_engine_release_name(cycle)}: {RELEASE_FILE} {reason}, and this file only "
                "goes with a release that repeats a candidate"
            )
        for number in new_labels:
            yield (
                f"{record_file(number)}: {RELEASE_FILE} {reason}, and this file only goes with a "
                "release that changes only a label"
            )
        return
    if waiting:
        yield (
            f"{RELEASE_FILE}: the ship that cycle {waiting[0]} decided is not merged, and this "
            "is another release"
        )
        return
    if not new_records and not new_labels:
        yield (
            f"{RELEASE_FILE}: a cycle is locked, so the release only moves to that of a decided "
            "ship, to one that repeats a candidate, with the file that "
            "open-eval check-engine-release writes, or to one that changes only a label, with the "
            "file that open-eval check-label-change writes. If a ship was decided, its score tag "
            "is not here: run git fetch --tags"
        )
    for cycle, data in new_records.items():
        try:
            _check_engine_release(data, cycle, records[cycle], release, current)
        except EngineReleaseError as error:
            yield f"{_engine_release_name(cycle)}: {error}"
    if new_records:
        for number in new_labels:
            yield (
                f"{record_file(number)}: a release ships in one way only, and "
                f"{_engine_release_name(next(iter(new_records)))} is another one"
            )
    elif new_labels:
        yield from _label_problems(top, base, new_labels, records.keys(), release, current)


def _label_problems(
    top: Path,
    base: str,
    new_labels: Mapping[int, bytes],
    scored: Collection[int],
    release: Release | None,
    current: Release | None,
) -> Iterator[str]:
    """What is wrong with the one new record that goes with a change of the release."""
    published = map(record_number, files_at(top, base, LABEL_CHANGES))
    following = max(filter(None, published), default=0) + 1
    number, *others = sorted(new_labels)
    for other in others:
        yield f"{record_file(other)}: one change of {RELEASE_FILE} has one record"
    if number != following:
        yield f"{record_file(number)}: the next record is {record_file(following)}"
        return
    try:
        _check_label_change(new_labels[number], number, release, current)
        check_no_candidate_waits(_locked_plans(top), {*scored, *_ended_on(top, base)})
    except LabelChangeError as error:
        yield f"{record_file(number)}: {error}"


def _check_label_change(
    data: bytes, number: int, release: Release | None, current: Release | None
) -> None:
    """Raise LabelChangeError unless the record is of this change of the release.

    The comparison itself is not made again, because it needs the wheel of the current release
    and the private export.
    """
    record = parse_label_change(data, number)
    if record.release != release:
        raise LabelChangeError(f"this is the record of another release than {RELEASE_FILE} has")
    if current is None:
        raise LabelChangeError(f"the {RELEASE_FILE} before this change holds no release")
    if record.replaces != current:
        raise LabelChangeError(
            f"replaces is not the release that {RELEASE_FILE} had before this change"
        )
    made_up = made_up_matches()
    ledger = [one.match for one in parse_matches(made_up)]
    players = {player for match in ledger for player in (*match.team_a, *match.team_b)}
    found = (record.made_up.sha256, record.made_up.matches, record.made_up.players)
    if found != (hashlib.sha256(made_up).hexdigest(), len(ledger), len(players)):
        raise LabelChangeError(
            "made_up does not describe the made-up matches of this repository. Run open-eval "
            "check-label-change again on the newest main"
        )


def _locked_plans(top: Path) -> dict[int, bytes | None]:
    """The cycle.json of every lock tag of this repository, by cycle."""
    listed = os.fsdecode(git(top, "for-each-ref", "--format=%(refname)", "refs/tags/cycle-*-lock"))
    plans = {}
    for tag in listed.splitlines():
        if (found := _LOCK_TAG.fullmatch(tag)) is not None:
            name = f"{CYCLES}/{found[1]}/cycle.json"
            plans[int(found[1])] = files_at(top, tag, name).get(name)
    return plans


def _ended_on(top: Path, commit: str) -> Iterator[int]:
    """The cycles that a valid declaration in this commit ends."""
    for name, data in files_at(top, commit, CYCLES).items():
        cycle = _cycle_of(name)
        if cycle is None or name != ended_file(cycle):
            continue
        try:
            yield parse_ended(data, cycle).cycle
        except EndedError:
            continue


def _release_in(files: Mapping[str, bytes]) -> Release | None:
    try:
        return parse_release(files[RELEASE_FILE], RELEASE_FILE)
    except (KeyError, ReleaseFileError):
        return None


def _check_engine_release(
    data: bytes, cycle: int, scored: ScoredCycle, release: Release, current: Release | None
) -> None:
    """Raise EngineReleaseError unless the record is of this release and this cycle's score."""
    record = parse_engine_release(data, cycle)
    if record.release != release:
        raise EngineReleaseError(f"this is the record of another release than {RELEASE_FILE} has")
    if record.score_commit != scored.commit:
        raise EngineReleaseError("score_commit is not the commit of the cycle's score tag")
    if record.data_version != scored.record.data_version:
        raise EngineReleaseError("data_version is not the one that the cycle was scored on")
    if current is None:
        raise EngineReleaseError(f"the {RELEASE_FILE} before this change holds no release")
    check_can_follow(release, scored, current)


def _check_candidate(top: Path, plan: CyclePlan) -> None:
    """Raise when the lock would refuse the candidate for what is in this repository.

    An engine's wheel is not here, so only its lock can check it. The lock
    replaces a stale plan and never reads its candidate.
    """
    candidate, release = plan.candidate, read_release(top / RELEASE_FILE)
    if is_stale(candidate, release):
        return
    check_caps_known(plan.rule, release.engine_version)
    if isinstance(candidate, EngineCandidate) and not plan.approved_moves:
        return
    check_candidate_rule(candidate, plan.rule)
    check_fitted_value(plan)
    engine = check_engine(release, top / "uv.lock")
    check_approved_moves(plan.approved_moves, candidate, release)
    if isinstance(candidate, EngineCandidate):
        return
    candidate_lock(candidate, engine, package_at(top, "HEAD"), None)


def plans_that_must_wait(repo: Path) -> list[str]:
    """The plans whose candidate this package could not report on once the cycle is scored.

    A lock would fix this code, so such a cycle could never have a locked result. A
    plan that is not valid is left to check_cycles.
    """
    top = checkout_top(repo)
    files = files_at(top, "HEAD", CYCLES)
    release = _release_in(files_at(top, "HEAD", RELEASE_FILE))
    problems = []
    for cycle in sorted({cycle for name in files if (cycle := _cycle_of(name))}):
        name = f"{CYCLES}/{cycle_label(cycle)}/cycle.json"
        if name not in files or _is_locked(top, cycle):
            continue
        try:
            plan = parse_cycle_plan(files[name], cycle)
        except CyclePlanError:
            continue
        parts = missing(plan.rule)
        if release is not None and plan.candidate and is_stale(plan.candidate, release):
            continue
        if parts:
            listed = "; ".join(DESCRIPTIONS[part] for part in parts)
            problems.append(
                f"{name}: a cycle with a candidate has to wait, because this package cannot make "
                f"these parts of its report yet: {listed}"
            )
        if lacks_ratings(plan):
            problems.append(
                f"{name}: the candidate's code gives no ratings, so no report can say how far it "
                "moves them, and a cycle with it has to wait. Give its entry in IN_REPOSITORY a "
                "function ratings, and update package_sha256 in the plan: cycles/README.md, "
                "Candidates"
            )
    return problems


def compare_with_caps(repo: Path, wheel: Path | None = None) -> Compared:
    """Say which moves of a candidate go past a change cap that the maintainer has not approved.

    Only a plan that waits for its lock can still change. A candidate with an engine of its own
    has its settings in its wheel, so without that wheel nothing is known of its moves.
    """
    top = checkout_top(repo)
    files = files_at(top, "HEAD", CYCLES)
    release = _release_in(files_at(top, "HEAD", RELEASE_FILE))
    found = Compared()
    digest = None if wheel is None else hashlib.sha256(wheel.read_bytes()).hexdigest()
    waiting = {} if release is None else _waiting_plans(top, files, release)
    engines = {
        name: plan.candidate.wheel_sha256
        for name, plan in waiting.items()
        if isinstance(plan.candidate, EngineCandidate)
    }
    if wheel is not None and not engines:
        found.problems.append(
            "--candidate-wheel: no plan that waits for its lock has an engine candidate that was "
            f"built on the release in {RELEASE_FILE}, so there is nothing to compare it with"
        )
    for name, plan in waiting.items():
        given = None
        if name in engines:
            if digest == engines[name]:
                given = wheel
            # With two such plans the wheel can be that of the other one.
            elif wheel is not None and digest not in engines.values():
                found.problems.append(
                    f"{name}: {wheel} has the wheel sha256 {digest}, not {engines[name]} as in the "
                    "plan. Nothing in it was run"
                )
        _compare_with_caps(top, name, plan, release, given, found)
    return found


def _waiting_plans(top: Path, files: Mapping[str, bytes], release: Release) -> dict[str, CyclePlan]:
    """The plans with a candidate that a lock could still use, by the names of their files."""
    waiting = {}
    for cycle in sorted({cycle for name in files if (cycle := _cycle_of(name))}):
        name = f"{CYCLES}/{cycle_label(cycle)}/cycle.json"
        if name not in files or _is_locked(top, cycle):
            continue
        try:
            plan = parse_cycle_plan(files[name], cycle)
        except CyclePlanError:
            continue  # check_cycles names it
        if plan.candidate is not None and not is_stale(plan.candidate, release):
            waiting[name] = plan
    return waiting


def _compare_with_caps(
    top: Path, name: str, plan: CyclePlan, release: Release, wheel: Path | None, found: Compared
) -> None:
    """Compare the moves of one plan. wheel is there only when it is the one of the plan."""
    is_engine = isinstance(plan.candidate, EngineCandidate)
    if plan.rule == "feature":
        if wheel is not None:
            found.notices.append(
                f"{name}: this is the wheel that the plan names. The rule is feature, so no "
                "change caps apply"
            )
        return
    if is_engine and wheel is None:
        found.notices.append(
            f"{name}: the moves of this candidate were not compared with the change caps, because "
            "its settings are in its own wheel. It may go past a cap that nobody approved. Before "
            "the plan is merged, run this command again where the wheel is, and add "
            "--candidate-wheel PATH"
        )
        return
    try:
        # The settings of the release come from the installed engine, so it has to be that one.
        check_engine(release, top / "uv.lock")
        cfg = Config.published(release.parameter_set)
        settings = candidate_settings(plan, cfg, wheel)
        can_be_shown = names_can_be_shown(plan, release, settings)
        moves = uncovered_moves(plan, release, settings)
    except OpenEvalError as error:
        # check_cycles names what is wrong with another candidate.
        if is_engine:
            found.problems.append(f"{name}: {error}")
        return
    if not can_be_shown:
        # The name itself stays out: nobody knows what it holds.
        found.problems.append(
            f"{name}: a setting of the candidate has a name or a key that a report cannot show, so "
            "this plan cannot lock. A name needs printable characters, and no backtick and no pipe"
        )
        return
    found.warnings.extend(
        f"{name}: {one}. If this plan locks, the report will say that the candidate broke the "
        "change caps, and the candidate does not ship. The plan cannot be changed after the lock"
        for one in moves
    )


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    parser = commands.add_parser(
        "check-cycles",
        help="check the plans and reports of the cycles, and any change of release.json",
        description="Check the plans and reports of the cycles, and any change of release.json. "
        "The lock and score tags of this repository decide, so run git fetch --tags first. "
        "GitHub is only asked when a new ended.json is there: when the lock of that cycle was "
        "published. A move past a change cap that no plan approves is a warning.",
    )
    parser.add_argument("--repo", type=Path, required=True, help="a folder in the checkout")
    parser.add_argument(
        "--base", metavar="REV", required=True, help="the commit to compare the checkout with"
    )
    parser.add_argument(
        "--candidate-wheel",
        type=Path,
        metavar="PATH",
        help="the wheel of the engine candidate in a plan that waits for its lock, to compare "
        "its settings with the change caps",
    )
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> int:
    compared = compare_with_github(args.repo, args.base)
    caps = compare_with_caps(args.repo, args.candidate_wheel)
    problems = [
        *check_cycles(args.repo, args.base),
        *plans_that_must_wait(args.repo),
        *compared.problems,
        *caps.problems,
    ]
    # Two of these checks can find the same thing.
    for problem in dict.fromkeys(problems):
        complain(problem)
    if not problems:
        names = files_at(checkout_top(args.repo), "HEAD", CYCLES)
        count = len({cycle for name in names if (cycle := _cycle_of(name))})
        say(f"The cycle files are valid ({count} cycle{'' if count == 1 else 's'} checked).")
    # Last, so that it stands beside the result.
    for warning in (*compared.warnings, *caps.warnings):
        say(f"WARNING: {warning}", warning=in_github())
    for notice in caps.notices:
        say(f"NOTICE: {notice}", warning=in_github())
    return PROBLEM_FOUND if problems else 0
