# SPDX-License-Identifier: AGPL-3.0-or-later
"""A label that is a whole number on paper is that number in the code.

The knots, the bins and the levels of the study cut at whole numbers, so the last bit of a
float must not decide on which side a label falls.
"""

from open_engine import MatchType

from open_evaluation.simulations.labels import LABELS, Facts, LabelEngine, label_values
from open_evaluation.simulations.league import night_date
from open_evaluation.simulations.noisy_league import entered_match
from open_evaluation.simulations.rating import V1


def by_name(facts: Facts) -> dict[str, float]:
    return dict(zip((label.name for label in LABELS), label_values(facts), strict=True))


def test_rd_alone_is_exactly_100_at_the_floor() -> None:
    live = LabelEngine(V1.cfg)
    for at in range(120):
        teams = (("A", "B"), ("C", "D"))
        live.record(entered_match(0, at, *teams, ((11, 9),), MatchType.LEAGUE))
    assert live.state("A").rd == V1.cfg.rd_min
    assert by_name(live.facts("A", night_date(0)))["RD alone"] == 100.0


def test_a_product_that_is_60_on_paper_is_established() -> None:
    # 78 x (1 - 0.75 x 4 / 13) = 60
    facts = Facts(
        present=78.0,
        faster=(78.0, 78.0, 78.0),
        certainty=78.0,
        matches=13,
        partner_share=0.25,
        self_reported_share=4 / 13,
        lean=0.0,
        flagged=False,
        connected=True,
    )
    assert by_name(facts)["self-reported share, 0.75"] == 60.0
