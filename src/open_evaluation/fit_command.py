# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fit the team weight on a Monday export, for the plan of a cycle (METHOD.md section 9).

Every run is a look at the outcomes, so every run leaves a private file, whatever it shows. The
next fits count these files, and the plan tells the number.
"""

import argparse
import fcntl
import json
import os
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, is_dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, get_type_hints

from open_engine import Config

from . import OpenEvalError
from .candidate import IN_REPOSITORY
from .clock import Clock, utc_now
from .dataset import CellError, InputError, parse_date, parse_matches
from .intervals import SINGLE_DATES
from .output import say
from .paths import checkout_top, private_path
from .records import read_export, write_private
from .release import Release
from .score_sources import read_running
from .simulations.command import whole_count
from .source import Package
from .team_weight import NO_CHANGE, check_known_engine
from .typed_json import JsonError, encode, load, read
from .weight_fit import (
    GRID,
    K_FACTORS,
    MIN_MATCHES,
    WARNINGS,
    WeightFit,
    explain,
    fit_team_weight,
    shown,
)

# METHOD.md section 9: an export can be this old when the plan merges.
OLDEST_EXPORT = timedelta(days=28)
# Exports come weekly, so an older last match may mean that the date is of a later one.
_USUAL_GAP = timedelta(days=7)
_MONDAY = 0
_CANDIDATE = "team-weight"
_FILES = f"{_CANDIDATE}-"


class FitError(OpenEvalError):
    """The fit cannot run as asked."""


@dataclass(frozen=True)
class EarlierFits:
    """The other fits before this one, and how many of them found a value.

    A fit is another one with another export, date, release or package.
    """

    others: int
    offered: int


@dataclass(frozen=True)
class _Found:
    offered: float | None


@dataclass(frozen=True)
class _Earlier:
    """What the count needs of an earlier result. Its other fields can change with the code."""

    fitted_at: datetime
    export_date: date
    data_version: str
    release: Release
    package: Package
    fit: _Found

    @property
    def key(self) -> tuple[date, str, Release, Package]:
        return self.export_date, self.data_version, self.release, self.package


@dataclass(frozen=True)
class FitRecord:
    """One run. value is what a plan can use, and verdict says why, or why there is none.

    on_hold is why no plan may use the candidate, whatever fit has. It is None without a hold.
    """

    fitted_at: datetime
    export_date: date
    last_day: date
    data_version: str
    matches_sha256: str
    left_out: int
    last_match: date | None
    release: Release
    package: Package
    fit: WeightFit
    value: float | None
    on_hold: str | None
    verdict: str
    earlier: EarlierFits
    plan_text: str | None

    @property
    def expired(self) -> bool:
        return self.fitted_at.date() > self.last_day

    @property
    def name(self) -> str:
        """What its files are called, without the ending."""
        return _name(self)

    @property
    def date_in_doubt(self) -> bool:
        """The export may be older than its date says. Its files cannot show it for certain."""
        return self.last_match is not None and self.export_date - self.last_match > _USUAL_GAP


@dataclass(frozen=True)
class Fitted:
    """A run, its result as JSON and the same result to read."""

    record: FitRecord
    path: Path
    text: Path


def _name(fit: FitRecord | _Earlier) -> str:
    return f"{_FILES}{fit.export_date}-{fit.data_version}-{fit.fitted_at:%Y%m%dT%H%M%SZ}"


def code_checkout() -> Path:
    """The checkout that this code is in."""
    return checkout_top(Path(__file__).parent)


def run_fit(data: Path, export_date: date, out: Path, jobs: int, clock: Clock = utc_now) -> Fitted:
    """Fit the weight on the matches through the export's date, and write the result."""
    now = clock().astimezone(UTC).replace(microsecond=0)
    if export_date.weekday() != _MONDAY:
        raise FitError(f"--export-date must be a Monday, and {export_date} is none")
    if export_date > now.date():
        raise FitError(f"--export-date {export_date} is after today, {now.date()} in UTC")
    source, folder = private_path(data), private_path(out)
    if source.is_relative_to(folder) or folder.is_relative_to(source):
        raise FitError(f"{data} and {out} must be separate folders")
    if not folder.is_dir():
        raise FitError(f"{out} is not a folder. Make it once, and use the same one for every fit")
    with _alone(folder):
        return _fit(source, export_date, folder, jobs, now)


