# SPDX-License-Identifier: AGPL-3.0-or-later
"""Write public texts, after the identifier and wording checks of METHOD.md section 15."""

import re
from collections.abc import Collection, Iterable, Mapping
from pathlib import Path

from . import OpenEvalError
from .codes import (
    HAS_CODE_FORM,
    is_club,
    is_event,
    is_match,
    is_player,
    is_submitter,
    looks_like_code,
)
from .dataset import MatchRecord
from .paths import resolve
from .terms import check_text, readings, words


class IdentifierError(OpenEvalError):
    """A text holds a code from the input."""

    exit_code = 1


class ExistingFileError(OpenEvalError):
    """A file that would be written is already there."""


class OutsideFolderError(OpenEvalError):
    """A file name leads out of the folder the texts are written to."""


def input_codes(records: Iterable[MatchRecord]) -> frozenset[str]:
    """Every player, match, event, club and submitter code of the input."""
    codes: set[str | None] = set()
    for record in records:
        match = record.match
        codes.update(match.team_a, match.team_b, match.confirmed_by)
        codes.update((match.match_id, record.event, record.club, record.submitter))
    return frozenset(code for code in codes if code is not None)


def codes_of_any_file(data: bytes) -> frozenset[str]:
    """Every code in a file whose rows cannot be read, by the form of the codes alone."""
    tokens = set(re.findall(r"[-\w]+", data.decode(errors="replace")))
    kinds = (is_player, is_match, is_event, is_club, is_submitter)
    return frozenset(token for token in tokens if any(is_code(token) for is_code in kinds))


def _squash(text: str) -> str:
    return "".join(word for word, _ in words(text))


def find_codes(text: str, codes: Collection[str]) -> frozenset[str]:
    """The codes that occur in the text as whole words.

    A run of words is compared with its separators left out, so a code is found
    in any case and however it is broken up. Every code starts with its type
    letter, so a bare number never matches.
    """
    if not codes:
        return frozenset()  # the search below is slow on a long text, and could find nothing
    squashed = {_squash(code): code for code in codes}
    longest = max(map(len, squashed), default=0)
    matches: set[str] = set()
    for found in readings(text):
        for start in range(len(found)):
            run = ""
            for word, _ in found[start:]:
                run += word
                if len(run) > longest:
                    break
                if run in squashed:
                    matches.add(squashed[run])
    return frozenset(matches)


def check_no_codes(text: str, codes: Collection[str], where: str) -> None:
    """Raise IdentifierError if the text holds a code from the input."""
    count = len(find_codes(text, codes))
    if count:
        noun = "code" if count == 1 else "codes"
        raise IdentifierError(f"{where}: holds {count} {noun} from the input")


def check_reason(text: str, codes: Collection[str], hashes: Collection[str], where: str) -> None:
    """Refuse a reason that a report could not show.

    The known codes are not all of them: a later export can hold more. So anything in the
    form of a code is refused too.
    """
    check_no_codes(text, codes, where)
    if looks_like_code(text):
        raise IdentifierError(f"{where}: {HAS_CODE_FORM}")
    check_text(text, where, hashes)


def write_public_texts(
    out: Path, texts: Mapping[str, str], *, codes: Collection[str], hashes: Collection[str]
) -> None:
    """Write each text to its file name under out.

    If any text or name fails a check, or a file is already there, nothing is
    written. No file is ever replaced. A disk error while writing, or a file that
    appears meanwhile, can leave earlier files.
    """
    for path, data in check_public_texts(out, texts, codes=codes, hashes=hashes).items():
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("xb") as file:
                file.write(data)
        except FileExistsError as error:
            raise ExistingFileError(f"{path} appeared before it could be written") from error


def check_public_texts(
    out: Path, texts: Mapping[str, str], *, codes: Collection[str], hashes: Collection[str]
) -> dict[Path, bytes]:
    """What write_public_texts writes, by path, once every text and name has passed."""
    folder = resolve(out)
    encoded: dict[Path, bytes] = {}
    for number, (name, text) in enumerate(texts.items(), start=1):
        # The name goes first: once it has passed, an error can show it.
        for checked, where in ((name, f"the name of file {number}"), (text, name)):
            check_no_codes(checked, codes, where)
            check_text(checked, where, hashes)
        path = resolve(out / name)
        if folder is None or path is None or folder not in path.parents:
            raise OutsideFolderError(f"the name of file {number}: leads out of {out}")
        if path.exists():
            raise ExistingFileError(f"{name} is already in {out}")
        encoded[path] = text.encode()
    return encoded
