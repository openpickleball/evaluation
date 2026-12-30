# SPDX-License-Identifier: AGPL-3.0-or-later
"""A scored cycle in the form of the engine's parameter changelog, its PARAMETERS.md.

It reads the public files of the cycle only, so anyone can make the same entry from a clone. The
score tag has the result, the lock tag the plan, and the result names the hash of each table.
"""

import argparse
import csv
import hashlib
import io
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

from . import OpenEvalError
from .change_caps import CAPS_COLUMNS, CAPS_FILE, CapMove, exception_text, shown_value
from .criteria import (
    APPROVED_MOVES,
    BROKE_CAPS,
    DOES_NOT_SHIP,
    EVIDENCE,
    GAIN_ON_BOTH,
    GAIN_ON_BRIER,
    GAIN_ON_LOG_LOSS,
    NEARLY_ALL_EVEN,
    NO_GAIN,
    NOT_SHOWN_NOT_WORSE,
    NOT_WORSE,
    SHIPS,
    STATED_REASON,
    SUPERSEDED,
    TOO_FEW,
    TOO_FEW_BY_BOTH,
    WITHIN_CAPS,
    Outcome,
)
from .criteria import NO_CAPS as NO_CAPS_APPLIED
from .cycle_data import MIN_MATCHES
from .cycle_plan import (
    CyclePlan,
    EngineCandidate,
    InRepositoryCandidate,
    cycle_label,
    parse_cycle_plan,
)
from .intervals import SINGLE_DATES
from .lock import cycle_number
from .lock_record import lock_date_in
from .output import say
from .paths import checkout_top, git
from .rating_shifts import FEW, SHIFTS_COLUMNS, SHIFTS_FILE
from .releases import local_score_records
from .report_numbers import NO_INTERVAL, count, number
from .report_text import bold, bullets, code, document, escape_outside, heading, paragraph, table
from .score_record import SCORE_FILE, Bound, ScoredCriterion, ScoreRecord
from .source import files_at

_REPOSITORY = "openpickleball/evaluation"
# What the entry says first. The words of METHOD.md on the outcome come with the result.
_LEADS: Mapping[Outcome, tuple[str, str]] = {
    "ships": (
        "This candidate ships.",
        "This entry is for the changelog of the engine. The engine names a new set, so put its "
        "name in the place of this heading.",
    ),
    "evidence": (
        "This is evidence only. The candidate does not ship.",
        "It is no entry of a released set. An engine release that repeats this candidate can "
        "still ship on this evidence, but only if the locked release that this candidate was "
        "tested against is still the current one then. It can then use this text.",
    ),
    "superseded": (
        "This candidate does not ship, because the release that it was tested against was "
        "replaced.",
        "It will be tested again, so do not enter it as a released set.",
    ),
    "does_not_ship": (
        "This candidate does not ship.",
        "Do not enter it as a released set.",
    ),
    "too_few_matches": (
        "This candidate was not tested, because there were too few matches. It does not ship.",
        "Do not enter it as a released set.",
    ),
}

_LEAD_NEARLY_ALL_EVEN = (
    "This candidate was not tested, because the numbers of its cycle would tell how a few matches "
    "ended. It does not ship.",
    "Do not enter it as a released set.",
)

_NO_NEW_SET = (
    "This entry is for the engine. It changes code, and brings no new parameter set. So the "
    "engine decides where the entry goes."
)


class ChangelogError(OpenEvalError):
    """The public files of the cycle do not give an entry."""


@dataclass(frozen=True)
class Public:
    """What the public files of a scored cycle hold. tables has the text of each table it needs."""

    record: ScoreRecord
    score_commit: str
    plan: CyclePlan
    lock_text: str
    tables: Mapping[str, str]


