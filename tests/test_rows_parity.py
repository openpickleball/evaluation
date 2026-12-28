# SPDX-License-Identifier: AGPL-3.0-or-later
"""The table of a report gives the original code's numbers on the stand-in with seed 1."""

from datetime import date
from importlib.metadata import version

import pytest
from open_engine import Config

from open_evaluation import intervals
from open_evaluation.cycle_data import build_cycle_data
from open_evaluation.rows import Estimate, build_table
from open_evaluation.standin import generate
from score_data import NO_CANDIDATE
from test_parity import ENGINES, LOCK, TOLERANCE, read_goldens

STOP = date(2026, 11, 20)  # the last date of the stand-in


@pytest.mark.skipif(
    version("openpickleball-engine") not in ENGINES,
    reason=f"the goldens hold the predictions of the engines {' and '.join(ENGINES)}",
)
def test_the_table_matches_the_original_code(monkeypatch: pytest.MonkeyPatch) -> None:
    # The original code showed an interval on any dates, and those of the stand-in are few.
    monkeypatch.setattr(intervals, "LEAST_SHOWN_DATES", 4)
    records = generate(1)
    assert max(record.match.played_on for record in records) == STOP
    data = build_cycle_data(
        records,
        lock_date=LOCK,
        stop=STOP,
        cfg=Config.published("v1"),
        plan=NO_CANDIDATE,
        wheel=None,
    )
    table = build_table(data)
    rows = {row.name: row for row in table.rows}
    found: dict[str, float | None] = {"scored": len(table.common)}

    def add_intervals(name: str, one: Estimate) -> None:
        for kind, interval in (("two_way", one.two_way), ("date", one.by_date)):
            assert interval is not None
            found[f"{name}_{kind}_low"], found[f"{name}_{kind}_high"] = interval.low, interval.high

    for name, label in (
        ("v1", "Locked release"),
        ("config", "Engine defaults"),
        # The original code had no calibration of a baseline.
        ("elo_tuned", "Elo, tuned, uncalibrated"),
    ):
        for metric in ("brier", "log_loss", "accuracy"):
            found[f"{name}_{metric}"] = rows[label].metrics[metric].value
        for metric in ("brier", "log_loss") if name != "v1" else ():
            difference = rows[label].differences[metric]
            found[f"{name}_minus_v1_{metric}"] = difference.value
            add_intervals(f"{name}_minus_v1_{metric}", difference)
    shares = rows["Locked release"].metrics
    found["v1_point_share_mse"] = shares["share_mse"].value
    found["v1_point_share_mae"] = shares["share_mae"].value
    found["v1_favourite_bias"] = shares["favourite_bias"].value
    add_intervals("v1_favourite_bias", shares["favourite_bias"])

    goldens = read_goldens()
    assert found == pytest.approx({name: float(goldens[name]) for name in found}, abs=TOLERANCE)
    assert rows["Elo, tuned, uncalibrated"].settings == f"K {goldens['elo_tuned_k']}"
