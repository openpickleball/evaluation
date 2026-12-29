# SPDX-License-Identifier: AGPL-3.0-or-later
"""The numbers in rating points are in the units of the settings that run.

v2 is v1 in other rating units, so what a report says has to be the same under both.
"""

import random
from collections import Counter
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

import pytest
from open_engine import Config, Match, RatingEngine, ScoringType

from open_evaluation import standin
from open_evaluation.checked import by_id
from open_evaluation.cycle_data import CycleData
from open_evaluation.engine_run import Prediction
from open_evaluation.lopsided_teams import lopsided_of
from open_evaluation.predict import predict
from open_evaluation.rating_gap import read_gap
from open_evaluation.release import read_release
from open_evaluation.segment_groups import BANDS, band_of, player_ratings_before, ratings_before
from open_evaluation.stability import SETTLE_LAST, SETTLE_MIN_MATCHES, SETTLE_WITHIN, settling_of
from open_evaluation.standin import generate
from report_data import result_of
from score_data import cycle_of, records_of
from test_cycle_report import part, report

V1, V2 = Config.published("v1"), Config.published("v2")
FACTOR = 2.28
ROOT = Path(__file__).parents[1]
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
    assert (
        f"Every player starts at the same rating, {shown} in this release, so the engine predicts "
        "worst for new players."
    ) in text


def test_the_report_says_that_v2_was_fitted_on_one_club() -> None:
    result = result_of()
    assert result.release.parameter_set == "v2"
    text = " ".join(part(report(result), "Limitations").split())
    assert (
        "The settings `v2` are those of `v1` in other rating units. They were fitted on the league "
        "and tournament play of one club, not on matches submitted through OPEN."
    ) in text


# What the rest of the evaluation makes of the two sets.


def ratings_of(ledger: list[Match], cfg: Config) -> list[float]:
    """The rating of each player after each match, in order of play."""
    engine, found = RatingEngine(cfg), []
    for match in ledger:
        engine.record(match)
        for player in (*match.team_a, *match.team_b):
            state = engine.players[player].ratings.get(match.rating_format)
            found.append(cfg.default_rating if state is None else state.rating)
    return found


def at_an_end(ratings: list[float], cfg: Config) -> bool:
    return min(ratings) <= cfg.min_rating or max(ratings) >= cfg.max_rating


def largest_difference(one: Mapping[str, Prediction], other: Mapping[str, Prediction]) -> float:
    """Between two predictions of a match, in the expected share or the win probability."""
    return max(
        max(abs(a.expected - b.expected), abs(a.win_probability - b.win_probability))
        for a, b in ((one[name], other[name]) for name in one)
    )


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_v1_and_v2_give_the_same_predictions(seed: int) -> None:
    ledger = [record.match for record in generate(seed)]
    one, other = (by_id(predict(ledger, cfg)) for cfg in (V1, V2))
    assert len(one) > 1000 and one.keys() == other.keys()
    assert largest_difference(one, other) < 1e-12
    old, new = (ratings_of(ledger, cfg) for cfg in (V1, V2))
    assert not at_an_end(old, V1) and not at_an_end(new, V2)
    assert new == pytest.approx([3.0 + FACTOR * (rating - 3.5) for rating in old], abs=1e-12)


def test_they_differ_once_a_rating_reaches_an_end_of_the_scale(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Skills four times as far apart, and rallies that the stronger team wins more often."""
    monkeypatch.setattr(standin, "SKILL_SD", 1.8)
    monkeypatch.setattr(standin, "SKILL_RANGE", (-9.0, 16.0))
    monkeypatch.setattr(standin, "RALLY_SLOPE", 0.8)
    wide = [record.match for record in generate(1)]
    assert at_an_end(ratings_of(wide, V2), V2)
    one, other = (by_id(predict(wide, cfg)) for cfg in (V1, V2))
    assert one.keys() == other.keys()
    assert 0.01 < largest_difference(one, other) < 0.2


def cycle_with(
    ledger: list[Match], cfg: Config, predictions: Mapping[str, Prediction]
) -> CycleData:
    """A cycle that scores every match that was predicted, with the same on every side."""
    return replace(
        cycle_of(()),
        records=tuple(records_of(ledger)),
        cfg=cfg,
        scored=tuple(match for match in ledger if match.match_id in predictions),
        locked=predictions,
        default=predictions,
        candidate=predictions,
    )


def test_the_bins_of_lopsided_teams_hold_the_same_matches(
    ledger: list[Match], predicted: dict[str, Mapping[str, Prediction]]
) -> None:
    old, new = (
        lopsided_of(cycle_with(ledger, cfg, predicted[name]))
        for name, cfg in (("v1", V1), ("v2", V2))
    )
    assert sum(len(one.matches) > 0 for one in old.bins) > 1
    assert (new.equal, [one.lopsided for one in new.bins]) == (
        old.equal,
        [one.lopsided for one in old.bins],
    )


def test_the_share_at_a_gap_of_one_point_does_not_depend_on_the_units(
    ledger: list[Match], predicted: dict[str, Mapping[str, Prediction]]
) -> None:
    """The gap is one of the players' own estimates, so the units of the ratings cancel."""
    before = {
        name: player_ratings_before(cycle_with(ledger, cfg, predicted[name]))
        for name, cfg in (("v1", V1), ("v2", V2))
    }
    rng = random.Random(1)
    last = {
        player: rating
        for match in ledger
        for player, rating in zip(
            match.team_a + match.team_b, before["v1"][match.match_id], strict=True
        )
    }
    estimates = {player: rating + rng.gauss(0, 0.2) for player, rating in sorted(last.items())}
    old, new = (
        read_gap(ledger, cfg, estimates, before[name]) for name, cfg in (("v1", V1), ("v2", V2))
    )
    assert old.main is not None and new.main is not None and old.usable == new.usable > 0
    assert (new.main.estimate, new.main.low, new.main.high) == pytest.approx(
        (old.main.estimate, old.main.low, old.main.high), abs=1e-9
    )
    assert new.check == old.check


def test_the_current_release_has_the_units_that_these_numbers_are_in() -> None:
    """When this fails, the numbers in rating points are in the units of an older release.

    They are the bands in segment_groups.py and SETTLE_WITHIN in stability.py, and sections 10 and
    11 of METHOD.md repeat them. METHOD.md also names the start.
    """
    cfg = Config.published(read_release(ROOT / "release.json").parameter_set)
    assert cfg.default_rating == V2.default_rating == 3.0
    assert cfg.scale_by_scoring == V2.scale_by_scoring == dict.fromkeys(ScoringType, FACTOR)
    assert set(V1.scale_by_scoring.values()) == {1.0}
    assert f"{V1_SETTLED * FACTOR:.2f}" == f"{SETTLE_WITHIN:.2f}"
    assert BANDS[2].startswith(f"{cfg.default_rating} to ")  # the start is on an edge