def read_public(repo: Path, cycle: int) -> Public:
    """Read a scored cycle from the commits of this checkout, and never from its folder.

    The lock is the one that the result names. The tables came onto main after the result, so
    they are read at the checked-out commit, once each has the hash that the result names.
    """
    top = checkout_top(repo)
    label = cycle_label(cycle)
    scored = local_score_records(top, cycle).get(cycle)
    if scored is None:
        raise ChangelogError(
            f"there is no tag cycle-{label}-score, so cycle {cycle} has no result here. If it was "
            "scored, git fetch --tags gets the tag"
        )
    record = scored.record
    tag = f"refs/tags/cycle-{label}-lock"
    if not git(top, "for-each-ref", tag):
        raise ChangelogError(f"there is no tag cycle-{label}-lock. git fetch --tags gets it")
    if git(top, "rev-parse", f"{tag}^{{commit}}").decode().strip() != record.lock_commit:
        raise ChangelogError(
            f"the tag cycle-{label}-lock is not the lock that {SCORE_FILE} names, so the plan is "
            "not known"
        )
    folder = f"cycles/{label}"
    names = [f"{folder}/{name}" for name in ("cycle.json", "lock.md")]
    locked = files_at(top, record.lock_commit, *names)
    if locked.keys() != set(names):
        raise ChangelogError(f"the tag cycle-{label}-lock does not have {' and '.join(names)}")
    plan = parse_cycle_plan(locked[names[0]], cycle)
    tables = {name: _read_table(top, folder, name, record) for name in _tables_needed(plan, record)}
    return Public(record, scored.commit, plan, locked[names[1]].decode(), tables)


def _tables_needed(plan: CyclePlan, record: ScoreRecord) -> Iterable[str]:
    # A report without a result has no part for the candidate.
    if plan.candidate is None or record.scored_matches < MIN_MATCHES or record.nearly_all_even:
        return
    yield SHIFTS_FILE
    # The caps are only checked for a parameter set that was tested.
    if plan.rule == "parameter-set" and record.criteria:
        yield CAPS_FILE


def _read_table(top: Path, folder: str, name: str, record: ScoreRecord) -> str:
    path = f"{folder}/{name}"
    digest = record.files.get(name)
    if digest is None:
        raise ChangelogError(f"the {SCORE_FILE} of cycle {record.cycle} names no {name}")
    data = files_at(top, "HEAD", path).get(path)
    if data is None:
        raise ChangelogError(
            f"{path} is not in this checkout. Take a commit that has the report: main, once the "
            "pull request of the report is merged. Before that, take the branch "
            f"score/{folder.replace('s/', '-')}, on the machine that made the score or once the "
            f"report is pushed to it. Until then that branch on origin has only {SCORE_FILE}"
        )
    if hashlib.sha256(data).hexdigest() != digest:
        raise ChangelogError(f"{path}: the sha256 is not the one that {SCORE_FILE} names")
    return data.decode()


def entry(public: Public) -> str:
    """The entry in Markdown, or one line when the cycle had no candidate."""
    record, plan = public.record, public.plan
    if plan.candidate is None:
        return document(
            [
                paragraph(
                    f"Cycle {record.cycle} tested no candidate, so there is nothing to enter in "
                    "the changelog."
                )
            ]
        )
    lead, then = _LEAD_NEARLY_ALL_EVEN if record.nearly_all_even else _LEADS[record.outcome]
    if record.outcome == "ships" and plan.rule == "feature":
        then = _NO_NEW_SET
    elif record.outcome == "ships" and (name := _published_set(plan)) is not None:
        then = (
            "This entry is for the changelog of the engine. The set is "
            f"{_name(name)}, so that name goes in the place of this heading."
        )
    parts: dict[str, list[str]] = {
        "Reason": [_reason(plan)],
        "Values": _values(public),
        "Data": [_data(public)],
        "Rule and result": _result(public),
        "Shift summary": _shifts(public),
        "Fingerprints": [_fingerprints(public)],
        "Evidence": [_evidence(public)],
    }
    blocks = [heading(2, f"Cycle {record.cycle}"), paragraph(bold(lead), then)]
    for title, part in parts.items():
        blocks += [heading(3, title), *part]
    return document(blocks)


