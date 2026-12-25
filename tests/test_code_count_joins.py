# SPDX-License-Identifier: AGPL-3.0-or-later
"""The only marks that join a count of matches: spaces, commas, semicolons and slashes."""

import pytest

from lock_repo import Place
from open_evaluation.codes import looks_like_code
from open_evaluation.publish import IdentifierError
from test_check_cycles import plan_files, problems
from test_lock import merge_plan

__all__ = ["problems"]  # a fixture

OTHERS = [
    *".:|+*=~&()'\"#_-",
    *"\u2e3a\u2e3b\u2043\u00b7\u2022\u058a\u2192\u2026\u2212",
]
REWORDED = "In March 1600 matches and then 1700 counted."


@pytest.mark.parametrize("mark", OTHERS, ids=ascii)
@pytest.mark.parametrize(
    "form", ["MABCD 1234{}5678", "mabcd{}1234 5678", "MABCD, 1234 {} 5678", "March{} 1600, 1700"]
)
def test_any_other_mark_makes_it_no_count(form: str, mark: str) -> None:
    assert looks_like_code(form.replace("{}", mark))


@pytest.mark.parametrize("mark", [" ", "\u00a0", "\t", ",", ", ", "; ", "/", " / ", " , "])
def test_these_marks_join_a_count(mark: str) -> None:
    assert not looks_like_code(f"It makes{mark}1600{mark}1700 matches.")


def says_what_to_do(message: str) -> None:
    assert "A word right before two numbers can look like a code too" in message
    assert "Put other words between them" in message
    assert "March" not in message


def test_a_lock_says_to_put_words_between(place: Place) -> None:
    merge_plan(place, reason="March: 1600, 1700 matches.")
    before = place.state()
    with pytest.raises(IdentifierError) as refusal:
        place.lock()
    says_what_to_do(str(refusal.value))
    assert place.state() == before


def test_the_check_of_a_pull_request_says_to_put_words_between(place: Place, problems) -> None:
    [problem] = problems(plan_files(place, reason="March: 1600, 1700 matches."))
    says_what_to_do(problem)


def test_with_words_between_them_it_locks(place: Place) -> None:
    merge_plan(place, reason=REWORDED)
    place.lock()
