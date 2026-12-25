# SPDX-License-Identifier: AGPL-3.0-or-later
"""The report says that somebody looked at the submitters, so there has to be a list to look at."""

from dataclasses import replace
from pathlib import Path

import pytest

from open_evaluation.records import open_records
from open_evaluation.run_record import first_scoring_run
from open_evaluation.score import run_score
from open_evaluation.score_export import check_same_export
from open_evaluation.score_sources import ScoreError
from score_repo import FEW, HISTORY, LATE, NOW, WINDOW, ScorePlace, in_time, no_index
from test_run_record import EXPORT, RUN

NO_LIST = "no list of the matches per submitter"
WHY = "A corrected export."


def look(place: ScorePlace, **options: object) -> None:
    place.score(submitter_check=None, **options)


def answer(place: ScorePlace, **options: object) -> object:
    """Score with the answer of a look, whether there was one or not."""
    place.assert_local()
    fixed = {"clock": lambda: NOW, "index": no_index, "resamples": FEW, "lock_times": in_time}
    return run_score(
        place.repo, place.data, place.records, 1, submitter_check="found", **fixed, **options
    )


def check_no_list(place: ScorePlace, **options: object) -> None:
    before = place.state()
    with pytest.raises(ScoreError, match=NO_LIST):
        answer(place, **options)
    assert place.state() == before


def test_an_answer_without_a_look_is_refused(scoring: ScorePlace) -> None:
    check_no_list(scoring)
    look(scoring)
    answer(scoring)
    assert [run.kind for run in scoring.runs().values()] == ["submitters", "locked"]


def test_a_list_that_is_gone_is_no_look(scoring: ScorePlace) -> None:
    look(scoring)
    (scoring.store.run_folder(1, 1) / "submitters.csv").unlink()
    check_no_list(scoring)


def test_a_deviation_needs_a_look_at_its_own_matches(scored_place: ScorePlace) -> None:
    scored_place.write_export((*HISTORY, LATE, *WINDOW[1:]))
    check_no_list(scored_place, deviation=WHY)
    look(scored_place, deviation=WHY)
    answer(scored_place, deviation=WHY)


def test_a_look_for_a_deviation_does_not_fix_the_export_of_the_cycle(tmp_path: Path) -> None:
    (tmp_path / "data").mkdir()
    store = open_records(tmp_path / "records", tmp_path / "data")
    first = replace(RUN, matches_sha256="0" * 64)
    found = {1: replace(first, reason=WHY)}
    assert first_scoring_run(found) is None
    check_same_export(store, found, EXPORT)
    assert first_scoring_run(found | {2: RUN}) is RUN
    check_same_export(store, found | {2: RUN}, EXPORT)
    # A look for the locked run still does.
    with pytest.raises(ScoreError, match="run 1 of this cycle read another export"):
        check_same_export(store, {1: first}, EXPORT)
