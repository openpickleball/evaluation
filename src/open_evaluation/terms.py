# SPDX-License-Identifier: AGPL-3.0-or-later
"""The wording check of METHOD.md section 15.

Terms are known only by their hashes, so no message here repeats a term, a
hash, or a line of the hash list.
"""

import argparse
import hashlib
import io
import logging
import os
import re
import unicodedata
from collections.abc import Collection, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import pypdf

from . import OpenEvalError
from .output import complain, one_line, say
from .paths import checkout_top, git

HASH_LIST = Path("checks/forbidden-terms.sha256")
MAX_WORDS = 3
# Published records, which are never rewritten. Matched from the top of the repository only.
EXEMPT_FILES = ("writeup.md",)
EXEMPT_FOLDERS = ("reports/", "preregistration/")

_WORD = re.compile(r"[^\W_]+")
_HASH = re.compile(rb"[0-9a-f]{64}")
_LINE_END_HYPHEN = re.compile(r"[-\u00ad\u2010][ \t]*\n\s*")
# UTF-32 first: its little-endian mark starts with the UTF-16 one.
_BYTE_ORDER_MARKS = (
    (b"\xff\xfe\0\0", "utf-32"),
    (b"\0\0\xfe\xff", "utf-32"),
    (b"\xff\xfe", "utf-16"),
    (b"\xfe\xff", "utf-16"),
)
_SUBMODULE = b"160000"


class ForbiddenTermError(OpenEvalError):
    """A text holds a forbidden term."""

    exit_code = 1


class UnreadablePdfError(OpenEvalError):
    """A PDF could not be read in full."""

    exit_code = 1


class HashListError(OpenEvalError):
    """The hash list cannot be used."""


class MissingHashListError(HashListError):
    """There is no hash list, or it holds no hashes."""


@dataclass
class ScanResult:
    """What a scan of a repository found."""

    problems: list[str] = field(default_factory=list)
    not_checked: list[str] = field(default_factory=list)
    checked: int = 0


def words(text: str) -> Iterator[tuple[str, int]]:
    """Each word of the text in lowercase, with the 1-based line it starts on."""
    text = unicodedata.normalize("NFKC", text)
    text = "".join(char for char in text if unicodedata.category(char) != "Cf").lower()
    line, position = 1, 0
    for match in _WORD.finditer(text):
        line += text.count("\n", position, match.start())
        position = match.start()
        yield match.group(), line


def readings(text: str) -> Iterator[list[tuple[str, int]]]:
    """The words of the text, read in each way that a reader could.

    A mark such as a trademark sign or a footnote number can be part of a word
    (CO2 with a subscript) or only touch it, so it is read as letters or digits
    first and then, when there is one, as a space.
    """
    yield list(words(text))
    if text.isascii():
        return  # no ASCII character is such a mark
    spaced = "".join(" " if _is_mark(char) else char for char in text)
    if spaced != text:
        yield list(words(spaced))


def _is_mark(char: str) -> bool:
    raised_or_lowered = unicodedata.decomposition(char).startswith(("<super>", "<sub>"))
    return raised_or_lowered or unicodedata.category(char) in ("No", "So")


def _hash_words(run: list[str]) -> str:
    return hashlib.sha256(" ".join(run).encode()).hexdigest()


def term_hash(term: str) -> str:
    """The hash that stands for a term in the hash list."""
    run = [word for word, _ in words(term)]
    if not 1 <= len(run) <= MAX_WORDS:
        raise ValueError("a term must have one to three words")
    return _hash_words(run)


def load_hashes(path: Path) -> frozenset[str]:
    """Read a hash list: one sha256 per line, with blank lines and # comments."""
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        raise MissingHashListError(f"there is no hash list at {path}") from None
    return parse_hashes(data, str(path))


