# SPDX-License-Identifier: AGPL-3.0-or-later
"""The whole family of words for a percentage is refused in a finding, wherever it stands."""

import pytest

from open_evaluation.note import NoteError
from open_evaluation.notes import read_notes
from relock_repo import everything
from score_repo import ScorePlace
from test_note import ready
from test_operator_words import write

__all__ = ["ready"]


@pytest.mark.parametrize(
    "text",
    [
        "There was a 4-percentage-point bias.",
        "It was off by four percentage points.",
        "Percentages were off.",
        "PERCENTAGE of four.",
        "It was off by four per centage points.",
        "It was off by four per-centages.",
        "It was off by four percents.",
        "It was off by four per cents.",
        "It was off by four pcts.",
        "It was off by 4pcts.",
        "It was off by four Pct.",
        "The % was off.",
    ],
)
def test_a_word_for_a_percentage_is_refused(text: str, ready: ScorePlace) -> None:
    before = everything(ready)
    with pytest.raises(NoteError, match="--text.*percentage.*section 12"):
        write(ready, "alarm", text)
    assert everything(ready) == before


@pytest.mark.parametrize(
    "text",
    [
        "The 4 percentiles were not looked at.",
        "They paid 2 per center and 3 per central court.",
        "The 3 percenters played there.",
    ],
)
def test_other_words_are_accepted_after_a_digit_too(text: str, ready: ScorePlace) -> None:
    write(ready, "alarm", text)
    [found] = read_notes(ready.store, 1)
    assert found.text == text
