# SPDX-License-Identifier: AGPL-3.0-or-later
"""Every rating setting of the engine shows on the made-up matches, or is listed with its reason.

A setting that no made-up match reaches could change in a release, and the check would call that
a change of a label only. One small move would show only that the matches reach a setting at one
point, and a release can set a limit anywhere. So each number moves to both sides, by a small
step and as far as it can still show. A setting that a later engine adds fails here until it is
on one of the lists.
"""

import json
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, fields, replace
from pathlib import Path

import pytest
from open_engine import Config, ConfigError, Match, RatingEngine

from open_evaluation.dataset import parse_matches
from open_evaluation.label_change import Trace, compare, run_engine
from test_label_comparison import RELEASE, SAME, current, engine, matches

__all__ = ["current", "matches"]  # fixtures

PRESENT = Config.published(RELEASE.parameter_set).to_dict()
MAPPINGS = {name: value for name, value in PRESENT.items() if isinstance(value, Mapping)}
GAMES = "allowed_game_formats"
HUGE = 1e100
LONGEST_WINDOW = 3_652_058  # days, the most that the engine takes


@dataclass(frozen=True)
class Off:
    """A move that cannot show, and why. It is one that the engine refuses, or changes nothing."""

    value: object
    reason: str
    refused: bool = False


@dataclass(frozen=True)
class Walk:
    """The values to which a number moves, the nearest first. The last is the furthest that shows.

    off has the first value past the furthest one, on each side where there is one.
    """

    below: tuple[float, ...]
    above: tuple[float, ...]
    off: tuple[Off, ...] = ()


def refused(value: object, reason: str) -> Off:
    return Off(value, reason, refused=True)


POSITIVE = "it has to be above 0"
NOT_NEGATIVE = "it cannot be below 0"
NEW_PLAYERS = "new_player_rd, which is 0.8, has to be from rd_min to rd_max"
ANY_GAP = tuple(gap / 2 for gap in range(15, 0, -1))
WIDTH = Off(8.0, "no two ratings are further apart than the scale is wide, from 0 to 8")

# The numbers. The entries of a mapping move one by one.
WALKS: dict[str, Walk] = {
    "min_rating": Walk(
        (-0.01, -HUGE),
        (0.01, 3.0),
        (refused(3.01, "default_rating has to be on the scale"),),
    ),
    "max_rating": Walk(
        (7.99, 3.0),
        (8.01, HUGE),
        (refused(2.99, "default_rating has to be on the scale"),),
    ),
    "default_rating": Walk(
        (2.99, 0.0),
        (3.01, 8.0),
        (
            refused(-0.01, "it has to be on the scale"),
            refused(8.01, "it has to be on the scale"),
        ),
    ),
    "scale_by_scoring.side_out": Walk((2.27, 0.01), (2.29, 100.0), (refused(0.0, POSITIVE),)),
    "scale_by_scoring.rally": Walk((2.27, 0.01), (2.29, 100.0), (refused(0.0, POSITIVE),)),
    "win_calibration_by_scoring.side_out": Walk(
        (0.475, 0.001), (0.477, 100.0), (refused(0.0, POSITIVE),)
    ),
    "win_calibration_by_scoring.rally": Walk(
        (0.99, 0.001), (1.01, 100.0), (refused(0.0, POSITIVE),)
    ),
    "k_min": Walk(
        (0.246, 0.0),
        (0.247, 1.23),
        (refused(-0.01, NOT_NEGATIVE), refused(1.24, "it cannot be above k_max")),
    ),
    "k_max": Walk((1.23, 0.247), (1.231, 100.0), (refused(0.24, "it cannot be below k_min"),)),
    "rd_min": Walk(
        (0.099, 0.0001),
        (0.101, 0.42),
        (
            refused(0.0, POSITIVE),
            refused(0.43, "external_seed_rd, which is 0.42, has to be from rd_min to rd_max"),
        ),
    ),
    "rd_max": Walk((), (0.801, 100.0), (refused(0.799, NEW_PLAYERS),)),
    "new_player_rd": Walk(
        (0.799, 0.1), (), (refused(0.099, "rd_min is 0.1"), refused(0.801, "rd_max is 0.8"))
    ),
    "rd_shrink_per_match": Walk((0.079, 0.0), (0.081, 100.0), (refused(-0.01, NOT_NEGATIVE),)),
    "rd_growth_per_day": Walk((0.0119, 0.0), (0.0121, 100.0), (refused(-0.01, NOT_NEGATIVE),)),
    "win_weight": Walk(
        (),
        (0.01, 1.0),
        (refused(-0.01, NOT_NEGATIVE), refused(1.01, "it is a share, so at most 1")),
    ),
    "match_weights.tournament": Walk((0.99, 0.01), (1.01, 100.0), (refused(0.0, POSITIVE),)),
    "match_weights.league": Walk((0.89, 0.01), (0.91, 100.0), (refused(0.0, POSITIVE),)),
    "match_weights.rec_verified": Walk((0.74, 0.01), (0.76, 100.0), (refused(0.0, POSITIVE),)),
    "match_weights.self_reported": Walk((0.39, 0.01), (0.41, 100.0), (refused(0.0, POSITIVE),)),
    "game_length_weights.11": Walk((0.99, 0.01), (1.01, 100.0)),
    "game_length_weights.15": Walk((1.09, 0.01), (1.11, 100.0)),
    "game_length_weights.21": Walk((1.19, 0.01), (1.21, 100.0)),
    "game_count_bonus": Walk((0.119, 0.0), (0.121, 100.0), (refused(-0.01, NOT_NEGATIVE),)),
    "max_information_multiplier": Walk(
        (1.29, 1.0),
        # The longest match, five games to 21, gives 1.2 * (1 + 4 * 0.12) = 1.776.
        (1.31, 1.5, 1.775, 100.0),
        (refused(0.99, "it has to be at least 1"),),
    ),
    "self_reported_repeat_window_days": Walk(
        (89, 60, 30, 5, 1),
        (91, 180, 365, LONGEST_WINDOW),
        (
            refused(0, POSITIVE),
            refused(LONGEST_WINDOW + 1, "it is longer than from the first day to the last"),
        ),
    ),
    "self_reported_repeat_factor": Walk(
        (0.49, 0.001),
        (0.51, 1.0),
        (refused(0.0, POSITIVE), refused(1.01, "it cannot be above 1")),
    ),
    "self_reported_max_repeats": Walk((3, 2, 1), (5, 6, 1000), (refused(0, POSITIVE),)),
    # These two are off, and a value turns them on. The widest is the nearest to off.
    "max_singles_rating_gap": Walk((7.99, *ANY_GAP, 0.0), (), (WIDTH, refused(-0.1, NOT_NEGATIVE))),
    "max_doubles_partner_gap": Walk(
        (7.99, *ANY_GAP, 0.0), (), (WIDTH, refused(-0.1, NOT_NEGATIVE))
    ),
}
# Why a number has no move to one side that shows. Its Walk has the value that was tried.
ONE_SIDED = {
    "rd_max": "the engine refuses one below new_player_rd, whose own walk shows",
    "new_player_rd": "the engine refuses one above rd_max, whose own walk shows",
    "win_weight": "it is 0, the lowest that there is",
    "max_singles_rating_gap": "no limit is the widest one",
    "max_doubles_partner_gap": "no limit is the widest one",
}