def parse_hashes(data: bytes, where: str) -> frozenset[str]:
    """The hashes in a hash list with these bytes. where names it in a message."""
    hashes = set()
    for number, line in enumerate(data.splitlines(), start=1):
        line = line.strip().lower()
        if not line or line.startswith(b"#"):
            continue
        if not _HASH.fullmatch(line):
            raise HashListError(f"{where}: line {number} is not a sha256 hash")
        hashes.add(line.decode())
    if not hashes:
        raise MissingHashListError(f"the hash list at {where} is empty")
    return frozenset(hashes)


def find_forbidden(text: str, hashes: Collection[str]) -> list[int]:
    """The lines on which a forbidden term starts."""
    if not hashes:
        raise MissingHashListError("there are no hashes to check the text against")
    lines = {
        line
        for found in readings(text)
        for start, (_, line) in enumerate(found)
        for end in range(start + 1, min(start + MAX_WORDS, len(found)) + 1)
        if _hash_words([word for word, _ in found[start:end]]) in hashes
    }
    return sorted(lines)


def check_text(text: str, where: str, hashes: Collection[str]) -> None:
    """Raise ForbiddenTermError if the text holds a forbidden term."""
    lines = find_forbidden(text, hashes)
    if lines:
        numbers = ", ".join(str(line) for line in lines)
        raise ForbiddenTermError(f"{where}: forbidden term on line {numbers}")


def scan_repo(root: Path, hashes: Collection[str]) -> ScanResult:
    """Check every tracked file of the checkout that holds root, and its path."""
    top = checkout_top(root)
    entries = [entry for entry in git(top, "ls-files", "-s", "-z").split(b"\0") if entry]
    # Unmerged paths are listed once per stage.
    modes = {os.fsdecode(name): info[:6] for info, _, name in (e.partition(b"\t") for e in entries)}
    result = ScanResult()
    for number, (name, mode) in enumerate(modes.items(), start=1):
        if name in EXEMPT_FILES or name.startswith(EXEMPT_FOLDERS):
            continue
        where = one_line(name)
        if find_forbidden(name, hashes):
            where = f"tracked file {number} in git ls-files (path not shown)"
            result.problems.append(f"{where}: forbidden term in its path")
        if mode != _SUBMODULE:
            _scan_file(top / name, where, hashes, result)
    return result


def _scan_file(path: Path, where: str, hashes: Collection[str], result: ScanResult) -> None:
    if path.is_symlink():
        data = os.fsencode(path.readlink())
    elif path.is_file():
        data = path.read_bytes()
        named_pdf = path.suffix.lower() == ".pdf"
        if named_pdf or data.startswith(b"%PDF-"):
            checked = _scan_pdf(data, where, hashes, result)
            # Under another name, people can read the file itself as text.
            if named_pdf or b"\0" in data:
                result.checked += checked
                return
    else:
        result.not_checked.append(f"{where}: not in the working tree")
        return
    text = _decode(data)
    if text is None:
        result.not_checked.append(f"{where}: binary")
        return
    result.checked += 1
    try:
        check_text(text, where, hashes)
    except ForbiddenTermError as error:
        result.problems.append(str(error))


def _scan_pdf(data: bytes, where: str, hashes: Collection[str], result: ScanResult) -> bool:
    """Check a PDF, and say whether it had text to check."""
    try:
        text, properties = read_pdf(data)
    except UnreadablePdfError as error:
        result.problems.append(f"{where}: {error}")
        return False
    if any(find_forbidden(value, hashes) for value in properties):
        result.problems.append(f"{where}: forbidden term in the PDF properties")
    if not text.strip():
        result.not_checked.append(f"{where}: a PDF with no text in it")
        return False
    if any(find_forbidden(reading, hashes) for reading in pdf_readings(text)):
        result.problems.append(f"{where}: forbidden term in the PDF text")
    return True


class _Records(logging.Handler):
    """Keeps the log records it is given."""

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


