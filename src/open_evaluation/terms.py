# SPDX-License-Identifier: AGPL-3.0-or-later
"""The wording check of METHOD.md section 15.

Terms are known only by their hashes, so no message here repeats a term, a
hash, or a line of the hash list.
"""

import argparse
import hashlib
import io
import os
import re
import unicodedata
from collections.abc import Collection, Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pypdf
from pypdf.errors import DependencyError, PyPdfError

from . import OpenEvalError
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
# What pypdf raises on a damaged file: its own errors, and plain ones from its parser.
_PDF_ERRORS = (
    PyPdfError,
    DependencyError,
    ArithmeticError,
    AttributeError,
    LookupError,
    RuntimeError,
    TypeError,
    ValueError,
)


class ForbiddenTermError(OpenEvalError):
    """A text holds a forbidden term."""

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
        lines = path.read_bytes().splitlines()
    except FileNotFoundError:
        raise MissingHashListError(f"there is no hash list at {path}") from None
    hashes = set()
    for number, line in enumerate(lines, start=1):
        line = line.strip().lower()
        if not line or line.startswith(b"#"):
            continue
        if not _HASH.fullmatch(line):
            raise HashListError(f"{path}: line {number} is not a sha256 hash")
        hashes.add(line.decode())
    if not hashes:
        raise MissingHashListError(f"the hash list at {path} is empty")
    return frozenset(hashes)


def find_forbidden(text: str, hashes: Collection[str]) -> list[int]:
    """The lines on which a forbidden term starts."""
    if not hashes:
        raise MissingHashListError("there are no hashes to check the text against")
    found = list(words(text))
    lines = {
        line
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
        # A line break in a path must not start a line of output, which GitHub could obey.
        where = "".join(char if char.isprintable() else "?" for char in name)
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
        if path.suffix.lower() == ".pdf" or data.startswith(b"%PDF-"):
            _scan_pdf(data, where, hashes, result)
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


def _scan_pdf(data: bytes, where: str, hashes: Collection[str], result: ScanResult) -> None:
    try:
        text = pdf_text(data)
    except _PDF_ERRORS:
        result.problems.append(f"{where}: this PDF could not be read")
        return
    if not text.strip():
        result.not_checked.append(f"{where}: a PDF with no text in it")
        return
    result.checked += 1
    if find_forbidden(text, hashes) or find_forbidden(_LINE_END_HYPHEN.sub("", text), hashes):
        result.problems.append(f"{where}: forbidden term in the PDF text")


def pdf_text(data: bytes) -> str:
    """The text of every page of a PDF."""
    return "\n".join(page.extract_text() for page in pypdf.PdfReader(io.BytesIO(data)).pages)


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
        prefix = "::warning::" if os.environ.get("GITHUB_ACTIONS") == "true" else ""
        print(f"{prefix}Warning: {error}, so nothing was checked against any term.")
        return 0

    result = scan_repo(top, hashes)
    problems = list(result.problems)
    for name in args.text_env:
        try:
            check_text(os.environ[name], name, hashes)
        except ForbiddenTermError as error:
            problems.append(str(error))
    for note in result.not_checked:
        print(f"not checked: {note}")
    if problems:
        raise ForbiddenTermError("\n".join(problems))
    files = "1 file" if result.checked == 1 else f"{result.checked} files"
    terms = "1 term" if len(hashes) == 1 else f"{len(hashes)} terms"
    print(f"No forbidden term found ({files} checked against {terms}).")
    return 0
