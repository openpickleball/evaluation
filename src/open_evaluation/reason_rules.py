# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a reason or a note that a person writes is checked with before it is kept.

It can reach a public file, so it can hold no known code and no term of a hash list.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .commits import fetch
from .publish import check_reason
from .records import Records
from .score_export import known_codes
from .score_sources import MAIN, CycleNames, ScoreError
from .source import files_at
from .terms import HASH_LIST, parse_hashes


@dataclass(frozen=True)
class ReasonRules:
    """The codes that the records of a cycle know, and the joined hash lists."""

    codes: frozenset[str]
    hashes: frozenset[str]

    def check(self, text: str, where: str) -> None:
        """Raise unless a public file could show this text."""
        check_reason(text, self.codes, self.hashes, where)


def read_reason_rules(
    top: Path, refs: Mapping[str, str], store: Records, cycle: int
) -> ReasonRules:
    """The rules for a text about a locked cycle. refs are those of origin.

    The code of the lock knows its own hash list. A pull request is checked with that of main.
    """
    listed = HASH_LIST.as_posix()
    hashes: frozenset[str] = frozenset()
    for name in (CycleNames(cycle).lock_tag, MAIN):
        if name not in refs:
            raise ScoreError(f"origin has no {name.split('/', 2)[2]}")
        fetch(top, name)
        hashes |= parse_hashes(files_at(top, refs[name], listed).get(listed, b""), listed)
    return ReasonRules(known_codes(store, cycle), hashes)
