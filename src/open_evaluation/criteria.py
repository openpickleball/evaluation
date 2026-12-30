# SPDX-License-Identifier: AGPL-3.0-or-later
"""The release rules of METHOD.md section 9, and the sentences that report them.

Every sentence has the words of that section. None says that a candidate, a cycle
or OPEN passed, because one criterion alone decides nothing.
"""

from dataclasses import dataclass
from typing import Literal

from .cycle_plan import Rule
from .intervals import Interval

CapResult = Literal["within", "approved", "broken", "none"]
CriterionName = Literal["gain", "non_inferiority", "change_caps", "stated_reason"]
# With too_few_matches the candidate was not tested. The sentence says why.
Outcome = Literal[
    "no_candidate", "too_few_matches", "does_not_ship", "superseded", "evidence", "ships"
]

# A lower bound must be above its bar. One exactly at the bar is not enough.
NON_INFERIORITY_BAR = -0.005
GAIN_BAR = 0.0

NOT_WORSE = "The candidate was not worse than the locked release by more than 0.005 in Brier score."
NOT_SHOWN_NOT_WORSE = (
    "The data did not show that the candidate is not worse than the locked release by more than "
    "0.005 in Brier score. This does not show that the candidate is worse."
)
GAIN_ON_BRIER = (
    "The candidate's Brier score was better than the locked release's, "
    "with a 95% lower bound above 0."
)
GAIN_ON_LOG_LOSS = (
    "The candidate's log loss was better than the locked release's, with a 95% lower bound above 0."
)
GAIN_ON_BOTH = (
    "The candidate's Brier score and log loss were better than the locked release's, "
    "with a 95% lower bound above 0."
)
NO_GAIN = (
    "The data did not show that the candidate's Brier score or log loss is better than the "
    "locked release's."
)
WITHIN_CAPS = "The candidate stayed within the change caps in force at the lock."
APPROVED_MOVES = (
    "The candidate moved past the change caps in force at the lock, only by moves that the "
    "maintainer approved before the lock."
)
BROKE_CAPS = "The candidate broke the change caps in force at the lock."
NO_CAPS = "No change caps applied at the lock."
STATED_REASON = "The cycle plan gave this reason for the change:"
# These three take the name of the rule.
SHIPS = "Under the {rule} rule, the candidate ships."
DOES_NOT_SHIP = "Under the {rule} rule, the candidate does not ship."
EVIDENCE = (
    "The candidate met every criterion of the {rule} rule. This is evidence for an engine change, "
    "not a ship; a later engine release that reproduces these predictions can ship without a new "
    "cycle, if this candidate's locked release is still the current release when its "
    "engine-release pull request merges."
)
TOO_FEW = (
    "Fewer than 20 matches were scored, so the candidate was not tested. It does not ship and "
    "can be tested again in a later cycle."
)
TOO_FEW_BY_BOTH = (
    "Fewer than 20 of the scored matches were predicted by both the candidate and the locked "
    "release, so the candidate was not tested. It does not ship and can be tested again in a "
    "later cycle."
)
NEARLY_ALL_EVEN = (
    "The locked release called nearly all of the scored matches even, so its numbers would tell "
    "how the few others ended. The candidate was not tested. It does not ship and can be tested "
    "again in a later cycle."
)
SUPERSEDED = (
    "The release this candidate was tested against is no longer the current release, so the "
    "candidate does not ship and will be retested."
)


@dataclass(frozen=True)
class Criterion:
    """One criterion of a rule. passed is None when nothing was there to test.

    outside is the plan's own text, which belongs after the sentence. It must be
    escaped before it is shown.
    """

    name: CriterionName
    passed: bool | None
    sentence: str
    outside: str | None = None


@dataclass(frozen=True)
class Decision:
    """What a cycle decides. Only a run on what the lock fixed may show the sentences."""

    criteria: tuple[Criterion, ...]
    outcome: Outcome
    outcome_sentence: str | None


def not_tested(rule: Rule, sentence: str) -> Decision:
    """The decision of a cycle that cannot test a candidate (sections 3 and 7)."""
    if rule == "none":
        return Decision((), "no_candidate", None)
    return Decision((), "too_few_matches", sentence)


def decide(
    *,
    rule: Rule,
    brier: Interval | None,
    log_loss: Interval | None,
    caps: CapResult | None,
    reason: str | None,
    ships_directly: bool,
    still_current: bool,
) -> Decision:
    """The decision of a rule. brier and log_loss are locked release minus candidate.

    They are the two-way intervals. None means that the matches are on too few
    dates for an interval, which meets no bar. caps counts for the rule parameter-set only,
    and reason for the rule feature only. Each must be there for its rule: ValueError otherwise.
    """
    criteria = _criteria(rule, brier, log_loss, caps, reason)
    if not criteria:
        return Decision((), "no_candidate", None)
    if any(criterion.passed is False for criterion in criteria):
        return Decision(criteria, "does_not_ship", DOES_NOT_SHIP.format(rule=rule))
    if not still_current:
        return Decision(criteria, "superseded", SUPERSEDED)
    if not ships_directly:
        return Decision(criteria, "evidence", EVIDENCE.format(rule=rule))
    return Decision(criteria, "ships", SHIPS.format(rule=rule))


def _criteria(
    rule: Rule,
    brier: Interval | None,
    log_loss: Interval | None,
    caps: CapResult | None,
    reason: str | None,
) -> tuple[Criterion, ...]:
    match rule:
        case "none":
            return ()
        case "feature":
            return (_non_inferiority(brier), _stated_reason(reason))
        case "parameter-set":
            return (_gain(brier, log_loss), _non_inferiority(brier), _change_caps(caps))
        case _:
            raise ValueError(f"there is no rule {rule}")


def _is_above(interval: Interval | None, bar: float) -> bool:
    """Whether the lower bound clears the bar."""
    # A numpy number compares to its own kind of bool, which is never the False that is looked for.
    return interval is not None and bool(interval.low > bar)


def _non_inferiority(brier: Interval | None) -> Criterion:
    passed = _is_above(brier, NON_INFERIORITY_BAR)
    return Criterion("non_inferiority", passed, NOT_WORSE if passed else NOT_SHOWN_NOT_WORSE)


def _gain(brier: Interval | None, log_loss: Interval | None) -> Criterion:
    match (_is_above(brier, GAIN_BAR), _is_above(log_loss, GAIN_BAR)):
        case (True, True):
            return Criterion("gain", True, GAIN_ON_BOTH)
        case (True, False):
            return Criterion("gain", True, GAIN_ON_BRIER)
        case (False, True):
            return Criterion("gain", True, GAIN_ON_LOG_LOSS)
        case _:
            return Criterion("gain", False, NO_GAIN)


def _change_caps(caps: CapResult | None) -> Criterion:
    match caps:
        case "within":
            return Criterion("change_caps", True, WITHIN_CAPS)
        case "approved":
            return Criterion("change_caps", True, APPROVED_MOVES)
        case "broken":
            return Criterion("change_caps", False, BROKE_CAPS)
        case "none":
            return Criterion("change_caps", None, NO_CAPS)
        case _:
            raise ValueError("the rule parameter-set needs the result of the change caps")


def _stated_reason(reason: str | None) -> Criterion:
    # The reader of cycle.json refuses a feature without one, and no sentence reports it.
    if reason is None or not reason.strip():
        raise ValueError("the rule feature needs the reason that the plan states")
    return Criterion("stated_reason", True, STATED_REASON, reason)
