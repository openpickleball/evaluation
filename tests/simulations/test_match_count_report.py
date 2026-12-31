# SPDX-License-Identifier: AGPL-3.0-or-later
import pytest

from open_evaluation.simulations import match_count_report as report
from open_evaluation.simulations import match_count_study as study


def test_the_least_size_must_hold_at_every_larger_one():
    assert report.smallest((1, 2, 3), lambda size: size != 2) == "3"
    assert report.smallest((1000, 2000), lambda size: True) == "1,000"
    assert report.smallest((1, 2), lambda size: size == 1) == "none of these sizes"


def test_wilson():
    assert report.wilson(0.5, 100) == pytest.approx((0.4038, 0.5962), abs=1e-4)


def _rows(leagues=2):
    """Made-up numbers in the shape of a run: only a lower K helps."""
    for task in study.tasks(1, study.Sizes(leagues)):
        world, group = task.world.name, task.group.name

        def row(what, size, estimate, passed, part=task.part, world=world, group=group):
            return study.Row(part, world, group, what, size, estimate, 0.001, passed)

        if task.part == "gate":
            for size in study.GATE_SIZES:
                yield row("bias", size, 0.0, size >= 1000)
                yield row("lead over Elo", size, 0.01, True)
                yield row("both", size, 0.01, size >= 1000)
                yield row("harm K x0.8, calibration x1", size, 0.002, False)
                yield row("harm K x1.2, calibration x1", size, -0.002, size >= 2000)
            continue
        for change in study.GRID[1:]:
            gain = 0.002 if change[0] < 1 else -0.002
            for size in (3500, 5000):
                yield row(f"mean {study.label(change)}", size, gain + task.number / 1e5, None)
        if task.part == "variety":
            continue
        for change in study.EDGES:
            for size in study.TEST_SIZES:
                passed = change[0] < 1 and size >= 2000
                yield row(f"test {study.label(change)}", size, 0.0, passed)
        for size in study.FIT_SIZES:
            change = (0.8, 1.0) if size >= 2500 else (1.2, 1.0)
            yield row(f"fit {study.label(change)}", size, 0.0, size >= 2500)


def test_the_report_reads_the_bars():
    text = report.markdown(list(_rows()))
    assert "in at least 80% of leagues: **2,000** matches" in text
    assert "the bar holds" in text
    assert "leagues in every world: **2,500** matches" in text
    assert text.count("**1,000** matches. The engine is sound in 3 of 3 worlds") == 3


def test_the_csv_has_a_line_for_each_cell():
    rows = list(_rows())
    lines = report.csv_files(rows)["cells.csv"].splitlines()
    assert len(lines) == 1 + len(report.cells(rows))
