# SPDX-License-Identifier: AGPL-3.0-or-later
"""The rules of METHOD.md section 9, at every bar and for every combination of inputs."""

import itertools
import math
import re
from pathlib import Path

import pytest

from open_evaluation import criteria
from open_evaluation.criteria import CapResult, Decision, Outcome, decide
from open_evaluation.cycle_plan import Rule
from open_evaluation.intervals import Interval

ROOT = Path(__file__).parent.parent
REASON = "It reads a score that was read wrongly."
UP, DOWN = math.inf, -math.inf


def low(value: float) -> Interval:
    """An interval with this lower bound. Nothing else of it may decide."""
    return Interval(estimate=0.5, low=value, high=1.0)


def feature(brier: Interval | None, **changes: object) -> Decision:
    given = {"reason": REASON, "ships_directly": True, "still_current": True} | changes
    return decide(rule="feature", brier=brier, log_loss=low(-1.0), caps=None, **given)


def parameter_set(
    brier: Interval | None, log_loss: Interval | None, caps: CapResult | None = "within"
) -> Decision:
    return decide(
        rule="parameter-set",
        brier=brier,
        log_loss=log_loss,
        caps=caps,
        reason=None,
        ships_directly=True,
        still_current=True,
    )


def passed(decision: Decision) -> dict[str, bool | None]:
    return {criterion.name: criterion.passed for criterion in decision.criteria}


def sentences(decision: Decision) -> list[str]:
    return [criterion.sentence for criterion in decision.criteria]


@pytest.mark.parametrize(
    ("bound", "expected"),
    [
        (-0.005, False),
        (math.nextafter(-0.005, UP), True),
        (math.nextafter(-0.005, DOWN), False),
        (math.nan, False),
    ],
)
def test_non_inferiority_needs_a_bound_above_its_bar(bound: float, expected: bool) -> None:
    decision = feature(low(bound))
    assert passed(decision) == {"non_inferiority": expected, "stated_reason": True}
    assert decision.outcome == ("ships" if expected else "does_not_ship")
    assert passed(parameter_set(low(bound), low(1.0)))["non_inferiority"] is expected


@pytest.mark.parametrize(
    ("bound", "expected"),
    [
        (0.0, False),
        (-0.0, False),
        (math.nextafter(0.0, UP), True),
        (math.nextafter(0.0, DOWN), False),
        (math.nan, False),
    ],
)
def test_a_gain_needs_a_bound_above_zero_on_either_metric(bound: float, expected: bool) -> None:
    for brier, log_loss in ((bound, -0.001), (-0.001, bound)):
        decision = parameter_set(low(brier), low(log_loss))
        assert passed(decision) == {
            "gain": expected,
            # A bound that is not a number passes nothing.
            "non_inferiority": not math.isnan(brier),
            "change_caps": True,
        }
        assert decision.outcome == ("ships" if expected else "does_not_ship")


def test_no_interval_passes_no_bar() -> None:
    assert passed(feature(None))["non_inferiority"] is False
    assert passed(parameter_set(None, None)) == {
        "gain": False,
        "non_inferiority": False,
        "change_caps": True,
    }
    # A gain on log loss does not stand in for the Brier bar.
    decision = parameter_set(None, low(0.1))
    assert passed(decision)["gain"] is True
    assert decision.outcome == "does_not_ship"


def test_the_sentence_of_a_gain_names_the_metrics_that_show_it() -> None:
    above, below = low(0.001), low(-0.001)
    assert sentences(parameter_set(above, below))[0] == criteria.GAIN_ON_BRIER
    assert sentences(parameter_set(below, above))[0] == criteria.GAIN_ON_LOG_LOSS
    assert sentences(parameter_set(above, above))[0] == criteria.GAIN_ON_BOTH
    assert sentences(parameter_set(below, below))[0] == criteria.NO_GAIN


def test_the_change_caps_stop_a_candidate_only_when_broken() -> None:
    found = {
        caps: parameter_set(low(0.001), low(0.001), caps) for caps in ("within", "broken", "none")
    }
    results = {caps: passed(decision)["change_caps"] for caps, decision in found.items()}
    assert results == {"within": True, "broken": False, "none": None}
    assert {caps: sentences(decision)[-1] for caps, decision in found.items()} == {
        "within": criteria.WITHIN_CAPS,
        "broken": criteria.BROKE_CAPS,
        "none": criteria.NO_CAPS,
    }
    assert [decision.outcome for decision in found.values()] == ["ships", "does_not_ship", "ships"]


def test_a_parameter_set_without_a_result_of_the_caps_is_an_error() -> None:
    with pytest.raises(ValueError, match="change caps"):
        parameter_set(low(0.001), low(0.001), None)


@pytest.mark.parametrize("reason", [None, "", " \n"])
def test_a_feature_without_a_reason_is_an_error(reason: str | None) -> None:
    with pytest.raises(ValueError, match="reason"):
        feature(low(0.0), reason=reason)


