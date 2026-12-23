# SPDX-License-Identifier: AGPL-3.0-or-later
"""Compare the text files of a simulation with published ones.

Text and whole numbers must be equal. A decimal number may be one unit off in its
last printed place, because rounding can fall either way on another machine.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from .. import OpenEvalError
from .report import CSV_NAMES, REPORT_NAME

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
    numbers: int  # how many were compared
    rounded: int  # how many of them are one unit off in the last place
    differences: tuple[str, ...]


def read_published(folder: Path) -> dict[str, str]:
    """The files of a published report that the comparison needs."""
    if not folder.is_dir():
        raise PublishedError(f"{folder} is not a folder")
    texts = {}
    for name in (REPORT_NAME, *CSV_NAMES):
        try:
            texts[name] = (folder / name).read_text(encoding="utf-8")
        except FileNotFoundError as error:
            raise PublishedError(f"{folder} has no {name}") from error
        except UnicodeDecodeError as error:
            raise PublishedError(f"{folder / name} is not UTF-8 text") from error
    return texts


def compare(new: Mapping[str, str], published: Mapping[str, str]) -> Comparison:
    """Compare every published file, and in the report every simulated section."""
    found, expected = _parts(new), _parts(published)
    numbers = rounded = 0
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
            counts = _compare_line(line, expected_line)
            if counts is None:
                differences.append(f'{part}, line {at}: "{line}" instead of "{expected_line}"')
            else:
                numbers += counts[0]
                rounded += counts[1]
    return Comparison(numbers, rounded, tuple(differences))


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


def _compare_line(line: str, expected: str) -> tuple[int, int] | None:
    """How many numbers were compared and how many are one unit off, or None for a difference."""
    if _NUMBER.split(line) != _NUMBER.split(expected):
        return None
    pairs = list(zip(_NUMBER.findall(line), _NUMBER.findall(expected), strict=True))
    unequal = [(number, other) for number, other in pairs if number != other]
    for number, other in unequal:
        places = len(number.partition(".")[2])
        if not places or places != len(other.partition(".")[2]):
            return None
        if abs(Decimal(number) - Decimal(other)) > Decimal(1).scaleb(-places):
            return None
    return len(pairs), len(unequal)
