# SPDX-License-Identifier: AGPL-3.0-or-later
"""A score tag that names no commit is refused with a message, and not with a crash."""

import pytest

from conftest import git
from lock_repo import Place
from open_evaluation.releases import ReleasesError, read_score_records
from test_releases import other, refs


@pytest.mark.parametrize("annotated", [False, True])
@pytest.mark.parametrize("target", ["HEAD:release.json", "HEAD^{tree}"])
def test_a_score_tag_on_a_file_or_a_folder_is_named(
    target: str, annotated: bool, place: Place
) -> None:
    folder = other(place)
    options = ["-a", "-m", "Score"] if annotated else []
    git(folder, "tag", *options, "cycle-02-score", target)
    git(folder, "push", "-q", "origin", "cycle-02-score")
    with pytest.raises(ReleasesError, match="cycle-02-score.*commit"):
        read_score_records(place.repo, refs(place))
