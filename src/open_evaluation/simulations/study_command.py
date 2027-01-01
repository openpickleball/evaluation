# SPDX-License-Identifier: AGPL-3.0-or-later
"""The open-eval study command.

It has no option for the seed or the number of leagues, so that nobody can run a study with
other values until they like its result.
"""

import argparse
import os
from collections.abc import Callable
from functools import partial
from pathlib import Path

from ..output import say
from ..publish import write_public_texts
from ..terms import load_hashes
from . import (
    gap_report,
    gap_study,
    match_count_report,
    match_count_study,
    reliability_report,
    reliability_study,
    weight_report,
    weight_study,
    win_weight_report,
    win_weight_study,
)
from .command import claim, hash_list, say_comparison, whole_count, writing_to
from .compare import compare_lines, read_published
from .self_reported import NAME, SEED, SIZES, run_self_reported
from .study_report import CSV_NAMES, REPORT_NAME, csv_files, markdown

type _Texts = dict[str, str]
type _Draw = Callable[[Path], list[str]]  # writes the figures, and returns their names


def _self_reported(jobs: int) -> tuple[_Texts, _Draw]:
    # matplotlib is slow to load, and neither the other commands nor the processes need it.
    from .study_figures import draw_study_figures

    results = run_self_reported(SEED, SIZES, jobs)
    texts = {REPORT_NAME: markdown(results), **csv_files(results)}
    return texts, partial(draw_study_figures, results)


def _reliability(jobs: int) -> tuple[_Texts, _Draw]:
    from .reliability_figures import draw_reliability_figures

    study, report = reliability_study, reliability_report
    results = study.run_reliability(study.SEED, study.SIZES, jobs)
    texts = {report.REPORT_NAME: report.markdown(results), **report.csv_files(results)}
    return texts, partial(draw_reliability_figures, results)


def _win_weight(jobs: int) -> tuple[_Texts, _Draw]:
    from .win_weight_figures import draw_win_weight_figures

    study, report = win_weight_study, win_weight_report
    results = study.run_win_weight(study.SEED, study.SIZES, jobs)
    texts = {report.REPORT_NAME: report.markdown(results), **report.csv_files(results)}
    return texts, partial(draw_win_weight_figures, results)


def _team_weight(jobs: int) -> tuple[_Texts, _Draw]:
    from .weight_figures import draw_weight_figures

    study, report = weight_study, weight_report
    results = study.run_team_weight(study.SEED, study.SIZES, jobs)
    texts = {report.REPORT_NAME: report.markdown(results), **report.csv_files(results)}
    return texts, partial(draw_weight_figures, results)


def _rating_gap(jobs: int) -> tuple[_Texts, _Draw]:
    from .gap_figures import draw_gap_figures

    study, report = gap_study, gap_report
    results = study.run_rating_gap(study.SEED, study.SIZES, jobs)
    texts = {report.REPORT_NAME: report.markdown(results), **report.csv_files(results)}
    return texts, partial(draw_gap_figures, results)


def _match_counts(jobs: int) -> tuple[_Texts, _Draw]:
    study, report = match_count_study, match_count_report
    results = study.run_match_counts(study.SEED, study.Sizes(), jobs)
    texts = {report.REPORT_NAME: report.markdown(results), **report.csv_files(results)}
    return texts, lambda _: []  # its tables say it all


# Each study with the names of its text files.
_STUDIES = {
    NAME: (_self_reported, (REPORT_NAME, *CSV_NAMES)),
    reliability_study.NAME: (
        _reliability,
        (reliability_report.REPORT_NAME, *reliability_report.CSV_NAMES),
    ),
    win_weight_study.NAME: (
        _win_weight,
        (win_weight_report.REPORT_NAME, *win_weight_report.CSV_NAMES),
    ),
    weight_study.NAME: (_team_weight, (weight_report.REPORT_NAME, *weight_report.CSV_NAMES)),
    gap_study.NAME: (_rating_gap, (gap_report.REPORT_NAME, *gap_report.CSV_NAMES)),
    match_count_study.NAME: (
        _match_counts,
        (match_count_report.REPORT_NAME, *match_count_report.CSV_NAMES),
    ),
}


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    parser = commands.add_parser(
        "study", help="study the engine on simulated leagues, with a fixed design"
    )
    parser.add_argument("--name", choices=list(_STUDIES), required=True, help="the study")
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
    study, names = _STUDIES[args.name]
    hashes = load_hashes(hash_list())
    published = None if args.compare is None else read_published(args.compare, names)
    claim(args.out)
    texts, draw = study(args.jobs)
    with writing_to(args.out):
        # Simulated data has no codes of real players or matches.
        write_public_texts(args.out, texts, codes=frozenset(), hashes=hashes)
        figures = draw(args.out)
    say(f"wrote {len(texts) + len(figures)} files to {args.out}")
    if published is None:
        return 0
    return say_comparison(compare_lines(texts, published), args.compare, "the figures")
