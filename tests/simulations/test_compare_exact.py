# SPDX-License-Identifier: AGPL-3.0-or-later
"""The comparison accepts no difference at all, however small."""

import pytest

from open_evaluation.simulations.compare import compare

FILES = {
    "behavior.md": """# Title

### Carrying

Clipped to 2.5 to 5.5, with a gain of -0.001.

| f | Error |
| --- | --- |
| 0.5 | +0.285 |
""",
    "carrying.csv": "carry_fraction,night,error\n0.5,1,-0.000001\n0.5,2,0.300000\n",
}


@pytest.mark.parametrize(
    ("name", "old", "new"),
    [
        ("behavior.md", "2.5 to", "2.6 to"),
        ("behavior.md", "| 0.5 |", "| 0.6 |"),
        ("behavior.md", "+0.285", "+0.286"),
        ("behavior.md", "+0.285", "0.285"),
        ("behavior.md", "-0.001", "0.000"),
        ("carrying.csv", "0.5,1,", "0.6,1,"),
        ("carrying.csv", "-0.000001", "-0.000000"),
        ("carrying.csv", "0.300000", "0.300001"),
    ],
)
def test_a_small_change_is_a_difference(name: str, old: str, new: str) -> None:
    assert FILES[name].count(old) == 1
    changed = FILES | {name: FILES[name].replace(old, new)}
    assert len(compare(changed, FILES).differences) == 1
    assert len(compare(FILES, changed).differences) == 1
