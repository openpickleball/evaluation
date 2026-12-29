# SPDX-License-Identifier: AGPL-3.0-or-later
"""The copies of the engine's change caps, and the comparison against the engine's own script."""

import hashlib
import json
import math
import random
from collections import Counter
from collections.abc import Mapping
from fractions import Fraction
from itertools import takewhile
from pathlib import Path
from typing import Any

import pytest
from open_engine import Config, __version__

import engine_caps_script_1_1_0 as script
from open_evaluation.change_caps import CapMove
from open_evaluation.engine_caps import (
    CAPS_BY_RELEASE,
    NEW_SETTING,
    NO_MOVE,
    Cap,
    EngineCapsError,
    caps_of,
    compare,
)
from open_evaluation.release import read_release

ROOT = Path(__file__).parents[1]
SCRIPT_BLOB = "a4df14cf60fee9166d2ba7ee77685a25820464c8"
SPDX = "# SPDX-License-Identifier: AGPL-3.0-or-later"
LABELS = ("version", "params_version")
CAPS = caps_of("1.2.0")
FIFTH = "20% of the current value"
V1 = {name: value for name, value in Config.published("v1").to_dict().items() if name not in LABELS}


# The copies.


def test_the_script_is_the_engines_own() -> None:
    lines = Path(script.__file__).read_bytes().splitlines(keepends=True)
    # The header is the comment lines at the top. The engine's script starts with its docstring.
    header = list(takewhile(lambda line: line.startswith(b"#"), lines))
    said = b"".join(header).decode()
    assert said.startswith(f"{SPDX}\n")
    for words in ("engine at tag v1.1.0", f"git blob id is {SCRIPT_BLOB}"):
        assert words in said
    content = b"".join(lines[len(header) :])
    assert content.startswith(b'"""')
    assert hashlib.sha1(b"blob %d\0" % len(content) + content).hexdigest() == SCRIPT_BLOB


@pytest.mark.parametrize("version", ["1.1.0", "1.2.0"])
def test_the_copy_has_the_caps_of_the_script(version: str) -> None:
    """The script is the same file at both tags."""
    caps = caps_of(version)
    assert caps is not None
    assert list(caps) == list(script.CAPS)
    for name, cap in script.CAPS.items():
        copied = caps[name]
        if cap is None:
            assert copied is None
        else:
            assert copied is not None
            assert (copied.kind, copied.limit, str(copied)) == (cap.kind, cap.limit, str(cap))


def test_every_setting_of_the_engine_is_in_its_caps() -> None:
    assert __version__ == "1.2.0"
    assert CAPS is not None and set(CAPS) == set(V1)


def test_engine_1_0_0_has_no_caps() -> None:
    assert caps_of("1.0.0") is None
    assert set(CAPS_BY_RELEASE) == {"1.0.0", "1.1.0", "1.2.0"}


def test_the_release_of_the_next_lock_has_a_copy() -> None:
    assert read_release(ROOT / "release.json").engine_version in CAPS_BY_RELEASE


@pytest.mark.parametrize("version", ["9.0.0", "1.1", "1.1.0rc1", "v1.1.0", ""])
def test_a_release_without_a_copy_is_an_error(version: str) -> None:
    with pytest.raises(EngineCapsError, match="no copy of the change caps") as caught:
        caps_of(version)
    # It says what to do.
    for words in ("scripts/check_parameter_caps.py", "src/open_evaluation/engine_caps.py"):
        assert words in str(caught.value)


# The arithmetic.


def past(old: Mapping[str, Any], new: Mapping[str, Any]) -> list[CapMove]:
    assert CAPS is not None
    return list(compare(CAPS, old, new).past)


