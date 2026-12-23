# SPDX-License-Identifier: AGPL-3.0-or-later
from dataclasses import replace
from pathlib import Path

import pytest
from small import small_results

from open_evaluation import OpenEvalError
from open_evaluation.simulations.figures import draw_figures


def test_more_carry_fractions_than_colours_are_refused(tmp_path: Path) -> None:
    results = small_results()
    carrying = results.carrying
    fourth = tuple(replace(row, fraction=0.75) for row in carrying.curve if row.fraction == 0.5)
    more = replace(carrying, curve=carrying.curve + fourth)
    with pytest.raises(OpenEvalError, match="4 carry fractions"):
        draw_figures(replace(results, carrying=more), tmp_path)


def test_more_cross_rates_than_colours_are_refused(tmp_path: Path) -> None:
    results = small_results()
    first = results.isolation.rates[0]
    rates = tuple(replace(first, cross=cross) for cross in range(6))
    more = replace(results.isolation, rates=rates)
    with pytest.raises(OpenEvalError, match="6 cross-pool rates"):
        draw_figures(replace(results, isolation=more), tmp_path)
