# SPDX-License-Identifier: AGPL-3.0-or-later
"""A plan's reason in the form of a code, which no export can show to be one."""

import pytest

from conftest import match_id
from lock_repo import Place
from open_evaluation.codes import looks_like_code
from open_evaluation.publish import IdentifierError
from test_check_cycles import plan_files, problems
from test_lock import merge_plan

__all__ = ["problems"]  # a fixture

# No export of these tests has one of them.
FORMS = ["M-ABCD-0000-0101", match_id(7777).lower(), "P ABCD 0101"]


@pytest.mark.parametrize("code", FORMS)
def test_a_lock_refuses_the_form_of_a_code_without_repeating_it(code: str, place: Place) -> None:
    merge_plan(place, reason=f"See {code}.")
    before = (place.state(), sorted(place.records.rglob("*")))
    with pytest.raises(IdentifierError, match=r"cycle\.json.*form of a code.*[Rr]eword") as refusal:
        place.lock()
    assert code not in str(refusal.value)
    assert (place.state(), sorted(place.records.rglob("*"))) == before


@pytest.mark.parametrize("code", FORMS)
def test_the_check_of_a_pull_request_finds_it_in_the_plan(
    code: str, place: Place, problems
) -> None:
    [problem] = problems(plan_files(place, reason=f"See {code}."))
    assert "cycles/01/cycle.json" in problem and "form of a code" in problem
    assert code not in problem


def test_a_number_among_words_is_no_code() -> None:
    assert not looks_like_code("That makes 1600 when the late ones come in.")


def test_the_check_leaves_a_locked_plan_alone(place: Place, problems) -> None:
    """Older code could lock such a reason, and it cannot change any more."""
    from open_evaluation import lock

    merge_plan(place, reason="See M-ABCD-0000-0101.")
    with pytest.MonkeyPatch.context() as patch:
        for name in ("check_reason", "check_no_codes"):
            patch.setattr(lock, name, lambda *args: None, raising=False)
        place.lock()
    assert problems({}) == []
