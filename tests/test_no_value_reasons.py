# SPDX-License-Identifier: AGPL-3.0-or-later
"""A number can be missing and not withheld, when a system predicted none of the matches."""

from collections.abc import Iterator

import pytest

from few_matches import Publisher, make_parts, part
from main_data import MANY, main_cycle, turned_in, varied
from score_repo import ScorePlace, copy_scoring

OURS = [varied(n) for n in range(MANY)]


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        make_parts(patch)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("rows")))


def test_a_candidate_without_any_prediction_is_no_reason(publisher: Publisher) -> None:
    data = main_cycle(OURS, turned_in(OURS, 3), [None] * MANY)
    text = part(publisher(data).text, "Favourite-side bias")
    assert (
        "The bias of the engine's defaults is withheld, because beside that of the locked release "
        "it would tell how a few matches ended." in text
    )
    assert "candidate" not in text
