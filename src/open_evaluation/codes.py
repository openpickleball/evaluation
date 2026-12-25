# SPDX-License-Identifier: AGPL-3.0-or-later
"""The forms of OPEN's codes, from METHOD.md section 2.

The last character of a public code is a check character. It is not verified,
because METHOD.md does not say how it is computed.
"""

import re
import unicodedata

_GROUP = "-[0-9A-HJKMNP-TV-Z]{4}"  # four Crockford base32 characters
_PLAYER = re.compile(f"P{_GROUP * 2}")
_EVENT = re.compile(f"E{_GROUP * 2}")
_CLUB = re.compile(f"C{_GROUP * 2}")
_MATCH = re.compile(f"M{_GROUP * 3}")
_SUBMITTER = re.compile("S-(?:[-_]*[0-9A-Za-z]){8,}[-_]*")
_ANY_CODE = re.compile(f"[PECM](?:{_GROUP}){{2,3}}|S-(?:[-_]*+[0-9A-Za-z]){{8}}[-_0-9A-Za-z]*")
# The forms again, in capitals and with any separators. A letter after an apostrophe is
# the end of a word such as "it's". Without a separator after its first letter, a form is
# only taken for a code when it holds a digit, because "character" has the form too.
_START = "(?<![^\\W_])(?<![^\\W_]['\u2019])"
_END = "(?![^\\W_])"
_DASH = "[-_\u2010-\u2015\u2212]"
_CHARS = "[0-9A-HJKMNP-TV-Z]{4}"
_LOOSE_CODE = re.compile(
    f"{_START}(?:"
    f"[PECM][\\W_]+{_CHARS}[\\W_]*{_CHARS}(?:[\\W_]*{_CHARS})?{_END}"
    f"|(?=[A-Z]*[0-9])(?:[PEC](?:{_CHARS}){{2}}|M(?:{_CHARS}){{3}}){_END}"
    # A submitter's code can be any word. After a dash that is enough. After other marks,
    # as in "U.S. Championships", the word must hold a digit too. The possessive repeats
    # keep a long line of marks from being tried again and again.
    f"|S(?:{_DASH}++(?:{_DASH}*+[0-9A-Z]){{8}}"
    f"|[\\W_]++(?=(?:{_DASH}*+[A-Z])*+{_DASH}*+[0-9])(?:{_DASH}*+[0-9A-Z]){{8}}))"
)
# A form with no separator after its first letter and one further on. Words and years have
# it too, as in "event 2027". So it must hold a digit. With other marks than dashes it must
# be that of a match, with a digit in two of its groups. A word with a year after it, as in
# "check-2026", is left out, unless dashes join it to the rest of a match's code. So is
# "match", which numbers often follow. A word of letters alone before two plain numbers that
# do not start with 0, as in "makes 1600, 1700", is a count and no code, when only spaces,
# commas, semicolons and slashes join the three.
_YEAR = f"[A-Z]{{5}}[\\W_]+(?:19|20)[0-9]{{2}}{_END}"
_COUNTS = f"[A-Z]{{5}}(?:[\\s,;/]+[1-9][0-9]{{3}}){{2}}{_END}"
_WHOLE_MATCH = f"M{_CHARS}{_DASH}+{_CHARS}{_DASH}+{_CHARS}{_END}"
_JOINED = f"{_START}(?!MATCH{_END})"
_DASHED_CODE = re.compile(
    f"{_JOINED}(?:{_WHOLE_MATCH}"
    f"|(?!{_YEAR})[PECM]{_CHARS}{_DASH}*{_CHARS}(?:{_DASH}*{_CHARS})?{_END})"
)
_SPACED_CODE = re.compile(
    f"{_JOINED}(?!{_YEAR}|{_COUNTS})M({_CHARS})[\\W_]*({_CHARS})[\\W_]*({_CHARS}){_END}"
)
_DIGIT = re.compile("[0-9]")

# What a refusal says after the name of the text. It never repeats what was found.
HAS_CODE_FORM = (
    "holds text in the form of a code, and codes are private. Reword it. A word right before two "
    "numbers can look like a code too, such as a word before numbers that a dash joins: "
    '"makes 1600-1700 matches". Put other words between them, as in "from 1600 to 1700 matches"'
)


def is_player(text: str) -> bool:
    return _PLAYER.fullmatch(text) is not None


def is_event(text: str) -> bool:
    return _EVENT.fullmatch(text) is not None


def is_club(text: str) -> bool:
    return _CLUB.fullmatch(text) is not None


def is_match(text: str) -> bool:
    return _MATCH.fullmatch(text) is not None


def is_submitter(text: str) -> bool:
    """Whether the text is an export-only S- code."""
    return _SUBMITTER.fullmatch(text) is not None


def looks_like_code(text: str) -> bool:
    """Whether any part of the text has the form of a code, in any case and with any separators.

    This is for a text that a person writes, which needs no code. It can take a few
    ordinary words for one, and the writer can then choose others.
    """
    plain = unicodedata.normalize("NFKC", text)
    plain = "".join(char for char in plain if unicodedata.category(char) != "Cf")
    capitals = plain.upper()
    return bool(
        _ANY_CODE.search(plain)
        or _LOOSE_CODE.search(capitals)
        or any(_DIGIT.search(found[0]) for found in _DASHED_CODE.finditer(capitals))
        or any(
            sum(_DIGIT.search(group) is not None for group in found.groups()) > 1
            for found in _SPACED_CODE.finditer(capitals)
        )
    )


def hide_codes(text: str) -> str:
    """The text without its codes, for a message that this package did not write."""
    return _ANY_CODE.sub("(code)", text)
