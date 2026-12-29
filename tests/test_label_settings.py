# SPDX-License-Identifier: AGPL-3.0-or-later
"""Every rating setting of the engine shows on the made-up matches, or is listed with its reason.

A setting that no made-up match reaches could change in a release, and the check would call that
a change of a label only. So a setting that a later engine adds fails here until it is on one of
the two lists.
"""

import json
from collections.abc import Iterator, Mapping
from dataclasses import fields, replace
from pathlib import Path

import pytest
from open_engine import Config

from open_evaluation.label_change import Trace, compare, run_engine
from test_label_comparison import RELEASE, SAME, current, engine, matches

__all__ = ["current", "matches"]  # fixtures

V1 = Config.published("v1").to_dict()
MAPPINGS = {name: value for name, value in V1.items() if isinstance(value, Mapping)}
GAMES = "allowed_game_formats"

# A small move of each setting, and for a limit one to each side. The entries of a mapping and the
# allowed formats move one by one, and a format moves by being taken off the list.
MOVES: dict[str, tuple[object, ...]] = {
    "min_rating": (1.99, 2.01),
    "max_rating": (7.99, 8.01),
    "default_rating": (3.51,),
    "scale_by_scoring.side_out": (1.01,),
    "scale_by_scoring.rally": (1.01,),
    "win_calibration_by_scoring.side_out": (0.477,),
    "win_calibration_by_scoring.rally": (0.99,),
    "k_min": (0.108,),
    "k_max": (0.54,),
    "rd_min": (0.101,),
    "rd_max": (0.81,),
    "new_player_rd": (0.79,),
    "rd_shrink_per_match": (0.081,),
    "rd_growth_per_day": (0.0121,),
    "win_weight": (0.01,),
    "match_weights.tournament": (0.99,),
    "match_weights.league": (0.91,),
    "match_weights.rec_verified": (0.76,),
    "match_weights.self_reported": (0.41,),
    f"{GAMES}.side_out 11": (None,),
    f"{GAMES}.side_out 15": (None,),
    f"{GAMES}.side_out 21": (None,),
    f"{GAMES}.rally 11": (None,),
    f"{GAMES}.rally 15": (None,),
    f"{GAMES}.rally 21": (None,),
    "game_length_weights.11": (1.01,),
    "game_length_weights.15": (1.11,),
    "game_length_weights.21": (1.19,),
    "game_count_bonus": (0.121,),
    "max_information_multiplier": (1.29, 1.31),
    "self_reported_requires_both_teams": (False,),
    "self_reported_repeat_window_days": (89, 91),
    "self_reported_repeat_factor": (0.51,),
    "self_reported_max_repeats": (3, 5),
    "reject_content_duplicates": (True,),
    "max_singles_rating_gap": (0.5,),
    "max_doubles_partner_gap": (0.5,),
}

RELIABILITY = "it only decides the reliability or established, which are labels"
NO_IMPORT = "it is for a rating from elsewhere, and matches.csv holds none"
NO_CATEGORY = "it is for mixed, men's and women's doubles, and matches.csv has doubles and singles"
# What may move without a difference, with a move and the reason.
LEFT_OUT: dict[str, tuple[object, str]] = {
    "version": (None, "it names the release"),
    "params_version": (None, "it names the parameter set"),
    "replay_interval_days": (
        8,
        "the engine only checks that it is above 0. It tells the platform how often to replay",
    ),
    "diversity_window_days": (366, RELIABILITY),
    "diversity_target": (13, RELIABILITY),
    "established_reliability_threshold": (61.0, RELIABILITY),
    "established_min_verified_matches": (4, RELIABILITY),
    "connectivity_reliability_cap": (50.0, RELIABILITY),
    "connectivity_min_shared_contacts": (5, RELIABILITY),
    "connectivity_min_contact_days": (4, RELIABILITY),
    "connectivity_min_outside_players": (9, RELIABILITY),
    "external_seed_rd": (0.43, NO_IMPORT),
    "import_reliability_carry_matches": (11, NO_IMPORT),
    "import_reliability_max_age_days": (366, NO_IMPORT),
    "category_seed_rd": (0.51, NO_CATEGORY),
    "category_feeds_parent": (False, NO_CATEGORY),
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


def every_setting() -> Iterator[str]:
    """Each field of Config, and each entry of one that holds several."""
    for field in fields(Config):
        if field.name in MAPPINGS:
            yield from (f"{field.name}.{key}" for key in MAPPINGS[field.name])
        elif field.name == GAMES:
            yield from (f"{GAMES}.{scoring} {points}" for scoring, points in V1[GAMES])
        else:
            yield field.name


def moved(setting: str, value: object) -> dict[str, object]:
    """The field with the setting moved to this value, as Config.from_dict takes it."""
    name, _, entry = setting.partition(".")
    if name == GAMES:
        kept = [form for form in V1[GAMES] if "{} {}".format(*form) != entry]
        assert len(kept) == len(V1[GAMES]) - 1
        return {name: kept}
    return {name: V1[name] | {entry: value} if entry else value}


def trace_of(changes: dict[str, object], matches: bytes, folder: Path) -> Trace:
    """What the engine makes of the matches with these fields changed."""
    cfg = Config.from_dict({**V1, "params_version": None, **changes})
    assert cfg.parameter_fingerprint() != RELEASE.parameter_fingerprint
    release = replace(RELEASE, parameter_fingerprint=cfg.parameter_fingerprint())
    edited = engine(folder, CHANGED, repr(json.dumps(changes)))
    return run_engine(edited, release, matches, "the engine")


def test_every_setting_is_on_one_list() -> None:
    settings = list(every_setting())
    assert sorted(settings) == sorted([*MOVES, *LEFT_OUT])


@pytest.mark.parametrize(
    ("setting", "value"), [(name, value) for name, values in MOVES.items() for value in values]
)
def test_a_small_move_of_a_rating_setting_shows(
    setting: str, value: object, current: Trace, matches: bytes, tmp_path: Path
) -> None:
    found = trace_of(moved(setting, value), matches, tmp_path)
    assert compare(current, found).any


@pytest.mark.parametrize(
    ("setting", "value"),
    [(name, value) for name, (value, _) in LEFT_OUT.items() if value is not None],
)
def test_a_setting_that_is_left_out_changes_nothing(
    setting: str, value: object, current: Trace, matches: bytes, tmp_path: Path
) -> None:
    assert compare(current, trace_of(moved(setting, value), matches, tmp_path)) == SAME
