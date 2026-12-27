# SPDX-License-Identifier: AGPL-3.0-or-later
"""The open-eval simulate command."""

import argparse
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .. import OpenEvalError
from ..output import say
from ..paths import GitError, checkout_top
from ..publish import write_public_texts
from ..terms import HASH_LIST, load_hashes
from .compare import NOT_COMPARED, Comparison, compare, read_published
from .report import REPORT_NAME, csv_files, markdown
from .suite import Sizes, run

SEED = 0
REPLICATES = 20
SIZES = Sizes()
_SHOWN = 20  # differences


def whole_count(text: str) -> int:
    try:
        count = int(text)
    except ValueError:
        count = 0
    if count < 1:
        raise argparse.ArgumentTypeError("must be a whole number of at least 1")
    return count


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    parser = commands.add_parser(
        "simulate", help="rate simulated leagues and report how the ratings behave"
    )
    parser.add_argument("--out", type=Path, required=True, help="a new or empty folder")
    parser.add_argument(
        "--seed", type=int, default=SEED, help="the seed of the leagues (default: %(default)s)"
    )
    parser.add_argument(
        "--replicates",
        type=whole_count,
        default=REPLICATES,
        help="how many leagues each scenario has (default: %(default)s)",
    )
    parser.add_argument(
        "--jobs",
        type=whole_count,
        default=os.cpu_count() or 1,
        help="how many processes to use, which never changes a result (default: all CPUs)",
    )
    parser.add_argument(
        "--compare", type=Path, metavar="DIR", help="a folder with a published report to compare"
    )
    parser.add_argument(
        "--hashes",
        type=Path,
        help="the hash list for the wording check of the report "
        f"(default: {HASH_LIST} in the checkout of the current folder)",
    )
    parser.set_defaults(run=_run)


@contextmanager
def writing_to(folder: Path) -> Iterator[None]:
    try:
        yield
    except OSError as error:
        raise OpenEvalError(f"cannot write to {folder}: {error}") from error


def hash_list(other_way: str = "") -> Path:
    """The hash list of the checkout. The other way is what else the user can do without one."""
    try:
        return checkout_top(Path.cwd()) / HASH_LIST
    except GitError as error:
        raise OpenEvalError(
            f"no hash list for the wording check: {error}. Run this in the checkout{other_way}."
        ) from error


def claim(folder: Path) -> None:
    """Make the output folder, or take an empty one, and show that it can be written to."""
    with writing_to(folder):
        folder.mkdir(parents=True, exist_ok=True)
        if any(folder.iterdir()):
            raise OpenEvalError(f"{folder} is not empty. Choose a new folder.")
        with tempfile.TemporaryFile(dir=folder) as file:
            file.write(b"0")


def _run(args: argparse.Namespace) -> int:
    # matplotlib is slow to load, and neither the other commands nor the processes need it.
    from .figures import draw_figures

    hashes = load_hashes(args.hashes or hash_list(", or name the list with --hashes"))
    published = None if args.compare is None else read_published(args.compare)
    claim(args.out)
    results = run(args.seed, args.replicates, args.jobs, SIZES)
    texts = {REPORT_NAME: markdown(results), **csv_files(results)}
    with writing_to(args.out):
        # Simulated data has no codes of real players or matches.
        write_public_texts(args.out, texts, codes=frozenset(), hashes=hashes)
        figures = draw_figures(results, args.out)
    say(f"wrote {len(texts) + len(figures)} files to {args.out}")
    if published is None:
        return 0
    return say_comparison(compare(texts, published), args.compare, NOT_COMPARED)


def say_comparison(found: Comparison, folder: Path, not_compared: str) -> int:
    """Print what differs, and return the exit code."""
    for difference in found.differences[:_SHOWN]:
        say(f"differs: {difference}")
    if len(found.differences) > _SHOWN:
        say(f"and {len(found.differences) - _SHOWN} more differences")
    say(f"numbers compared with {folder}: {found.numbers}")
    say(f"differences: {len(found.differences)}")
    say(f"not compared: {not_compared}")
    return 1 if found.differences else 0