@contextmanager
def _pypdf_log() -> Iterator[list[logging.LogRecord]]:
    """Collect what pypdf logs at WARNING or above, and keep it off the terminal."""
    logger = logging.getLogger("pypdf")
    handler = _Records()
    level, propagate = logger.level, logger.propagate
    logger.addHandler(handler)
    logger.setLevel(logging.WARNING)
    logger.propagate = False
    try:
        yield handler.records
    finally:
        logger.removeHandler(handler)
        logger.setLevel(level)
        logger.propagate = propagate


def pdf_readings(text: str) -> tuple[str, str]:
    """The text of a PDF as it is, and with the hyphens at line ends removed."""
    return text, _LINE_END_HYPHEN.sub("", text)


def read_pdf(data: bytes) -> tuple[str, list[str]]:
    """The text of a PDF, and the values of its properties, such as the title."""
    pages, properties = read_pdf_pages(data)
    return "\n".join(pages), properties


def read_pdf_pages(data: bytes) -> tuple[list[str], list[str]]:
    """The text of each page of a PDF, and the values of its properties.

    Raises UnreadablePdfError unless pypdf reads all of it without a complaint.
    """
    with _pypdf_log() as records:
        try:
            reader = pypdf.PdfReader(io.BytesIO(data))
            pages = [page.extract_text() for page in reader.pages]
            info = reader.metadata or {}
            # Reading by key follows an indirect reference to the value itself.
            values = [info[key] for key in info]
            properties = [str(value) for value in values]
        # A damaged file can make the parser raise anything, and whatever it
        # raises means that the file was not read.
        except Exception as error:
            raise UnreadablePdfError("this PDF could not be read") from error
    # pypdf only logs a page it cannot decompress, and gives no text for it.
    # A value it cannot decode stays bytes, and str() would guess at the encoding.
    if records or any(isinstance(value, bytes) for value in values):
        raise UnreadablePdfError("this PDF could not be read")
    return pages, properties


def _decode(data: bytes) -> str | None:
    """The text of a file, or None when it is binary."""
    for mark, encoding in _BYTE_ORDER_MARKS:
        if data.startswith(mark):
            return data.decode(encoding, errors="replace")
    return None if b"\0" in data else data.decode(errors="replace")


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    parser = commands.add_parser(
        "check-terms", help="check the tracked files for terms that public files must not contain"
    )
    parser.add_argument("--repo", type=Path, required=True, help="a folder in the checkout")
    parser.add_argument("--hashes", type=Path, help=f"the hash list (default: {HASH_LIST})")
    parser.add_argument(
        "--text-env",
        metavar="NAME",
        nargs="+",
        action="extend",
        default=[],
        help="also check the text in these environment variables",
    )
    parser.add_argument(
        "--require-list", action="store_true", help="fail when there is no hash list"
    )
    parser.set_defaults(run=_run)


def in_github() -> bool:
    """Whether this runs in GitHub Actions. It only decides how a warning is printed."""
    return os.environ.get("GITHUB_ACTIONS") == "true"


def _run(args: argparse.Namespace) -> int:
    unset = [name for name in args.text_env if name not in os.environ]
    if unset:
        raise OpenEvalError(f"environment variable {', '.join(unset)} is not set")
    top = checkout_top(args.repo)
    try:
        hashes = load_hashes(args.hashes or top / HASH_LIST)
    except MissingHashListError as error:
        if args.require_list:
            raise
        say(f"Warning: {error}, so nothing was checked against any term.", warning=in_github())
        return 0

    result = scan_repo(top, hashes)
    problems = list(result.problems)
    for name in args.text_env:
        try:
            check_text(os.environ[name], name, hashes)
        except ForbiddenTermError as error:
            problems.append(str(error))
    for note in result.not_checked:
        say(f"not checked: {note}")
    if problems:
        for problem in problems:
            complain(problem)
        return ForbiddenTermError.exit_code
    files = "1 file" if result.checked == 1 else f"{result.checked} files"
    terms = "1 term" if len(hashes) == 1 else f"{len(hashes)} terms"
    say(f"No forbidden term found ({files} checked against {terms}).")
    return 0
