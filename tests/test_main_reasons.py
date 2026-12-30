# SPDX-License-Identifier: AGPL-3.0-or-later
"""The report says which numbers of the main tables are withheld, and why (METHOD.md, section 7)."""

from collections.abc import Iterator

import pytest

from few_matches import Publisher, make_parts, part
from main_data import (
    CANDIDATE,
    DEFAULTS,
    MANY,
    ROUNDING,
    calls,
    main_cycle,
    near_to,
    turned_in,
    varied,
)
from open_evaluation.cycle_data import CycleData
from open_evaluation.rows import compare_candidate
from open_evaluation.withheld import counts_only, favourites_hidden, why_counts_only
from score_repo import FEW, ScorePlace, copy_scoring
from test_live_frozen_few import LAST, frozen, groups, published

OURS = [varied(n) for n in range(MANY)]
APART = [one + 0.02 for one in OURS]
SHARES = [0.51 + 0.003 * n for n in range(MANY)]
BASELINES = "The locked release against the baselines"
COMPARED = "The candidate against the locked release"


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("reasons")))


@pytest.fixture(autouse=True)
def parts(monkeypatch: pytest.MonkeyPatch) -> None:
    make_parts(monkeypatch)


def half_even() -> tuple[list[float], list[float | None]]:
    """The locked release called 60 matches even. The other side declined 41, one not even."""
    gone = {0, *range(60, 100)}
    return (
        [varied(n) if n < 60 else 0.5 for n in range(MANY)],
        [None if n in gone else varied(n) + 0.02 for n in range(MANY)],
    )


def cycles() -> dict[str, CycleData]:
    """A cycle for each reason, with the defaults in it, and with the candidate."""
    even, few = half_even()
    close, share = near_to(OURS, 3, 0), {"locked": SHARES}
    return {
        "few_not_even": main_cycle(even, few),
        "own_even": main_cycle(OURS, calls(3, ROUNDING)),
        "same_chance": main_cycle(OURS, close),
        "same_share": main_cycle(OURS, APART, shares=share | {"default": near_to(SHARES, 3, 0)}),
        "candidate_chance": main_cycle(OURS, APART, near_to(APART, 3, 0)),
        "candidate_share": main_cycle(
            OURS,
            APART,
            [one + 0.01 for one in OURS],
            shares={"candidate": near_to([0.65] * MANY, 3, 0)},
        ),
    }


WORDS = {
    "few_not_even": "leaving out the matches that the locked release called even",
    "own_even": "it called nearly all of these matches even",
    "same_chance": "it gave nearly all of these matches the same chance as the locked release",
    "same_share": "expected the same share of the points as the locked release",
    "candidate_chance": "its chances and those of the candidate differ in only a few",
    "candidate_share": "its expected shares of the points and those of the candidate differ in",
}


@pytest.mark.parametrize("reason", list(WORDS))
def test_the_section_of_the_baselines_gives_the_reason(reason: str, publisher: Publisher) -> None:
    data = cycles()[reason]
    assert why_counts_only(data) == {DEFAULTS: reason}
    assert counts_only(data) == {DEFAULTS}
    found = publisher(data)
    text = part(found.text, BASELINES)
    assert WORDS[reason] in text
    predicted = sum(one.match_id in data.default for one in data.scored)
    counts = f"{predicted} scored matches predicted and {MANY - predicted} declined"
    assert f"Counts only: {counts}, because" in text
    assert f"Matches: {MANY}, all the scored matches. Every row is scored on them but" in text
    assert "would give the results of a few matches" in text
    assert "Every row is scored on the same ones" not in text


def test_the_section_of_the_candidate_gives_the_reason(publisher: Publisher) -> None:
    even, few = half_even()
    close, shares = near_to(OURS, 3, 0), {"locked": SHARES, "candidate": near_to(SHARES, 3, 0)}
    for reason, data in {
        "few_not_even": main_cycle(even, [0.8] * MANY, few),
        "own_even": main_cycle(OURS, APART, calls(3, ROUNDING)),
        "same_chance": main_cycle(OURS, APART, close),
        "same_share": main_cycle(OURS, APART, [one + 0.04 for one in OURS], shares=shares),
    }.items():
        assert why_counts_only(data) == {CANDIDATE: reason}
        found = publisher(data)
        for title in (COMPARED, "Criteria"):
            text = part(found.text, title)
            assert "The numbers of the candidate are withheld, because" in text
            assert WORDS[reason] in text
        assert "would give the results of those few matches" in part(found.text, COMPARED)


def test_live_against_frozen_names_the_other_scores_too(publisher: Publisher) -> None:
    few = {name: 0.5 for names in groups().values() for name in names}
    few |= {name: 0.9 - n / 1000 for n, name in enumerate(groups()[LAST][:3])}
    why = "It can also mean that these numbers, together with the other Brier scores of this report"
    assert why in published(publisher, few).text
    assert why not in published(publisher, frozen({LAST: 100})).text


