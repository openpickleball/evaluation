# SPDX-License-Identifier: AGPL-3.0-or-later
import shutil
from pathlib import Path

import pytest
from open_evaluation.simulations.compare import compare, read_published

from open_evaluation import OpenEvalError

PUBLISHED = Path(__file__).parents[2] / "reports" / "behavior-2026-11"

REPORT = """# Title

Any header, 1.0.

## System behavior

### Drift

The gap is -0.285 [-0.362, -0.236] after 104 weeks.

| Week | Gap |
| --- | --- |
| 13 | +0.309 |

### On real data (exploratory)

Real 5.

## Doubles and gaming

An introduction, 2.9.

### Farming

No numbers.
"""
CSV = "week,gap\n1,0.500000\n2,-0.000000\n3,\n"
FILES = {"behavior.md": REPORT, "drift.csv": CSV}


def changed(name: str, old: str, new: str) -> dict[str, str]:
    assert FILES[name].count(old) == 1
    return FILES | {name: FILES[name].replace(old, new)}


def test_equal_files_have_no_difference() -> None:
    result = compare(FILES, FILES)
    assert (result.rounded, result.differences) == (0, ())
    # 6 numbers in the section on drift, and 5 in the CSV file.
    assert result.numbers == 11


@pytest.mark.parametrize(
    ("name", "old", "new"),
    [
        ("behavior.md", "-0.285", "-0.284"),
        ("behavior.md", "-0.285", "-0.286"),
        ("drift.csv", "0.500000", "0.499999"),
        # The sign of a zero can fall either way as well.
        ("drift.csv", "-0.000000", "0.000000"),
        ("drift.csv", "-0.000000", "0.000001"),
    ],
)
def test_one_unit_in_the_last_place_is_counted_and_accepted(name: str, old: str, new: str) -> None:
    result = compare(changed(name, old, new), FILES)
    assert (result.rounded, result.differences) == (1, ())


@pytest.mark.parametrize(
    ("name", "old", "new"),
    [
        ("behavior.md", "-0.285", "-0.283"),
        ("behavior.md", "-0.285", "0.285"),
        ("behavior.md", "-0.285", "-0.2850"),
        ("behavior.md", "104 weeks", "105 weeks"),
        ("behavior.md", "104 weeks", "104.0 weeks"),
        ("behavior.md", "The gap", "A gap"),
        ("behavior.md", "| 13 | +0.309 |\n", ""),
        ("behavior.md", "| 13 | +0.309 |\n", "| 13 | +0.309 |\n| 14 | +0.309 |\n"),
        ("behavior.md", "### Farming\n\nNo numbers.\n", ""),
        ("drift.csv", "1,0.5", "2,0.5"),
        ("drift.csv", "3,\n", "3,0.100000\n"),
        ("drift.csv", "3,\n", ""),
    ],
)
def test_any_other_change_is_a_difference(name: str, old: str, new: str) -> None:
    assert len(compare(changed(name, old, new), FILES).differences) == 1
    assert len(compare(FILES, changed(name, old, new)).differences) == 1


def test_a_difference_says_where_it_is() -> None:
    (found,) = compare(changed("drift.csv", "0.500000", "0.6"), FILES).differences
    assert found == 'drift.csv, line 2: "1,0.6" instead of "1,0.500000"'
    (found,) = compare(changed("behavior.md", "-0.285", "-0.3"), FILES).differences
    assert found.startswith('behavior.md, "Drift", line 2: "The gap is -0.3 ')


@pytest.mark.parametrize("old", ["Any header, 1.0.", "Real 5.", "An introduction, 2.9."])
def test_the_header_the_introduction_and_the_real_data_are_not_compared(old: str) -> None:
    result = compare(changed("behavior.md", old, "Other text, 7."), FILES)
    assert (result.numbers, result.differences) == (11, ())


def test_the_published_report_equals_itself() -> None:
    published = read_published(PUBLISHED)
    assert len(published) == 10
    result = compare(published, published)
    assert result.differences == ()
    assert result.numbers > 10_000


def test_a_published_file_that_is_missing_is_an_error(tmp_path: Path) -> None:
    shutil.copytree(PUBLISHED, tmp_path / "copy")
    (tmp_path / "copy" / "farming.csv").unlink()
    with pytest.raises(OpenEvalError, match="farming.csv"):
        read_published(tmp_path / "copy")
    with pytest.raises(OpenEvalError, match="not a folder"):
        read_published(tmp_path / "absent")


def test_a_published_file_that_is_not_text_is_an_error(tmp_path: Path) -> None:
    shutil.copytree(PUBLISHED, tmp_path / "copy")
    (tmp_path / "copy" / "farming.csv").write_bytes(b"\xff")
    with pytest.raises(OpenEvalError, match="UTF-8"):
        read_published(tmp_path / "copy")
