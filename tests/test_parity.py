# SPDX-License-Identifier: AGPL-3.0-or-later
"""The package gives the original code's numbers on the stand-in with seed 1.

The original code wrote tests/parity/goldens-seed1.csv. The plan of issue #8 holds
the script. The file is never edited to match this package.
"""

import csv
from datetime import date
from importlib.metadata import version
from pathlib import Path

import pytest
from open_engine import Config

from open_evaluation.baselines import (
    COIN_FLIP,
    DEFAULT_ELO,
    ELO_GRID,
    fit,
    higher_rated,
    probabilities,
)
from open_evaluation.dataset import MATCHES_FILE, data_version, parse_matches
from open_evaluation.eligibility import eligible
from open_evaluation.glicko2 import DEFAULT_GLICKO2, GLICKO2_GRID
from open_evaluation.intervals import date_interval, two_way_interval
from open_evaluation.metrics import (
    absolute_error,
    accuracy,
    bins,
    brier,
    favourite_bias,
    log_loss,
    mean_of,
    squared_error,
)
from open_evaluation.predict import predict
from open_evaluation.standin import write_stand_in
from open_evaluation.trueskill import DEFAULT_TRUESKILL, TRUESKILL_GRID

ENGINES = ("1.0.0", "1.1.0", "1.2.0")  # all give the numbers of the goldens
STAND_IN_VERSION = "5c9cc59ea2ae"
GOLDENS = Path(__file__).parent / "parity" / "goldens-seed1.csv"
LOCK, START = date(2026, 8, 23), date(2026, 8, 24)
TOLERANCE = 1e-12

pytestmark = pytest.mark.skipif(
    version("openpickleball-engine") not in ENGINES,
    reason=f"the goldens hold the predictions of the engines {' and '.join(ENGINES)}",
)


def compute(data: bytes) -> dict[str, float]:
    """Every quantity of the goldens, by its name there."""
    ledger = [record.match for record in parse_matches(data)]
    history = [match for match in ledger if match.played_on <= LOCK]
    cfg = Config.published("v1")
    counted = {match.match_id for match in eligible(ledger, cfg) if match.played_on >= START}
    v1 = sorted(
        (p for p in predict(ledger, cfg, START) if p.match_id in counted),
        key=lambda p: (p.played_on, p.match_id),
    )
    won = [p.team_a_won for p in v1]
    elo = fit(history, cfg, ELO_GRID, DEFAULT_ELO)
    glicko2 = fit(history, cfg, GLICKO2_GRID, DEFAULT_GLICKO2)
    trueskill = fit(history, cfg, TRUESKILL_GRID, DEFAULT_TRUESKILL)
    rows: dict[str, float] = {
        "matches": len(ledger),
        "history_eligible": len(eligible(history, cfg)),
        "eligible": len(counted),
        "scored": len(v1),
        "elo_tuned_k": elo.settings.k,
        "glicko2_tuned_tau": glicko2.settings.tau,
        "glicko2_tuned_initial_rd": glicko2.settings.initial_rd,
        "glicko2_tuned_period_days": glicko2.settings.period_days,
        "trueskill_tuned_beta": trueskill.settings.beta,
        "trueskill_tuned_tau": trueskill.settings.tau,
    }
    models = {
        "v1": {p.match_id: p.win_probability for p in v1},
        "config": {p.match_id: p.win_probability for p in predict(ledger, Config(), START)},
        "elo_tuned": probabilities(ledger, elo.settings),
        "elo_default": probabilities(ledger, DEFAULT_ELO),
        "glicko2_tuned": probabilities(ledger, glicko2.settings),
        "glicko2_default": probabilities(ledger, DEFAULT_GLICKO2),
        "trueskill_tuned": probabilities(ledger, trueskill.settings),
        "trueskill_default": probabilities(ledger, DEFAULT_TRUESKILL),
        "higher_rated": {p.match_id: higher_rated(p.expected) for p in v1},
        "coin_flip": {p.match_id: COIN_FLIP for p in v1},
    }

    def add_intervals(name: str, values: list[float]) -> None:
        two_way, by_date = two_way_interval(v1, values), date_interval(v1, values)
        rows[name] = two_way.estimate
        rows[f"{name}_two_way_low"], rows[f"{name}_two_way_high"] = two_way.low, two_way.high
        rows[f"{name}_date_low"], rows[f"{name}_date_high"] = by_date.low, by_date.high

    locked = [p.win_probability for p in v1]
    for name, model in models.items():
        chances = [model[p.match_id] for p in v1]
        rows[f"{name}_accuracy"] = mean_of(accuracy, chances, won)
        for metric in (brier, log_loss):
            if name == "higher_rated" and metric is log_loss:
                continue
            label = "log_loss" if metric is log_loss else "brier"
            rows[f"{name}_{label}"] = mean_of(metric, chances, won)
            if name != "v1":
                pairs = zip(chances, locked, won, strict=True)
                add_intervals(
                    f"{name}_minus_v1_{label}", [metric(q, o) - metric(p, o) for q, p, o in pairs]
                )

    expected, actual = [p.expected for p in v1], [p.actual for p in v1]
    rows["v1_point_share_mse"] = mean_of(squared_error, expected, actual)
    rows["v1_point_share_mae"] = mean_of(absolute_error, expected, actual)
    add_intervals(
        "v1_favourite_bias", [favourite_bias(e, a) for e, a in zip(expected, actual, strict=True)]
    )
    for table, found in (
        ("v1_reliability", bins(locked, won)),
        ("v1_point_share", bins(expected, actual)),
    ):
        for one in found:
            rows[f"{table}_{one.lower:g}_predicted"] = one.predicted
            rows[f"{table}_{one.lower:g}_observed"] = one.observed
            rows[f"{table}_{one.lower:g}_count"] = one.count
    return rows


def read_goldens() -> dict[str, str]:
    with GOLDENS.open(newline="", encoding="utf-8") as file:
        return {row["quantity"]: row["value"] for row in csv.DictReader(file)}


@pytest.fixture(scope="module")
def stand_in(tmp_path_factory: pytest.TempPathFactory) -> bytes:
    folder = tmp_path_factory.mktemp("parity")
    write_stand_in(folder, seed=1)
    return (folder / MATCHES_FILE).read_bytes()


def test_the_goldens_belong_to_this_stand_in(stand_in: bytes) -> None:
    assert data_version(stand_in) == STAND_IN_VERSION


def test_every_number_matches_the_original_code(stand_in: bytes) -> None:
    goldens, rows = read_goldens(), compute(stand_in)
    assert rows.keys() == goldens.keys()
    differ = {}
    for name, golden in goldens.items():
        # A count is a whole number and must be the same one.
        tolerance = 0 if golden.isdecimal() else TOLERANCE
        if not abs(rows[name] - float(golden)) <= tolerance:
            differ[name] = (rows[name], golden)
    assert differ == {}
