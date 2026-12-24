# SPDX-License-Identifier: AGPL-3.0-or-later
"""The other ways to write a figure of monitoring in a finding (METHOD.md, section 12)."""

import pytest

from open_evaluation.note import NoteError
from open_evaluation.notes import read_notes
from relock_repo import everything
from score_repo import ScorePlace
from test_note import ready
from test_operator_words import write

__all__ = ["ready"]


@pytest.mark.parametrize(
    "figure",
    [
        "4 Percent",
        "4 PERCENT",
        "4percent",
        "4 per cent",
        "4 Per Cent",
        "4 per-cent",
        "4-percent",
        "4 pct",
        "4PCT",
        "4-pct",
        "four percent",
        "four per cent",
        "four %",
        "4 percentage points",
        "-4e-2",
        "4E-2",
        "4e+1",
        "4e1",
    ],
)
def test_every_form_of_a_percentage_or_an_exponent_is_refused(
    figure: str, ready: ScorePlace
) -> None:
    before = everything(ready)
    with pytest.raises(NoteError, match="--text.*exponent.*section 12"):
        write(ready, "alarm", f"The bias was {figure} there.")
    assert everything(ready) == before


@pytest.mark.parametrize(
    "text",
    [
        "Two clubs met at the super center on court 4e, as commit 1a4e2 shows.",
        "One paper centre had 2 percussion bands beside its 3 courts.",
        "The upper cent of the coin was gone.",
        "No percentile was looked at.",
    ],
)
def test_a_word_that_only_holds_those_letters_is_accepted(text: str, ready: ScorePlace) -> None:
    write(ready, "alarm", text)
    [found] = read_notes(ready.store, 1)
    assert found.text == text
