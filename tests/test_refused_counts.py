# SPDX-License-Identifier: AGPL-3.0-or-later
"""Counts that are refused: a hash of withheld matches in any form, and each command's exit code."""

import json

import pytest

from open_evaluation import score
from open_evaluation.cli import main
from open_evaluation.window_counts import UnreadableCountsError, WindowCountsError
from score_repo import ScorePlace

HASH = "a" * 64


def change(place: ScorePlace, *without: str, **changes: object) -> None:
    path = place.data / "window_counts.json"
    fields = json.loads(path.read_text()) | changes
    path.write_text(json.dumps({name: fields[name] for name in fields if name not in without}))


@pytest.mark.parametrize(
    ("without", "changes"),
    [
        (("withheld_window_chains",), {}),
        ((), {"format": 2}),
        ((), {"a_new_field": 1}),
        (("corrected_window_chains", "withheld_window_chains"), {}),
    ],
)
def test_a_hash_is_refused_in_any_form_and_nothing_is_logged(
    without: tuple[str, ...], changes: dict[str, object], scoring: ScorePlace
) -> None:
    change(scoring, *without, withheld_sha256=HASH, **changes)
    before = scoring.runs()
    with pytest.raises(WindowCountsError, match="withheld_sha256 must be null") as refusal:
        scoring.look()
    assert not isinstance(refusal.value, UnreadableCountsError)
    assert scoring.runs() == before


def test_a_null_hash_without_the_chains_is_a_form_that_cannot_be_read(scoring: ScorePlace) -> None:
    change(scoring, "withheld_window_chains")
    with pytest.raises(UnreadableCountsError):
        scoring.look()


@pytest.mark.parametrize("changes", [{"withheld_sha256": HASH}, {"format": 2}])
def test_only_validate_exits_with_1(
    changes: dict[str, object], scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    change(scoring, **changes)
    assert main(["validate", "--data", str(scoring.data)]) == 1

    def run(*args: object, **given: object) -> object:
        return scoring.look()

    monkeypatch.setattr(score, "run_score", run)
    folders = ["--repo", scoring.repo, "--data", scoring.data, "--records", scoring.records]
    assert main(["score", *map(str, folders), "--cycle", "1"]) == 2
