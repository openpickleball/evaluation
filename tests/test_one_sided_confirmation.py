# SPDX-License-Identifier: AGPL-3.0-or-later
"""A self-reported match that OPEN counts because an organizer sent the same match.

When no player of one of the teams confirmed it, the engine does not rate it (METHOD.md
section 3). It still counts as an earlier match and toward the 400, it is never scored,
and the report flags it.
"""

from pathlib import Path

import pytest
from open_engine import Config

from conftest import csv_bytes, match_id
from export_rows import export_csv, export_row, in_day_order
from lock_repo import FakeClock, at
from monitor_data import Folder
from open_evaluation.count import run_count
from open_evaluation.dataset import parse_matches
from open_evaluation.eligibility import eligible
from open_evaluation.predict import predict
from open_evaluation.schedule import parse_schedule
from score_repo import HISTORY, SECOND_LOCK, WINDOW, ScorePlace
from test_release import RELEASE

CFG = Config.published(RELEASE.parameter_set)
ONE_SIDED = ["A", "B", ""]
ELIGIBLE = 25  # of the window of the scored cycle, and the engine rates them all


@pytest.mark.parametrize("teams", ONE_SIDED)
def test_it_counts_as_an_earlier_match(teams: str) -> None:
    """The four players have five earlier matches, and only this one makes the fifth."""
    rows = [export_row(number, played_on=f"2027-02-{number:02d}") for number in range(1, 5)]
    fifth = export_row(5, played_on="2027-02-05", confirmed_teams=teams)
    sixth = export_row(6, played_on="2027-02-06", match_type="league")

    def ids(*chosen: dict[str, str]) -> list[str]:
        data = export_csv(*in_day_order(chosen))
        found = [match.match_id for match in eligible(parse_schedule(data), CFG)]
        # The count, which reads no confirmation, and the score agree.
        ledger = [record.match for record in parse_matches(data)]
        assert [match.match_id for match in eligible(ledger, CFG)] == found
        return found

    assert ids(*rows, fifth, sixth) == [match_id(6)]
    assert ids(*rows, sixth) == []


@pytest.mark.parametrize("teams", ["A;B", *ONE_SIDED])
def test_the_engine_predicts_it_only_when_both_teams_confirmed(teams: str) -> None:
    rows = [
        export_row(number, played_on=f"2027-02-{number:02d}", match_type="league")
        for number in range(1, 6)
    ]
    rows.append(export_row(6, played_on="2027-02-06", confirmed_teams=teams))
    records = parse_matches(export_csv(*in_day_order(rows)))
    ledger = [record.match for record in records]
    assert [match.match_id for match in eligible(ledger, CFG)] == [match_id(6)]
    predicted = {one.match_id for one in predict(ledger, CFG)}
    assert (match_id(6) in predicted) == (teams == "A;B")


def window_with(teams: str) -> list[dict[str, str]]:
    """The window of the scored cycle, in which one self-reported match has these teams."""
    window = [dict(row) for row in WINDOW]
    chosen = next(row for row in window if row["match_type"] == "self_reported")
    chosen["confirmed_teams"] = teams
    return window


@pytest.mark.parametrize("teams", ["A;B", *ONE_SIDED])
def test_it_counts_toward_the_400(teams: str, tmp_path: Path, no_flush: None) -> None:
    folder = Folder(tmp_path / "records")
    folder.lock()
    data = tmp_path / "data"
    data.mkdir()
    (data / "matches.csv").write_bytes(csv_bytes(*HISTORY, *window_with(teams)))
    run = run_count(data, folder.root, FakeClock(at(SECOND_LOCK)))
    assert run.eligible_in_window == ELIGIBLE


@pytest.mark.parametrize("teams", ONE_SIDED)
def test_it_is_not_scored_and_the_report_flags_it(teams: str, scoring: ScorePlace) -> None:
    scoring.write_export((*HISTORY, *window_with(teams)))
    text = " ".join(scoring.report(scoring.score().commit).split())
    assert f"Eligible matches in the window: {ELIGIBLE} " in text
    assert "Flag: eligible matches of the window that the locked release declined: 1 " in text
    assert f"Scored matches: {ELIGIBLE - 1} " in text
    assert scoring.public_record().scored_matches == ELIGIBLE - 1
