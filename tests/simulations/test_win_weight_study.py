# SPDX-License-Identifier: AGPL-3.0-or-later
"""The design of the study as the plan fixes it, and its parts on small cases."""

import math
import re
from dataclasses import replace
from pathlib import Path

import pytest
from open_engine import MatchType

from open_evaluation.simulations import win_weight_study as study
from open_evaluation.simulations.bridges import Extra, PoolEngine
from open_evaluation.simulations.pool_leagues import (
    SEASON,
    LinkWorld,
    Meeting,
    Place,
    PoolLeague,
    Season,
    ThrowWorld,
    Way,
)
from open_evaluation.simulations.rating import V1
from open_evaluation.simulations.study import Verdict
from open_evaluation.simulations.win_weight_study import (
    BRIDGES,
    PRESENT,
    WIN_WEIGHT,
    Linking,
    Prediction,
    Setting,
    Sizes,
    Tuned,
    accuracy,
    comparisons_in,
    contrast_rows,
    fit,
    link_up,
    measures_of,
    rate,
    slope_sums,
)

SHORT = Season(nights=9, event=5, thrown=2)


# The design


def test_the_seed_and_the_sizes_are_those_of_the_plan() -> None:
    # The seed is spelled backwards, so that no test holds it.
    assert str(study.SEED)[::-1] == "82216202"
    assert study.SIZES == Sizes(tuning=100, test=400, season=SEASON)
    assert study.NAME == "win-weight-and-bridges"
    assert study.BASE is V1
    with pytest.raises(ValueError):
        Sizes(tuning=0, test=2)
    with pytest.raises(ValueError):
        Sizes(tuning=1, test=1)


def test_no_test_names_the_seed_of_the_study() -> None:
    files = list(Path(__file__).parents[1].rglob("*.py"))
    assert Path(__file__) in files and {path.parent.name for path in files} >= {
        "tests",
        "simulations",
    }
    seed = str(study.SEED)
    # An underscore changes nothing in a number.
    assert not [path.name for path in files if seed in path.read_text().replace("_", "")]


def test_the_worlds_of_part_1() -> None:
    assert WIN_WEIGHT.worlds == (
        ThrowWorld("as league"),
        ThrowWorld("average thrower", thrower=3.8),
        ThrowWorld("changing skill", step_sd=0.05),
        ThrowWorld("less noise", form_sd=0.3),
        ThrowWorld("more noise", form_sd=1.2),
        ThrowWorld("wider skills", skill_sd=0.8),
        ThrowWorld("coasting", coasting=True),
        ThrowWorld("closing skill", closing_sd=0.5),
    )
    plain = ThrowWorld("x")
    assert (plain.thrower, plain.step_sd, plain.form_sd, plain.skill_sd) == (4.4, 0.0, 0.6, 0.5)


def test_the_worlds_of_part_2() -> None:
    assert BRIDGES.worlds == (
        LinkWorld("three a night"),
        LinkWorld("one a night", cross=1),
        LinkWorld("six a night", cross=6),
        LinkWorld("no real gap", group_mean=3.8),
        LinkWorld("noisier links", across_sd=1.2),
        LinkWorld("same travellers", travellers=True),
        LinkWorld("larger group", group=20),
        LinkWorld("changing skill", step_sd=0.05),
        LinkWorld("loose pool", meeting=Meeting.NEVER),
        LinkWorld("fed wins", meeting=Meeting.FED),
    )
    plain = LinkWorld("x")
    assert (plain.cross, plain.group, plain.group_mean, plain.across_sd) == (3, 12, 3.2, 0.6)
    assert plain.meeting is Meeting.LINKED


