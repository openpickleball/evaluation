# SPDX-License-Identifier: AGPL-3.0-or-later
"""Git can be told to show another object for a commit. Nothing here may believe it."""

from dataclasses import replace

import pytest

from conftest import git
from open_evaluation.release import read_release
from score_repo import MAIN, ScorePlace, published
from test_releases import release_text
from test_score_candidate import built, engine, engine_template, wheel_of

__all__ = ["built", "engine", "engine_template"]  # fixtures


@pytest.mark.usefixtures("built")
def test_a_replaced_commit_of_main_does_not_hide_its_release(engine: ScorePlace) -> None:
    release = read_release(engine.repo / "release.json")
    newer = replace(release, engine_version="1.2.0", wheel_sha256="9" * 64)
    old = engine.remote()[MAIN]
    engine.merge({"release.json": release_text(newer)}, pull=False)
    git(engine.repo, "fetch", "-q", "origin", "main")
    git(engine.repo, "replace", engine.remote()[MAIN], old)
    wheel = wheel_of(engine)
    engine.score(candidate_wheel=wheel, index=published(wheel))
    assert engine.public_record().outcome == "superseded"
