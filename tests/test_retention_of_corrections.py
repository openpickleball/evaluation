# SPDX-License-Identifier: AGPL-3.0-or-later
"""A lock that was recorded wrong and corrected is still the one of its records."""

from datetime import date
from pathlib import Path

import pytest

from conftest import git
from lock_repo import Place, at
from open_evaluation import OpenEvalError
from open_evaluation.retention import read_retention
from relock_repo import WRONG, build_wrong, correct, release_template

__all__ = ["release_template"]  # a fixture


@pytest.mark.parametrize("corrected", [False, True])
@pytest.mark.parametrize("what", ["commit", "method_sha256"])
def test_a_corrected_lock_is_accepted(
    what: str, corrected: bool, release_template: Place, tmp_path: Path, no_flush: None
) -> None:
    place = build_wrong(release_template, tmp_path, {1: WRONG[what]})
    if corrected:
        correct(place)
    git(place.repo, "fetch", "-q", "origin")

    def read() -> set[str]:
        clock = lambda: at(date(2027, 4, 20), hour=12)  # noqa: E731
        found = read_retention(place.records, place.repo, clock=clock)[1]
        return {one.data_version for one in found.kept}

    if what == "commit" and not corrected:
        with pytest.raises(OpenEvalError, match="Is this the right repository"):
            read()
        return
    assert read() == set(place.store.exports())
