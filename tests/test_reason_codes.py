# SPDX-License-Identifier: AGPL-3.0-or-later
"""A reason that a person gives reaches a public report, so no code may be in it."""

from pathlib import Path

import pytest

from conftest import git, match_id
from lock_repo import FakeClock, Place, at, copy_place
from open_evaluation.publish import IdentifierError
from open_evaluation.terms import ForbiddenTermError, term_hash
from open_evaluation.window import Stop
from score_repo import (
    CANCELLED,
    HISTORY,
    LATE,
    NOW,
    SECOND_LOCK,
    STOP,
    WINDOW,
    ScorePlace,
    after_the_stop,
)
from test_score_deviation import change_method
from test_score_guards import change_lock

# Match 101 is in the window. No export of these tests holds a code with ABCD.
FORMS = (
    "M-ABCD-0000-0101",
    "m-abcd-0000-0101",
    "M ABCD 0000 0101",
    "M_ABCD_0000_0101",
    "MABCD00000101",
    "'P-ABCD-0001'",
    "p.abcd.0001",
    "E/ABCD/0001",
    "C-ABCD-EFGH",
    "S-abcdefgh",
    "s_abcd-efgh-1",
    "\uff2d-ABCD-0000-0101",
    "M-AB\u200bCD-0000-0101",
)
PLAIN = (
    "The maintainer's computer failed on 2027-03-14.",
    "The maintainer\u2019s computer failed.",
    "The character set of the event 2027 data was wrong.",
    "In March 2027 data came late, so I'm behind.",
    "Release 1.10.0 replaced commit 3c368e1.",
)


def check_refused(
    place: ScorePlace, reason: str, error: type[Exception] = IdentifierError, **options: object
) -> str:
    before = place.state()
    with pytest.raises(error, match=reason) as found:
        place.score(**options)
    assert place.state() == before
    return str(found.value)


def test_a_code_that_only_another_run_of_the_cycle_read_is_refused(scoring: ScorePlace) -> None:
    scoring.score(submitter_check=None)
    scoring.write_export((*HISTORY, LATE, *WINDOW[1:]))
    change_method(scoring)
    # The second one has not the form of a code, so only the kept export can tell.
    for code in (match_id(101), "MTEST 0000 0101"):
        check_refused(scoring, "this run: holds 1 code", deviation=f"The match {code} was missing.")


def test_a_code_that_only_the_export_of_the_lock_holds_is_refused(scoring: ScorePlace) -> None:
    # The club of the cancelled match, which the history does not have.
    for code in ("C-TEST-0009", "CTEST 0009"):
        change_lock(scoring, 1, late_reason=f"The club {code} was closed.")
        check_refused(scoring, "late lock: holds 1 code")


@pytest.mark.parametrize("form", FORMS)
def test_text_in_the_form_of_a_code_is_refused_in_a_deviation(
    form: str, scoring: ScorePlace
) -> None:
    change_method(scoring)
    message = check_refused(scoring, "this run.*form of a code", deviation=f"See {form}.")
    assert "0101" not in message and "ABCD" not in message.upper()


def test_text_in_the_form_of_a_code_in_an_old_lock_is_refused(scoring: ScorePlace) -> None:
    change_lock(scoring, 1, late_reason="See M-ABCD-0000-0101.")
    check_refused(scoring, "late lock.*form of a code")


def test_plain_words_are_not_taken_for_a_code(scoring: ScorePlace) -> None:
    scoring.fail_locked()
    change_method(scoring)
    scored = scoring.score(deviation=" ".join(PLAIN))
    assert "computer failed on 2027-03-14" in scoring.report(
        scored.commit, folder="cycles/01/deviation-1"
    )


def test_a_term_that_only_the_list_of_the_lock_holds_is_refused_in_a_deviation(
    scoring: ScorePlace,
) -> None:
    # Else the locked run, which reads the lock's list, could never show the logged reason.
    change_method(scoring)
    (scoring.repo / "checks/forbidden-terms.sha256").write_text(f"{term_hash('quagga')}\n")
    git(scoring.repo, "commit", "-qam", "Change the list")
    for term in ("Zebra crossing", "Quagga"):
        check_refused(scoring, "this run", ForbiddenTermError, deviation=f"{term}.")


@pytest.fixture
def late(lock_template: Place, tmp_path: Path) -> ScorePlace:
    """Cycle 2 can be locked, and only with a reason for being late."""
    copy_place(lock_template, tmp_path)
    place = ScorePlace(tmp_path)
    place.write_data(*HISTORY)
    place.lock(1)
    place.merge_lock(1)
    place.write_data(*HISTORY, CANCELLED, *WINDOW)
    place.write_run(SECOND_LOCK, Stop(STOP, True, at(SECOND_LOCK).date().replace(day=14), "a" * 12))
    return place


@pytest.mark.parametrize(
    ("reason", "error"),
    [
        (f"The match {match_id(101)} was wrong.", IdentifierError),
        # The export has this club, and the history does not.
        ("The club CTEST 0009 was closed.", IdentifierError),
        ("See M-ABCD-0000-0101.", IdentifierError),
        ("Zebra crossing.", ForbiddenTermError),
    ],
)
def test_a_lock_refuses_a_late_reason_that_no_report_could_show(
    reason: str, error: type[Exception], late: ScorePlace
) -> None:
    before = (late.state(), sorted((late.records / "locks").rglob("*")))
    with pytest.raises(error, match="late-reason"):
        late.lock(2, FakeClock(at(SECOND_LOCK)), late_reason=reason)
    assert (late.state(), sorted((late.records / "locks").rglob("*"))) == before
    late.lock(2, FakeClock(at(SECOND_LOCK)), late_reason="The maintainer's computer failed.")


def test_the_finish_of_a_public_result_knows_the_codes_of_every_run(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = []
    real = scoring.score(clock=FakeClock(NOW))
    scoring.write_export((*HISTORY, *WINDOW, after_the_stop(9100)))
    scoring.score(deviation="Another export.")
    monkeypatch.setattr("open_evaluation.score._finish", lambda *args: seen.append(args[5]) or real)
    scoring.score()
    assert {match_id(9100), "C-TEST-0009", match_id(90)} <= seen[0]
