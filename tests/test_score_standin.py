# SPDX-License-Identifier: AGPL-3.0-or-later
"""The stand-in from its first lock to its result, by the commands' own functions."""

from datetime import timedelta
from pathlib import Path

import pytest
from open_engine import Config

from conftest import git
from lock_repo import FakeClock, Place, at, copy_place
from open_evaluation.eligibility import eligible
from open_evaluation.export_day import export_time
from open_evaluation.score_sources import ScoreError
from open_evaluation.standin import generate
from open_evaluation.window import Stop
from score_repo import FEW, SCORE_TAG, ScorePlace
from test_release import RELEASE
from test_two_cycles import FIRST, count_weekly, export


def to_its_score(template: Place, folder: Path) -> tuple[ScorePlace, Stop, dict[str, object]]:
    """Cycle 1 of the stand-in on its export day: the place, its stop and how to score it."""
    copy_place(template, folder)
    place, records = ScorePlace(folder), generate(1)
    export(place, records, FIRST)
    place.lock(1, FakeClock(at(FIRST)))
    place.merge_lock(1)
    stop = count_weekly(place, records).stop
    assert stop is not None
    place.lock(2, FakeClock(at(stop.set_on)))

    due = export_time(stop.played_on, stop.set_on)
    export(place, records, due.date())
    text = (place.data / "matches.csv").read_text().splitlines()
    rows = [dict(zip(text[0].split(","), line.split(","), strict=True)) for line in text[1:]]
    place.write_export(rows, window=(FIRST + timedelta(days=1), stop.played_on), exported_at=due)
    place.to_tag()
    return place, stop, {"clock": FakeClock(due + timedelta(hours=1)), "resamples": FEW}


def test_a_cycle_of_the_stand_in_from_its_lock_to_its_result(
    lock_template: Place, tmp_path: Path
) -> None:
    place, stop, options = to_its_score(lock_template, tmp_path)
    records = generate(1)
    scored = place.score(**options)
    window = [
        match
        for match in eligible(
            [one.match for one in records], Config.published(RELEASE.parameter_set)
        )
        if FIRST < match.played_on <= stop.played_on
    ]
    assert len(window) >= 400
    assert place.public_record().scored_matches <= len(window)
    assert f"Eligible matches in the window: {len(window)}" in place.report(scored.commit)

    # The window is scored once. A rerun is a deviation, and another method needs one too.
    tagged = place.remote()[SCORE_TAG]
    assert place.score(**options).run == scored.run
    assert len(place.runs()) == 2
    (place.repo / "METHOD.md").write_text("Another method.\n")
    git(place.repo, "commit", "-qam", "Change the method")
    (place.records / "scores").rename(tmp_path / "another-machine")
    with pytest.raises(ScoreError, match="already has its result"):
        place.score(**options)
    again = place.score(**options, deviation="To see what the method changes.")
    folder = "cycles/01/deviation-1"
    assert place.report(again.commit, "rows.csv", folder).replace("deviation 1,", "locked,") == (
        place.report(scored.commit, "rows.csv")
    )
    assert place.remote()[SCORE_TAG] == tagged