def test_the_settings_of_part_1_change_win_weight_or_k_and_nothing_else() -> None:
    cfg = V1.cfg
    expected = {PRESENT: cfg}
    for value in (0.05, 0.10, 0.20, 0.30, 0.50, 1.00):
        expected[f"win_weight {value:.2f}"] = replace(cfg, win_weight=value)
    for factor in (0.8, 1.2):
        expected[f"K x{factor}"] = replace(cfg, k_min=cfg.k_min * factor, k_max=cfg.k_max * factor)
    assert {own.name: own.cfg for own in WIN_WEIGHT.settings} == expected
    assert list(expected) == [own.name for own in WIN_WEIGHT.settings]
    assert {own.extra for own in WIN_WEIGHT.settings} == {Extra.NONE}
    assert [own.name for own in WIN_WEIGHT.settings if own.exception] == [
        "win_weight 0.20",
        "win_weight 0.30",
        "win_weight 0.50",
        "win_weight 1.00",
    ]


def test_the_settings_of_part_2_change_the_weight_of_some_matches_and_nothing_else() -> None:
    found = []
    for own in BRIDGES.settings:
        weights = own.cfg.match_weights
        found.append((own.name, own.extra, weights[MatchType.TOURNAMENT]))
        assert weights[MatchType.LEAGUE] == 0.9
        assert replace(own.cfg, match_weights=V1.cfg.match_weights) == V1.cfg
        assert own.exception == (own.name != PRESENT)
    assert found == [
        (PRESENT, Extra.NONE, 1.0),
        ("cross-pool matches as tournament", Extra.TRUE, 1.0),
        ("bridges x1.5", Extra.RULE, pytest.approx(1.35)),
        ("bridges x2", Extra.RULE, 1.8),
        ("bridges x3", Extra.RULE, pytest.approx(2.7)),
        ("elsewhere x1.5", Extra.CONTROL, pytest.approx(1.35)),
        ("elsewhere x2", Extra.CONTROL, 1.8),
        ("elsewhere x3", Extra.CONTROL, pytest.approx(2.7)),
        ("true cross-pool x2", Extra.TRUE, 1.8),
        ("true cross-pool x3", Extra.TRUE, pytest.approx(2.7)),
    ]


def test_the_contrasts() -> None:
    names = [own.name for own in WIN_WEIGHT.settings]
    assert WIN_WEIGHT.contrasts == tuple((name, PRESENT) for name in names[1:])
    names = [own.name for own in BRIDGES.settings]
    assert BRIDGES.contrasts == (
        *((name, PRESENT) for name in names[1:]),
        ("bridges x1.5", "elsewhere x1.5"),
        ("bridges x2", "elsewhere x2"),
        ("bridges x3", "elsewhere x3"),
    )


HONEST_BARS = {
    "Brier score, own a": 0.001,
    "Brier score, present a": 0.001,
    "log loss, own a": 0.002,
    "log loss, present a": 0.002,
    "rating error, own stretch": 0.01,
    "rating error, present stretch": 0.01,
    "rank correlation": 0.01,
}
THROW_BARS = {
    f"{way}: {name}": bar
    for way in ("lose 0-11", "lose 9-11", "win only 11-9")
    for name, bar in (
        ("drop per thrown match, own stretch", 0.005),
        ("drop per thrown match, present stretch", 0.005),
        ("mean gap afterwards, own stretch", 0.05),
        ("mean gap afterwards, present stretch", 0.05),
    )
}
LINKED_BARS = {
    "gap error between the pools": 0.03,
    "Brier score across the pools, own a": 0.001,
    "Brier score across the pools, present a": 0.001,
    "Brier score inside the pools, own a": 0.001,
    "Brier score inside the pools, present a": 0.001,
    "rating error in the main pool": 0.01,
    "rating error in the group": 0.01,
    "rank correlation in the main pool": 0.01,
    "rank correlation in the group": 0.01,
}


