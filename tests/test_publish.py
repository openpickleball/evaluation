# SPDX-License-Identifier: AGPL-3.0-or-later
from pathlib import Path

import pytest

from conftest import csv_bytes, match_id, match_row, player, withheld_row
from open_evaluation import OpenEvalError
from open_evaluation.dataset import parse_matches
from open_evaluation.publish import (
    IdentifierError,
    check_no_codes,
    find_codes,
    input_codes,
    write_public_texts,
)
from open_evaluation.terms import ForbiddenTermError, MissingHashListError, term_hash
from open_evaluation.withheld import parse_withheld

EVENT, CLUB, SUBMITTER = "E-TEST-0001", "C-TEST-0001", "S-tEst_00-01x9"
ROWS = [
    match_row(1, event=EVENT, club=CLUB),
    match_row(2, submitted_via="app", submitter=SUBMITTER, submitter_team=""),
    match_row(3, submitter=player(8), submitter_team=""),
]
CODES = input_codes(
    parse_matches(csv_bytes(*ROWS)),
    parse_withheld(csv_bytes(withheld_row(11, 11), withheld_row(12, 11)), set()),
)
HASHES = frozenset({term_hash("zebra crossing")})


def test_every_code_of_both_files_is_collected() -> None:
    players = {player(number) for number in (1, 2, 3, 4, 8)}
    matches = {match_id(number) for number in (1, 2, 3, 11, 12)}
    assert CODES == players | matches | {EVENT, CLUB, SUBMITTER}


def test_codes_can_come_from_matches_alone() -> None:
    assert match_id(1) in input_codes(parse_matches(csv_bytes(match_row(1))), None)


@pytest.mark.parametrize("code", [player(8), match_id(12), EVENT, CLUB, SUBMITTER])
@pytest.mark.parametrize(
    "variant",
    [
        "{code}",
        "see ({code}).",
        "{code}'s matches",
        "{code}\u00b9",
        "{code}\u2122 and \u2460{code}",
        "cycles/{code}_a.md",
        "| 3 | {code} | 11-5 |",
    ],
)
def test_a_code_is_found_in_any_place(code: str, variant: str) -> None:
    assert find_codes(variant.format(code=code), CODES) == {code}


@pytest.mark.parametrize("code", [player(8), match_id(12), EVENT, CLUB, SUBMITTER])
@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("-", ""),
        ("-", " "),
        ("-", "-\n"),
        ("-", " | "),
        ("-", "\u2011"),
        ("-", "\u2212"),
        ("-", "\u00ad"),
        ("0", "0\n"),
        ("-", "\u00b9-"),
    ],
)
def test_a_code_is_found_however_it_is_broken_up(code: str, old: str, new: str) -> None:
    assert find_codes(code.replace(old, new), CODES) == {code}
    assert find_codes(code.replace(old, new).lower(), CODES) == {code}


@pytest.mark.parametrize(
    "text",
    [
        "",
        "1 2 3 4 11 12 0001 0012",
        "11-5;9-11;12-10",
        "0000 0012 and 00000012",
        "TEST-0001",
        "P-TEST-9999",
        "P-TEST-00011",
        "XP-TEST-0001",
        "2027-03-14, 1,601 matches, 189 players",
    ],
)
def test_other_text_is_not_a_code(text: str) -> None:
    assert find_codes(text, CODES) == frozenset()
    check_no_codes(text, CODES, "report.md")


def test_the_error_gives_the_place_and_a_count_and_no_code() -> None:
    with pytest.raises(IdentifierError) as error:
        check_no_codes(f"{player(1)} {player(1)} {EVENT}", CODES, "report.md")
    assert str(error.value) == "report.md: holds 2 codes from the input"


