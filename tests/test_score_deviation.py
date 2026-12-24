# SPDX-License-Identifier: AGPL-3.0-or-later
"""Runs that are not the locked one: evidence only, on a local branch, and never pushed."""

import pytest

from conftest import git
from open_evaluation import OpenEvalError, window_counts
from open_evaluation.score_sources import ScoreError
from score_repo import (
    BRANCH,
    HISTORY,
    SCORE_TAG,
    UNREADABLE,
    WINDOW,
    ScorePlace,
    read_the_unreadable,
)

FIRST, SECOND = (f"{BRANCH}-deviation-{number}" for number in (1, 2))


def change_method(place: ScorePlace) -> None:
    """Stand on a commit whose method is not the locked one."""
    (place.repo / "METHOD.md").write_text("Another method.\n")
    git(place.repo, "commit", "-qam", "Change the method")


def test_two_reruns_are_numbered_and_stay_on_this_machine(scored_place: ScorePlace) -> None:
    refs, main = scored_place.remote(), scored_place.remote()["refs/heads/main"]
    first = scored_place.score(deviation="To see it again.")
    second = scored_place.score(deviation="Once more.")
    assert scored_place.remote() == refs
    assert (first.branch, second.branch) == (FIRST, SECOND)
    for number, (scored, name) in enumerate(((first, FIRST), (second, SECOND)), start=1):
        assert scored.record is None
        assert git(scored_place.repo, "rev-parse", name).strip() == scored.commit
        assert git(scored_place.repo, "rev-parse", f"{name}^").strip() == main
        changed = git(scored_place.repo, "diff", "--name-only", main, name).split()
        assert all(one.startswith(f"cycles/01/deviation-{number}/") for one in changed)
        assert "score.json" not in " ".join(changed)
        assert scored_place.runs()[2 + number].deviation_number == number
    text = scored_place.report(first.commit, folder="cycles/01/deviation-1")
    assert "To see it again" in text
    assert "The locked result of this cycle exists, and it stands." in text
    assert "It is a rerun." in text
    # The same numbers as the result, under another name.
    rows = scored_place.report(first.commit, "rows.csv", "cycles/01/deviation-1")
    assert rows.replace("deviation 1,", "locked,") == scored_place.report(BRANCH, "rows.csv")


def test_a_deviation_before_any_result_names_what_differs(scoring: ScorePlace) -> None:
    scoring.fail_locked()
    change_method(scoring)
    refs = scoring.remote()
    scored = scoring.score(deviation="The method had a fault.")
    text = scoring.report(scored.commit, folder="cycles/01/deviation-1")
    assert "No locked result of this cycle exists." in text
    assert "METHOD.md: the sha256 is" in text
    head = git(scoring.repo, "rev-parse", "HEAD").strip()
    assert f"The commit that ran is {head}" in text
    assert "package" not in text.split("What differs from the lock")[1].split("##")[0]
    assert scoring.remote() == refs
    # The locked run stays possible, and its report names the deviation.
    scoring.to_tag()
    result = scoring.score()
    assert "a deviation run. Reason: The method had a fault" in scoring.report(result.commit)


@pytest.mark.parametrize("where", ["main", "origin", "repo", "log"])
def test_a_deviation_takes_a_number_that_nobody_used(where: str, scored_place: ScorePlace) -> None:
    if where == "main":
        scored_place.merge({"cycles/01/deviation-4/report.md": "Another one.\n"}, pull=False)
    elif where == "log":
        scored_place.score(deviation="Why.")
        git(scored_place.repo, "update-ref", "-d", FIRST)
    else:
        git(getattr(scored_place, where), "update-ref", f"{BRANCH}-deviation-4", "main")
    scored = scored_place.score(deviation="Why.")
    assert scored.branch == f"{BRANCH}-deviation-{2 if where == 'log' else 5}"


