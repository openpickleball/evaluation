# SPDX-License-Identifier: AGPL-3.0-or-later
import hashlib
import io
import zlib
from collections.abc import Callable
from pathlib import Path

import pypdf
import pytest
import typst
from pypdf.generic import ByteStringObject, DictionaryObject, NameObject, StreamObject

from conftest import git
from open_evaluation.cli import main
from open_evaluation.terms import (
    ForbiddenTermError,
    HashListError,
    MissingHashListError,
    check_text,
    find_forbidden,
    load_hashes,
    readings,
    scan_repo,
    term_hash,
    words,
)

HASHES = frozenset({term_hash("zebra crossing"), term_hash("quokka"), term_hash("one two three")})
LIST = "checks/forbidden-terms.sha256"


@pytest.fixture
def add(repo: Path) -> Callable[[str, str | bytes], Path]:
    """Write a file in the throwaway repository and track it."""

    def add_file(name: str, content: str | bytes) -> Path:
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode() if isinstance(content, str) else content)
        git(repo, "--literal-pathspecs", "add", "-f", "--", name)
        return path

    return add_file


def pdf(source: str) -> bytes:
    return typst.compile(source.encode())


# Tokens and hashes


def test_term_hash_is_the_sha256_of_the_lowercase_words_joined_by_spaces() -> None:
    assert term_hash("  Zebra-CROSSING ") == hashlib.sha256(b"zebra crossing").hexdigest()


@pytest.mark.parametrize("term", ["", " -- ", "zebra crossing over there"])
def test_term_hash_refuses_a_term_it_cannot_match_without_repeating_it(term: str) -> None:
    with pytest.raises(ValueError, match="one to three words") as error:
        term_hash(term)
    assert "zebra" not in str(error.value)


@pytest.mark.parametrize(
    "text",
    [
        "a Zebra Crossing here",
        "a zebra\ncrossing",
        "a zebra\r\n  crossing",
        "| zebra | crossing |",
        "zebra-crossing",
        "zebra_crossing.md",
        "**zebra** crossing",
        "ze\u00adbra cros\u200bsing",
        "\uff5aebra crossing",
        "quokka",
        "one, two; three",
    ],
)
def test_a_term_is_found(text: str) -> None:
    assert find_forbidden(text, HASHES) == [1]


@pytest.mark.parametrize(
    "text", ["", "zebras crossing", "zebra crossings", "crossing zebra", "quokkas", "one two four"]
)
def test_other_words_are_not_found(text: str) -> None:
    assert find_forbidden(text, HASHES) == []


def test_every_line_with_a_match_is_given_once() -> None:
    text = "fine\nquokka quokka\nfine\nzebra\ncrossing\n"
    assert find_forbidden(text, HASHES) == [2, 4]


def test_an_empty_set_of_hashes_is_refused() -> None:
    with pytest.raises(MissingHashListError):
        find_forbidden("anything", frozenset())


def test_check_text_names_the_place_and_not_the_term() -> None:
    with pytest.raises(ForbiddenTermError) as error:
        check_text("fine\na quokka", "report.md", HASHES)
    assert str(error.value) == "report.md: forbidden term on line 2"


def test_check_text_accepts_clean_text() -> None:
    check_text("fine", "report.md", HASHES)


# The hash list


def test_load_hashes_reads_hashes_comments_and_blank_lines(tmp_path: Path) -> None:
    path = tmp_path / "list"
    path.write_text(f"# a comment\n\n{term_hash('quokka')}\n{term_hash('zebra').upper()}\n")
    assert load_hashes(path) == {term_hash("quokka"), term_hash("zebra")}


@pytest.mark.parametrize("content", [None, "", "# only a comment\n\n"])
def test_a_missing_or_empty_list_is_its_own_error(tmp_path: Path, content: str | None) -> None:
    path = tmp_path / "list"
    if content is not None:
        path.write_text(content)
    with pytest.raises(MissingHashListError):
        load_hashes(path)


