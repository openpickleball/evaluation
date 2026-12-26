# SPDX-License-Identifier: AGPL-3.0-or-later
"""The change caps of each engine release, and the moves of a candidate that go past one.

The caps belong to the engine (METHOD.md section 10), and its wheel does not have them. So this
module holds a copy of them for each release that a cycle can lock.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

from . import OpenEvalError
from .change_caps import CapMove
from .cycle_plan import is_number, same_value

# So that float rounding does not reject a move of exactly the cap.
_ROUNDING = 1e-9
# The text for a setting that the release has and that a retune does not move.
NO_MOVE = "no move"
# The text for a setting that the release does not have.
NEW_SETTING = "none for a new setting"


class EngineCapsError(OpenEvalError):
    """This package has no copy of the change caps of a release."""


@dataclass(frozen=True)
class Cap:
    """The most a number may move: a share of its current value, or an absolute amount."""

    kind: Literal["relative", "absolute"]
    limit: float

    def allows(self, old: float, new: float) -> bool:
        """Whether the move is at most the cap. A move of exactly the cap passes."""
        try:
            most = self.limit * abs(old) if self.kind == "relative" else self.limit
            return abs(new - old) <= most * (1 + _ROUNDING)
        except OverflowError:  # a whole number that no float can hold
            return False

    def __str__(self) -> str:
        if self.kind == "relative":
            return f"{self.limit:.0%} of the current value"
        return f"{self.limit}"


type Caps = Mapping[str, Cap | None]

_FIFTH = Cap("relative", 0.20)

# By the engine's version. None is a release that has no caps at all, and a release that is not
# here is an error. In the caps of a release, None is a setting that a retune does not move, and
# the cap of a mapping holds for each of its values.
CAPS_BY_RELEASE: Mapping[str, Caps | None] = {
    "1.0.0": None,
    # https://github.com/openpickleball/engine/blob/v1.1.0/scripts/check_parameter_caps.py
    # The git blob id of that file is a4df14cf60fee9166d2ba7ee77685a25820464c8.
    "1.1.0": {
        "min_rating": None,
        "max_rating": None,
        "default_rating": None,
        "scale_by_scoring": None,
        "win_calibration_by_scoring": _FIFTH,
        "k_min": _FIFTH,
        "k_max": _FIFTH,
        "rd_min": _FIFTH,
        "rd_max": _FIFTH,
        "new_player_rd": _FIFTH,
        "external_seed_rd": _FIFTH,
        "category_seed_rd": _FIFTH,
        "rd_shrink_per_match": _FIFTH,
        "rd_growth_per_day": _FIFTH,
        "win_weight": Cap("absolute", 0.10),
        "match_weights": None,
        "allowed_game_formats": None,
        "game_length_weights": _FIFTH,
        "game_count_bonus": _FIFTH,
        "max_information_multiplier": _FIFTH,
        "replay_interval_days": None,
        "diversity_window_days": None,
        "diversity_target": None,
        "self_reported_requires_both_teams": None,
        "self_reported_repeat_window_days": None,
        "self_reported_repeat_factor": None,
        "self_reported_max_repeats": None,
        "reject_content_duplicates": None,
        "import_reliability_carry_matches": None,
        "import_reliability_max_age_days": None,
        "established_reliability_threshold": None,
        "established_min_verified_matches": None,
        "connectivity_reliability_cap": None,
        "connectivity_min_shared_contacts": None,
        "connectivity_min_contact_days": None,
        "connectivity_min_outside_players": None,
        "category_feeds_parent": None,
        "max_singles_rating_gap": None,
        "max_doubles_partner_gap": None,
    },
}


def caps_of(version: str) -> Caps | None:
    """The caps of this engine release, or None when it has none.

    A release without a copy raises EngineCapsError, so it is never read as one without caps.
    """
    if version not in CAPS_BY_RELEASE:
        raise EngineCapsError(
            f"this package has no copy of the change caps of engine {version}. Copy them from "
            "scripts/check_parameter_caps.py of that release into CAPS_BY_RELEASE in "
            "src/open_evaluation/engine_caps.py"
        )
    return CAPS_BY_RELEASE[version]


@dataclass(frozen=True)
class Compared:
    """How a candidate's settings differ from those that it starts from, by name.

    within are the moves that a cap allows, and past are all others. unset names the new
    settings that have no value, which are no move.
    """

    within: tuple[CapMove, ...]
    past: tuple[CapMove, ...]
    unset: tuple[str, ...]


def compare(caps: Caps, old: Mapping[str, Any], new: Mapping[str, Any]) -> Compared:
    """Every move from old to new. Both have the names of Config.to_dict(), without its labels.

    It finds what scripts/check_parameter_caps.py of the engine finds, but the same value is
    never a move here, and a setting that is on one side only is null on the other.
    """
    within: list[CapMove] = []
    past: list[CapMove] = []
    for name in sorted({*old, *new}):
        cap = caps.get(name)
        text = str(cap) if cap else NO_MOVE if name in caps else NEW_SETTING
        for place, before, after in _values(name, old.get(name), new.get(name)):
            if _same(before, after):
                continue
            allowed = cap is not None and _is_within(cap, before, after)
            (within if allowed else past).append(CapMove(place, text, before, after))
    unset = sorted(name for name in new if name not in old and new[name] is None)
    return Compared(tuple(within), tuple(past), tuple(unset))


def _values(name: str, old: Any, new: Any) -> list[tuple[str, Any, Any]]:
    """The values that a cap is for: each one of a mapping, while its keys stay the same."""
    if isinstance(old, dict) and isinstance(new, dict) and old.keys() == new.keys():
        return [(f"{name}[{key}]", old[key], new[key]) for key in sorted(old, key=str)]
    return [(name, old, new)]


def _is_within(cap: Cap, old: Any, new: Any) -> bool:
    return all(map(_is_finite, (old, new))) and cap.allows(old, new)


def _is_finite(value: Any) -> bool:
    return is_number(value) and (isinstance(value, int) or math.isfinite(value))


def _same(old: Any, new: Any) -> bool:
    """As same_value, also inside mappings and lists of them, where == would take True for 1."""
    if isinstance(old, dict) and isinstance(new, dict):
        return old.keys() == new.keys() and all(_same(old[key], new[key]) for key in old)
    if isinstance(old, list | tuple) and isinstance(new, list | tuple):
        return len(old) == len(new) and all(map(_same, old, new))
    return same_value(old, new)