def test_clean_texts_are_written(tmp_path: Path) -> None:
    out = tmp_path / "out"
    texts = {"report.md": "caf\u00e9\n", "data/counts.csv": "a,b\n1,2\n"}
    write_public_texts(out, texts, codes=CODES, hashes=HASHES)
    assert (out / "report.md").read_bytes() == "caf\u00e9\n".encode()
    assert (out / "data/counts.csv").read_bytes() == b"a,b\n1,2\n"


@pytest.mark.parametrize(
    ("texts", "error", "place"),
    [
        ({"a.md": "fine", "b.md": player(1)}, IdentifierError, "b.md"),
        ({"a.md": "fine", "b.md": "a zebra\ncrossing"}, ForbiddenTermError, "b.md"),
        ({"a.md": "fine", f"{player(1)}.md": "fine"}, IdentifierError, "the name of file 2"),
        ({"a.md": "fine", "zebra/crossing.md": "x"}, ForbiddenTermError, "the name of file 2"),
    ],
)
def test_nothing_is_written_when_one_text_fails(
    tmp_path: Path, texts: dict[str, str], error: type[Exception], place: str
) -> None:
    out = tmp_path / "out"
    with pytest.raises(error) as raised:
        write_public_texts(out, texts, codes=CODES, hashes=HASHES)
    assert str(raised.value).startswith(f"{place}: ")
    assert player(1) not in str(raised.value)
    assert not out.exists()


def test_nothing_is_written_without_a_hash_list(tmp_path: Path) -> None:
    with pytest.raises(MissingHashListError):
        write_public_texts(tmp_path / "out", {"a.md": "fine"}, codes=CODES, hashes=frozenset())
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    "name",
    ["../b.md", "x/../../b.md", "{tmp}/b.md", "link/b.md", "link.md", "loop/b.md", ".", "", "a\0b"],
)
def test_nothing_is_written_when_a_name_leads_out_of_the_folder(tmp_path: Path, name: str) -> None:
    out, elsewhere = tmp_path / "out", tmp_path / "elsewhere"
    out.mkdir()
    elsewhere.mkdir()
    (out / "link").symlink_to(elsewhere)
    (out / "link.md").symlink_to(elsewhere / "b.md")
    (out / "loop").symlink_to(out / "loop")
    texts = {"a.md": "fine", name.format(tmp=tmp_path): "fine"}
    with pytest.raises(OpenEvalError, match="the name of file 2: "):
        write_public_texts(out, texts, codes=CODES, hashes=HASHES)
    assert not (out / "a.md").exists()
    assert list(elsewhere.iterdir()) == []
    assert not (tmp_path / "b.md").exists()


def test_a_folder_reached_through_a_symlink_can_be_written(tmp_path: Path) -> None:
    (tmp_path / "real").mkdir()
    (tmp_path / "out").symlink_to(tmp_path / "real")
    write_public_texts(tmp_path / "out", {"x/a.md": "fine"}, codes=CODES, hashes=HASHES)
    assert (tmp_path / "real/x/a.md").read_text() == "fine"


def test_an_existing_file_is_found_before_anything_is_written(tmp_path: Path) -> None:
    (tmp_path / "b.md").write_text("mine")
    texts = {"a.md": "fine", "b.md": "fine", "x/c.md": "fine"}
    with pytest.raises(OpenEvalError, match="b.md"):
        write_public_texts(tmp_path, texts, codes=CODES, hashes=HASHES)
    assert [path.name for path in tmp_path.iterdir()] == ["b.md"]
    assert (tmp_path / "b.md").read_text() == "mine"


def test_a_file_that_appears_while_writing_is_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make = Path.mkdir

    def make_and_write(folder: Path, *args: object, **options: object) -> None:
        make(folder, *args, **options)
        (folder / "a.md").write_text("mine")

    monkeypatch.setattr(Path, "mkdir", make_and_write)
    with pytest.raises((OpenEvalError, FileExistsError), match="a.md"):
        write_public_texts(tmp_path / "out", {"a.md": "fine"}, codes=CODES, hashes=HASHES)
    assert (tmp_path / "out/a.md").read_text() == "mine"