# What is not a number has one other value. A format moves by being taken off the list, which
# has every format that there is.
SWITCHES: dict[str, object] = {
    **{f"{GAMES}.{scoring} {points}": None for scoring, points in PRESENT[GAMES]},
    "self_reported_requires_both_teams": False,
    "reject_content_duplicates": True,
}

RELIABILITY = "it only decides the reliability or established, which are labels"
NO_IMPORT = "it is for a rating from elsewhere, and matches.csv holds none"
NO_CATEGORY = "it is for mixed, men's and women's doubles, and matches.csv has doubles and singles"
# What may move without a difference, with moves and the reason.
LEFT_OUT: dict[str, tuple[tuple[object, ...], str]] = {
    "version": ((), "it names the release"),
    "params_version": ((), "it names the parameter set"),
    "replay_interval_days": (
        (1, 365),
        "the engine only checks that it is above 0. It tells the platform how often to replay",
    ),
    "diversity_window_days": ((1, 3650), RELIABILITY),
    "diversity_target": ((1, 100), RELIABILITY),
    "established_reliability_threshold": ((0.0, 100.0), RELIABILITY),
    "established_min_verified_matches": ((0, 100), RELIABILITY),
    "connectivity_reliability_cap": ((0.0, 100.0), RELIABILITY),
    "connectivity_min_shared_contacts": ((1, 100), RELIABILITY),
    "connectivity_min_contact_days": ((1, 100), RELIABILITY),
    "connectivity_min_outside_players": ((1, 100), RELIABILITY),
    "external_seed_rd": ((0.1, 0.8), NO_IMPORT),
    "import_reliability_carry_matches": ((0, 100), NO_IMPORT),
    "import_reliability_max_age_days": ((0, 3650), NO_IMPORT),
    "category_seed_rd": ((0.1, 0.8), NO_CATEGORY),
    "category_feeds_parent": ((False,), NO_CATEGORY),
}

# What replaces Config.published at the end of an engine.
CHANGED = """
import json
from ._config import Config
_published = Config.published
def published(label):
    changes = json.loads(CHANGE)
    return Config.from_dict({**_published(label).to_dict(), "params_version": None, **changes})
Config.published = published
"""

type States = Iterator[tuple[object, ...]]


