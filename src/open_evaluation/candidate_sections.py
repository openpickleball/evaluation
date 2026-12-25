# SPDX-License-Identifier: AGPL-3.0-or-later
"""The parts of a report that only a cycle with a candidate has (METHOD.md section 10).

This package cannot build any of them yet. Until it can, a cycle with a candidate
has no locked result, because its report would leave out what the method asks for.
"""

from collections.abc import Callable
from dataclasses import dataclass

from . import OpenEvalError
from .criteria import CapResult
from .cycle_data import CycleData
from .cycle_plan import Rule

REQUIRED = ("rating_shifts", "segments")
CHANGE_CAPS = "change_caps"
# What messages and the report call each part, in the order of the report.
DESCRIPTIONS = {
    "rating_shifts": "the rating-shift summary",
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
    """

    title: str
    body: str
    files: dict[str, str]
    private: dict[str, bytes]
    caps: CapResult | None = None


# The builder of each part, by the names in DESCRIPTIONS. Each gets the predictions of any
# candidate, and candidate_cfg for one with parameters only: see CycleData. A part that
# needs the ratings of another candidate has to refuse without them, never use cfg. A part
# with results by match has to leave out the numbers of a system that withheld.counts_only
# names, and those of the locked release on the matches of that system alone.
BUILDERS: dict[str, Callable[[CycleData], Section]] = {}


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


def build_sections(data: CycleData) -> tuple[Section, ...]:
    """The sections that the cycle's rule needs, without the missing ones."""
    parts = _required(data.plan.rule, tested=not data.untested)
    return tuple(_build(part, data) for part in parts if part in BUILDERS)


def _build(part: str, data: CycleData) -> Section:
    section = BUILDERS[part](data)
    if part == CHANGE_CAPS and section.caps is None:
        raise SectionError(f"{DESCRIPTIONS[part]} gave no result")
    if part != CHANGE_CAPS and section.caps is not None:
        raise SectionError(
            f"{DESCRIPTIONS[part]} gave a result of the change caps, "
            f"and only {DESCRIPTIONS[CHANGE_CAPS]} can"
        )
    return section
