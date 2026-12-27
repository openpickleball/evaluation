# SPDX-License-Identifier: AGPL-3.0-or-later
"""The part on lopsided teams in a real cycle, from the lock to the published report."""

import csv
import io

from few_matches import part
from open_evaluation.dataset import read_matches
from open_evaluation.predict import predict
from score_repo import ScorePlace
from shift_cycles import public_files
from test_team_weight import V1
from test_team_weight_cycle import approved, approved_template, quick

__all__ = ["approved", "approved_template", "quick"]  # fixtures


def test_a_cycle_with_team_weight_publishes_the_part(approved: ScorePlace) -> None:
    text = approved.report(approved.score().commit)
    files = public_files(approved, "score/cycle-01")
    assert text.index("\n## Change caps\n") < text.index("\n## Lopsided teams\n")
    own = part(text, "Lopsided teams")
    lines = list(csv.DictReader(io.StringIO(files["cycles/01/lopsided-teams.csv"])))
    assert approved.public_record().files.keys() >= {"lopsided-teams.csv"}

    # The players of these matches have few earlier ones, so there is no fit up to the cutoff.
    matches = [one.match for one in read_matches(approved.data / "matches.csv")]
    before = [one for one in matches if f"{one.played_on}" <= "2027-02-22"]
    assert len(before) < 400
    assert "| In the plan | 0.60 | 2027-02-22 | `aaaaaaaaaaaa` |" in own
    assert "There is no repeated fit, because it has fewer than 400 matches." in own

    # Every scored match is in a bin or has equal gaps, and both sides predicted all of them.
    counts = [int(one["matches"]) for one in lines if one["side"] == "locked"]
    [equal] = [int(one["matches"]) for one in lines if one["kind"] == "equal_gaps"]
    assert sum(counts) + equal == approved.public_record().scored_matches
    assert len(predict(matches, V1)) > sum(counts) > 0
    assert any(one["value"] for one in lines if one["kind"] == "bin")
    assert "TEST" not in own + files["cycles/01/lopsided-teams.csv"]