@pytest.mark.parametrize(
    ("name", "old", "new", "allowed"),
    [
        # A fifth of the value: the exact cap, one float past it, and past the tolerance.
        ("k_min", 10.0, 12.0, True),
        ("k_min", 10.0, 8.0, True),
        ("k_min", 10.0, math.nextafter(12.0, 13), True),
        ("k_min", 10.0, 12.0 + 1.9e-9, True),
        ("k_min", 10.0, 12.0 + 2.1e-9, False),
        ("k_min", 10.0, 8.0 - 2.1e-9, False),
        ("k_min", -10.0, -12.0, True),
        ("k_min", -10.0, -12.1, False),
        ("k_min", 10, 12.0, True),
        ("k_min", 10.0, 12, True),
        ("k_min", 10, 13, False),
        # No share of 0 is a move.
        ("k_min", 0.0, 1e-300, False),
        ("k_min", 0, 0.1, False),
        # An amount.
        ("win_weight", 0.0, 0.1, True),
        ("win_weight", 0.0, -0.1, True),
        ("win_weight", 0.0, math.nextafter(0.1, 1), True),
        ("win_weight", 0.0, 0.1 + 0.9e-10, True),
        ("win_weight", 0.0, 0.1 + 1.1e-10, False),
        # What is no finite number has no size.
        ("k_min", 10.0, math.inf, False),
        ("k_min", 10.0, math.nan, False),
        ("k_min", 1.0, True, False),
        ("k_min", True, 1.0, False),
        ("k_min", 1.0, None, False),
        ("k_min", 1.0, "1.0", False),
        ("k_min", 1.0, [1.0], False),
        ("k_min", 1.0, {"a": 1.0}, False),
        ("k_min", 1.0, 10**400, False),
        ("k_min", 10**400, 1.0, False),
    ],
)
def test_a_move_of_a_setting_with_a_cap(name: str, old: Any, new: Any, allowed: bool) -> None:
    assert CAPS is not None
    found = compare(CAPS, {name: old}, {name: new})
    move = CapMove(name, str(CAPS[name]), old, new)
    if allowed:
        assert (found.within, found.past) == ((move,), ())
    else:
        assert found.within == ()
        [one] = found.past
        assert (one.setting, one.cap, one.old) == (name, move.cap, old)
        assert one.new is new


@pytest.mark.parametrize(
    ("name", "old", "new"),
    [
        ("k_min", 0, 0.0),
        ("k_min", 1, 1.0),
        ("k_min", 0.1, 0.1),
        ("replay_interval_days", 7, 7.0),
        ("category_feeds_parent", True, True),
        ("connectivity_reliability_cap", None, None),
        ("allowed_game_formats", [["rally", 11]], [["rally", 11.0]]),
        ("allowed_game_formats", [["rally", 11]], (("rally", 11),)),
        ("match_weights", {"league": 1}, {"league": 1.0}),
        ("game_length_weights", {"11": 1}, {"11": 1.0}),
        ("no_such_setting", 1, 1.0),
    ],
)
def test_the_same_value_is_no_move(name: str, old: Any, new: Any) -> None:
    assert CAPS is not None
    found = compare(CAPS, {name: old}, {name: new})
    assert (found.within, found.past, found.unset) == ((), (), ())


@pytest.mark.parametrize(
    ("name", "old", "new"),
    [
        ("default_rating", 3.5, math.nextafter(3.5, 4)),
        ("reject_content_duplicates", True, 1),
        ("reject_content_duplicates", False, 0),
        ("self_reported_max_repeats", 1, True),
        ("connectivity_reliability_cap", None, 50),
        ("connectivity_reliability_cap", None, False),
        ("allowed_game_formats", [["rally", 11]], []),
        ("allowed_game_formats", [["rally", 1]], [["rally", True]]),
    ],
)
def test_a_setting_without_a_cap_does_not_move(name: str, old: Any, new: Any) -> None:
    [move] = past({name: old}, {name: new})
    assert (move.setting, move.cap, move.old) == (name, NO_MOVE, old)
    assert move.new is new


def test_each_value_of_a_mapping_is_a_move_of_its_own() -> None:
    assert CAPS is not None
    old = {"game_length_weights": {"11": 1.0, "15": 1.1}, "match_weights": {"a": 1.0, "b": 2.0}}
    new = {"game_length_weights": {"11": 1.1, "15": 2.2}, "match_weights": {"a": 1.0, "b": 2.1}}
    found = compare(CAPS, old, new)
    assert found.within == (CapMove("game_length_weights[11]", FIFTH, 1.0, 1.1),)
    assert found.past == (
        CapMove("game_length_weights[15]", FIFTH, 1.1, 2.2),
        CapMove("match_weights[b]", NO_MOVE, 2.0, 2.1),
    )


