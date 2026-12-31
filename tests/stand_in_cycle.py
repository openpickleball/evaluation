# SPDX-License-Identifier: AGPL-3.0-or-later
"""Run one whole cycle on the stand-in's invented matches: a demonstration, never a result.

    uv run python tests/stand_in_cycle.py --out ../stand-in-cycle

Locks, counts and scores need set days, a remote and GitHub's activity log. This script
stands in for all three. Everything happens in the new folder that it is given: the "origin"
is a folder there, and git refuses every address that is not a folder. So it cannot reach
the real repository, and no command of open-eval gets a way to change its clock.
"""

import argparse
import os
import subprocess
import sys
from collections.abc import Iterable
from contextlib import chdir
from datetime import date, datetime, timedelta
from functools import partial
from pathlib import Path
from unittest.mock import patch

from conftest import git
from lock_repo import ROOT, FakeClock, Place, at, build_template
from open_evaluation import OpenEvalError, cli, count, lock, score
from open_evaluation.count import read_runs
from open_evaluation.dataset import MATCHES_FILE, MatchRecord, parse_matches
from open_evaluation.estimates import ESTIMATES_FILE, estimates_csv, parse_estimates
from open_evaluation.export_day import export_time
from open_evaluation.intervals import RESAMPLES
from open_evaluation.output import complain, say
from open_evaluation.paths import private_path
from open_evaluation.terms import HASH_LIST
from score_repo import ScorePlace, in_time, no_index
from test_two_cycles import export

FIRST_LOCK = date(2026, 2, 2)
MARK = (
    "**This is a demonstration on invented matches. It is not a result of OPEN, and its numbers "
    "say nothing about real play.**"
)
PLAN = f"{MARK}\n\nThis cycle tests no candidate.\n"
CYCLE_JSON = """{
  "cycle": 1,
  "rule": "none",
  "candidate": null,
  "fitted_value": null,
  "standard_plan": false,
  "standard_plan_reason": null,
  "reason": "A demonstration on invented matches."
}
"""
# Used instead of the user's own git settings, which could sign each commit, for example.
GIT_SETTINGS = """[commit]
	gpgSign = false
[protocol]
	allow = never
[protocol "file"]
	allow = always
"""


class DemonstrationError(OpenEvalError):
    """A step of the demonstration did not end as it has to."""

    exit_code = 1


def step(text: str) -> None:
    say("")
    say(f"== {text}")


def open_eval(*args: str | Path) -> None:
    """Run a command of open-eval as a user does, and show it."""
    words = [str(arg) for arg in args]
    say(f"$ open-eval {' '.join(words)}")
    if code := cli.main(words):
        raise DemonstrationError(f"open-eval {words[0]} ended with {code}")


def open_eval_at(
    place: Place, now: datetime, command: str, *args: str, resamples: int = RESAMPLES
) -> None:
    """Run count, lock or score as if it were this moment, with an invented activity log."""
    _check_origin(place)
    clock = FakeClock(now)
    module, faked = {
        "count": (count, {"clock": clock}),
        "lock": (lock, {"clock": clock, "lock_times": in_time}),
        "score": (
            score,
            {"clock": clock, "lock_times": in_time, "index": no_index, "resamples": resamples},
        ),
    }[command]
    name = f"run_{command}"
    say(f"(as if it were {now:%A %Y-%m-%d %H:%M} UTC)")
    with patch.object(module, name, partial(getattr(module, name), **faked)):
        open_eval(command, *args)


def _check_origin(place: Place) -> None:
    """Refuse an origin that is not the folder, for a fetch or for a push."""
    for way in ((), ("--push",)):
        urls = git(place.repo, "remote", "get-url", "--all", *way, "origin").splitlines()
        if urls != [str(place.origin)] or not place.origin.is_dir():
            raise DemonstrationError(f"origin is not the folder {place.origin}")


def demonstrate(out: Path, resamples: int = RESAMPLES) -> Path:
    """Run the cycle in a new folder, and give the path of the PDF of its report."""
    folder = private_path(out)
    if folder.exists() and any(folder.iterdir()):
        raise DemonstrationError(f"{out} is not empty. Choose a new folder.")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ".gitconfig").write_text(GIT_SETTINGS)
    # Git looks for the user's settings in these. A GIT_ variable can name another repository.
    ours = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith("GIT_") and name != "XDG_CONFIG_HOME"
    }
    # In the folder every path is short, and works as it would for a user there.
    with chdir(folder), patch.dict(os.environ, ours | {"HOME": str(folder)}, clear=True):
        return folder / _run_cycle(resamples)


def _players(records: Iterable[MatchRecord]) -> set[str]:
    return {player for one in records for player in (*one.match.team_a, *one.match.team_b)}


