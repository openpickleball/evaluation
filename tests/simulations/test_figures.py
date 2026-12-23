# SPDX-License-Identifier: AGPL-3.0-or-later
from pathlib import Path

from small import small_results

from open_evaluation.simulations.figures import draw_figures

PUBLISHED = Path(__file__).parents[2] / "reports" / "behavior-2026-11"


def size(path: Path) -> bytes:
    """The width and height in the header of a PNG file."""
    content = path.read_bytes()
    assert content.startswith(b"\x89PNG\r\n\x1a\n")
    return content[16:24]


def test_the_figures_are_the_published_ones_without_the_real_data(tmp_path: Path) -> None:
    drawn = draw_figures(small_results(), tmp_path)
    published = {path.name for path in PUBLISHED.glob("*.png")} - {"real-drift.png"}
    assert set(drawn) == {path.name for path in tmp_path.iterdir()} == published
    for name in published - {"ranking-recovery.png"}:
        assert size(tmp_path / name) == size(PUBLISHED / name)
