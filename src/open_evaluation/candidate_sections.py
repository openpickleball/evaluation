# SPDX-License-Identifier: AGPL-3.0-or-later
"""The parts of a report that only a cycle with a candidate has (METHOD.md section 10).

This package cannot build any of them yet. Until it can, a cycle with a candidate
has no locked result, because its report would leave out what the method asks for.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace

from . import OpenEvalError
from .candidate import gives_ratings
from .change_caps import CAPS_FILE, CapMove, judge, moves_csv, report_moves
from .criteria import CapResult
from .cycle_data import CycleData
from .cycle_plan import ApprovedMove, CyclePlan, Rule

RATING_SHIFTS = "rating_shifts"
REQUIRED = (RATING_SHIFTS, "segments")
CHANGE_CAPS = "change_caps"
# What messages and the report call each part, in the order of the report.
DESCRIPTIONS = {
    RATING_SHIFTS: "the rating-shift summary",
    "segments": "the results by match type, club and rating band",
    CHANGE_CAPS: "the check of the change caps",
}


class SectionError(OpenEvalError):
    """The builder of a section gave something that its part cannot have."""


@dataclass(frozen=True)
class Section:
    """One part of the report. Only the change caps have a result in caps.

    body is Markdown. files are the CSV files that are published with the report,
    and private are the files that stay in the run's folder.

    The change caps are "broken" for every candidate that goes past one, and moves then has all
    of its moves past a cap. Whether the plan approves them is worked out here, so no builder
    says "approved", and its body has no words on it. within has the other moves, and all of
    them when no caps applied. The public table of the moves is made here from both.
    """

    title: str
    body: str
    files: dict[str, str]
    private: dict[str, bytes]
    caps: CapResult | None = None
    moves: tuple[CapMove, ...] = ()
    within: tuple[CapMove, ...] = ()


# The builder of each part, by the names in DESCRIPTIONS. Each gets the predictions of any
# candidate, and candidate_cfg for one with parameters only: see CycleData. A part that
# needs the ratings of another candidate has to refuse without them, never use cfg. A part
# with results by match has to leave out the numbers of a system that withheld.counts_only
# names, and those of the locked release on the matches of that system alone.
BUILDERS: dict[str, Callable[[CycleData], Section]] = {}
_READ_RATINGS: set[Callable] = set()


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


def reads_ratings[T: Callable](builder: T) -> T:
    """Mark a builder that cannot make its part without the ratings of the candidate."""
    _READ_RATINGS.add(builder)
    return builder


def _lacks_ratings(plan: CyclePlan) -> bool:
    """Whether the builder of the rating shifts needs ratings that the candidate does not give."""
    if plan.candidate is None or BUILDERS.get(RATING_SHIFTS) not in _READ_RATINGS:
        return False
    return not gives_ratings(plan.candidate)


def missing_for(plan: CyclePlan, *, tested: bool = True) -> tuple[str, ...]:
    """The parts that a report on this plan needs and that nothing here can build for it."""
    return with_lacking(plan, missing(plan.rule, tested=tested))


def with_lacking(plan: CyclePlan, parts: tuple[str, ...]) -> tuple[str, ...]:
    """These missing parts, and the rating shifts when the candidate gives no ratings."""
    lacking = (*parts, RATING_SHIFTS) if _lacks_ratings(plan) else parts
    return tuple(part for part in DESCRIPTIONS if part in lacking)


def build_sections(data: CycleData) -> tuple[Section, ...]:
    """The sections that the cycle's plan needs, without the missing ones."""
    tested = not data.untested
    lacking = missing_for(data.plan, tested=tested)
    parts = _required(data.plan.rule, tested)
    return tuple(_build(part, data) for part in parts if part not in lacking)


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


def with_approved(section: Section, approved: tuple[ApprovedMove, ...]) -> Section:
    """The check of the change caps as a report shows it, with its table.

    Its moves are compared with the approved ones here.
    """
    if section.caps == "broken" and approved and not section.moves:
        raise SectionError(
            f"{DESCRIPTIONS[CHANGE_CAPS]} found a broken cap and gave no move, so it cannot be "
            "compared with the moves that the plan approves"
        )
    body = "\n\n".join((section.body.strip(), *report_moves(section.moves, approved)))
    caps = judge(section.moves, approved) if section.moves else section.caps
    files = section.files | {CAPS_FILE: moves_csv(section.within, section.moves)}
    return replace(section, body=body, caps=caps, files=files)
