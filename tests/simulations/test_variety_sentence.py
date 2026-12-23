# SPDX-License-Identifier: AGPL-3.0-or-later
from dataclasses import replace

from open_engine import MatchType
from small import SMALL_GAMING, small_results

from open_evaluation.simulations.gaming import replicate_padding, summarize_padding
from open_evaluation.simulations.rating import PUBLISHED
from open_evaluation.simulations.report import markdown


def variety_text(count: int) -> str:
    """The report when T has met this many players in one of 20 replicates, in one arm."""
    first, second = replicate_padding(0, 0, SMALL_GAMING, PUBLISHED)
    arm = (MatchType.LEAGUE, 4)
    low = replace(
        first,
        collusion=first.collusion | {arm: replace(first.collusion[arm], variety_after=count)},
    )
    runs = [(low, second), *[(first, second)] * 19]
    padding = summarize_padding(runs, SMALL_GAMING, PUBLISHED)
    # The 10th percentile does not see one replicate of 20.
    assert min(row.variety_after.p10 for row in padding.collusion) >= 12
    return markdown(replace(small_results(), padding=padding))


def test_one_replicate_below_the_target_is_not_called_full_variety() -> None:
    assert "so T's factor is 1 throughout" in variety_text(12)
    assert "so T's factor is 1 throughout" not in variety_text(11)
    assert "T's count falls below the target of 12 in some replicates." in variety_text(11)
