# SPDX-License-Identifier: AGPL-3.0-or-later
from collections.abc import Callable

import pytest

from open_evaluation.codes import (
    hide_codes,
    is_club,
    is_event,
    is_match,
    is_player,
    is_submitter,
)


@pytest.mark.parametrize(
    ("check", "code"),
    [
        (is_player, "P-0A1B-2C3D"),
        (is_event, "E-0A1B-2C3D"),
        (is_club, "C-0A1B-2C3D"),
        (is_match, "M-0A1B-2C3D-4E5F"),
        (is_submitter, "S-abcDEF12"),
        (is_submitter, "S-ab_cd-ef12_"),
    ],
)
def test_a_code_of_each_kind_is_accepted(check: Callable[[str], bool], code: str) -> None:
    assert check(code)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "12345678",
        "P0A1B2C3D",
        "P-0A1B-2C3",
        "P-0A1B-2C3D-4E5F",
        "P-0a1b-2c3d",
        "P-0A1B-2C3I",
        "P-0A1B-2C3U",
        " P-0A1B-2C3D",
        "P-0A1B-2C3D\n",
        "P-0A1B-2C3\u0664",
        "E-0A1B-2C3D",
    ],
)
def test_other_text_is_not_a_player_code(text: str) -> None:
    assert not is_player(text)


@pytest.mark.parametrize("text", ["M-0A1B-2C3D", "P-0A1B-2C3D-4E5F", "12"])
def test_other_text_is_not_a_match_code(text: str) -> None:
    assert not is_match(text)


@pytest.mark.parametrize(
    "text", ["S-", "S-abcdef1", "S---------", "S-abcdef12;", "12345678", "s-abcdef12"]
)
def test_other_text_is_not_a_submitter_code(text: str) -> None:
    assert not is_submitter(text)


def test_every_code_in_a_message_is_hidden() -> None:
    codes = ("P-0A1B-2C3D", "E-0A1B-2C3D", "C-0A1B-2C3D", "M-0A1B-2C3D-4E5F", "S-ab_cd-ef12_")
    for code in codes:
        assert hide_codes(f"match '{code}': no rating") == "match '(code)': no rating"
    assert hide_codes("a side-out S-1 match") == "a side-out S-1 match"
