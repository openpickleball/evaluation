# SPDX-License-Identifier: AGPL-3.0-or-later
import csv
import pickle
import statistics
from collections import Counter
from dataclasses import fields, replace
from datetime import date
from pathlib import Path

import pytest
from open_engine import Config, MatchType, RatingEngine, RejectionReason

from open_evaluation.simulations import study_command
from open_evaluation.simulations.gaming import GamingSizes
from open_evaluation.simulations.league import seeded
from open_evaluation.simulations.noisy_league import (
    EVERYONE,
    INSIDE,
    LEAGUE_FORM_SD,
    OUTSIDERS,
    SELF_REPORTED_SHARE,
)
from open_evaluation.simulations.self_reported import (
    PARTS,
    SEED,
    SETTINGS,
    SIZES,
    cost_side,
    entry_noise,
    noise_ratio,
)
from open_evaluation.simulations.study import (
    A_GRID,
    ALPHA,
    BASES,
    FIRST_NIGHTS,
    MATERIAL,
    PLAYED,
    SimulatedLeague,
    StudySizes,
    World,
    comparisons_in,
)

ROOT = Path(__file__).parents[2]
WEIGHTS, REPEATS = PARTS
PRESENT = {
    MatchType.TOURNAMENT: 1.0,
    MatchType.LEAGUE: 0.9,
    MatchType.REC_VERIFIED: 0.75,
    MatchType.SELF_REPORTED: 0.4,
}


def named(part_world: str) -> World:
    return next(world for part in PARTS for world in part.worlds if world.name == part_world)


def test_the_seed_is_the_date_of_the_plan() -> None:
    assert date(2026, 12, 26).strftime("%Y%m%d") == str(SEED)


def test_no_test_of_a_simulation_holds_the_seed() -> None:
    # The seed is a date, which other tests can hold as one.
    texts = [str(SEED), f"{SEED:_}"]
    for path in Path(__file__).parent.rglob("*.py"):
        assert not any(text in path.read_text(encoding="utf-8") for text in texts), path


def test_the_sizes_are_those_of_the_plan() -> None:
    assert SIZES.study == StudySizes(tuning=50, test=200, nights=26)
    assert (SIZES.cost_replicates, SIZES.cost) == (20, GamingSizes())


def test_the_command_has_the_seed_and_the_sizes_of_the_study() -> None:
    assert (study_command.SEED, study_command.SIZES) == (SEED, SIZES)


def test_the_rule_is_that_of_the_plan() -> None:
    assert (ALPHA, MATERIAL, FIRST_NIGHTS) == (0.05, 0.001, 8)
    assert (LEAGUE_FORM_SD, SELF_REPORTED_SHARE) == (0.6, 0.75)
    assert (min(A_GRID), max(A_GRID)) == (0.05, 3.0)
    assert [base.name for base in BASES] == ["v1", "Config()"]
    assert BASES[0].cfg == Config.published("v1")
    assert BASES[1].cfg == Config()


def test_there_are_2544_comparisons() -> None:
    assert comparisons_in(PARTS[:1]) == 672
    assert comparisons_in(PARTS[1:]) == 1872
    assert comparisons_in(PARTS) == 2544


def weights(**changed: float) -> dict[str, object]:
    return {"match_weights": PRESENT | {MatchType(name): w for name, w in changed.items()}}


def scaled(factor: float) -> dict[str, object]:
    return {
        "match_weights": {
            name: pytest.approx(weight * factor, rel=1e-15) for name, weight in PRESENT.items()
        }
    }


def limit(factor: float, most: int, days: int) -> dict[str, object]:
    return {
        "self_reported_repeat_factor": factor,
        "self_reported_max_repeats": most,
        "self_reported_repeat_window_days": days,
    }


NONE = 1_000_000
OFF = limit(1, NONE, 90)
WEIGHT_SETTINGS = {
    "present": {},
    "weight 0.10": weights(self_reported=0.1),
    "weight 0.20": weights(self_reported=0.2),
    "weight 0.30": weights(self_reported=0.3),
    "weight 0.50": weights(self_reported=0.5),
    "weight 0.60": weights(self_reported=0.6),
    "weight 0.75": weights(self_reported=0.75),
    "weight 0.90": weights(self_reported=0.9),
    "weight 1.00": weights(self_reported=1.0),
    "all weights as at 0.20": scaled(5 / 7),
    "all weights as at 0.60": scaled(9 / 7),
    "all weights as at 0.90": scaled(12 / 7),
    "limit off": OFF,
}
REPEAT_SETTINGS = {
    "present": {},
    "factor 1": limit(1, 4, 90),
    "factor 1, at most 8": limit(1, 8, 90),
    "factor 0.75, no maximum": limit(0.75, NONE, 90),
    "factor 0.5, no maximum": limit(0.5, NONE, 90),
    "at most 2": limit(0.5, 2, 90),
    "window 30 days": limit(0.5, 4, 30),
    "limit off": OFF,
    "limit off, weight 0.10": OFF | weights(self_reported=0.1),
    "limit off, weight 0.20": OFF | weights(self_reported=0.2),
    "limit off, weight 0.60": OFF | weights(self_reported=0.6),
    "limit off, weight 0.90": OFF | weights(self_reported=0.9),
    "weight 0.20": weights(self_reported=0.2),
    "weight 0.90": weights(self_reported=0.9),
}


