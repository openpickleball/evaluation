# SPDX-License-Identifier: AGPL-3.0-or-later
"""The open-eval study command.

It has no option for the seed or the number of leagues, so that nobody can run a study with
other values until they like its result.
"""

import argparse
import os
from pathlib import Path

from ..output import say
from ..publish import write_public_texts
from ..terms import load_hashes
from .command import claim, hash_list, say_comparison, whole_count, writing_to
from .compare import compare_lines, read_published
from .self_reported import NAME, SEED, SIZES, run_self_reported
from .study_report import CSV_NAMES, REPORT_NAME, csv_files, markdown


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    parser = commands.add_parser(
        "study", help="compare engine settings on simulated leagues, with a fixed design"
    )
    parser.add_argument("--name", choices=[NAME], required=True, help="the study")
    parser.add_argument("--out", type=Path, required=True, help="a new or empty folder")
    parser.add_argument(
        "--jobs",
        type=whole_count,
        default=os.cpu_count() or 1,
        help="how many processes to use, which never changes a result (default: all CPUs)",
    )
    parser.add_argument(
        "--compare", type=Path, metavar="DIR", help="a folder with a published report to compare"
    )
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> int:
    # matplotlib is slow to load, and neither the other commands nor the processes need it.
    from .study_figures import draw_study_figures

    hashes = load_hashes(hash_list())
    names = (REPORT_NAME, *CSV_NAMES)
    published = None if args.compare is None else read_published(args.compare, names)
    claim(args.out)
    results = run_self_reported(SEED, SIZES, args.jobs)
    texts = {REPORT_NAME: markdown(results), **csv_files(results)}
    with writing_to(args.out):
        # Simulated data has no codes of real players or matches.
        write_public_texts(args.out, texts, codes=frozenset(), hashes=hashes)
        figures = draw_study_figures(results, args.out)
    say(f"wrote {len(texts) + len(figures)} files to {args.out}")
    if published is None:
        return 0
    return say_comparison(compare_lines(texts, published), args.compare, "the figures")