@pytest.mark.parametrize("line", ["zebra crossing", term_hash("quokka")[:-1], "zebra \udcff"])
def test_a_malformed_line_is_named_by_number_only(tmp_path: Path, line: str) -> None:
    path = tmp_path / "list"
    path.write_text(f"# fine\n{line}\n", errors="surrogateescape")
    with pytest.raises(HashListError, match="line 2") as error:
        load_hashes(path)
    assert "zebra" not in str(error.value)


# Scanning a repository


def test_scan_reads_tracked_files_only(repo: Path, add: Callable[..., Path]) -> None:
    add("docs/a.md", "fine\n| zebra | crossing |\n")
    (repo / "untracked.md").write_text("quokka")
    result = scan_repo(repo, HASHES)
    assert result.problems == ["docs/a.md: forbidden term on line 2"]
    assert result.not_checked == []


def test_scan_covers_the_whole_checkout_from_a_subfolder(
    repo: Path, add: Callable[..., Path]
) -> None:
    add("a.md", "quokka")
    add("docs/b.md", "fine")
    result = scan_repo(repo / "docs", HASHES)
    assert result.problems == ["a.md: forbidden term on line 1"]
    assert result.checked == 2


def test_scan_reads_the_working_tree_and_not_the_index(
    repo: Path, add: Callable[..., Path]
) -> None:
    add("a.md", "fine").write_text("quokka")
    assert scan_repo(repo, HASHES).problems == ["a.md: forbidden term on line 1"]


def test_published_records_are_exempt_at_the_top_only(repo: Path, add: Callable[..., Path]) -> None:
    for name in ("writeup.md", "reports/x.md", "preregistration/deep/x.md"):
        add(name, "quokka")
    for name in ("cycles/01/reports/x.md", "docs/writeup.md", "reports.md", "Reports2/x.md"):
        add(name, "quokka")
    assert scan_repo(repo, HASHES).problems == [
        "Reports2/x.md: forbidden term on line 1",
        "cycles/01/reports/x.md: forbidden term on line 1",
        "docs/writeup.md: forbidden term on line 1",
        "reports.md: forbidden term on line 1",
    ]


def test_a_term_in_a_path_is_found_and_the_path_is_not_shown(
    repo: Path, add: Callable[..., Path]
) -> None:
    add("a.md", "fine")
    add("docs/zebra-crossing.md", "quokka")
    result = scan_repo(repo, HASHES)
    assert result.problems == [
        "tracked file 2 in git ls-files (path not shown): forbidden term in its path",
        "tracked file 2 in git ls-files (path not shown): forbidden term on line 1",
    ]


def test_a_symlink_is_checked_by_its_target_text(
    repo: Path, tmp_path: Path, add: Callable[..., Path]
) -> None:
    outside = tmp_path / "outside.md"
    outside.write_text("quokka")
    (repo / "clean").symlink_to(outside)
    (repo / "dirty").symlink_to("quokka/nowhere")
    git(repo, "add", "clean", "dirty")
    assert scan_repo(repo, HASHES).problems == ["dirty: forbidden term on line 1"]


def test_a_submodule_entry_is_skipped(repo: Path, add: Callable[..., Path]) -> None:
    add("a.md", "fine")
    git(repo, "update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},sub")
    result = scan_repo(repo, HASHES)
    assert (result.problems, result.not_checked, result.checked) == ([], [], 1)


@pytest.mark.parametrize("name", ["report.pdf", "report.PDF", "report.bin"])
def test_pdf_text_is_checked(repo: Path, add: Callable[..., Path], name: str) -> None:
    add(name, pdf("#table(columns: 2, [zebra], [crossing])"))
    assert scan_repo(repo, HASHES).problems == [f"{name}: forbidden term in the PDF text"]


def test_a_word_hyphenated_at_a_line_end_in_a_pdf_is_joined(
    repo: Path, add: Callable[..., Path]
) -> None:
    source = (
        '#set page(width: 3cm, margin: 0.5cm)\n#set text(hyphenate: true, lang: "en")\n'
        "uncharacteristically"
    )
    data = pdf(source)
    assert "uncharacteristically" not in pypdf.PdfReader(io.BytesIO(data)).pages[0].extract_text()
    add("a.pdf", data)
    hashes = frozenset({term_hash("uncharacteristically")})
    assert scan_repo(repo, hashes).problems == ["a.pdf: forbidden term in the PDF text"]