def _reason(plan: CyclePlan) -> str:
    if plan.reason is None or not plan.reason.strip():
        return paragraph(
            "The plan gives no reason in `cycle.json`. Its reasons are in the `plan.md` beside it."
        )
    # A line that starts with a text of the plan could be a command for GitHub Actions.
    return paragraph(f"The plan gives this reason: {escape_outside(plan.reason)}")


def _values(public: Public) -> list[str]:
    plan = public.plan
    if plan.rule == "feature":
        return [
            paragraph(
                "The candidate changes code, and no parameter value is the change under test."
            )
        ]
    blocks = []
    if CAPS_FILE not in public.tables:
        blocks.append(
            paragraph(
                "The candidate was not tested, so its values were not compared with the change "
                "caps. This is what the plan gives:"
            )
        )
        blocks += _planned(plan)
    elif rows := _rows(public, CAPS_FILE, CAPS_COLUMNS):
        start = "the value in the locked release"
        if isinstance(plan.candidate, InRepositoryCandidate):
            start = "the value where the code repeats the locked release"
        blocks += [
            paragraph(
                f"These are the settings that the candidate moves. From is {start}, and `null` "
                "stands for a setting that is not there."
            ),
            table(
                ("Setting", "From", "To", "Change cap", "Approved past the cap"),
                [_move(public, row) for row in rows],
            ),
        ]
    else:
        blocks.append(paragraph("The candidate moved no setting."))
    if (fitted := plan.fitted_value) is not None:
        blocks.append(
            paragraph(
                f"Fitted before the lock: {escape_outside(fitted.name)} is {fitted.value}, on the "
                f"matches through {fitted.cutoff} of data version {code(fitted.data_version)}."
            )
        )
    return blocks


def _planned(plan: CyclePlan) -> list[str]:
    """The settings as the plan names them."""
    candidate = plan.candidate
    if isinstance(candidate, InRepositoryCandidate):
        values: Mapping[str, Any] = candidate.setting
    else:
        values = candidate.parameters or {}
    if not values:
        return [
            paragraph(f"The published set {escape_outside(candidate.parameter_set)}, as it is.")
        ]
    return [bullets(f"{_name(name)}: {shown_value(one)}" for name, one in values.items())]


def _published_set(plan: CyclePlan) -> str | None:
    """The name of the candidate's parameter set, when it uses a published one as it is."""
    candidate = plan.candidate
    if isinstance(candidate, InRepositoryCandidate) or candidate.parameters:
        return None
    return candidate.parameter_set


def _name(text: str) -> str:
    """A name or a version. A plan can hold one that code cannot show."""
    try:
        return code(text)
    except ValueError:
        return escape_outside(text)


def _move(public: Public, row: Mapping[str, str]) -> tuple[str, ...]:
    move = CapMove(row["setting"], row["cap"], _value(row["from"]), _value(row["to"]))
    return (
        code(move.setting),
        shown_value(move.old),
        shown_value(move.new),
        escape_outside(move.cap),
        _approval(public, move) if row["within_cap"] == "no" else "not needed",
    )


def _approval(public: Public, move: CapMove) -> str:
    one = {one.setting: one for one in public.plan.approved_moves}.get(move.setting)
    says = exception_text(move, one)
    return says if one is None else f"{says}: {escape_outside(one.reason)}"


def _value(text: str) -> Any:
    try:
        return json.loads(text)
    except ValueError:
        raise ChangelogError(f"{CAPS_FILE} has a value that is not JSON") from None


def _data(public: Public) -> str:
    record = public.record
    try:
        locked = lock_date_in(public.lock_text)
    except ValueError:
        raise ChangelogError(f"the lock.md of cycle {record.cycle} has no lock date") from None
    return bullets(
        (
            f"{count(record.scored_matches, 'match', 'matches')} "
            f"{'was' if record.scored_matches == 1 else 'were'} scored.",
            f"The rule and the candidate were locked on {locked}. The window of matches to score "
            f"began on {locked + timedelta(days=1)}, and the report says when it ended.",
            f"Data version {code(record.data_version)}. The matches are private, and only totals "
            "and averages are published.",
        )
    )


