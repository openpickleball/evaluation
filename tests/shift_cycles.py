# SPDX-License-Identifier: AGPL-3.0-or-later
"""Scored cycles whose reports have the real rating shifts and the real check of the caps.

The results by match type, club and rating band are invented, because this package cannot make
them yet.
"""

from collections.abc import Mapping
from dataclasses import asdict
from datetime import date, timedelta
from functools import partial
from pathlib import Path

import pytest

from conftest import git, player
from few_matches import make_parts
from lock_repo import FakeClock, Place
from open_evaluation import score
from open_evaluation.candidate_caps import build_change_caps
from open_evaluation.candidate_sections import BUILDERS
from open_evaluation.cli import main
from open_evaluation.cycle_plan import ParametersCandidate
from open_evaluation.rating_shifts import build_rating_shifts
from open_evaluation.release import read_release
from score_repo import (
    AFTER,
    FEW,
    HISTORY,
    LATE,
    NOW,
    WINDOW,
    ScorePlace,
    _doubles,
    in_time,
    no_index,
)
from test_candidate import changed_fingerprint
from test_score_candidate import plan

# Matches of 32 more players before the window, which were all confirmed after the lock.
OTHERS = [
    _doubles(400 + 10 * group + n, date(2027, 2, 15) + timedelta(days=n), 8 + 4 * group)
    for group in range(8)
    for n in range(3)
]
PLAYERS = [player(n) for n in range(1, 41)]
MANY = (*HISTORY, LATE, *OTHERS, *WINDOW, *AFTER)


def real_parts(monkeypatch: pytest.MonkeyPatch) -> None:
    make_parts(monkeypatch)
    monkeypatch.setitem(BUILDERS, "rating_shifts", build_rating_shifts)
    monkeypatch.setitem(BUILDERS, "change_caps", build_change_caps)


def parameters_plan(template: Place, *moves: object, **changes: object) -> dict[str, object]:
    """A plan with other parameter values, and maybe approved moves."""
    release = read_release(template.repo / "release.json")
    candidate = ParametersCandidate(
        "parameters", release.parameter_set, changes, changed_fingerprint(changes), release
    )
    fields = plan("parameter-set", asdict(candidate), "We refit it.")
    return fields | ({"approved_moves": list(moves)} if moves else {})


def score_command(place: ScorePlace, *more: str, **options: object) -> int:
    """The command itself, with an invented clock, activity log and package index."""
    faked = {"clock": FakeClock(NOW), "lock_times": in_time, "index": no_index, "resamples": FEW}
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(score, "run_score", partial(score.run_score, **faked | options))
        folders = ("--repo", place.repo, "--data", place.data, "--records", place.records)
        return main(["score", *map(str, folders), "--cycle", "1", *more])


def to_report(place: ScorePlace) -> None:
    """Stand on the branch with the report, as main does after its pull request."""
    git(place.repo, "fetch", "-q", "--tags", "origin")
    git(place.repo, "switch", "-q", "score/cycle-01")


def public_files(place: ScorePlace, commit: str) -> Mapping[str, str]:
    names = git(place.repo, "ls-tree", "-r", "--name-only", commit, "cycles").split()
    return {name: git(place.repo, "show", f"{commit}:{name}") for name in names}


def changelog(place: ScorePlace | Path, cycle: int = 1) -> int:
    repo = place if isinstance(place, Path) else place.repo
    return main(["changelog", "--repo", str(repo), "--cycle", str(cycle)])