@pytest.mark.parametrize("base", BASES, ids=lambda base: base.name)
@pytest.mark.parametrize(
    ("part", "expected"), [(WEIGHTS, WEIGHT_SETTINGS), (REPEATS, REPEAT_SETTINGS)]
)
def test_each_setting_changes_only_the_fields_that_it_names(
    base: object, part: object, expected: dict[str, dict[str, object]]
) -> None:
    assert [setting.name for setting in part.settings] == list(expected)
    for setting in part.settings:
        cfg = setting.change(base.cfg)
        for field in fields(Config):
            if not field.init:
                continue
            value = expected[setting.name].get(field.name, getattr(base.cfg, field.name))
            assert (
                dict(cfg.match_weights) == value
                if field.name == "match_weights"
                else (getattr(cfg, field.name) == value)
            ), (setting.name, field.name)


def test_a_control_has_the_mean_weight_of_the_setting_that_it_is_named_after() -> None:
    def mean(name: str) -> float:
        cfg = SETTINGS[name].change(Config())
        found = cfg.match_weights
        return 0.75 * found[MatchType.SELF_REPORTED] + 0.25 * found[MatchType.LEAGUE]

    for weight in ("0.20", "0.60", "0.90"):
        assert mean(f"all weights as at {weight}") == pytest.approx(mean(f"weight {weight}"))


def test_there_are_23_different_settings() -> None:
    assert len(SETTINGS) == 23
    for base in BASES:
        changed = {
            setting.change(base.cfg).parameter_fingerprint() for setting in SETTINGS.values()
        }
        assert len(changed) == 23
        for setting in (*WEIGHTS.settings, *REPEATS.settings):
            assert SETTINGS[setting.name].change(base.cfg) == setting.change(base.cfg)


def assumption(world: World) -> dict[str, float]:
    """The fields of the world's assumption that are not at their defaults."""
    found = world.play.keywords["assumption"]
    default = type(found)("")
    return {
        field.name: getattr(found, field.name)
        for field in fields(found)
        if field.name != "name" and getattr(found, field.name) != getattr(default, field.name)
    }


def test_the_worlds_of_the_weights() -> None:
    expected = {
        "as league": {},
        "noise x1.5": {"self_reported_sd": 0.9},
        "noise x2": {"self_reported_sd": 1.2},
        "noise x3": {"self_reported_sd": 1.8},
        "wrong scores": {"wrong_share": 0.1},
        "one-sided": {"winners_only": 8},
        "fabricated": {"fabricators": 4},
    }
    assert {world.name: assumption(world) for world in WEIGHTS.worlds} == {
        f"{name}: {skill} skill": fields | step
        for name, fields in expected.items()
        for skill, step in (("fixed", {}), ("changing", {"step_sd": 0.05}))
    }
    for world in WEIGHTS.worlds:
        assert world.places == (PLAYED,)
        population = world.play.keywords["population"]
        assert (population.pool, population.group, population.exhibitions) == (32, 0, 0)


def test_the_worlds_of_the_repeat_limit() -> None:
    populations = {
        "foursome": 4,
        "foursome, no outside play": 4,
        "fixed pairs": 8,
        "eight rotating": 8,
        "mixed pool": 0,
    }
    expected = {
        "steady": {},
        "changing skill": {"step_sd": 0.05},
        "noisier": {"self_reported_sd": 1.2},
        "lasting edge": {"edge_sd": 0.3},
    }
    assert {world.name: assumption(world) for world in REPEATS.worlds} == {
        f"{population}: {name}": fields
        for population in populations
        for name, fields in expected.items()
    }
    for world in REPEATS.worlds:
        name = world.name.split(":")[0]
        population = world.play.keywords["population"]
        assert population.exhibitions == 12
        assert population.group == populations[name]
        assert population.joins == (name != "foursome, no outside play")
        assert population.paired == (name == "fixed pairs")
        alone = name == "mixed pool"
        assert population.pool == (32 if alone else 24)
        assert world.places == ((EVERYONE,) if alone else (INSIDE, OUTSIDERS))


def test_every_place_of_a_world_has_matches() -> None:
    for part in PARTS:
        for world in part.worlds:
            places = {moment.place for moment in world.play(1, 0, 1).moments} - {None}
            assert places == {PLAYED, *world.places}


