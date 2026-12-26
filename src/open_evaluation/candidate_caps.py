# SPDX-License-Identifier: AGPL-3.0-or-later
"""The part of a report on the change caps of a parameter-set candidate (METHOD.md section 10).

It says how far the candidate moved each setting. What follows from a move past a cap is worked
out in candidate_sections, from the moves that the plan of the lock approves.
"""

from .candidate import start_settings
from .candidate_sections import CHANGE_CAPS, DESCRIPTIONS, Section, SectionError
from .change_caps import span
from .cycle_data import CycleData
from .engine_caps import Compared, caps_of, compare
from .report_text import code, paragraph, table

_TITLE = "Change caps"


def build_change_caps(data: CycleData) -> Section:
    """The check of the change caps of the release in the lock, whatever release runs."""
    version, settings = data.locked_version, data.candidate_settings
    if version is None or settings is None or data.plan.candidate is None:
        raise SectionError(
            f"{DESCRIPTIONS[CHANGE_CAPS]} needs the engine version in the lock and the settings "
            "of the candidate"
        )
    caps = caps_of(version)
    if caps is None:
        text = paragraph(f"Engine {version}, the release in the lock, has no change caps.")
        return Section(_TITLE, text, {}, {}, "none")
    found = compare(caps, start_settings(data.plan.candidate, data.cfg), settings)
    intro = paragraph(
        f"This check uses the change caps of engine {version}, the release in the lock. A cap "
        "is the most that one change may move a setting."
    )
    body = "\n\n".join((intro, *_moves(found)))
    return Section(_TITLE, body, {}, {}, "broken" if found.past else "within", found.past)


def _moves(found: Compared) -> list[str]:
    """What the candidate moved. The table of the moves past a cap comes after this text."""
    blocks = []
    if found.within:
        blocks += [
            paragraph("The candidate moved these settings, each by no more than its cap:"),
            table(
                ("Setting", "Cap", "Move"),
                [(code(one.setting), one.cap, span(one.old, one.new)) for one in found.within],
            ),
        ]
    if not (found.within or found.past):
        blocks.append(paragraph("The candidate moved no setting."))
    if found.unset:
        names = ", ".join(map(code, found.unset))
        blocks.append(
            paragraph(f"The candidate has new settings without a value, which is no move: {names}.")
        )
    if found.past:
        blocks.append(paragraph("The candidate moved these settings past a cap:"))
    return blocks
