# SPDX-License-Identifier: AGPL-3.0-or-later
"""The parts of a report that only a cycle with a candidate has (METHOD.md section 10).

A cycle whose report would leave out what the method asks for has no locked result. That
is so for a candidate that is code in this repository and gives no ratings, and for a part
that nothing here can build.
"""

from collections.abc import Callable

from .candidate import gives_ratings
from .candidate_caps import build_change_caps
from .cycle_data import CycleData
from .cycle_plan import CyclePlan, InRepositoryCandidate, Rule
from .lopsided_teams import build_lopsided_teams
from .rating_shifts import build_rating_shifts
from .report_section import (
    CHANGE_CAPS,
    DESCRIPTIONS,
    RATING_SHIFTS,
    READ_RATINGS,
    REQUIRED,
    SEGMENTS,
    Section,
    SectionError,
    reads_ratings,
    with_approved,
)
from .segments import build_segments

__all__ = [
    "BUILDERS",
    "CHANGE_CAPS",
    "DESCRIPTIONS",
    "RATING_SHIFTS",
    "REQUIRED",
    "SEGMENTS",
    "Section",
    "SectionError",
    "build_sections",
    "lacks_ratings",
    "missing",
    "missing_for",
    "reads_ratings",
    "with_approved",
    "with_lacking",
]

# The builder of each part, by the names in DESCRIPTIONS. Each gets the predictions of any
# candidate, and candidate_cfg for one with parameters only: see CycleData. A part that
# needs the ratings of another candidate has to refuse without them, never use cfg. A part
# with results by match has to leave out the numbers of a system that withheld.counts_only
# names, and those of the locked release on the matches of that system alone. It also has to leave
# out the accuracy and the favourite-side bias of a system that withheld.favourites_hidden names.
BUILDERS: dict[str, Callable[[CycleData], Section]] = {
    RATING_SHIFTS: build_rating_shifts,
    SEGMENTS: build_segments,
    CHANGE_CAPS: build_change_caps,
}

# The part that one candidate in this repository has of its own, by the name of the candidate. It
# comes after the parts of the rule. No rule asks for it, so it is in none of the lists above.
OWN_BUILDERS: dict[str, Callable[[CycleData], Section]] = {"team-weight": build_lopsided_teams}


def _required(rule: Rule, tested: bool) -> tuple[str, ...]:
    match rule:
        case "none":
            return ()
        case "feature":
            return REQUIRED
        case "parameter-set":
            # The caps are a criterion, and a candidate that is not tested has none.
            return (*REQUIRED, CHANGE_CAPS) if tested else REQUIRED


def missing(rule: Rule, *, tested: bool = True) -> tuple[str, ...]:
    """The parts that the rule needs and that nothing here can build."""
    return tuple(part for part in _required(rule, tested) if part not in BUILDERS)


def lacks_ratings(plan: CyclePlan) -> bool:
    """Whether the builder of the rating shifts needs ratings that the candidate does not give."""
    if plan.candidate is None or BUILDERS.get(RATING_SHIFTS) not in READ_RATINGS:
        return False
    return not gives_ratings(plan.candidate)


def missing_for(plan: CyclePlan, *, tested: bool = True) -> tuple[str, ...]:
    """The parts that a report on this plan needs and that nothing here can build for it."""
    return with_lacking(plan, missing(plan.rule, tested=tested))


def with_lacking(plan: CyclePlan, parts: tuple[str, ...]) -> tuple[str, ...]:
    """These missing parts, and the rating shifts when the candidate gives no ratings."""
    lacking = (*parts, RATING_SHIFTS) if lacks_ratings(plan) else parts
    return tuple(part for part in DESCRIPTIONS if part in lacking)


def build_sections(data: CycleData) -> tuple[Section, ...]:
    """The sections that the cycle's plan needs, without the missing ones."""
    tested = not data.untested
    lacking = missing_for(data.plan, tested=tested)
    parts = _required(data.plan.rule, tested)
    found = [_build(part, data) for part in parts if part not in lacking]
    candidate = data.plan.candidate
    if isinstance(candidate, InRepositoryCandidate) and candidate.name in OWN_BUILDERS:
        own = OWN_BUILDERS[candidate.name](data)
        if own.caps is not None or own.moves or own.within:
            raise SectionError(f"the part {own.title} gave a result of the change caps")
        found.append(own)
    return tuple(found)


def _build(part: str, data: CycleData) -> Section:
    section = BUILDERS[part](data)
    if part == CHANGE_CAPS and section.caps is None:
        raise SectionError(f"{DESCRIPTIONS[part]} gave no result")
    if part != CHANGE_CAPS and (section.caps is not None or section.within):
        raise SectionError(
            f"{DESCRIPTIONS[part]} gave a result of the change caps, "
            f"and only {DESCRIPTIONS[CHANGE_CAPS]} can"
        )
    if section.caps == "approved":
        raise SectionError(f"{DESCRIPTIONS[part]} cannot say itself that a move is approved")
    if section.moves and section.caps != "broken":
        raise SectionError(f"{DESCRIPTIONS[part]} gave moves past a cap, and no broken cap")
    return section if part != CHANGE_CAPS else with_approved(section, data.plan.approved_moves)
