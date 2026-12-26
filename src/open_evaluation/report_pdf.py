# SPDX-License-Identifier: AGPL-3.0-or-later
"""The PDF of a cycle's report, made from report.md and its figures.

The words go to a fixed layout as data. Before a PDF is written, its text is read back and
has to be the text of the report, so it can lack nothing and add nothing. The same report
gives the same bytes with the same versions of typst and matplotlib, which uv.lock fixes.
"""

import argparse
import json
import os
import shlex
import shutil
import tempfile
import xml.etree.ElementTree as ElementTree
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import asdict
from pathlib import Path

import matplotlib
import typst

from . import OpenEvalError
from .cycle_report import REPORT_FILE
from .lock import cycle_number
from .output import say
from .paths import checkout_top
from .publish import check_no_codes
from .records import open_records
from .report_blocks import Block, Bullets, Figure, Heading, Paragraph, Table, plain, read_blocks
from .score_export import known_codes
from .score_sources import CycleNames
from .terms import HASH_LIST, check_text, load_hashes, pdf_readings, read_pdf_pages

PDF_FILE = "report.pdf"
LAYOUT = Path(__file__).with_name("report_layout.typ")

# Only these two. The same folder has a font of last resort, which would hide that a
# character has no glyph.
_FIGURE_FONTS = ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf")
_SVG = "{http://www.w3.org/2000/svg}"
# The text of the first is in pixels, and the second is not drawn.
_UNCHECKED_PARTS = ("image", "foreignObject")


class NoReportError(OpenEvalError):
    """There is no report here to make a PDF from."""


class ReportPdfError(OpenEvalError):
    """The PDF of a report cannot be made as it has to be."""

    exit_code = 1


def write_pdf(repo: Path, records: Path, cycle: int, deviation: int | None = None) -> Path:
    """Write the PDF beside the report in this checkout, and give its path.

    A refusal writes nothing, and a PDF that is there already stays as it is.
    """
    top, names = checkout_top(repo), CycleNames(cycle)
    folder, branch = top / names.folder, names.branch
    if deviation is not None:
        folder, branch = folder / f"deviation-{deviation}", names.deviation_branch(deviation)
    if not (folder / REPORT_FILE).is_file():
        raise NoReportError(
            f"there is no {(folder / REPORT_FILE).relative_to(top)} in this checkout. Switch to "
            f"the branch {branch.removeprefix('refs/heads/')} and run this again"
        )
    store = open_records(records)
    if cycle not in store.locked_cycles():
        raise NoReportError(f"cycle {cycle} has no finished lock record in {store.root}")
    hashes = load_hashes(top / HASH_LIST)
    pdf = make_pdf(folder, codes=known_codes(store, cycle), hashes=hashes)
    _replace(folder / PDF_FILE, pdf)
    return folder / PDF_FILE


