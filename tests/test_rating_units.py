# SPDX-License-Identifier: AGPL-3.0-or-later
"""The numbers in rating points are in the units of the settings that run.

v2 is v1 in other rating units, so what a report says has to be the same under both.
"""

from collections import Counter
from collections.abc import Mapping
from dataclasses import replace

import pytest
from open_engine import Config, Match

from open_evaluation.checked import by_id
from open_evaluation.engine_run import Prediction
from open_evaluation.predict import predict
from open_evaluation.segment_groups import BANDS, band_of, ratings_before
from open_evaluation.stability import SETTLE_LAST, SETTLE_MIN_MATCHES, settling_of
from open_evaluation.standin import generate
from report_data import result_of
from score_data import cycle_of, records_of
from test_cycle_report import part, report

V1, V2 = Config.published("v1"), Config.published("v2")
FACTOR = 2.28
# What the first evaluation and the drafts of the method used under v1.
V1_EDGES = (3.0, 3.5, 4.0, 4.5)
V1_SETTLED = 0.25


@pytest.fixture(scope="module")
def ledger() -> list[Match]:
    return [record.match for record in generate(1)]


@pytest.fixture(scope="module")
def predicted(ledger: list[Match]) -> dict[str, Mapping[str, Prediction]]:
    return {name: by_id(predict(ledger, cfg)) for name, cfg in (("v1", V1), ("v2", V2))}


def means_before(ledger: list[Match], cfg: Config) -> dict[str, float]:
    """The mean rating of the four players before each match."""
    return ratings_before(replace(cycle_of(()), records=tuple(records_of(ledger)), cfg=cfg))


def test_each_rating_band_holds_the_matches_it_held_under_v1(
    ledger: list[Match], predicted: dict[str, Mapping[str, Prediction]]
) -> None:
    under_v1, under_v2 = (means_before(ledger, cfg) for cfg in (V1, V2))
    rated = predicted["v2"]
    old = Counter(BANDS[sum(edge <= under_v1[name] for edge in V1_EDGES)] for name in rated)
    assert Counter(band_of(under_v2[name]) for name in rated) == old


@pytest.mark.parametrize(("off", "settled"), [(0.99, 1), (1.01, 11)])
def test_a_rating_settles_at_the_distance_it_had_under_v1(off: float, settled: int) -> None:
    """The first ten ratings are this share of the old distance from the later level."""
    away = V2.default_rating + off * V1_SETTLED * FACTOR
    path = [away] * 10 + [V2.default_rating] * (SETTLE_MIN_MATCHES - 10)
    assert len(path) - SETTLE_LAST > 10
    found = settling_of({str(number): path for number in range(20)})
    assert found is not None and found.matches_to_settle is not None
    assert found.matches_to_settle.median == settled


@pytest.mark.parametrize(("start", "shown"), [(3.0, "3.0"), (3.5, "3.5"), (3.25, "3.25")])
def test_the_report_names_the_start_of_the_settings_that_ran(start: float, shown: str) -> None:
    result = result_of()
    cfg = replace(result.data.cfg, params_version=None, default_rating=start)
    text = part(report(replace(result, data=replace(result.data, cfg=cfg))), "Limitations")
    assert f"Every player starts at {shown}, so the engine predicts worst for new" in text


def test_the_report_says_that_v2_was_fitted_on_one_club() -> None:
    result = result_of()
    assert result.release.parameter_set == "v2"
    text = " ".join(part(report(result), "Limitations").split())
    assert (
        "The settings `v2` are those of `v1` in other rating units. They were fitted on the league "
        "and tournament play of one club, not on matches submitted through OPEN."
    ) in text
