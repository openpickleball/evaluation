# SPDX-License-Identifier: AGPL-3.0-or-later
"""The open-eval simulate command."""

import argparse
import os
from pathlib import Path

from ..output import say
from ..paths import require_empty
from .compare import NOT_COMPARED, Comparison, compare, read_published
from .report import REPORT_NAME, csv_files, markdown
from .suite import Sizes, run

SEED = 0
REPLICATES = 20
SIZES = Sizes()
_SHOWN = 20  # differences


def _count(text: str) -> int:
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
        type=_count,
        default=REPLICATES,
        help="how many leagues each scenario has (default: %(default)s)",
    )
    parser.add_argument(
        "--jobs",
        type=_count,
        default=os.cpu_count() or 1,
        help="how many processes to use, which never changes a result (default: all CPUs)",
    )
    parser.add_argument(
        "--compare", type=Path, metavar="DIR", help="a folder with a published report to compare"
    )
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> int:
    # matplotlib is slow to load, and neither the other commands nor the processes need it.
    from .figures import draw_figures

    require_empty(args.out)
    published = None if args.compare is None else read_published(args.compare)
    results = run(args.seed, args.replicates, args.jobs, SIZES)
    texts = {REPORT_NAME: markdown(results), **csv_files(results)}
    args.out.mkdir(parents=True, exist_ok=True)
    for name, text in texts.items():
        (args.out / name).write_text(text, encoding="utf-8", newline="\n")
    figures = draw_figures(results, args.out)
    say(f"wrote {len(texts) + len(figures)} files to {args.out}")
    if published is None:
        return 0
    return _say_comparison(compare(texts, published), args.compare)


def _say_comparison(found: Comparison, folder: Path) -> int:
    for difference in found.differences[:_SHOWN]:
        say(f"differs: {difference}")
    if len(found.differences) > _SHOWN:
        say(f"and {len(found.differences) - _SHOWN} more differences")
    say(f"numbers compared with {folder}: {found.numbers}")
    say(f"one unit apart in the last printed place: {found.rounded}")
    say(f"differences: {len(found.differences)}")
    say(f"not compared: {NOT_COMPARED}")
    return 1 if found.differences else 0
