# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the builder of a part of a candidate's report gives (METHOD.md section 10).

candidate_sections has the builders, and each builder needs what is here.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace

from . import OpenEvalError
from .change_caps import CAPS_FILE, CapMove, judge, moves_csv, report_moves
from .criteria import CapResult
from .cycle_plan import ApprovedMove

RATING_SHIFTS = "rating_shifts"
SEGMENTS = "segments"
REQUIRED = (RATING_SHIFTS, SEGMENTS)
CHANGE_CAPS = "change_caps"
# What messages and the report call each part, in the order of the report.
DESCRIPTIONS = {
    RATING_SHIFTS: "the rating-shift summary",
    SEGMENTS: "the results by match type, club and rating band",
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


READ_RATINGS: set[Callable] = set()


def reads_ratings[T: Callable](builder: T) -> T:
    """Mark a builder that cannot make its part without the ratings of the candidate."""
    READ_RATINGS.add(builder)
    return builder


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
