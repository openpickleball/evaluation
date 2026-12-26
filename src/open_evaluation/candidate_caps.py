# SPDX-License-Identifier: AGPL-3.0-or-later
"""The part of a report on the change caps of a parameter-set candidate (METHOD.md section 10).

It says how far the candidate moved each setting. What follows from a move past a cap is worked
out in candidate_sections, from the moves that the plan of the lock approves.
"""

from collections.abc import Callable
from pathlib import Path

from open_engine import Config

from .candidate import CandidateError, start_settings
from .candidate_sections import CHANGE_CAPS, DESCRIPTIONS, Section, SectionError
from .change_caps import span
from .cycle_data import CycleData, candidate_settings
from .cycle_plan import CyclePlan, value_text
from .engine_caps import Compared, caps_of, compare
from .release import Release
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
    blocks = [intro, *_moves(found)]
    if (other := data.runs_instead) is not None:
        # The result can be another one than from the locked values, so the report says why.
        start = paragraph(
            "This run scored another release than the one in the lock: engine "
            f"{other.engine_version} with the settings {code(other.parameter_set)}. The moves "
            "start at the values of that release, and not at those of the release in the lock. "
            "So a move can look smaller or larger here than it is from the lock."
        )
        blocks.insert(1, start)
    body = "\n\n".join(blocks)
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


def check_can_be_shown(
    plan: CyclePlan, release: Release, wheel: Path | None, check: Callable[[str, str], None]
) -> None:
    """Raise unless a report can show every setting that a parameter set moves.

    The names and texts come from the candidate's own engine or code. After the lock nobody can
    change them, and a report that cannot show one is refused at every score. check gets each
    text and what a message calls it, which holds a name only once that name has passed.
    """
    cfg = Config.published(release.parameter_set)
    settings = candidate_settings(plan, cfg, wheel)
    if settings is None:
        return
    # Without any cap each move is past one, so every setting that differs is here.
    found = compare({}, start_settings(plan.candidate, cfg), settings)
    for name in (*(move.setting for move in found.past), *found.unset):
        if not _is_plain(name):
            raise CandidateError(
                "a setting of the candidate has a name or a key that a report cannot show"
            )
        check(name, "the name of a setting of the candidate")
    for move in found.past:
        for value in (move.old, move.new):
            check(value_text(value), f"a value of {move.setting} of the candidate")


def _is_plain(name: str) -> bool:
    try:
        table(("Setting",), [(code(name),)])
    except ValueError:
        return False
    return name.isprintable()