def every_setting() -> Iterator[str]:
    """Each field of Config, and each entry of one that holds several."""
    for field in fields(Config):
        if field.name in MAPPINGS:
            yield from (f"{field.name}.{key}" for key in MAPPINGS[field.name])
        elif field.name == GAMES:
            yield from (f"{GAMES}.{scoring} {points}" for scoring, points in PRESENT[GAMES])
        else:
            yield field.name


def present(setting: str) -> object:
    name, _, entry = setting.partition(".")
    return PRESENT[name][entry] if entry else PRESENT[name]


def moved(setting: str, value: object) -> dict[str, object]:
    """The field with the setting moved to this value, as Config.from_dict takes it."""
    name, _, entry = setting.partition(".")
    if name == GAMES:
        kept = [form for form in PRESENT[GAMES] if "{} {}".format(*form) != entry]
        assert len(kept) == len(PRESENT[GAMES]) - 1
        return {name: kept}
    return {name: PRESENT[name] | {entry: value} if entry else value}


def config(changes: Mapping[str, object]) -> Config:
    return Config.from_dict({**PRESENT, "params_version": None, **changes})


def trace_of(changes: dict[str, object], matches: bytes, folder: Path) -> Trace:
    """What the engine makes of the matches with these fields changed."""
    fingerprint = config(changes).parameter_fingerprint()
    assert fingerprint != RELEASE.parameter_fingerprint
    edited = engine(folder, CHANGED, repr(json.dumps(changes)))
    return run_engine(
        edited, replace(RELEASE, parameter_fingerprint=fingerprint), matches, "the engine"
    )


def states(cfg: Config, ledger: Sequence[Match]) -> States:
    """After each match, whether it counted and the states of its players.

    The comparison has a hash of these and of every other state, so it differs where these do.
    """
    engine = RatingEngine(cfg)
    for match in ledger:
        found: list[object] = [engine.record(match).counted]
        for name in (*match.team_a, *match.team_b):
            player = engine.players.get(name)
            state = None if player is None else player.ratings.get(match.rating_format)
            found.append(None if state is None else (state.rating, state.rd))
        yield tuple(found)


@pytest.fixture(scope="session")
def ledger(matches: bytes) -> list[Match]:
    return [record.match for record in parse_matches(matches)]


@pytest.fixture(scope="session")
def present_states(ledger: list[Match]) -> list[tuple[object, ...]]:
    return list(states(Config.published(RELEASE.parameter_set), ledger))


def test_every_setting_is_on_one_list() -> None:
    assert sorted(every_setting()) == sorted([*WALKS, *SWITCHES, *LEFT_OUT])


def test_every_number_moves_to_both_sides_and_by_more_than_one_distance() -> None:
    one_sided = set()
    for setting, walk in WALKS.items():
        value = present(setting)
        # Without a limit, everything is allowed.
        value = float("inf") if value is None else value
        assert list(walk.below) == sorted(walk.below, reverse=True), setting
        assert list(walk.above) == sorted(walk.above), setting
        assert all(one < value for one in walk.below), setting
        assert all(one > value for one in walk.above), setting
        assert {len(walk.below) > 1, len(walk.above) > 1} & {True}, setting
        assert 1 not in (len(walk.below), len(walk.above)), setting
        if not (walk.below and walk.above):
            one_sided.add(setting)
    assert one_sided == ONE_SIDED.keys()


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        *((name, value) for name, walk in WALKS.items() for value in (*walk.below, *walk.above)),
        *SWITCHES.items(),
    ],
)
def test_a_move_of_a_rating_setting_shows(
    setting: str,
    value: object,
    ledger: list[Match],
    present_states: list[tuple[object, ...]],
    current: Trace,
    matches: bytes,
    tmp_path: Path,
) -> None:
    changes = moved(setting, value)
    pairs = zip(states(config(changes), ledger), present_states, strict=True)
    # Most moves show within a few matches, so the whole comparison is only for the others.
    if any(one != other for one, other in pairs):
        return
    assert compare(current, trace_of(changes, matches, tmp_path)).any


@pytest.mark.parametrize(
    ("setting", "off"),
    [(name, off) for name, walk in WALKS.items() for off in walk.off],
    ids=lambda one: str(one.value) if isinstance(one, Off) else one,
)
def test_a_move_that_is_let_off_cannot_show(
    setting: str, off: Off, current: Trace, matches: bytes, tmp_path: Path
) -> None:
    if off.refused:
        with pytest.raises(ConfigError):
            config(moved(setting, off.value))
    else:
        assert compare(current, trace_of(moved(setting, off.value), matches, tmp_path)) == SAME


@pytest.mark.parametrize(
    ("setting", "value"),
    [(name, value) for name, (values, _) in LEFT_OUT.items() for value in values],
)
def test_a_setting_that_is_left_out_changes_nothing(
    setting: str, value: object, current: Trace, matches: bytes, tmp_path: Path
) -> None:
    assert compare(current, trace_of(moved(setting, value), matches, tmp_path)) == SAME