@pytest.mark.parametrize(
    ("name", "cap"), [("game_length_weights", FIFTH), ("match_weights", NO_MOVE)]
)
@pytest.mark.parametrize(
    "new", [{"11": 9.0}, {"11": 1.0, "15": 1.0, "21": None}, {}, {"11": 1.0, "21": 1.0}]
)
def test_a_mapping_that_gets_or_loses_a_key_is_one_move(
    name: str, cap: str, new: dict[str, Any]
) -> None:
    old = {"11": 1.0, "15": 1.0}
    assert past({name: old}, {name: new}) == [CapMove(name, cap, old, new)]


def test_a_mapping_that_is_no_mapping_any_more_is_one_move() -> None:
    old = {"11": 1.0}
    assert past({"game_length_weights": old}, {"game_length_weights": 1.0}) == [
        CapMove("game_length_weights", FIFTH, old, 1.0)
    ]


def test_true_inside_a_mapping_of_a_mapping_is_not_1() -> None:
    """No release has such a setting, and the engine of a candidate can."""
    [move] = past({"x": {"a": {"b": 1}}}, {"x": {"a": {"b": True}}})
    assert move.setting == "x[a]"
    assert past({"x": {"a": {"b": 1}}}, {"x": {"a": {"b": 1.0}}}) == []


# Settings that only one side has.


@pytest.mark.parametrize("value", [0.4, 0, False, "", [], {}, {"a": 1}])
def test_a_new_setting_is_a_move_past_the_caps(value: Any) -> None:
    assert past({}, {"team_weight": value}) == [CapMove("team_weight", NEW_SETTING, None, value)]


def test_a_new_setting_without_a_value_is_named_and_is_no_move() -> None:
    assert CAPS is not None
    found = compare(CAPS, {}, {"team_weight": None, "a_limit": None})
    assert (found.within, found.past, found.unset) == ((), (), ("a_limit", "team_weight"))


def test_a_setting_that_is_gone_is_a_move_to_null() -> None:
    old = {"k_min": 0.1, "default_rating": 3.5, "match_weights": {"a": 1}, "team_weight": 0.5}
    assert past(old, {}) == [
        CapMove("default_rating", NO_MOVE, 3.5, None),
        CapMove("k_min", FIFTH, 0.1, None),
        CapMove("match_weights", NO_MOVE, {"a": 1}, None),
        CapMove("team_weight", NEW_SETTING, 0.5, None),
    ]


def test_the_text_of_a_cap() -> None:
    assert str(Cap("relative", 0.2)) == FIFTH
    assert str(Cap("absolute", 0.1)) == "0.1"
    assert NO_MOVE == "no move"


# Against the engine's own script.

PAIRS = 4000


def canonical(value: Any) -> Any:
    """The value so that == tells what is the same: 1 and 1.0 are, and True and 1 are not."""
    match value:
        case bool() | str() | None:
            return (type(value).__name__, value)
        case int() | float():
            return ("number", Fraction(value))
        case dict():
            return ("mapping", tuple(sorted((key, canonical(one)) for key, one in value.items())))
        case _:
            return ("list", tuple(map(canonical, value)))


def by_the_script(old: Mapping[str, Any], new: Mapping[str, Any]) -> tuple[Counter[str], set[str]]:
    """The moves that the script finds, as this package names them, and the readings it needed."""
    found, readings = set(), set()
    for problem in script.cap_problems(old, new):
        place = problem.partition(":")[0]
        name, _, key = place.removesuffix("]").partition("[")
        before, after = old.get(name), new.get(name)
        if name not in old and after is None:
            readings.add("unset")
        elif canonical(before) == canonical(after):
            readings.add("same value")
        elif isinstance(before, dict) and isinstance(after, dict) and before.keys() == after.keys():
            # The script names no value of a mapping without a cap.
            for one in [key] if key else before:
                if canonical(before[one]) != canonical(after[one]):
                    found.add(f"{name}[{one}]")
                else:
                    readings.add("same value")
        else:
            found.add(name)
    return Counter(found), readings