def _run_cycle(resamples: int) -> Path:
    """The steps, in the current folder."""
    step("Invent the matches, and check them")
    open_eval("stand-in", "--out", "stand-in", "--seed", "1", "--every-group", "--estimates")
    open_eval("validate", "--data", "stand-in")
    records = parse_matches(Path("stand-in", MATCHES_FILE).read_bytes())
    estimates = parse_estimates(Path("stand-in", ESTIMATES_FILE).read_bytes(), _players(records))

    step("Make a throwaway repository with a folder as its origin, and merge the cycle's plan")
    place = ScorePlace(build_template(Path.cwd()).folder)
    hashes = HASH_LIST.as_posix()
    plan = {"cycles/01/plan.md": PLAN, "cycles/01/cycle.json": CYCLE_JSON}
    place.merge(plan | {hashes: (ROOT / hashes).read_text()})
    # The helper sets this in the other two repositories, but not in the clone that merges.
    git(place.folder / "other", "config", "protocol.allow", "never")
    git(place.folder / "other", "config", "protocol.file.allow", "always")
    say(f"origin: {place.origin}")
    data = ("--data", "data", "--records", "records")

    step("Lock cycle 1. GitHub knows nothing of this lock, so the warning below is right")
    export(place, records, FIRST_LOCK)
    open_eval_at(place, at(FIRST_LOCK), "lock", "--repo", "repo", *data, "--cycle", "1")
    place.merge_lock(1)

    step("Count every Monday, until a count sets the stopping date")
    monday, stop = FIRST_LOCK, None
    while stop is None:
        monday += timedelta(weeks=1)
        export(place, records, monday)
        open_eval_at(place, at(monday), "count", *data)
        stop = read_runs(place.store, 1)[-1].stop

    step("Lock cycle 2 in the same session, which closes cycle 1")
    open_eval_at(place, at(monday, 9, 30), "lock", "--repo", "repo", *data, "--cycle", "2")
    place.merge_lock(2)

    step("Monitor every count. What it finds stays in the records folder")
    open_eval("monitor", "--records", "records")

    due = export_time(stop.played_on, monday)
    step(f"Score cycle 1 on the export of {due:%Y-%m-%d %H:%M} UTC. First look at the submitters")
    export(place, records, due.date())
    text = (place.data / MATCHES_FILE).read_text()
    names, *lines = (line.split(",") for line in text.splitlines())
    place.write_export(
        [dict(zip(names, line, strict=True)) for line in lines],
        window=(FIRST_LOCK + timedelta(days=1), stop.played_on),
        exported_at=due,
    )
    # As the backend does: only with a scoring export, and only for the players in it.
    playing = _players(parse_matches(text.encode()))
    given = {player: one for player, one in estimates.items() if player in playing}
    (place.data / ESTIMATES_FILE).write_bytes(estimates_csv(given))
    open_eval("validate", "--data", "data")
    place.to_tag(1)
    scoring = ("score", "--repo", "repo", *data, "--cycle", "1")
    later = due + timedelta(hours=1)
    open_eval_at(place, later, *scoring, resamples=resamples)
    answer = ("--submitter-check", "nothing-found")
    open_eval_at(place, later, *scoring, *answer, resamples=resamples)

    step("Mark the report as a demonstration, and make its PDF")
    worktree = Path("report-01")
    git(place.repo, "worktree", "add", "-q", str(worktree.resolve()), "score/cycle-01")
    report = worktree / "cycles/01/report.md"
    title, rest = report.read_text().split("\n", 1)
    report.write_text(f"{title}\n\n{MARK}\n{rest}")
    open_eval("pdf", "--repo", worktree, "--records", "records", "--cycle", "1")
    git(worktree, "add", "cycles/01/report.md", "cycles/01/report.pdf")
    git(worktree, "commit", "-qm", "Mark the report as a demonstration, and add its PDF")

    step("Check the pull request that would publish the report")
    git(place.repo, "fetch", "-q", "--tags", "origin", "main")
    open_eval("check-cycles", "--repo", worktree, "--base", "origin/main")
    open_eval("check-terms", "--repo", worktree, "--require-list")
    return report.with_suffix(".pdf")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a whole cycle on invented matches.")
    parser.add_argument("--out", type=Path, required=True, help="a new folder, outside a checkout")
    args = parser.parse_args(argv)
    try:
        pdf = demonstrate(args.out)
    except OpenEvalError as error:
        complain(str(error))
        return error.exit_code
    except subprocess.CalledProcessError as error:
        complain(f"git failed: {error.stderr.strip()}")
        return 1
    except OSError as error:
        complain(str(error))
        return 2
    step("Done")
    say(f"The report on invented matches is {pdf.with_suffix('.md')}, and its PDF is beside it.")
    say(f"Everything is in {args.out}. Delete that folder when you have seen enough.")
    return 0


if __name__ == "__main__":
    # In a log, an error comes after the steps before it.
    sys.stdout.reconfigure(line_buffering=True)
    sys.exit(main())