def test_the_measures_of_every_world_and_their_bars() -> None:
    def bars(world: ThrowWorld | LinkWorld) -> dict[str, float]:
        return {measure.name: measure.bar for measure in measures_of(world)}

    for world in WIN_WEIGHT.worlds:
        honest = dict(HONEST_BARS)
        if world.name == "closing skill":
            honest = dict(list(HONEST_BARS.items())[:4])
        assert bars(world) == honest | THROW_BARS
    for world in BRIDGES.worlds[:8]:
        assert bars(world) == LINKED_BARS
    loose, fed = BRIDGES.worlds[8:]
    assert bars(loose) == {
        "Brier score, own a": 0.001,
        "Brier score, present a": 0.001,
        "rating error, own stretch": 0.01,
        "rank correlation": 0.01,
    }
    assert bars(fed) == {"gain per fed match": 0.005, "mean gain afterwards": 0.05}
    for world in (*WIN_WEIGHT.worlds, *BRIDGES.worlds):
        for measure in measures_of(world):
            assert measure.higher == ("rank correlation" in measure.name)


def test_the_number_of_comparisons() -> None:
    assert comparisons_in([WIN_WEIGHT]) == 1192
    assert comparisons_in([BRIDGES]) == 936
    assert comparisons_in(study.PARTS) == 2128


# The verdicts

AS_LEAGUE = WIN_WEIGHT.worlds[0]


def judged(values: dict[str, tuple[float, ...]], compared: int = 2128) -> dict[str, Verdict]:
    """The verdicts of win_weight 0.05, which scores below the present setting by these values."""
    names = [measure.name for measure in measures_of(AS_LEAGUE)]
    count = len(next(iter(values.values())))
    leagues = []
    for league in range(count):
        present = dict.fromkeys(names, 0.5)
        other = {name: 0.5 - values.get(name, (0.0,) * count)[league] for name in names}
        leagues.append([present, other, *[present] * 7])
    rows = contrast_rows(WIN_WEIGHT, AS_LEAGUE, leagues, compared)
    assert len(rows) == 8 * 19
    return {row.measure: row for row in rows if row.setting == "win_weight 0.05"}


def test_the_verdict_comes_from_the_corrected_interval() -> None:
    # The mean is 0.002, and the standard error 0.0008: 2.5 of them.
    spread = 0.0008 * math.sqrt(100)
    values = tuple(0.002 + spread * (1 if at % 2 else -1) for at in range(100))
    row = judged({"Brier score, own a": values})["Brier score, own a"]
    assert row.interval.low > 0 > row.corrected.low
    assert row.verdict is Verdict.NOT_SETTLED
    row = judged({"Brier score, own a": values}, compared=1)["Brier score, own a"]
    assert row.verdict is Verdict.BETTER


@pytest.mark.parametrize(("name", "bar"), [*HONEST_BARS.items(), *THROW_BARS.items()])
def test_each_measure_has_its_own_bar_and_direction(name: str, bar: float) -> None:
    sign = -1 if name == "rank correlation" else 1

    def found(size: float) -> Verdict:
        values = tuple(sign * size + (1e-9 if at % 2 else -1e-9) for at in range(4))
        return judged({name: values})[name].verdict

    assert found(1.1 * bar) is Verdict.BETTER
    assert found(-1.1 * bar) is Verdict.WORSE
    assert found(0.9 * bar) is found(-0.9 * bar) is Verdict.NO_MATERIAL_DIFFERENCE


def test_a_difference_is_the_score_of_the_reference_minus_that_of_the_setting() -> None:
    names = [measure.name for measure in measures_of(BRIDGES.worlds[0])]
    leagues = [
        [{name: 0.1 * at + 0.001 * league * at for name in names} for at in range(10)]
        for league in range(3)
    ]
    rows = {
        (row.setting, row.against, row.measure): row
        for row in contrast_rows(BRIDGES, BRIDGES.worlds[0], leagues, 936)
    }
    assert len(rows) == 12 * 9
    order = [own.name for own in BRIDGES.settings]
    for (setting, against, measure), row in rows.items():
        higher = "rank" in measure
        expected = 0.101 * (order.index(against) - order.index(setting)) * (-1 if higher else 1)
        assert row.interval.estimate == pytest.approx(expected)
        assert row.corrected.estimate == pytest.approx(expected)
        assert row.leagues == 3 and row.world == "three a night"