@contextmanager
def _alone(folder: Path) -> Iterator[None]:
    """Hold the folder until the result is in it, because two fits at a time miss each other.

    The system lets go of it when the process ends, however it ends, and no file is left behind.
    """
    opened = os.open(folder, os.O_RDONLY)
    try:
        try:
            fcntl.flock(opened, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise FitError(
                f"another fit is running with {folder}, and each has to count the other. Run this "
                "one again when it has ended"
            ) from None
        yield
    finally:
        os.close(opened)


def _fit(source: Path, export_date: date, folder: Path, jobs: int, now: datetime) -> Fitted:
    check_known_engine()
    running = read_running(code_checkout(), "HEAD")
    release = running.engine.release
    others = _earlier(folder)

    export = read_export(source)
    try:
        matches = [record.match for record in parse_matches(export.matches)]
    except InputError:
        # Its message can name a match, and nothing here does.
        raise FitError(
            "a row of the export is not valid. Run open-eval validate on it to see which one"
        ) from None
    ledger = [match for match in matches if match.played_on <= export_date]
    fit = fit_team_weight(ledger, Config.published(release.parameter_set), jobs)

    last_day = export_date + OLDEST_EXPORT
    on_hold = IN_REPOSITORY[_CANDIDATE].on_hold
    value = fit.offered if on_hold is None and now.date() <= last_day else None
    this = _Earlier(
        now, export_date, export.data_version, release, running.package, _Found(fit.offered)
    )
    earlier = _count(others, this)
    record = FitRecord(
        fitted_at=now,
        export_date=export_date,
        last_day=last_day,
        data_version=export.data_version,
        matches_sha256=export.matches_sha256,
        left_out=len(matches) - len(ledger),
        last_match=max((match.played_on for match in ledger), default=None),
        release=release,
        package=running.package,
        fit=fit,
        value=value,
        on_hold=on_hold,
        verdict=_verdict(fit, value, last_day, on_hold),
        earlier=earlier,
        plan_text=None
        if value is None
        else _plan_text(value, export_date, export.data_version, last_day, earlier, release),
    )
    path, text = (folder / f"{record.name}{ending}" for ending in (".json", ".md"))
    write_private(path, encode(record))
    write_private(text, _markdown(record).encode())
    return Fitted(record, path, text)


def _earlier(folder: Path) -> list[_Earlier]:
    """The results that are in the folder. Raises FitError when one of them cannot be read."""
    found = []
    for path in sorted({one.with_suffix(".json") for one in folder.glob(f"{_FILES}*")}):
        try:
            one = read(_Earlier, _needed(_Earlier, load(path.read_bytes())))
        except FileNotFoundError:
            raise _unreadable(path, "it is not there, and its text is") from None
        except JsonError as error:
            raise _unreadable(path, str(error)) from None
        if _name(one) != path.stem:
            raise _unreadable(path, "it is not named after what it holds")
        found.append(one)
    return found


def _needed(kind: type, value: dict[str, Any]) -> dict[str, Any]:
    """The fields of the dataclass, without those that other code has added."""
    return {
        name: _needed(hint, value[name])
        if is_dataclass(hint) and isinstance(value[name], dict)
        else value[name]
        for name, hint in get_type_hints(kind).items()
        if name in value
    }


def _unreadable(path: Path, why: str) -> FitError:
    return FitError(
        f"{path}: {why}. So the earlier fits cannot be counted, and nothing was fitted. Put the "
        "file back from the backup"
    )


def _count(found: Iterable[_Earlier], this: _Earlier) -> EarlierFits:
    """The same fit counts once, however often it was run, and by what it found.

    A value that came too late for a plan was still seen.
    """
    offered: dict[tuple[date, str, Release, Package], bool] = {}
    for one in found:
        offered[one.key] = offered.get(one.key, False) or one.fit.offered is not None
    offered.pop(this.key, None)
    return EarlierFits(len(offered), sum(offered.values()))


def _verdict(fit: WeightFit, value: float | None, last_day: date, on_hold: str | None) -> str:
    if on_hold is not None:
        found = (
            explain(fit)
            if fit.offered is None
            else f"The rule found w = {fit.offered:.2f}, with the whole two-way interval above "
            f"{NO_CHANGE}. That is no offer, and no plan may use it."
        )
        return (
            f"No value is given, because the candidate {_CANDIDATE} is on hold. The hold is "
            f"the reason, whatever the data show. {on_hold}\n\n"
            f"What the data show, apart from the hold: {found}"
        )
    if fit.reason is not None:
        return f"No candidate. {explain(fit)}"
    if value is None:
        return f"No candidate. A plan could use this export until {last_day} only."
    return f"The fit offers w = {value:.2f}. The whole two-way interval is above {NO_CHANGE}."


def _plan_text(
    value: float,
    export_date: date,
    data_version: str,
    last_day: date,
    earlier: EarlierFits,
    release: Release,
) -> str:
    """What the plan needs. It is made public, so it has the value and no other result."""
    reason = f"It was fitted before the lock, on the export of {export_date}."
    fields = {
        "rule": "parameter-set",
        "candidate": {"kind": "in_repository", "name": _CANDIDATE, "setting": {"w": value}},
        "fitted_value": {
            "name": "w",
            "value": value,
            "data_version": data_version,
            "cutoff": export_date.isoformat(),
        },
        "approved_moves": [{"setting": "w", "from": NO_CHANGE, "to": value, "reason": reason}],
    }
    sentences = (
        f"The weight of the weaker player, w = {value:.2f}, was fitted on the export of "
        f"{export_date} with the data version {data_version}, on every match dated on or before "
        "that day.",
        "The rule: these matches are replayed with each w from 0 to 1 in steps of 0.1. The loss is "
        "the mean squared error of the expected point share, over those of them that are eligible "
        "after the burn-in. The fit is the lowest point of the parabola through the best w and "
        "its two neighbors, rounded to 0.01.",
        "Every other setting, K included, stays that of the release: engine "
        f"{release.engine_version} with the parameter set {release.parameter_set}.",
        f"The rule gives no value with fewer than {MIN_MATCHES} eligible matches, when the best w "
        "is at an end of the grid, or when the two-way 95% interval is not wholly above 0.5. It "
        "also gives none when the losses point to no w, when the matches are on "
        f"{SINGLE_DATES} dates or fewer, or when the rounded value is not above 0.5 and below 1.",
        f"Other fits before this one: {earlier.others}. Of these, {earlier.offered} found a "
        "value. A fit is another one with another export, date, release or version of this code. "
        "A repeat with all of these the same counts once. This counts the results in one private "
        "folder of fits.",
        f"The first merge of a plan with this value has to be on or before {last_day}. If that "
        "plan is locked too late, the same plan locks under the next number without a new fit.",
        *WARNINGS,
    )
    return f"```json\n{json.dumps(fields, indent=2)}\n```\n\n" + "\n\n".join(sentences) + "\n"


def _markdown(record: FitRecord) -> str:
    fit, release, package = record.fit, record.release, record.package
    parts = [
        f"# Fit of the team weight on the export of {record.export_date}",
        "This file is private. It holds results on matches of a window that can still be open.",
        "## Result",
        record.verdict,
        f"The last day for the first merge of a plan with this export is {record.last_day}."
        if record.on_hold is None
        else "No plan can be merged with this export while the hold lasts.",
        *WARNINGS,
        "## What was fitted",
        "\n".join(
            (
                f"- Fitted at: {record.fitted_at:%Y-%m-%d %H:%M:%S} UTC",
                f"- Data version: `{record.data_version}`",
                f"- Fitted on: {fit.matches} matches on {fit.dates} dates",
                f"- Last match on or before the date of the export: {record.last_match or 'none'}",
                f"- Matches after the date of the export, left out: {record.left_out}",
                f"- Engine: {release.engine_version} with the parameter set "
                f"{release.parameter_set}, fingerprint `{release.parameter_fingerprint}`",
                f"- Package: {package.version}, source sha256 `{package.sha256}`",
                "- Other fits before this one, in this folder (another export, date, release or "
                f"version of this code): {record.earlier.others}",
                f"- Of these, found a value: {record.earlier.offered}",
            )
        ),
        "## The fit",
        "The loss is the mean squared error of the expected point share. It is not the metric "
        "that judges a cycle. At 0.5 the code repeats the release.",
        # Without a match to fit on there is no loss.
        _table(
            ("w", "Loss"),
            ((f"{w:.1f}", f"{loss:.6f}") for w, loss in zip(GRID, fit.losses, strict=False)),
        ),
        f"The fit: {'none' if fit.fit is None else shown(fit.fit)}",
        _table(
            ("95% interval", "Low", "High"),
            (
                (name, *(("none", "none") if one is None else (shown(one.low), shown(one.high))))
                for name, one in (
                    ("Two-way, which decides", fit.two_way),
                    ("Dates only, which is too narrow", fit.by_date),
                )
            ),
        ),
    ]
    if (other := fit.other_k) is not None:
        edges = K_FACTORS[0], K_FACTORS[-1]
        at_edge = other.k_min_factor in edges or other.k_max_factor in edges
        best = "none" if other.best is None else f"{other.best:.1f}"
        parts += [
            "## With other K values",
            "This is information only, and it changes nothing above. Of the values of `k_min` and "
            "`k_max` near those of the release, these have the lowest loss: "
            f"`k_min` times {other.k_min_factor} and `k_max` times {other.k_max_factor}, with a "
            f"loss of {other.loss:.6f}. The best weight on the grid is {best} there, and the fit "
            f"is {'none' if other.fit is None else shown(other.fit)}. When this fit is much "
            "nearer to 0.5 than the one above, the weight may only stand in for a K that does "
            "not fit."
            + (
                " This pair is at an edge of the values that were tried, so a pair beyond them "
                "may have a lower loss still."
                if at_edge
                else ""
            ),
        ]
    if record.plan_text is not None:
        parts += [
            "## For the plan",
            "Only this part is for the public plan. The fields go into `cycle.json`, and the "
            "sentences into `plan.md`. The candidate also needs `package_version`, "
            "`package_sha256` and `built_on`.",
            record.plan_text.strip(),
        ]
    return "\n\n".join(parts) + "\n"


def _table(header: tuple[str, ...], rows: Iterable[tuple[str, ...]]) -> str:
    lines = (header, ("---",) * len(header), *rows)
    return "\n".join(f"| {' | '.join(cells)} |" for cells in lines)


def _day(text: str) -> date:
    try:
        return parse_date("--export-date", text)
    except CellError as error:
        raise argparse.ArgumentTypeError(str(error)) from None


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    parser = commands.add_parser(
        "fit-team-weight",
        help="fit the weight of the weaker partner (the candidate is on hold: no value is given)"
        if IN_REPOSITORY[_CANDIDATE].on_hold
        else "fit the weight of the weaker partner, for the plan of a cycle",
    )
    parser.add_argument("--data", type=Path, required=True, help="the folder with the export")
    parser.add_argument(
        "--export-date", type=_day, required=True, help="the Monday on which the export was made"
    )
    parser.add_argument(
        "--out", type=Path, required=True, help="the private folder of all fits, always the same"
    )
    parser.add_argument(
        "--jobs",
        type=whole_count,
        default=os.cpu_count() or 1,
        help="how many processes to use, which never changes a result (default: all CPUs)",
    )
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> int:
    done = run_fit(args.data, args.export_date, args.out, args.jobs)
    record = done.record
    say(f"data_version: {record.data_version}")
    say(_outcome(record))
    if record.on_hold is None:
        say(f"last day for a plan: {record.last_day}")
    if record.date_in_doubt:
        say(
            f"WARNING: the last match is of {record.last_match}, so {record.export_date} may not "
            "be the date of this export. If it is not, "
            + (
                "the last day for a plan would be wrong"
                if record.on_hold is None
                else "this fit is saved and counted under a wrong date"
            )
        )
    say(f"files: {done.path} and {done.text.name}")
    return 0


def _outcome(record: FitRecord) -> str:
    """The value, or why there is none, without a hint at where the fit or its interval lies.

    For the same reason a hold, and an export that is too old, are named before the fit is looked
    at.
    """
    if record.on_hold is not None:
        return (
            f"no value: the candidate {_CANDIDATE} is on hold, whatever the data show. The fit is "
            "kept in the files. It is no offer, and no plan may use it"
        )
    if record.value is not None:
        return f"offered value: w = {record.value:.2f}"
    if record.fit.reason == "too_few_matches":
        return f"no candidate: fewer than {MIN_MATCHES} matches can be used for the fit"
    if record.expired:
        return f"no candidate: a plan could use this export until {record.last_day} only"
    return "no candidate: the fit gives no value that a plan can use"
