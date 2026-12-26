# SPDX-License-Identifier: AGPL-3.0-or-later
"""A cycle with a candidate, from its plan to its report, with the real parts of the report."""

import csv
import hashlib
import io
import json
import re
from collections.abc import Mapping
from pathlib import Path

import pytest

from conftest import git
from lock_repo import Place
from open_evaluation import segments
from open_evaluation.candidate_sections import missing_for
from open_evaluation.cli import main
from score_data import plan_with
from score_repo import FEW, ScorePlace, build_scoring, copy_scoring
from segment_cycles import club_code, club_rows
from shift_cycles import parameters_plan, public_files, score_command
from test_candidate_ratings import in_repository, register

ANSWER = ("--submitter-check", "nothing-found")
CLUBS = 3


@pytest.fixture(autouse=True)
def quick(monkeypatch: pytest.MonkeyPatch, no_flush: None) -> None:
    monkeypatch.setattr(segments, "RESAMPLES", FEW)


@pytest.fixture(scope="module")
def clubs_template(lock_template: Place, tmp_path_factory: pytest.TempPathFactory) -> ScorePlace:
    folder = tmp_path_factory.mktemp("clubs")
    place = build_scoring(lock_template, folder, parameters_plan(lock_template, k_min=0.3))
    place.write_export(club_rows(CLUBS))
    return place


@pytest.fixture
def place(clubs_template: ScorePlace, tmp_path: Path) -> ScorePlace:
    return copy_scoring(clubs_template, tmp_path)


def rows(files: Mapping[str, str], name: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(files[f"cycles/01/{name}"])))


def test_a_candidate_gets_its_locked_result_with_every_part(
    place: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    assert score_command(place) == score_command(place, *ANSWER) == 0
    shown = capsys.readouterr()
    files = public_files(place, "score/cycle-01")
    report = files["cycles/01/report.md"]
    assert "Status: locked result." in report and "This report is not complete" not in report
    titles = ("Rating shifts", "Results by match type, club and rating band", "Change caps")
    places = [report.index(f"\n## {title}\n") for title in titles]
    assert places == sorted(places)
    record = place.public_record()
    for name in ("rating-shifts.csv", "segments.csv", "change-caps.csv"):
        digest = hashlib.sha256(files[f"cycles/01/{name}"].encode()).hexdigest()
        assert record.files[name] == digest
    table = rows(files, "segments.csv")
    assert {row["side"] for row in table} == {"", "locked", "candidate"}
    clubs = [row["segment"] for row in table if row["measure"] == "favourite_won"]
    assert clubs[4:9] == ["Club 1", "Club 2", "Club 3", "other clubs", "no club"]
    # The two sides differ, so the candidate's numbers are not those of the locked release.
    briers = {
        row["side"]: f"{float(row['value']):.4f}"
        for row in table
        if (row["segment"], row["measure"]) == ("Club 1", "brier")
    }
    assert briers["locked"] != briers["candidate"]
    # No code of a club, and of nothing else, is public or on the screen.
    for name, text in {**files, "the terminal": shown.out + shown.err}.items():
        assert not re.search(r"[PCME]-TEST", text.upper()), name
        assert not any(club_code(number) in text for number in range(CLUBS)), name


def test_ci_takes_a_plan_with_a_candidate(
    place: ScorePlace, lock_template: Place, capsys: pytest.CaptureFixture[str]
) -> None:
    place.to_main()
    folder = place.repo / "cycles/03"
    folder.mkdir()
    fields = parameters_plan(lock_template, default_rating=3.6) | {"cycle": 3}
    (folder / "cycle.json").write_text(json.dumps(fields))
    (folder / "plan.md").write_text("Our plan.\n")
    git(place.repo, "add", "cycles/03")
    git(place.repo, "commit", "-qm", "Plan a cycle")
    capsys.readouterr()
    assert main(["check-cycles", "--repo", str(place.repo), "--base", "origin/main"]) == 0


def test_code_without_ratings_still_waits(monkeypatch: pytest.MonkeyPatch) -> None:
    given = plan_with(in_repository())
    register(monkeypatch, None)
    assert missing_for(given) == ("rating_shifts",)
    register(monkeypatch)
    assert missing_for(given) == ()