def _result(public: Public) -> list[str]:
    record, plan = public.record, public.plan
    said = [
        f"The rule {code(plan.rule)} of METHOD.md, section 9, was fixed before the window began.",
    ]
    release = (
        f"the locked release, engine {code(record.locked_release.engine_version)} with the set "
        f"{code(record.locked_release.parameter_set)}"
    )
    blocks = []
    if record.outcome == "too_few_matches":
        said.append(f"The candidate was not compared with {release}, so there is no result.")
    else:
        said.append(f"The candidate was compared with {release}, match by match.")
        said.append(
            "A difference is the locked release minus the candidate, so a positive value favours "
            "the candidate."
        )
        if any(one.brier or one.log_loss for one in record.criteria):
            said.append("The intervals are two-way 95% intervals.")
        blocks += [
            _numbers(record),
            paragraph("This is what the rule asks for, and what was found:"),
            bullets(_sentence(public, criterion) for criterion in record.criteria),
        ]
    return [paragraph(*said), *blocks, paragraph(_outcome(public))]


def _numbers(record: ScoreRecord) -> str:
    if record.numbers_withheld:
        return paragraph(
            "The numbers that decided are withheld, because together with the report they could "
            "tell the results of single matches. The report says which numbers it gives."
        )
    found = {one.name: one for one in record.criteria}
    lines = [f"Brier score: {_bound(found['non_inferiority'].brier)}."]
    if "gain" in found:
        lines.append(f"Log loss: {_bound(found['gain'].log_loss)}.")
    return bullets(lines)


def _bound(found: Bound | None) -> str:
    if found is None:
        return (
            f"{NO_INTERVAL}, because the matches that both sides predicted are on {SINGLE_DATES} "
            "dates or fewer"
        )
    return f"{found.estimate:+.6f}, interval [{found.low:+.6f}, {found.high:+.6f}]"


def _sentence(public: Public, criterion: ScoredCriterion) -> str:
    """The sentence of METHOD.md on this criterion, as the report has it."""
    match criterion.name:
        case "gain":
            return _gain(criterion, public.record.numbers_withheld)
        case "non_inferiority":
            return NOT_WORSE if criterion.passed else NOT_SHOWN_NOT_WORSE
        case "stated_reason":
            return f"{STATED_REASON} {escape_outside(public.plan.reason or '')}"
        case "change_caps":
            if criterion.passed is None:
                return NO_CAPS_APPLIED
            if not criterion.passed:
                return BROKE_CAPS
            rows = _rows(public, CAPS_FILE, CAPS_COLUMNS)
            # Both pass, and only the table tells one from the other.
            return APPROVED_MOVES if any(row["within_cap"] == "no" for row in rows) else WITHIN_CAPS


def _gain(criterion: ScoredCriterion, withheld: bool) -> str:
    if not criterion.passed:
        return NO_GAIN
    if withheld:
        return (
            "The gain criterion was met. Which of the Brier score and the log loss met it is in "
            "the report."
        )
    brier, log_loss = (
        one is not None and one.low > one.bar for one in (criterion.brier, criterion.log_loss)
    )
    if brier and log_loss:
        return GAIN_ON_BOTH
    return GAIN_ON_BRIER if brier else GAIN_ON_LOG_LOSS


def _outcome(public: Public) -> str:
    rule = public.plan.rule
    match public.record.outcome:
        case "ships":
            return SHIPS.format(rule=rule)
        case "evidence":
            return EVIDENCE.format(rule=rule)
        case "superseded":
            return SUPERSEDED
        case "too_few_matches":
            if public.record.nearly_all_even:
                return NEARLY_ALL_EVEN
            few = public.record.scored_matches < MIN_MATCHES
            return TOO_FEW if few else TOO_FEW_BY_BOTH
        case _:
            return DOES_NOT_SHIP.format(rule=rule)