def _replace(path: Path, data: bytes) -> None:
    """Write a file in one step, so that it is the old one or the whole new one."""
    handle, name = tempfile.mkstemp(prefix=".new-", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
        temporary.chmod(0o644)
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def make_pdf(folder: Path, *, codes: Collection[str], hashes: Collection[str]) -> bytes:
    """The PDF of the report.md in a folder, once every check has passed. It writes nothing.

    The report and its figures are checked first, so that no later message can repeat a term
    or a code from them.
    """
    report = _decode((folder / REPORT_FILE).read_bytes(), REPORT_FILE)
    _check(report, REPORT_FILE, codes, hashes)
    blocks = read_blocks(report)
    names = dict.fromkeys(block.file for block in blocks if isinstance(block, Figure))
    figures, figure_texts = {}, {}
    for number, name in enumerate(names, start=1):
        _check(name, f"the name of figure {number}", codes, hashes)
        figures[name] = (folder / name).read_bytes()
        svg = _decode(figures[name], name)
        _check(svg, name, codes, hashes)
        figure_texts[name] = _figure_text(name, svg)
    pdf = _render(blocks, figures)
    pages, properties = read_pdf_pages(pdf)
    _check_same_words(pages, blocks, figure_texts)
    for reading in pdf_readings("\n".join(pages)):
        _check(reading, PDF_FILE, codes, hashes)
    for value in properties:
        _check(value, f"the properties of {PDF_FILE}", codes, hashes)
    return pdf


def _check(text: str, where: str, codes: Collection[str], hashes: Collection[str]) -> None:
    check_no_codes(text, codes, where)
    check_text(text, where, hashes)


def _decode(data: bytes, name: str) -> str:
    try:
        return data.decode()
    except UnicodeDecodeError:
        raise ReportPdfError(f"{name} is not UTF-8") from None


def _figure_text(name: str, svg: str) -> str:
    """All that a figure says, in the order in which it is drawn."""
    try:
        root = ElementTree.fromstring(svg)
    except ElementTree.ParseError as error:
        raise ReportPdfError(f"{name} is not an SVG figure") from error
    if root.tag != f"{_SVG}svg":
        raise ReportPdfError(f"{name} is not an SVG figure")
    if any(next(root.iter(_SVG + part), None) is not None for part in _UNCHECKED_PARTS):
        raise ReportPdfError(f"{name} has a part whose text cannot be checked")
    return "".join("".join(one.itertext()) for one in root.iter(f"{_SVG}text"))


def _render(blocks: Sequence[Block], figures: Mapping[str, bytes]) -> bytes:
    """The PDF, made of the layout, the words and the figures and of nothing else."""
    report = {"title": plain(blocks[0].words), "blocks": [_as_data(one) for one in blocks]}
    files = {
        "main.typ": LAYOUT.read_bytes(),
        "report.json": json.dumps(report).encode(),
        **figures,
    }
    with tempfile.TemporaryDirectory() as made:
        # Without an empty root, a figure could show a file of the folder this runs in.
        root, fonts = Path(made, "root"), Path(made, "fonts")
        root.mkdir()
        fonts.mkdir()
        for name in _FIGURE_FONTS:
            shutil.copyfile(Path(matplotlib.get_data_path(), "fonts/ttf", name), fonts / name)
        try:
            pdf, warnings = typst.compile_with_warnings(
                files,
                root=root,
                font_paths=typst.Fonts(include_system_fonts=False, font_paths=[fonts]),
                format="pdf",
                # With this standard, a character that no font has is an error.
                pdf_standards="ua-1",
                timestamp=0,
            )
        except typst.TypstError as error:
            raise ReportPdfError(f"the PDF cannot be made: {error.message}") from error
    if warnings:
        raise ReportPdfError(f"the PDF cannot be made without a warning: {warnings[0].message}")
    return pdf


def _as_data(block: Block) -> dict[str, object]:
    """A block as the layout reads it."""
    match block:
        case Heading():
            return {"kind": "heading"} | asdict(block)
        case Paragraph():
            return {"kind": "paragraph"} | asdict(block)
        case Bullets():
            return {"kind": "list"} | asdict(block)
        case Table():
            return {"kind": "table"} | asdict(block)
        case Figure():
            return {"kind": "figure", "alt": plain(block.words)} | asdict(block)


def _check_same_words(
    pages: Sequence[str], blocks: Sequence[Block], figure_texts: Mapping[str, str]
) -> None:
    """Refuse a PDF whose text is not that of the report, in the same order.

    White space is left out, because lines end elsewhere. A page ends with its number, and
    it can start with the header of a table that goes on.
    """
    expected = _squeeze("".join(_texts(blocks, figure_texts)))
    headers = [
        _squeeze("".join(map(plain, one.rows[0]))) for one in blocks if isinstance(one, Table)
    ]
    place = 0
    for number, page in enumerate(pages, start=1):
        found, foot = _squeeze(page), f"{number}/{len(pages)}"
        rests = [
            found[len(header) : -len(foot)]
            for header in ("", *headers)
            if found.endswith(foot) and found.startswith(header)
        ]
        rest = next((one for one in rests if expected.startswith(one, place)), None)
        if rest is None:
            raise ReportPdfError(f"page {number} of the PDF has not the words of {REPORT_FILE}")
        place += len(rest)
    if place != len(expected):
        raise ReportPdfError(f"the end of the PDF has not the words of {REPORT_FILE}")


def _texts(blocks: Sequence[Block], figure_texts: Mapping[str, str]) -> Iterator[str]:
    """Every text that the PDF shows, in its order."""
    for block in blocks:
        match block:
            case Bullets():
                yield from (f"\u2022{plain(item)}" for item in block.items)
            case Table():
                yield from (plain(cell) for row in block.rows for cell in row)
            case Figure():
                yield figure_texts[block.file]
                yield plain(block.words)
            case Heading() | Paragraph():
                yield plain(block.words)


def _squeeze(text: str) -> str:
    return "".join(text.split())


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    parser = commands.add_parser(
        "pdf", help="make report.pdf from the report.md of a scored cycle, once it is final"
    )
    parser.add_argument(
        "--repo", type=Path, required=True, help="a checkout of the branch with the report"
    )
    parser.add_argument("--records", type=Path, required=True, help="the private records folder")
    parser.add_argument("--cycle", type=cycle_number, required=True, help="the cycle")
    parser.add_argument(
        "--deviation",
        type=cycle_number,
        metavar="NUMBER",
        help="the number of a deviation, for the PDF of its report",
    )
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> int:
    path = write_pdf(args.repo, args.records, args.cycle, args.deviation)
    say(f"The PDF is in {path}")
    say("Look at each page. After another edit of report.md, make the PDF again.")
    here, name = shlex.quote(str(path.parent)), PDF_FILE
    say(f"commit: git -C {here} add {name} && git -C {here} commit -s -m 'Add the PDF' -- {name}")
    return 0
