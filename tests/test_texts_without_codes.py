# SPDX-License-Identifier: AGPL-3.0-or-later
"""A text is not searched when there are no codes to find.

The search goes on from every word to the end of its text, so a long file of a simulation, which
has no codes at all, would take many minutes.
"""

import pytest

from open_evaluation import publish


def test_without_codes_no_word_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    read = []
    monkeypatch.setattr(publish, "readings", lambda text: read.append(text) or iter(()))
    assert publish.find_codes("a text with words", frozenset()) == frozenset()
    assert read == []
    publish.find_codes("a text with words", frozenset({"P1"}))
    assert read == ["a text with words"]