def test_a_clean_pdf_passes(repo: Path, add: Callable[..., Path]) -> None:
    add("a.pdf", pdf("A fine report"))
    result = scan_repo(repo, HASHES)
    assert (result.problems, result.not_checked, result.checked) == ([], [], 1)


def encrypted_pdf() -> bytes:
    writer = pypdf.PdfWriter(clone_from=io.BytesIO(pdf("fine")))
    writer.encrypt("secret", algorithm="RC4-128")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


@pytest.mark.parametrize("data", [b"%PDF-1.7\nbroken", b"", pdf("fine")[:900], encrypted_pdf()])
def test_a_pdf_that_cannot_be_read_is_a_problem(
    repo: Path, add: Callable[..., Path], data: bytes
) -> None:
    add("a.pdf", data)
    assert scan_repo(repo, HASHES).problems == ["a.pdf: this PDF could not be read"]


def test_a_pdf_with_no_text_is_listed_as_not_checked(repo: Path, add: Callable[..., Path]) -> None:
    add("a.pdf", pdf("#rect()"))
    assert scan_repo(repo, HASHES).not_checked == ["a.pdf: a PDF with no text in it"]


@pytest.mark.parametrize("encoding", ["utf-16", "utf-32", "utf-8-sig", "latin-1"])
def test_other_encodings_are_read(repo: Path, add: Callable[..., Path], encoding: str) -> None:
    add("a.txt", "caf\u00e9 quokka".encode(encoding))
    assert scan_repo(repo, HASHES).problems == ["a.txt: forbidden term on line 1"]


def test_binary_and_missing_files_are_listed_as_not_checked(
    repo: Path, add: Callable[..., Path]
) -> None:
    add("a.png", b"\x89PNG\0quokka")
    add("gone.md", "fine").unlink()
    result = scan_repo(repo, HASHES)
    assert result.problems == []
    assert result.not_checked == ["a.png: binary", "gone.md: not in the working tree"]


def test_a_line_break_in_a_path_cannot_start_a_line_of_output(
    repo: Path, add: Callable[..., Path]
) -> None:
    add("a\n::error::b.md", "quokka")
    assert scan_repo(repo, HASHES).problems == ["a?::error::b.md: forbidden term on line 1"]


# The command


def write_list(repo: Path) -> None:
    path = repo / LIST
    path.parent.mkdir(exist_ok=True)
    path.write_text("".join(f"{digest}\n" for digest in sorted(HASHES)))


def test_command_passes_on_a_clean_tree(
    repo: Path, add: Callable[..., Path], capsys: pytest.CaptureFixture[str]
) -> None:
    write_list(repo)
    add("a.md", "fine")
    assert main(["check-terms", "--repo", str(repo)]) == 0
    assert capsys.readouterr().out == "No forbidden term found (1 file checked against 3 terms).\n"


def test_command_fails_on_a_hit_without_printing_the_term_or_its_hash(
    repo: Path, add: Callable[..., Path], capsys: pytest.CaptureFixture[str]
) -> None:
    write_list(repo)
    add("a.md", "a quokka")
    add("b.png", b"\0")
    assert main(["check-terms", "--repo", str(repo)]) == 1
    output = "".join(capsys.readouterr())
    assert "a.md: forbidden term on line 1" in output
    assert "not checked: b.png: binary" in output
    assert "quokka" not in output
    assert term_hash("quokka") not in output


@pytest.mark.parametrize("content", [None, "# nothing yet\n"])
def test_command_says_so_when_there_is_no_list(
    repo: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, content: str
) -> None:
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    if content is not None:
        (repo / "checks").mkdir()
        (repo / LIST).write_text(content)
    assert main(["check-terms", "--repo", str(repo)]) == 0
    warning = capsys.readouterr().out
    assert "nothing was checked against any term" in warning
    assert not warning.startswith("::")

    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert main(["check-terms", "--repo", str(repo)]) == 0
    assert capsys.readouterr().out == f"::warning::{warning}"

    assert main(["check-terms", "--repo", str(repo), "--require-list"]) == 2


