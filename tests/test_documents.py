# SPDX-License-Identifier: AGPL-3.0-or-later
"""The commands in the README, the runbook and cycles/README.md are ones that open-eval takes."""

import argparse
import re
import shlex
from collections.abc import Iterator
from itertools import groupby

import pytest

from lock_repo import ROOT
from open_evaluation.cli import build_parser

RUNBOOK = "RUNBOOK.md"
# The commands of which each document has to show at least one whole call. So a change that
# hides them from these tests fails.
SHOWN = {
    "README.md": {"stand-in", "validate", "simulate"},
    RUNBOOK: {
        "check-cycles",
        "check-terms",
        "count",
        "delete-exports",
        "lock",
        "monitor",
        "note",
        "pdf",
        "score",
        "validate",
    },
    "cycles/README.md": {
        "check-cycles",
        "check-engine-release",
        "check-label-change",
        "delete-exports",
        "exports",
        "lock",
        "monitor",
        "note",
        "pdf",
        "relock",
        "score",
    },
}
DEMONSTRATION = "uv run python tests/stand_in_cycle.py --out"
_FENCE = "```"


def blocks(document: str) -> Iterator[tuple[str, list[str]]]:
    """The language and the lines of each code block. The text between two has no language."""
    language, lines = None, []
    for line in (ROOT / document).read_text().splitlines():
        if not line.strip().startswith(_FENCE):
            lines.append(line)
            continue
        yield language, lines
        language, lines = (line.strip().removeprefix(_FENCE) if language is None else None), []
    assert language is None, f"{document} has a code block without an end"
    yield language, lines


def calls(code: str) -> Iterator[list[str]]:
    """The words after open-eval of each call in a line of code, which can be a chain."""
    parts = shlex.shlex(code, posix=True, punctuation_chars="&|;")
    parts.whitespace_split, parts.commenters = True, ""
    for between, group in groupby(parts, key=lambda word: not word.strip("&|;")):
        words = [] if between else list(group)
        words = words[2:] if words[:2] == ["uv", "run"] else words
        if words[:1] == ["open-eval"] and words[1:] not in ([], ["--version"]):
            yield words[1:]


def is_mention(words: list[str]) -> bool:
    """Whether code in a sentence only names a command, or one of its options without a value."""
    return all(word.startswith("--") for word in words[1:])


def in_document(document: str) -> tuple[list[list[str]], list[list[str]]]:
    """The whole calls of open-eval in a document, and the mentions."""
    whole, mentions = [], []
    for language, lines in blocks(document):
        if language is not None:
            whole += [words for line in lines if "open-eval" in line for words in calls(line)]
            continue
        for code in re.findall(r"`([^`]+)`", "\n".join(lines)):
            for words in calls(code) if "open-eval" in code else ():
                (mentions if is_mention(words) else whole).append(words)
    return whole, mentions


def commands() -> dict[str, argparse.ArgumentParser]:
    actions = build_parser()._actions
    return next(one for one in actions if isinstance(one, argparse._SubParsersAction)).choices


@pytest.mark.parametrize("document", SHOWN)
def test_every_command_of_a_document_is_one_that_open_eval_takes(document: str) -> None:
    whole, _ = in_document(document)
    for words in whole:
        # N stands for the number of a cycle.
        given = ["1" if word == "N" else word for word in words]
        try:
            build_parser().parse_args(given)
        except SystemExit:
            pytest.fail(f"{document}: open-eval does not take {shlex.join(words)}")
    assert {words[0] for words in whole} >= SHOWN[document]


@pytest.mark.parametrize("document", SHOWN)
def test_every_command_and_option_has_its_full_name(document: str) -> None:
    """Also those in a mention. The parser itself takes the start of an option for the option."""
    whole, mentions = in_document(document)
    known = commands()
    for name, *words in whole + mentions:
        assert name in known, f"{document} names open-eval {name}"
        options = {word for word in words if word.startswith("--")}
        assert options <= known[name]._option_string_actions.keys(), f"{document}: {name}"


def test_every_command_of_the_runbook_is_on_one_line() -> None:
    shell = [
        line.strip() for language, lines in blocks(RUNBOOK) if language == "sh" for line in lines
    ]
    lines = [line for line in shell if line]
    assert len(lines) > 20
    for line in lines:
        assert not line.endswith(("\\", "&&", "|")), f"{line} goes on"
        # An open quote is an error here.
        assert shlex.split(line)


def test_ci_runs_the_demonstration_of_the_readme() -> None:
    lines = [line for language, lines in blocks("README.md") if language == "sh" for line in lines]
    assert f"{DEMONSTRATION} ../stand-in-cycle" in lines
    steps = (ROOT / ".github/workflows/ci.yml").read_text().splitlines()
    assert f'- run: {DEMONSTRATION} "$RUNNER_TEMP/stand-in-cycle"' in map(str.strip, steps)
