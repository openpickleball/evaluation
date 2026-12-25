# SPDX-License-Identifier: AGPL-3.0-or-later
"""Small cycles beside other runs, and candidates that predicted nothing."""

import csv
import io
from dataclasses import replace

import pytest

from few_matches import Publisher, few_cycle, part
from open_evaluation.rows import compare_candidate
from score_repo import FEW, HISTORY, LATE, WINDOW, ScorePlace
from test_words_for_few import parts, publisher

__all__ = ["parts", "publisher"]  # fixtures

SMALL = (*HISTORY, LATE, *WINDOW[:12])
ONE_RUN = "This is the cycle's one locked run."
ONE_FINISHED = "This is the cycle's one finished locked run."
NO_MINIMUM = "The candidate with no minimum of earlier matches"


def test_a_first_locked_run_is_the_only_one(scoring: ScorePlace) -> None:
    scoring.write_export(SMALL)
    text = scoring.report(scoring.score().commit)
    assert ONE_RUN in text and ONE_FINISHED not in text


def test_a_locked_run_after_a_failed_one_is_the_one_that_finished(scoring: ScorePlace) -> None:
    scoring.write_export(SMALL)
    scoring.fail_locked()
    text = scoring.report(scoring.score().commit)
    assert ONE_FINISHED in text and ONE_RUN not in text


def test_an_ordinary_result_after_a_failed_run_keeps_its_words(scoring: ScorePlace) -> None:
    scoring.fail_locked()
    assert "This is the cycle's one result." in scoring.report(scoring.score().commit)


def test_a_small_deviation_after_an_ordinary_result_has_no_warning(scoring: ScorePlace) -> None:
    """It has no result, so nothing can be worked out from the two."""
    scoring.score()
    scoring.write_export(SMALL)
    again = scoring.score(deviation="A corrected export.")
    text = scoring.report(again.commit, folder="cycles/01/deviation-1")
    assert "fewer than 20" in text and "Privacy warning" not in text


@pytest.mark.parametrize("deviation", [False, True])
def test_a_candidate_that_predicted_nothing_has_no_matches_without_a_minimum(
    deviation: bool, publisher: Publisher
) -> None:
    for gone, words, reason in ((60, "no matches", ""), (59, "withheld", "withheld")):
        found = publisher(few_cycle(60, candidate=range(gone)), deviation=deviation)
        table = found.text.split(f"### {NO_MINIMUM}\n")[1].split("\n#")[0]
        rows = [line for line in table.splitlines() if line.startswith("| ")][1:]
        cells = [line for line in rows if "---" not in line]
        assert cells and all(words in line for line in cells)
        assert ("withheld" in table) == bool(reason)
        lines = csv.DictReader(io.StringIO(found.files["information.csv"]))
        own = [one for one in lines if one["table"] == "no_burn_in" and one["side"]]
        assert {(one["count"], one["value"], one["hidden"]) for one in own} == {
            (str(60 - gone), "", reason)
        }


def test_a_deviation_says_that_the_candidate_has_no_numbers(publisher: Publisher) -> None:
    found = publisher(few_cycle(60, candidate=range(60)), deviation=True)
    summary = part(found.text, "In plain language")
    assert "called the candidate. It has no numbers. The next section says why." in summary


def test_a_report_cannot_be_made_with_the_numbers_that_it_withholds(publisher: Publisher) -> None:
    data = few_cycle(60, candidate=range(3))
    result = publisher(data).result
    full = compare_candidate(data, FEW)
    assert full.differences["brier"].value is not None
    with pytest.raises(ValueError, match="cannot hold the numbers that it withholds"):
        replace(result, comparison=full)
    assert replace(result, comparison=full.shown()) == result
