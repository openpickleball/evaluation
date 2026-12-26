# SPDX-License-Identifier: AGPL-3.0-or-later
"""The part of a report on the change caps of a parameter-set candidate (METHOD.md section 10).

It says how far the candidate moved each setting. What follows from a move past a cap is worked
out in candidate_sections, from the moves that the plan of the lock approves.
"""

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import replace
from typing import Any

from open_engine import Config

from .candidate import CandidateError, start_settings, without_labels
from .candidate_sections import (
    CHANGE_CAPS,
    DESCRIPTIONS,
    Section,
    SectionError,
    with_approved,
)
from .change_caps import NO_CAPS, CapMove, moves_text, say_uncovered, span, uncovered
from .cycle_data import CycleData
from .cycle_plan import Candidate, CyclePlan, value_text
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
    return _section(version, data.plan.candidate, data.cfg, settings, data.runs_instead)


def _section(
    version: str,
    candidate: Candidate,
    cfg: Config,
    settings: Mapping[str, Any],
    runs_instead: Release | None = None,
) -> Section:
    """The part for these settings. version is the engine in the lock, and cfg the release's."""
    start = start_settings(candidate, cfg)
    caps = caps_of(version)
    if caps is None:
        text = paragraph(f"Engine {version}, the release in the lock, has no change caps.")
        moved = tuple(replace(one, cap=NO_CAPS) for one in compare({}, start, settings).past)
        return Section(_TITLE, text, {}, {}, "none", within=moved)
    found = compare(caps, start, settings)
    intro = paragraph(
        f"This check uses the change caps of engine {version}, the release in the lock. A cap "
        "is the most that one change may move a setting."
    )
    blocks = [intro, *_moves(found)]
    if found.past:
        # The table of these moves comes right after this text.
        blocks.append(_past(found.past, without_labels(cfg.to_dict()), start))
    if (other := runs_instead) is not None:
        # The result can be another one than from the locked values, so the report says why.
        says = paragraph(
            "This run scored another release than the one in the lock: engine "
            f"{other.engine_version} with the settings {code(other.parameter_set)}. The moves "
            "start at the values of that release, and not at those of the release in the lock. "
            "So a move can look smaller or larger here than it is from the lock."
        )
        blocks.insert(1, says)
    body = "\n\n".join(blocks)
    caps_were = "broken" if found.past else "within"
    return Section(_TITLE, body, {}, {}, caps_were, found.past, found.within)


def _moves(found: Compared) -> list[str]:
    """What the candidate moved within its caps, and what is new and has no value."""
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
        names = _unset(found)
        blocks.append(
            paragraph(f"The candidate has new settings without a value, which is no move: {names}.")
        )
    return blocks


def _unset(found: Compared) -> str:
    return ", ".join(map(code, found.unset))


def _new_names(moves: Iterable[CapMove], release: Collection[str]) -> list[str]:
    return sorted({one.setting.partition("[")[0] for one in moves} - set(release))


def _lists(found: Compared, release: Collection[str]) -> list[str]:
    """The lists of names in the report that the candidate alone chose."""
    new = _new_names(found.past, release)
    return [*([_listed(new)] if new else []), *([_unset(found)] if found.unset else [])]


def _past(moves: Iterable[CapMove], release: Collection[str], start: Collection[str]) -> str:
    """The text before the moves past a cap, which says what a setting that is new there means."""
    said = "The candidate moved these settings past a cap"
    new = _new_names(moves, release)
    if not new:
        return paragraph(f"{said}:")
    are = "is a new setting" if len(new) == 1 else "are new settings"
    text = (
        f"{_listed(new)} {are} that the release does not have, which counts as a move past the caps"
    )
    # Code in this repository can have a value there, so not every new setting starts at null.
    if absent := [name for name in new if name not in start]:
        text += (
            f", and `null` as the start of {_listed(absent)} means that there is no such setting "
            "there"
        )
    return paragraph(f"{said}.", f"{text}.")


def _listed(names: Sequence[str]) -> str:
    *others, last = map(code, names)
    return f"{', '.join(others)} and {last}" if others else last


def uncovered_moves(
    plan: CyclePlan, release: Release, settings: Mapping[str, Any]
) -> tuple[str, ...]:
    """What a warning says of each move past a cap that no approved move of the plan covers.

    The check in the report uses the same functions, and with any such move it says that the
    candidate broke the caps. settings are those of the candidate, as in CycleData.
    """
    # Nothing is rendered here, because a name that a report cannot show would stop that.
    caps = caps_of(release.engine_version)
    if caps is None:
        return ()
    start = start_settings(plan.candidate, Config.published(release.parameter_set))
    past = compare(caps, start, settings).past
    approved = plan.approved_moves
    return tuple(say_uncovered(one, approved) for one in uncovered(past, approved))


def names_can_be_shown(plan: CyclePlan, release: Release, settings: Mapping[str, Any]) -> bool:
    """Whether a report can show the name of every setting that the candidate moves or adds."""
    found = _all_moves(plan, release, settings)
    return all(map(_is_plain, (*(move.setting for move in found.past), *found.unset)))


def _all_moves(plan: CyclePlan, release: Release, settings: Mapping[str, Any]) -> Compared:
    """Every setting that differs. Without any cap each move is past one, so past has them all."""
    cfg = Config.published(release.parameter_set)
    return compare({}, start_settings(plan.candidate, cfg), settings)


def check_can_be_shown(
    plan: CyclePlan,
    release: Release,
    settings: Mapping[str, Any],
    check: Callable[[str, str], None],
) -> None:
    """Raise unless a report can show every setting that a parameter set moves.

    The names and texts come from the candidate's own engine or code. After the lock nobody can
    change them, and a report that cannot show one is refused at every score. check gets each
    text and what a message calls it, which holds a name only once that name has passed.

    A term or a code can also run from one name into the next, so they go through check as the
    report lists them too. public_texts has the rest of what the report puts side by side.
    """
    cfg = Config.published(release.parameter_set)
    found = _all_moves(plan, release, settings)
    for name in (*(move.setting for move in found.past), *found.unset):
        if not _is_plain(name):
            raise CandidateError(
                "a setting of the candidate has a name or a key that a report cannot show"
            )
        check(name, "the name of a setting of the candidate")
    for move in found.past:
        for value in (move.old, move.new):
            check(value_text(value), f"a value of {move.setting} of the candidate")
    for names in _lists(found, without_labels(cfg.to_dict())):
        check(names, "the names of the new settings of the candidate, one after another,")


def public_texts(plan: CyclePlan, release: Release, settings: Mapping[str, Any]) -> tuple[str, ...]:
    """The part of the report on the change caps, with the plan's reasons, and its table."""
    cfg = Config.published(release.parameter_set)
    section = _section(release.engine_version, plan.candidate, cfg, settings)
    shown = with_approved(section, plan.approved_moves)
    moves = moves_text((*section.within, *section.moves))
    # An empty text has no words to check.
    return tuple(text for text in (shown.body, *shown.files.values(), moves) if text)


def _is_plain(name: str) -> bool:
    try:
        table(("Setting",), [(code(name),)])
    except ValueError:
        return False
    return name.isprintable()