def _shifts(public: Public) -> list[str]:
    if SHIFTS_FILE not in public.tables:
        why = (
            "the locked release called nearly all of the scored matches even, so the report has "
            "counts only"
            if public.record.nearly_all_even
            else f"fewer than {MIN_MATCHES} matches were scored"
        )
        return [paragraph(f"The report has no rating shifts, because {why}.")]
    rows = _rows(public, SHIFTS_FILE, SHIFTS_COLUMNS)
    found = {(row["format"], row["measure"]): row for row in rows}
    lines = [
        _shift(form, change, found[form, "size"])
        for (form, measure), change in found.items()
        if measure == "change"
    ]
    return [
        paragraph(
            "This is the candidate's rating of each player minus that of the locked release, both "
            "on the day on which the window ended. The size is the same change without its "
            "direction."
        ),
        bullets(lines),
    ]


def _shift(form: str, change: Mapping[str, str], size: Mapping[str, str]) -> str:
    name = form.capitalize()
    if change["hidden"]:
        return f"{name}: {FEW} players."
    text = f"{name}, {change['players']} players: {_spread(change, signed=True)}. "
    text += f"Size: {_spread(size)}."
    if (apart := int(change["one_side_only"])) == 0:
        return text
    return f"{text} {apart} more {'has' if apart == 1 else 'have'} a rating on one side only."


def _spread(row: Mapping[str, str], *, signed: bool = False) -> str:
    q1, median, q3 = (number(float(row[one]), signed=signed) for one in ("q1", "median", "q3"))
    return f"median {median}, quartiles {q1} to {q3}"


def _fingerprints(public: Public) -> str:
    candidate, release = public.plan.candidate, public.record.locked_release
    if isinstance(candidate, InRepositoryCandidate):
        own = (
            f"The candidate is code in {_REPOSITORY} on the engine of the locked release, so it "
            f"has no parameter fingerprint. It is {code(candidate.name)} in version "
            f"{_name(candidate.package_version)} of that package, whose source has the "
            f"sha256 {code(candidate.package_sha256)}."
        )
    else:
        engine = f"engine {code(release.engine_version)}"
        if isinstance(candidate, EngineCandidate):
            engine = (
                f"engine {_name(candidate.engine_version)} "
                f"({escape_outside(candidate.source)}), whose wheel has the sha256 "
                f"{code(candidate.wheel_sha256)}"
            )
        own = f"{code(candidate.parameter_fingerprint)} on {engine}."
        name = _published_set(public.plan)
        if name is not None:
            own = f"the published set {_name(name)}, with the fingerprint {own}"
        own = f"Candidate: {own}"
    return bullets(
        (
            own,
            f"Locked release: {code(release.parameter_fingerprint)} on engine "
            f"{code(release.engine_version)}, whose wheel has the sha256 "
            f"{code(release.wheel_sha256)}.",
        )
    )


def _evidence(public: Public) -> str:
    label = cycle_label(public.record.cycle)
    folder = f"cycles/{label}"
    return bullets(
        (
            f"Report: {code(f'{folder}/report.md')} in {_REPOSITORY}.",
            f"Result: {code(f'{folder}/{SCORE_FILE}')} at the tag {code(f'cycle-{label}-score')}, "
            f"commit {code(public.score_commit)}.",
            f"Plan and lock: {code(folder)} at the tag {code(f'cycle-{label}-lock')}, commit "
            f"{code(public.record.lock_commit)}.",
        )
    )


def _rows(public: Public, name: str, columns: tuple[str, ...]) -> list[dict[str, str]]:
    reader = csv.DictReader(io.StringIO(public.tables[name]))
    if tuple(reader.fieldnames or ()) != columns:
        raise ChangelogError(f"{name} has other columns than this version reads")
    return list(reader)


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    parser = commands.add_parser(
        "changelog",
        help="print a scored cycle in the form of the engine's parameter changelog",
        description="Print a scored cycle in the form of the engine's parameter changelog. It "
        "reads only the public files of this repository, and writes nothing.",
    )
    parser.add_argument("--repo", type=Path, required=True, help="a checkout with the report")
    parser.add_argument("--cycle", type=cycle_number, required=True, help="the scored cycle")
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> int:
    for line in entry(read_public(args.repo, args.cycle)).splitlines():
        say(line)
    return 0