def test_a_deviation_can_read_another_export_and_says_so(scored_place: ScorePlace) -> None:
    scored_place.write_export((*HISTORY, *WINDOW))
    scored = scored_place.score(deviation="A corrected export.")
    text = scored_place.report(scored.commit, folder="cycles/01/deviation-1")
    assert "The export is another one than that of the cycle's result" in text
    assert "It is a rerun." not in text


def refuse_and_look(place: ScorePlace, *rows: object) -> None:
    """The locked code cannot read this export, and then looks at a good one, its first run."""
    place.write_export(*rows)
    with pytest.raises(OpenEvalError):
        place.score(submitter_check=None)
    place.write_export()
    place.score(submitter_check=None)


def test_a_deviation_names_an_export_whose_counts_alone_are_not_the_first_runs(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    scoring.score()
    scoring.write_export(format=2)
    monkeypatch.setattr(window_counts, "FORMAT", 2)
    change_method(scoring)
    scored = scoring.score(deviation="The method had a fault.")
    text = scoring.report(scored.commit, folder="cycles/01/deviation-1")
    assert "The export is another one than that of the cycle's first run" in text
    assert "The withheld matches or the counts differ" in text


def test_a_look_at_the_submitters_makes_no_deviation(scoring: ScorePlace) -> None:
    scoring.fail_locked()
    change_method(scoring)
    before = scoring.state()
    scoring.score(deviation="Why.", submitter_check=None)
    assert scoring.state()["refs"] == before["refs"]
    run = list(scoring.runs().values())[-1]
    assert (run.kind, run.deviation_number, run.reason) == ("submitters", None, "Why.")


def test_a_deviation_on_another_export_does_not_change_the_first_one(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    refuse_and_look(scoring, UNREADABLE)
    scoring.write_export(UNREADABLE)
    change_method(scoring)
    with monkeypatch.context() as patch:
        read_the_unreadable(patch)
        with pytest.raises(ScoreError, match="run 2 of the locked code read another export"):
            scoring.score(deviation="Another export.")
    scoring.to_tag()
    before = scoring.state()
    with pytest.raises(ScoreError, match="run 2 of this cycle read another export"):
        scoring.score()
    assert scoring.state() == before
    scoring.write_export()
    scoring.score()
    assert scoring.public_record().matches_sha256 == scoring.runs()[2].matches_sha256


def test_a_reason_cannot_change_the_report(scored_place: ScorePlace) -> None:
    reason = (
        "One.\n# Heading\n| a | b |\n[link](https://example.org) ![x](y.svg) `code` **bold** "
        "<b>html</b>\r\n- item"
    )
    text = scored_place.report(
        scored_place.score(deviation=reason).commit, folder="cycles/01/deviation-1"
    )
    [line] = [one for one in text.splitlines() if one.startswith("The reason given for this run:")]
    assert "Heading" in line and "item" in line
    for raw in ("[link]", "https://example", "![x]", "`code`", "**bold**", "<b>"):
        assert raw not in line
    # The next report lists the reason among the other runs, as harmless.
    text = scored_place.report(
        scored_place.score(deviation="Again.").commit, folder="cycles/01/deviation-2"
    )
    assert not [one for one in text.splitlines() if one.startswith(("# Heading", "| a |"))]


@pytest.mark.parametrize("reason", ["half \ud800", "a NUL \0"])
def test_a_reason_that_no_file_can_hold_is_refused(reason: str, scored_place: ScorePlace) -> None:
    before = scored_place.state()
    with pytest.raises(ScoreError, match="reason"):
        scored_place.score(deviation=reason)
    assert scored_place.state() == before


def test_a_failed_deviation_does_not_stop_the_next_one(
    scored_place: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: object, **options: object) -> None:
        raise ScoreError("it failed")

    with monkeypatch.context() as patch, pytest.raises(ScoreError, match="it failed"):
        patch.setattr("open_evaluation.score.build_table", fail)
        scored_place.score(deviation="Why.")
    assert scored_place.score(deviation="Why.").branch == SECOND
    assert SCORE_TAG in scored_place.remote()