# The parts


def test_a_factor_of_1_gives_exactly_the_present_ratings() -> None:
    for world in (LinkWorld("a"), LinkWorld("b", meeting=Meeting.NEVER)):
        league = world.play(3, 0, SHORT)
        present = rate(league, BRIDGES.settings[0])
        for extra in (Extra.RULE, Extra.CONTROL, Extra.TRUE):
            same = study.weighted("x1", extra, 1.0)
            assert same.cfg.match_weights[MatchType.TOURNAMENT] == 0.9
            assert rate(league, same) == present
    league = LinkWorld("a").play(3, 0, SHORT)
    present = rate(league, BRIDGES.settings[0])
    twice = rate(league, study.weighted("x2", Extra.TRUE, 2.0))
    apart = SHORT.event - 1
    assert twice.ratings[:apart] == present.ratings[:apart]
    assert twice.ratings[apart] != present.ratings[apart]


def test_only_settled_matches_are_predicted_and_exhibitions_change_nothing() -> None:
    league = LinkWorld("a").play(3, 0, SHORT)
    found = rate(league, BRIDGES.settings[0])
    # Everybody has 3 matches a night, or 2 when they sat out once, so nobody is settled at first.
    assert min(own.night for own in found.predictions) == 2
    bare = replace(league, games=tuple(g for g in league.games if g.sequence is not None))
    assert rate(bare, BRIDGES.settings[0]).ratings == found.ratings


def test_a_group_is_connected_while_apart_or_later_or_never() -> None:
    small, large = (LinkWorld("x", group=size).play(3, 0, SHORT) for size in (12, 20))
    assert link_up(large, SHORT) == Linking(before=1.0, matches=0)
    found = link_up(small, SHORT)
    assert found.before == 0.0 and found.matches is not None and found.matches > 0
    apart = replace(small, games=tuple(g for g in small.games if g.place is not Place.ACROSS))
    assert link_up(apart, SHORT) == Linking(before=0.0, matches=None)


def test_a_night_without_a_match_has_the_ratings_of_the_night_before() -> None:
    league = LinkWorld("a").play(3, 0, SHORT)
    present = BRIDGES.settings[0]
    whole = rate(league, present).ratings
    assert len(whole) == 9
    for empty in (1, 4, 9):
        games = tuple(game for game in league.games if game.night != empty)
        found = rate(replace(league, games=games), present).ratings
        assert len(found) == 9
        before = whole[empty - 2] if empty > 1 else dict.fromkeys(whole[0], 3.5)
        assert found[empty - 1] == before
        assert found[: empty - 1] == whole[: empty - 1]