def test_each_part_has_its_own_leagues() -> None:
    for part, scenario in (
        (WEIGHTS, "self-reported-weights"),
        (REPEATS, "self-reported-repeats"),
    ):
        first = {tuple(world.play(1, 2, 1).skill.items())[:24] for world in part.worlds}
        assert len(first) == 1
        rng = seeded(1, scenario, 2)
        for _ in range(12):
            rng.getrandbits(64)
        skill = max(2.5, min(5.5, rng.gauss(3.8, 0.5)))
        assert dict(first.pop())["P01"] == skill


def test_a_part_can_go_to_another_process() -> None:
    copied = pickle.loads(pickle.dumps(PARTS))
    for setting, again in zip(WEIGHTS.settings, copied[0].settings, strict=True):
        assert again.name == setting.name
        assert again.change(Config()) == setting.change(Config())
    assert copied[1].worlds[0].play(1, 0, 1) == REPEATS.worlds[0].play(1, 0, 1)


# What the present limit does


def group_results(world: World) -> Counter[bool]:
    """Whether the present limit declined each match of the group among itself."""
    engine = RatingEngine(Config.published("v1"))
    found: Counter[bool] = Counter()
    league = world.play(1, 0, 26)
    group = set(league.group)
    for moment in league.moments:
        if moment.entered is None:
            continue
        result = engine.record(moment.entered)
        if group >= {*moment.team_a, *moment.team_b}:
            found[result.reason is RejectionReason.SELF_REPORTED_REPEAT_LIMIT] += 1
    return found


def test_the_present_limit_declines_69_percent_of_the_matches_of_a_foursome() -> None:
    found = group_results(named("foursome, no outside play: steady"))
    # Of 26 weekly meetings the limit counts four in 90 days, twice.
    assert found == {False: 3 * 8, True: 3 * 18}


def test_the_present_limit_declines_most_matches_of_fixed_pairs_and_none_of_eight() -> None:
    pairs = group_results(named("fixed pairs: steady"))
    assert pairs[True] / pairs.total() == pytest.approx(0.6, abs=0.1)
    assert group_results(named("eight rotating: steady"))[True] == 0


# How noisy the entries are


def test_the_noise_of_the_entries_is_a_mean_square_by_match_type() -> None:
    league = named("fabricated: fixed skill").play(1, 0, 2)
    looks = [entry_noise(league)]
    squares: dict[MatchType, list[float]] = {}
    for moment in league.moments:
        assert moment.entered is not None
        ((score_a, score_b),) = moment.entered.games
        gap = score_a / (score_a + score_b) - moment.true_share
        squares.setdefault(moment.entered.match_type, []).append(gap**2)
    own, others = (
        statistics.fmean(squares[kind]) for kind in (MatchType.SELF_REPORTED, MatchType.LEAGUE)
    )
    assert noise_ratio(looks) == pytest.approx(own / others)
    # The matches of all leagues count the same.
    other = named("fabricated: fixed skill").play(1, 1, 3)
    sums = [a + b for a, b in zip(entry_noise(league), entry_noise(other), strict=True)]
    assert noise_ratio([entry_noise(league), entry_noise(other)]) == pytest.approx(
        (sums[0] / sums[1]) / (sums[2] / sums[3])
    )


def test_a_noise_ratio_needs_matches_of_both_kinds() -> None:
    empty = SimulatedLeague((), {}, ())
    assert noise_ratio([entry_noise(empty)]) is None


# The cost side


def test_the_present_rows_are_those_of_the_published_padding_scenario() -> None:
    published = {}
    with (ROOT / "reports" / "behavior-2026-11" / "padding.csv").open() as file:
        for row in csv.DictReader(file):
            if (row["part"], row["setting"]) == ("collusion", "self_reported"):
                key = (row["config"], int(row["size"]), row["measure"])
                published[key] = (row["median"], row["p10"], row["p90"])
    found = cost_side((SETTINGS["present"],), SIZES.cost_replicates, SIZES.cost, 1)
    assert len(found) == 6
    for row in found:
        assert row.setting == "present"
        key = (row.base, row.fabricated)
        assert f"{row.counted_share:.6f}" == published[*key, "counted_share"][0]
        for name in ("target_gain", "others_change"):
            band = getattr(row, name)
            shown = tuple(f"{value:.6f}" for value in (band.median, band.p10, band.p90))
            assert shown == published[*key, name]


def test_the_cost_side_rates_every_setting_under_both_bases() -> None:
    sizes = replace(
        GamingSizes(), collusion_background=8, collusion_established=1, collusion_sizes=(6,)
    )
    settings = tuple(SETTINGS.values())
    found = cost_side(settings, 2, sizes, 1)
    assert [(row.base, row.setting, row.fabricated) for row in found] == [
        (base.name, name, 6) for base in BASES for name in SETTINGS
    ]
    by_name = {row.setting: row for row in found if row.base == "v1"}
    assert by_name["limit off"].counted_share == 1
    assert by_name["weight 0.90"].target_gain.median > by_name["present"].target_gain.median
    assert cost_side(settings, 2, sizes, 2) == found
