# SPDX-License-Identifier: AGPL-3.0-or-later
"""Compare the text files of a simulation with published ones.

Every line must be equal. A tolerance for rounding would also accept a changed label
or setting, because a line does not say which of its numbers were measured.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from .. import OpenEvalError
from .report import CSV_NAMES, REPORT_NAME

_NAMES = (REPORT_NAME, *CSV_NAMES)
NOT_COMPARED = (
    f"the header and the introductions of {REPORT_NAME}, its two sections on real data, "
    "and the figures"
)
_REAL_DATA = ("On real data (exploratory)", "Lopsided teams on real data (exploratory)")
_NUMBER = re.compile(r"[+-]?\d+(?:\.\d+)?")


class PublishedError(OpenEvalError):
    """The published files cannot be read."""


@dataclass(frozen=True)
class Comparison:
    numbers: int  # how many the compared lines hold
    differences: tuple[str, ...]


def read_published(folder: Path, names: Iterable[str] = _NAMES) -> dict[str, str]:
    """The files of a published report that the comparison needs."""
    if not folder.is_dir():
        raise PublishedError(f"{folder} is not a folder")
    texts = {}
    for name in names:
        try:
            texts[name] = (folder / name).read_text(encoding="utf-8")
        except FileNotFoundError as error:
            raise PublishedError(f"{folder} has no {name}") from error
        except UnicodeDecodeError as error:
            raise PublishedError(f"{folder / name} is not UTF-8 text") from error
    return texts


def compare(new: Mapping[str, str], published: Mapping[str, str]) -> Comparison:
    """Compare every published file, and in the report every simulated section."""
    return compare_lines(_parts(new), _parts(published))


def compare_lines(found: Mapping[str, str], expected: Mapping[str, str]) -> Comparison:
    """Compare every line of every text under its name."""
    numbers = 0
    differences = [f"{part} is missing" for part in expected if part not in found]
    differences += [f"{part} was not published" for part in found if part not in expected]
    for part, text in expected.items():
        if part not in found:
            continue
        lines, expected_lines = found[part].splitlines(), text.splitlines()
        if len(lines) != len(expected_lines):
            differences.append(f"{part} has {len(lines)} lines instead of {len(expected_lines)}")
            continue
        for at, (line, expected_line) in enumerate(zip(lines, expected_lines, strict=True), 1):
            numbers += len(_NUMBER.findall(expected_line))
            if line != expected_line:
                differences.append(f'{part}, line {at}: "{line}" instead of "{expected_line}"')
    return Comparison(numbers, tuple(differences))


def _parts(texts: Mapping[str, str]) -> dict[str, str]:
    """The files under their names, and the report as its simulated sections."""
    parts = {name: text for name, text in texts.items() if name != REPORT_NAME}
    # Whatever stands between a heading of a higher level and the next section is not compared.
    for block in re.split(r"^(?=#{1,3} )", texts[REPORT_NAME], flags=re.MULTILINE):
        heading, _, body = block.partition("\n")
        title = heading.removeprefix("### ")
        if title != heading and title not in _REAL_DATA:
            parts[f'{REPORT_NAME}, "{title}"'] = body.rstrip()
    return parts
