# SPDX-License-Identifier: AGPL-3.0-or-later
"""A dash between two numbers after a word: that can be a code, and the refusal says so."""

import pytest

from lock_repo import Place
from open_evaluation.codes import looks_like_code
from open_evaluation.publish import IdentifierError
from test_check_cycles import plan_files, problems
from test_lock import merge_plan

__all__ = ["problems"]  # a fixture

DASHES = ["-", "_", "\u2010", "\u2011", "\u2012", "\u2013", "\u2014", "\u2015", "\u2212", "\uff0d"]
CODE = "MABCD 1234-5678"
REWORDED = "It takes from 1600 to 1700 matches."


@pytest.mark.parametrize("dash", DASHES)
@pytest.mark.parametrize(
    "form",
    [
        "MABCD 1234{}5678",
        "mabcd: 1234{}5678",
        "MABCD, 1234{}5678",
        "MABCD 1234 {} 5678",
        "MABCD {} 1234 {} 5678",
        "MABCD {} 1234, 5678",
        "MABCD 1234,{}{}5678",
        "It makes 1600{}1700 matches.",
    ],
)
def test_a_dash_between_the_parts_is_no_count(form: str, dash: str) -> None:
    assert looks_like_code(form.replace("{}", dash))


def says_what_to_reword(message: str) -> None:
    assert "form of a code" in message and "codes are private" in message
    assert "a word before numbers that a dash joins" in message.lower()
    assert '"makes 1600-1700 matches"' in message
    assert '"from 1600 to 1700 matches"' in message
    assert "MABCD" not in message and "1234" not in message and "5678" not in message


def test_a_lock_says_what_to_reword(place: Place) -> None:
    merge_plan(place, reason=f"See {CODE}.")
    before = (place.state(), sorted(place.records.rglob("*")))
    with pytest.raises(IdentifierError, match=r"cycle\.json") as refusal:
        place.lock()
    says_what_to_reword(str(refusal.value))
    assert (place.state(), sorted(place.records.rglob("*"))) == before


def test_the_check_of_a_pull_request_says_what_to_reword(place: Place, problems) -> None:
    [problem] = problems(plan_files(place, reason=f"See {CODE}."))
    assert "cycles/01/cycle.json" in problem
    says_what_to_reword(problem)


def test_the_check_accepts_the_other_wording(place: Place, problems) -> None:
    assert problems(plan_files(place, reason=REWORDED)) == []


def test_a_lock_accepts_the_other_wording(place: Place) -> None:
    merge_plan(place, reason=REWORDED)
    place.lock()