def test_command_stops_on_a_malformed_list(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "checks").mkdir()
    (repo / LIST).write_text("zebra crossing\n")
    assert main(["check-terms", "--repo", str(repo)]) == 2
    error = capsys.readouterr().err
    assert "line 1" in error
    assert "zebra" not in error


def test_command_takes_another_list(repo: Path, tmp_path: Path, add: Callable[..., Path]) -> None:
    add("a.md", "wombat")
    other = tmp_path / "other"
    other.write_text(term_hash("wombat"))
    assert main(["check-terms", "--repo", str(repo), "--hashes", str(other)]) == 1


def test_command_checks_text_from_the_environment(
    repo: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    write_list(repo)
    monkeypatch.setenv("PR_TITLE", "--hashes fine")
    monkeypatch.setenv("PR_BODY", "--fine\nquokka")
    command = ["check-terms", "--repo", str(repo), "--text-env", "PR_TITLE"]
    assert main(command) == 0
    assert main([*command, "PR_BODY"]) == 1
    assert "PR_BODY: forbidden term on line 2" in capsys.readouterr().err


def test_command_stops_when_a_named_variable_is_not_set(
    repo: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("NOT_SET", raising=False)
    assert main(["check-terms", "--repo", str(repo), "--text-env", "NOT_SET"]) == 2
    assert "NOT_SET is not set" in capsys.readouterr().err


def test_command_stops_outside_a_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["check-terms", "--repo", str(tmp_path)]) == 2
    error = capsys.readouterr().err
    assert error.startswith("open-eval: ")
    assert error.count("\n") == 1


def test_command_ignores_git_variables_that_point_elsewhere(
    repo: Path, tmp_path: Path, add: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    write_list(repo)
    add("a.md", "quokka")
    other = tmp_path / "other"
    git(tmp_path, "init", "-q", str(other))
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    assert main(["check-terms", "--repo", str(repo)]) == 1


def test_a_path_cannot_give_github_a_workflow_command(
    repo: Path, add: Callable[..., Path], capsys: pytest.CaptureFixture[str]
) -> None:
    write_list(repo)
    add("a.md", "quokka")
    add("::warning::b.md", "quokka")
    add("::error::c.md", "quokka")
    assert main(["check-terms", "--repo", str(repo)]) == 1
    lines = "".join(capsys.readouterr()).splitlines()
    assert len(lines) == 3
    assert not any(line.startswith("::") for line in lines)


# Marks that touch a word


@pytest.mark.parametrize(
    "text",
    [
        "quokka\u2122",
        "quokka\u00b9",
        "quokka\u2460",
        "quokka\u2776",
        "\u00bdquokka",
        "quokka\u02b0",
    ],
    ids=ascii,
)
def test_a_mark_that_touches_a_word_does_not_hide_it(text: str) -> None:
    assert find_forbidden(f"fine\n{text}", HASHES) == [2]
    assert find_forbidden(f"zebra\u00b2\ncrossing {text}", HASHES) == [1, 2]


@pytest.mark.parametrize("text", ["CO\u2082", "co2", "\uff23\uff2f\u2082"], ids=ascii)
def test_a_mark_can_also_be_part_of_a_word(text: str) -> None:
    assert find_forbidden(text, frozenset({term_hash("CO2")})) == [1]


def test_a_ligature_is_still_read_as_letters() -> None:
    assert find_forbidden("\ufb01ne\u00b9", frozenset({term_hash("fine")})) == [1]


def test_the_hash_of_a_term_with_a_mark_has_not_changed() -> None:
    assert term_hash("zebra\u2122") == hashlib.sha256(b"zebratm").hexdigest()


# What a PDF can hide


def pdf_with(
    stream: bytes = b"", filter_name: str = "/FlateDecode", info: dict[str, str] | None = None
) -> bytes:
    """A PDF with one page that says "fine", a page with the given stream, and properties."""
    writer = pypdf.PdfWriter(clone_from=io.BytesIO(pdf("fine")))
    content = StreamObject()
    content._data = stream or zlib.compress(b" ")
    content[NameObject("/Filter")] = NameObject(filter_name)
    page = writer.add_blank_page(300, 300)
    page[NameObject("/Contents")] = writer._add_object(content)
    # pypdf does not read the stream of a page that has no font.
    font = {"/Type": "/Font", "/Subtype": "/Type1", "/BaseFont": "/Helvetica"}
    named = DictionaryObject({NameObject(key): NameObject(value) for key, value in font.items()})
    fonts = DictionaryObject({NameObject("/F1"): named})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): fonts})
    writer.add_metadata(info or {})
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


