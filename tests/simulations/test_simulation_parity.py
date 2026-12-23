# SPDX-License-Identifier: AGPL-3.0-or-later
"""The simulations give the original code's numbers at seed 0, on small sizes.

The original code wrote tests/parity/simulations-seed0.csv. The plan of the simulation
port for issue #8 holds the script. The file is never edited to match this package.
"""

import csv
from collections.abc import Iterator
from dataclasses import fields, is_dataclass
from importlib.metadata import version
from pathlib import Path

import pytest
from small import SMALL_BEHAVIOR, SMALL_GAMING

from open_evaluation.simulations import behavior, gaming

ENGINE = "1.0.0"
GOLDENS = Path(__file__).parents[1] / "parity" / "simulations-seed0.csv"
SEED, REPLICATES = 0, 2
TOLERANCE = 1e-12

SCENARIOS = {
    "recovery": (behavior.run_recovery, SMALL_BEHAVIOR),
    "convergence": (behavior.run_convergence, SMALL_BEHAVIOR),
    "drift": (behavior.run_drift, SMALL_BEHAVIOR),
    "isolation": (behavior.run_isolation, SMALL_BEHAVIOR),
    "carrying": (gaming.run_carrying, SMALL_GAMING),
    "lopsided": (gaming.run_lopsided, SMALL_GAMING),
    "sandbagging": (gaming.run_sandbagging, SMALL_GAMING),
    "farming": (gaming.run_farming, SMALL_GAMING),
    "padding": (gaming.run_padding, SMALL_GAMING),
}

pytestmark = pytest.mark.skipif(
    version("openpickleball-engine") != ENGINE,
    reason=f"the goldens hold the ratings of engine {ENGINE}",
)


def leaves(value: object, path: str) -> Iterator[tuple[str, object]]:
    """Every value inside a result, named as in the goldens."""
    if is_dataclass(value):
        for field in fields(value):
            yield from leaves(getattr(value, field.name), f"{path}.{field.name}")
    elif isinstance(value, list | tuple):
        for index, item in enumerate(value):
            yield from leaves(item, f"{path}[{index}]")
    else:
        yield path, value


def same(value: object, golden: str) -> bool:
    if value is None:
        return golden == ""
    if isinstance(value, float) and golden:
        # A whole number must be the same one.
        tolerance = 0 if golden.isdecimal() else TOLERANCE
        return abs(value - float(golden)) <= tolerance
    return str(value) == golden


def read_goldens(scenario: str) -> dict[str, str]:
    with GOLDENS.open(newline="", encoding="utf-8") as file:
        return {
            row["quantity"]: row["value"]
            for row in csv.DictReader(file)
            if row["quantity"].startswith(f"{scenario}.")
        }


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_every_number_matches_the_original_code(scenario: str) -> None:
    run, sizes = SCENARIOS[scenario]
    found = dict(leaves(run(SEED, REPLICATES, sizes), scenario))
    goldens = read_goldens(scenario)
    assert found.keys() == goldens.keys()
    differ = {
        name: (found[name], golden)
        for name, golden in goldens.items()
        if not same(found[name], golden)
    }
    assert differ == {}


def test_the_goldens_hold_only_these_scenarios() -> None:
    with GOLDENS.open(newline="", encoding="utf-8") as file:
        names = {row["quantity"].partition(".")[0] for row in csv.DictReader(file)}
    assert names == SCENARIOS.keys()