def drawn_number(rng: random.Random, name: str, old: Any) -> Any:
    cap = script.CAPS.get(name)
    if isinstance(old, bool) or not isinstance(old, int | float):
        return rng.choice((old, None, 0, 1, 0.5, True, False))
    limit = 0.1 if cap is None else cap.limit * (abs(old) if cap.kind == "relative" else 1)
    exact = old + rng.choice((-1, 1)) * limit
    away = math.inf if exact > old else -math.inf
    return rng.choice(
        (
            old,
            float(old),
            int(old),
            exact,
            math.nextafter(exact, away),
            math.nextafter(exact, old),
            old + (exact - old) * (1 + 0.9e-9),
            old + (exact - old) * (1 + 1.1e-9),
            old + (exact - old) * rng.uniform(0, 2),
            -old,
            0,
            bool(old),
            None,
        )
    )


def drawn_value(rng: random.Random, name: str, old: Any) -> Any:
    if isinstance(old, dict):
        new = {key: drawn_number(rng, name, one) for key, one in old.items()}
        if rng.random() < 0.2:
            new[f"added_{rng.randrange(3)}"] = rng.choice((1, 0.5, None))
        if rng.random() < 0.2:
            del new[rng.choice(list(new))]
        return new
    if isinstance(old, list):
        return rng.choice((old, old[1:], [*old, ["rally", 9]], [[a, float(b)] for a, b in old]))
    return drawn_number(rng, name, old)


def drawn_base(rng: random.Random, old: Any) -> Any:
    """The value of the release, or at times 0, a whole number, true or nothing instead."""
    if isinstance(old, dict):
        return {key: drawn_base(rng, one) for key, one in old.items()}
    if isinstance(old, list) or rng.random() < 0.6:
        return old
    return rng.choice((0, 0.0, 1, 1.0, 10, -3.5, True, None, rng.uniform(0, 5)))


def drawn_pair(rng: random.Random) -> tuple[dict[str, Any], dict[str, Any]]:
    old = {name: drawn_base(rng, value) for name, value in V1.items()}
    changed = rng.sample(list(old), rng.choice((0, 1, 1, 2, 5, 39)))
    new = {
        name: drawn_value(rng, name, value) if name in changed else value
        for name, value in old.items()
    }
    # A name on one side only. The script also asks for every setting of the caps itself.
    if rng.random() < 0.15:
        new["team_weight"] = rng.choice((0.4, 0, None, {"a": 1}))
    if rng.random() < 0.05:
        old["gone_weight"] = rng.choice((0.4, 0, {"a": 1}))
    if rng.random() < 0.1:
        del rng.choice((old, new))[rng.choice(list(V1))]
    return old, new


def test_random_pairs_get_what_the_engines_script_gives() -> None:
    assert CAPS is not None
    rng = random.Random(20261226)
    seen: Counter[object] = Counter()
    for _ in range(PAIRS):
        old, new = drawn_pair(rng)
        wanted, readings = by_the_script(old, new)
        found = compare(CAPS, old, new)
        shown = json.dumps([old, new])
        assert Counter(move.setting for move in found.past) == wanted, shown
        if not readings:
            assert bool(found.past) == bool(script.cap_problems(old, new)), shown
        seen.update([("broken", bool(wanted)), *(("reading", one) for one in readings)])
        seen["within"] += bool(found.within)
        seen["exact"] += any(
            cap is not None
            and script.Cap(cap.kind, cap.limit).allows(move.old, move.new)
            and not script.Cap(cap.kind, cap.limit * (1 - 1e-8)).allows(move.old, move.new)
            for move in found.within
            if (cap := script.CAPS[move.setting.partition("[")[0]]) is not None
        )
    # Each kind of pair is in the draw often enough to mean something.
    for kind in (
        ("broken", True),
        ("broken", False),
        ("reading", "unset"),
        ("reading", "same value"),
        "within",
        "exact",
    ):
        assert seen[kind] > 50, (kind, seen)