def test_an_unknown_rule_is_an_error_and_not_a_cycle_without_a_candidate() -> None:
    with pytest.raises(ValueError, match="no rule"):
        decide(
            rule="parameter_set",
            brier=None,
            log_loss=None,
            caps="within",
            reason=REASON,
            ships_directly=True,
            still_current=True,
        )


def test_only_the_stated_reason_holds_text_from_outside() -> None:
    [non_inferiority, stated] = feature(low(0.0)).criteria
    assert (non_inferiority.sentence, non_inferiority.outside) == (criteria.NOT_WORSE, None)
    assert (stated.sentence, stated.outside) == (criteria.STATED_REASON, REASON)
    assert all(one.outside is None for one in parameter_set(low(1.0), low(1.0)).criteria)


def expected_outcome(
    rule: Rule,
    brier: float | None,
    log_loss: float | None,
    caps: CapResult,
    ships_directly: bool,
    still_current: bool,
) -> Outcome:
    """Section 9 written again as one table, with bounds that are clear of both bars."""
    if rule == "none":
        return "no_candidate"
    meets = brier in (-0.004, 0.001)
    if rule == "parameter-set":
        meets = meets and 0.001 in (brier, log_loss) and caps != "broken"
    match (meets, still_current, ships_directly):
        case (False, _, _):
            return "does_not_ship"
        case (_, False, _):
            return "superseded"
        case (_, _, False):
            return "evidence"
        case _:
            return "ships"


def test_every_combination_of_inputs_gives_its_outcome() -> None:
    bounds = (None, -0.006, -0.004, 0.001)
    rules: tuple[Rule, ...] = ("none", "feature", "parameter-set")
    caps: tuple[CapResult, ...] = ("within", "broken", "none")
    truth = (True, False)
    seen = set()
    for rule, brier, log_loss, cap, direct, current in itertools.product(
        rules, bounds, bounds, caps, truth, truth
    ):
        decision = decide(
            rule=rule,
            brier=None if brier is None else low(brier),
            log_loss=None if log_loss is None else low(log_loss),
            caps=cap if rule == "parameter-set" else None,
            reason=REASON,
            ships_directly=direct,
            still_current=current,
        )
        expected = expected_outcome(rule, brier, log_loss, cap, direct, current)
        assert decision.outcome == expected, (rule, brier, log_loss, cap, direct, current)
        texts = {
            "no_candidate": None,
            "does_not_ship": f"Under the {rule} rule, the candidate does not ship.",
            "superseded": criteria.SUPERSEDED,
            "evidence": criteria.EVIDENCE.format(rule=rule),
            "ships": f"Under the {rule} rule, the candidate ships.",
        }
        assert decision.outcome_sentence == texts[expected]
        assert bool(decision.criteria) == (rule != "none")
        seen.add((rule, expected))
    assert len(seen) == 9


def normalised(text: str) -> str:
    for curly, plain in {"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"'}.items():
        text = text.replace(curly, plain)
    return " ".join(text.split())


def section_9() -> str:
    text = (ROOT / "METHOD.md").read_text()
    found = re.search(r"^## 9\. .*?(?=^## )", text, re.MULTILINE | re.DOTALL)
    assert found is not None
    return normalised(found[0])


@pytest.mark.parametrize(
    "sentence",
    [
        criteria.NOT_WORSE,
        criteria.NOT_SHOWN_NOT_WORSE,
        criteria.GAIN_ON_BRIER,
        criteria.NO_GAIN,
        criteria.WITHIN_CAPS,
        criteria.BROKE_CAPS,
        criteria.NO_CAPS,
        criteria.SHIPS.format(rule="feature"),
        criteria.DOES_NOT_SHIP.format(rule="feature"),
        criteria.EVIDENCE.format(rule="[feature|parameter-set]"),
        criteria.SUPERSEDED,
    ],
)
def test_each_sentence_is_in_the_method_word_for_word(sentence: str) -> None:
    assert f'"{sentence}"' in section_9()


def test_the_other_sentences_are_built_from_the_methods_words() -> None:
    method = section_9()
    assert f'"{criteria.STATED_REASON} ..."' in method
    assert f'"{criteria.GAIN_ON_BRIER}" (or "log loss", or both, as the case may be)' in method
    assert (
        criteria.GAIN_ON_BRIER.replace("Brier score was", "log loss was")
        == criteria.GAIN_ON_LOG_LOSS
    )
    both = criteria.GAIN_ON_BRIER.replace("Brier score was", "Brier score and log loss were")
    assert both == criteria.GAIN_ON_BOTH
    ships = criteria.DOES_NOT_SHIP.format(rule="feature")
    assert f'"{ships}" (and the same with "parameter-set rule")' in method


def test_no_sentence_says_that_anything_passed() -> None:
    constants = [value for name, value in vars(criteria).items() if name.isupper()]
    texts = [value for value in constants if isinstance(value, str)]
    assert len(texts) == 17
    for text in texts:
        assert not re.search(r"\bpass", text, re.IGNORECASE), text
