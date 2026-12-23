# SPDX-License-Identifier: AGPL-3.0-or-later
"""The forms of OPEN's codes, from METHOD.md section 2.

The last character of a public code is a check character. It is not verified,
because METHOD.md does not say how it is computed.
"""

import re

_GROUP = "-[0-9A-HJKMNP-TV-Z]{4}"  # four Crockford base32 characters
_PLAYER = re.compile(f"P{_GROUP * 2}")
_EVENT = re.compile(f"E{_GROUP * 2}")
_CLUB = re.compile(f"C{_GROUP * 2}")
_MATCH = re.compile(f"M{_GROUP * 3}")
_SUBMITTER = re.compile("S-(?:[-_]*[0-9A-Za-z]){8,}[-_]*")
_ANY_CODE = re.compile(rf"\b(?:[PECM](?:{_GROUP}){{2,3}}|S-[-_0-9A-Za-z]{{8,}})")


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


def hide_codes(text: str) -> str:
    """The text without its codes, for a message that this package did not write."""
    return _ANY_CODE.sub("(code)", text)