def test_the_share_of_leagues_in_which_a_rating_was_held_at_the_end_of_the_range(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    floors = (2.0, 2.9, 3.0, 3.1, 3.2, 3.3)
    settings = (
        Setting(PRESENT, V1.cfg),
        *(Setting(f"floor {low}", replace(V1.cfg, min_rating=low)) for low in floors[1:]),
    )
    worlds = (ThrowWorld("as league"), LinkWorld("fed wins", meeting=Meeting.FED))
    parts = tuple(study.Part(world.name, (world,), settings, ()) for world in worlds)
    monkeypatch.setattr(study, "PARTS", parts)
    season = Season(nights=8, event=5, thrown=2)
    results = study.run_win_weight(3, Sizes(tuning=1, test=4, season=season), 1)

    def held(league: PoolLeague, setting: Setting) -> bool:
        live = PoolEngine(setting.cfg)
        return any([bool(live.enter(game).clamped) for game in league.games])

    expected = []
    thrown = []
    for part, world in zip(parts, worlds, strict=True):
        for setting in settings:
            twins = [world.play(3, number, season) for number in (1, 2, 3, 4)]
            if isinstance(world, LinkWorld):
                twins = [world.thrown(twin, season) for twin in twins]
            else:
                lost = [world.thrown(twin, Way.LOSE_BADLY, season) for twin in twins]
                thrown.append(sum(held(league, setting) for league in lost) / 4)
            share = sum(held(league, setting) for league in twins) / 4
            expected.append((part.name, world.name, setting.name, share))
    found = [(row.part, row.world, row.setting, row.share) for row in results.clamped]
    assert found == expected
    shares = [share for *_, share in expected]
    assert min(shares) == 0 and max(shares) == 1 and len(set(shares)) > 2
    # The thrown matches of the first part do not count.
    assert thrown != shares[: len(settings)]


def test_the_fit_picks_the_lowest_pooled_score_and_the_first_of_a_tie() -> None:
    grid = len(study.A_GRID)

    def tuned(*lows: int) -> Tuned:
        sums = tuple(1.0 if at in lows else 2.0 for at in range(grid))
        return Tuned(matches=4, sums=sums, products=3.0, squares=2.0)

    found = fit("p", "w", "s", [tuned(5, 9), tuned(9, 5)])
    assert (found.a, found.a_at_bound) == (study.A_GRID[5], False)
    assert (found.slope, found.b, found.usable) == (1.5, 1.5, True)
    assert fit("p", "w", "s", [tuned(0)]).a_at_bound
    assert fit("p", "w", "s", [tuned(grid - 1)]).a_at_bound
    heavy = replace(tuned(3), sums=tuple(5.0 if at != 3 else 0.0 for at in range(grid)))
    assert fit("p", "w", "s", [tuned(9), heavy]).a == study.A_GRID[3]


@pytest.mark.parametrize(
    ("products", "squares", "usable"),
    [(0.099, 1.0, False), (0.1, 1.0, True), (-3.0, 1.0, False), (1.0, 0.0, False)],
)
def test_an_unusable_slope_leaves_the_ratings_as_they_are(
    products: float, squares: float, usable: bool
) -> None:
    sums = tuple(map(float, range(len(study.A_GRID))))
    found = fit("p", "w", "s", [Tuned(4, sums, products, squares)])
    assert found.usable is usable
    assert found.b == (0.1 if usable else 1.0)


def test_the_slope_is_taken_inside_each_pool() -> None:
    skill = {"a": 1.0, "b": 3.0, "c": 5.0, "d": 6.0}
    ratings = {"a": 2.0, "b": 3.0, "c": 9.0, "d": 9.5}
    # Each pool has a slope of 1/2 around its own mean, however far apart they are.
    products, squares = slope_sums(ratings, skill, (("a", "b"), ("c", "d")))
    assert (products, squares) == (pytest.approx(1.25), pytest.approx(2.5))


def test_the_scores_of_predictions() -> None:
    won = Prediction(1, "x", share=0.5, actual=0.6, log_odds=0.0)
    lost = replace(won, log_odds=math.log(3))
    # With an a of 1 the chances of what happened are 1/2 and 3/4.
    brier, log_loss = accuracy([won, lost], 1.0)
    assert brier == pytest.approx((0.25 + 0.0625) / 2)
    assert log_loss == pytest.approx(-(math.log(0.5) + math.log(0.75)) / 2)
    with pytest.raises(ValueError, match="settled"):
        accuracy([], 1.0)


def test_every_setting_can_go_to_another_process() -> None:
    import pickle

    for part in study.PARTS:
        assert pickle.loads(pickle.dumps(part)) == part


def test_ways_have_their_own_measures() -> None:
    names = [measure.name for measure in study.THROW_MEASURES]
    assert len(names) == len(set(names)) == 12
    assert [measure.way for measure in study.THROW_MEASURES] == [w for w in Way for _ in range(4)]
    assert isinstance(WIN_WEIGHT.settings[0], Setting)
    assert re.search("own", names[0])
