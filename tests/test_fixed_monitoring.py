# SPDX-License-Identifier: AGPL-3.0-or-later
"""The exact JSON of a monitoring record, which the code of another cycle reads.

Once a cycle has locked, the expected texts in this file can never change, as in
test_fixed_forms.py. If a test here fails, change the code back and not the test.
"""

from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from monitor_data import Folder
from open_evaluation.monitor_record import (
    Checkpoint,
    MonitoredBin,
    MonitoredMetric,
    MonitorRun,
    read_monitoring,
)
from open_evaluation.typed_json import decode, encode

KEPT = MonitorRun(
    cycle=1,
    count_date=date(2027, 3, 15),
    monitored_at=datetime(2027, 3, 15, 8, 30, 5, 250000, tzinfo=UTC),
    data_version="aaaaaaaaaaaa",
    matches_sha256="a" * 64,
    export_kept=True,
    scored_matches=101,
    metrics=(
        MonitoredMetric("brier", 0.25, 0.125, 0.375),
        MonitoredMetric("log_loss", 0.5, 0.25, 0.75),
        MonitoredMetric("accuracy", 0.5, 0.25, 0.75),
        MonitoredMetric("share_mse", 0.5, 0.25, 0.75),
        MonitoredMetric("share_mae", 0.5, 0.25, 0.75),
        MonitoredMetric("favourite_bias", -0.0625, -0.125, 0.03125),
    ),
    reliability=(MonitoredBin(0.5, 0.5625, 0.25, 101, 0.125, 0.5),),
    point_share=(
        MonitoredBin(0.4, 0.4375, 0.5, 1, None, None),
        MonitoredBin(0.5, 0.5625, 0.25, 100, 0.125, 0.5),
    ),
    checkpoints=(Checkpoint(100, -0.0625, -0.125, -0.03125, True),),
)
KEPT_JSON = """\
{
  "cycle": 1,
  "count_date": "2027-03-15",
  "monitored_at": "2027-03-15T08:30:05.250000+00:00",
  "data_version": "aaaaaaaaaaaa",
  "matches_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "export_kept": true,
  "scored_matches": 101,
  "metrics": [
    {
      "name": "brier",
      "value": 0.25,
      "low": 0.125,
      "high": 0.375
    },
    {
      "name": "log_loss",
      "value": 0.5,
      "low": 0.25,
      "high": 0.75
    },
    {
      "name": "accuracy",
      "value": 0.5,
      "low": 0.25,
      "high": 0.75
    },
    {
      "name": "share_mse",
      "value": 0.5,
      "low": 0.25,
      "high": 0.75
    },
    {
      "name": "share_mae",
      "value": 0.5,
      "low": 0.25,
      "high": 0.75
    },
    {
      "name": "favourite_bias",
      "value": -0.0625,
      "low": -0.125,
      "high": 0.03125
    }
  ],
  "reliability": [
    {
      "lower": 0.5,
      "predicted": 0.5625,
      "observed": 0.25,
      "count": 101,
      "low": 0.125,
      "high": 0.5
    }
  ],
  "point_share": [
    {
      "lower": 0.4,
      "predicted": 0.4375,
      "observed": 0.5,
      "count": 1,
      "low": null,
      "high": null
    },
    {
      "lower": 0.5,
      "predicted": 0.5625,
      "observed": 0.25,
      "count": 100,
      "low": 0.125,
      "high": 0.5
    }
  ],
  "checkpoints": [
    {
      "matches": 100,
      "estimate": -0.0625,
      "low": -0.125,
      "high": -0.03125,
      "alarm": true
    }
  ]
}
"""
GONE = MonitorRun(
    cycle=12,
    count_date=date(2027, 3, 22),
    monitored_at=datetime(2027, 3, 22, 8, 30, tzinfo=UTC),
    data_version="bbbbbbbbbbbb",
    matches_sha256="b" * 64,
    export_kept=False,
    scored_matches=None,
    metrics=(),
    reliability=(),
    point_share=(),
    checkpoints=(),
)
GONE_JSON = """\
{
  "cycle": 12,
  "count_date": "2027-03-22",
  "monitored_at": "2027-03-22T08:30:00+00:00",
  "data_version": "bbbbbbbbbbbb",
  "matches_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "export_kept": false,
  "scored_matches": null,
  "metrics": [],
  "reliability": [],
  "point_share": [],
  "checkpoints": []
}
"""


@pytest.mark.parametrize(("record", "text"), [(KEPT, KEPT_JSON), (GONE, GONE_JSON)])
def test_the_json_of_a_monitoring_record_never_changes(record: MonitorRun, text: str) -> None:
    assert encode(record) == text.encode()
    assert decode(MonitorRun, text.encode()) == record


def test_the_reader_takes_these_records(tmp_path: Path, no_flush: None) -> None:
    folder = Folder(tmp_path / "records")
    for record, text in ((KEPT, KEPT_JSON), (GONE, GONE_JSON)):
        count = folder.count(record.count_date, b"", cycle=record.cycle)
        fields = {"data_version": count.data_version, "matches_sha256": count.matches_sha256}
        for name, value in fields.items():
            text = text.replace(f'"{getattr(record, name)}"', f'"{value}"')
        folder.store.write_monitoring(record.cycle, record.count_date, text.encode())
        assert read_monitoring(folder.store, record.cycle) == (replace(record, **fields),)
