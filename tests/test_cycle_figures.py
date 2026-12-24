# SPDX-License-Identifier: AGPL-3.0-or-later
import os
import subprocess
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path

import matplotlib

from open_evaluation.cycle_figures import (
    DIFFERENCES_SVG,
    RELIABILITY_SVG,
    differences_figure,
    draw_figures,
    reliability_figure,
)
from open_evaluation.information import BinRow, BinTable
from open_evaluation.intervals import Interval
from open_evaluation.metrics import Bin
from open_evaluation.publish import write_public_texts
from open_evaluation.rows import Estimate, Row

HARD_CALL = "Higher-rated team wins"


def bin_row(index: int, count: int, *, interval: bool = True) -> BinRow:
    middle = index / 10 + 0.05
    found = Interval(middle, max(0.0, middle - 0.2), min(1.0, middle + 0.2))
    return BinRow(Bin(index / 10, middle, middle, count), found if interval else None)


def reliability(*rows: BinRow) -> BinTable:
    return BinTable("Locked release", "win_probability", sum(row.bin.count for row in rows), rows)


def row(name: str, low: float, value: float, high: float) -> Row:
    found = Estimate(400, value, Interval(value, low, high), None)
    return Row(name, "", "", {}, {"brier": found})


BINS = reliability(*(bin_row(index, 10 * index + 1) for index in range(10)))
LOCKED = Row("Locked release", "v1", "", {}, {})
ROWS = (
    LOCKED,
    row("Engine defaults", -0.006, 0.003, 0.014),
    row("Elo, tuned and calibrated", 0.009, 0.017, 0.026),
    row(HARD_CALL, 0.095, 0.15, 0.195),
)


def texts(svg: str) -> list[str]:
    root = ElementTree.fromstring(svg)
    return [
        "".join(one.itertext()).strip() for one in root.iter("{http://www.w3.org/2000/svg}text")
    ]


def test_the_text_of_a_figure_is_text(tmp_path: Path) -> None:
    drawn = draw_figures(BINS, ROWS)
    assert list(drawn) == [RELIABILITY_SVG, DIFFERENCES_SVG]
    # The number of matches of each bin can be read.
    assert {str(10 * index + 1) for index in range(10)} <= set(texts(drawn[RELIABILITY_SVG]))
    names = texts(drawn[DIFFERENCES_SVG])
    assert {"Engine defaults", "Elo, tuned and calibrated", HARD_CALL} <= set(names)
    assert "Locked release" not in names
    write_public_texts(tmp_path, drawn, codes={"P-TEST-0001"}, hashes={"0" * 64})


def test_a_row_far_off_the_scale_is_named_with_its_numbers() -> None:
    drawn = draw_figures(BINS, ROWS)[DIFFERENCES_SVG]
    assert "+0.1500 [+0.0950, +0.1950], off the scale" in texts(drawn)
    ax = differences_figure(ROWS).axes[0]
    assert ax.get_xlim()[1] < 0.095
    # With another row as far away, the scale has room for both.
    far = row("Coin flip", 0.1, 0.18, 0.25)
    assert not any("off the scale" in text for text in _strings((*ROWS, far)))


def _strings(rows: tuple[Row, ...]) -> list[str]:
    return [text.get_text() for text in differences_figure(rows).axes[0].texts]


def test_a_figure_holds_no_date_and_no_version() -> None:
    for svg in draw_figures(BINS, ROWS).values():
        assert "dc:date" not in svg
        assert matplotlib.__version__ not in svg
        assert "matplotlib.org/" not in svg


def test_a_figure_can_be_drawn_with_little_or_nothing() -> None:
    nothing = Row("Coin flip", "", "", {}, {"brier": Estimate(0, None, None, None)})
    alone = Row("Coin flip", "", "", {}, {"brier": Estimate(1, 0.02, None, None)})
    for bins in ((), (bin_row(5, 1, interval=False),), (bin_row(0, 3), bin_row(9, 2))):
        for rows in ((LOCKED, nothing), (LOCKED, alone), (LOCKED, alone, ROWS[-1])):
            drawn = draw_figures(reliability(*bins), rows)
            for svg in drawn.values():
                ElementTree.fromstring(svg)
    assert "No match was scored" in texts(
        draw_figures(reliability(), (LOCKED, nothing))[RELIABILITY_SVG]
    )
    assert "no scored match" in _strings((LOCKED, nothing))
    assert "no interval" in _strings((LOCKED, alone))


def test_every_interval_is_inside_the_axes() -> None:
    wide = (LOCKED, row("Engine defaults", -0.4, 0.1, 0.6), row("Coin flip", -0.2, 0.0, 0.3))
    low, high = differences_figure(wide).axes[0].get_xlim()
    assert low < -0.4
    assert high > 0.6
    low, high = reliability_figure(BINS).axes[0].get_ylim()
    assert low < 0
    assert high > 1


SCRIPT = """
import sys
sys.path.insert(0, sys.argv[1])
from test_cycle_figures import BINS, ROWS, draw_figures
sys.stdout.write("".join(draw_figures(BINS, ROWS).values()))
"""


def test_two_processes_draw_the_same_bytes(tmp_path: Path) -> None:
    # The second one has other hashes of strings and a settings file of its own.
    (tmp_path / "matplotlibrc").write_text("lines.linewidth: 9\nfont.size: 20\n")
    drawn = [
        subprocess.run(
            [sys.executable, "-c", SCRIPT, str(Path(__file__).parent)],
            env=os.environ | changes,
            capture_output=True,
            check=True,
        ).stdout
        for changes in (
            {"PYTHONHASHSEED": "1"},
            {"PYTHONHASHSEED": "2", "MATPLOTLIBRC": str(tmp_path), "SOURCE_DATE_EPOCH": "1"},
        )
    ]
    assert drawn[0] == drawn[1]
    assert drawn[0].decode() == "".join(draw_figures(BINS, ROWS).values())