def test_the_first_reason_is_that_of_the_matches_it_predicted() -> None:
    none = [None] * MANY
    assert why_counts_only(main_cycle(OURS, none)) == {DEFAULTS: "few_predicted"}
    declined = [None if n < 3 else one for n, one in enumerate(APART)]
    assert why_counts_only(main_cycle(OURS, declined)) == {DEFAULTS: "few_declined"}
    assert why_counts_only(main_cycle(OURS, APART, declined)) == {CANDIDATE: "few_declined"}
    # Each declined enough, and the two sets are one match apart.
    default = [None if n < 30 else one for n, one in enumerate(APART)]
    candidate = [None if n < 31 else one for n, one in enumerate(OURS)]
    candidate = [None if one is None else one + 0.01 for one in candidate]
    assert why_counts_only(main_cycle(OURS, default, candidate)) == {DEFAULTS: "together"}


def test_the_two_together_are_tested_without_the_even_matches_too() -> None:
    """The sets of the two are 25 matches apart, and the locked release called 24 of them even."""
    ours = [varied(n) if n < 60 else 0.5 for n in range(MANY)]
    default = [None if n < 25 else varied(n) + 0.02 for n in range(MANY)]
    candidate = [None if n < 24 or 60 <= n < 84 else varied(n) + 0.01 for n in range(MANY)]
    assert why_counts_only(main_cycle(ours, default, candidate)) == {DEFAULTS: "together"}
    # With all of the matches that are apart called even, nothing is told.
    candidate = [None if n < 25 or 60 <= n < 84 else varied(n) + 0.01 for n in range(MANY)]
    assert why_counts_only(main_cycle(ours, default, candidate)) == {}


# The numbers by favourite.


def test_the_report_says_that_the_accuracy_of_the_defaults_is_withheld(
    publisher: Publisher,
) -> None:
    text = publisher(main_cycle(OURS, turned_in(OURS, 3))).text
    why = "because beside those of the locked release they would tell how a few matches ended"
    said = f"Its accuracy and its favourite-side bias are withheld, {why}"
    assert said in part(text, BASELINES)
    bias = part(text, "Favourite-side bias")
    row = f"| Engine defaults, against their expected share | {MANY} | withheld | withheld |"
    assert row in bias
    assert "The bias of the engine's defaults is withheld, because beside that of" in bias
    # Nothing is said of it in a report that has these numbers.
    shown = publisher(main_cycle(OURS, APART)).text
    assert "withheld" not in part(shown, BASELINES) + part(shown, "Favourite-side bias")


def test_it_names_the_candidate_when_the_defaults_give_way_to_it(publisher: Publisher) -> None:
    candidate = [one + 0.005 for one in turned_in(OURS, 43)]
    data = main_cycle(OURS, turned_in(OURS, 40), candidate)
    assert favourites_hidden(data) == {DEFAULTS}
    text = part(publisher(data).text, BASELINES)
    assert "beside those of the locked release and of the candidate they would tell" in text


@pytest.mark.parametrize("deviation", [False, True])
def test_the_report_says_that_the_accuracy_of_the_candidate_is_withheld(
    deviation: bool, publisher: Publisher
) -> None:
    data = main_cycle(OURS, APART, turned_in(OURS, 3))
    found = publisher(data, deviation=deviation)
    text = part(found.text, COMPARED)
    assert (
        "The candidate's accuracy and favourite-side bias are withheld, because beside those of "
        "the locked release they would tell how a few matches ended." in text
    )
    [row] = [line for line in text.splitlines() if line.startswith("| Accuracy ")]
    assert row.endswith("| withheld |") and row.count("withheld") == 1
    # Its other numbers are there, and so is the test of it.
    [row] = [line for line in text.splitlines() if line.startswith("| Brier score ")][:1]
    assert "withheld" not in row
    assert "The numbers of the candidate are withheld" not in found.text
    if not deviation:
        assert len(found.result.decision.criteria) == 3
    plain = publisher(main_cycle(OURS, APART, [one + 0.01 for one in OURS]), deviation=deviation)
    assert "accuracy and favourite-side bias are withheld" not in plain.text


def test_a_comparison_keeps_what_only_the_criteria_may_read() -> None:
    comparison = compare_candidate(main_cycle(OURS, APART, turned_in(OURS, 3)), FEW)
    assert comparison.favourites_withheld and not comparison.withheld
    assert comparison.candidate["accuracy"].value is not None
    shown = comparison.shown()
    assert shown == shown.shown()
    names = {name for name, one in shown.candidate.items() if one.withheld}
    assert names == {"accuracy", "favourite_bias"}
    assert shown.locked == comparison.locked
    assert shown.differences == comparison.differences