@pytest.mark.parametrize(
    ("stream", "filter_name"), [(b"a damaged stream", "/FlateDecode"), (zlib.compress(b" "), "/Fl")]
)
def test_a_pdf_with_a_page_that_cannot_be_read_is_a_problem(
    repo: Path,
    add: Callable[..., Path],
    capsys: pytest.CaptureFixture[str],
    stream: bytes,
    filter_name: str,
) -> None:
    write_list(repo)
    add("a.pdf", pdf_with(stream, filter_name))
    assert main(["check-terms", "--repo", str(repo)]) == 1
    assert "".join(capsys.readouterr()) == "open-eval: a.pdf: this PDF could not be read\n"


@pytest.mark.parametrize("key", ["/Title", "/Author", "/Subject", "/Keywords", "/Anything"])
def test_the_properties_of_a_pdf_are_checked(
    repo: Path, add: Callable[..., Path], key: str
) -> None:
    add("a.pdf", pdf_with(info={"/Creator": "fine", key: "Zebra crossing"}))
    add("fine.pdf", pdf_with(info={"/Creator": "zebra", key: "crossing"}))
    assert scan_repo(repo, HASHES).problems == ["a.pdf: forbidden term in the PDF properties"]


@pytest.mark.parametrize("indirect", [False, True])
def test_a_pdf_with_a_property_that_cannot_be_decoded_is_a_problem(
    repo: Path, add: Callable[..., Path], indirect: bool
) -> None:
    writer = pypdf.PdfWriter(clone_from=io.BytesIO(pdf_with(info={"/Title": "fine"})))
    # UTF-8 is not allowed here. pypdf reads an even number of such bytes as UTF-16.
    title = ByteStringObject("Quokka en el pa\u00eds".encode())
    assert len(title) % 2 == 0
    writer._info[NameObject("/Title")] = writer._add_object(title) if indirect else title
    out = io.BytesIO()
    writer.write(out)
    add("a.pdf", out.getvalue())
    assert scan_repo(repo, HASHES).problems == ["a.pdf: this PDF could not be read"]


def test_the_properties_of_a_pdf_with_no_text_are_checked(
    repo: Path, add: Callable[..., Path]
) -> None:
    add("a.pdf", pdf('#set document(title: "quokka")\n#rect()'))
    result = scan_repo(repo, HASHES)
    assert result.problems == ["a.pdf: forbidden term in the PDF properties"]
    assert result.not_checked == ["a.pdf: a PDF with no text in it"]


def test_a_text_file_that_starts_like_a_pdf_is_also_checked_as_text(
    repo: Path, add: Callable[..., Path]
) -> None:
    add("binary.md", b"%PDF-1.7\n\0quokka")
    add("notes.md", "%PDF-1.7\nquokka")
    add("raw.pdf", "%PDF-1.7\nquokka")
    assert scan_repo(repo, HASHES).problems == [
        "binary.md: this PDF could not be read",
        "notes.md: this PDF could not be read",
        "notes.md: forbidden term on line 2",
        "raw.pdf: this PDF could not be read",
    ]


def test_ascii_text_has_one_reading_because_it_holds_no_mark() -> None:
    every = "".join(map(chr, range(128)))
    text = f"{every} co2 a+b x^2 `y` {every}"
    # With one mark in it, the text is read both ways, and only the mark tells them apart.
    [first, second] = readings(f"{text} \u00a9")
    assert list(readings(text)) == [list(words(text))] == [first[: len(second)]] == [second]
