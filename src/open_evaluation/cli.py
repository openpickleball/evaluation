# SPDX-License-Identifier: AGPL-3.0-or-later
"""The open-eval command.

Exit codes: 0 when all is well, 1 when a check found a problem, 2 when the
command could not be run as asked.
"""

import argparse
from typing import NoReturn

from . import (
    OpenEvalError,
    __version__,
    changelog,
    check_cycles,
    count,
    engine_release,
    fit_command,
    held_exports,
    label_change,
    lock,
    monitor,
    note,
    relock,
    report_pdf,
    retention,
    score,
    standin,
    terms,
    validate,
)
from .output import complain, one_line
from .simulations import command as simulate
from .simulations import study_command as study


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        super().error(one_line(message))


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="open-eval", description="Evaluate the OPEN reference rating engine.")
    parser.add_argument("--version", action="version", version=f"open-eval {__version__}")
    commands = parser.add_subparsers(title="commands", required=True, metavar="command")
    changelog.register(commands)
    check_cycles.register(commands)
    count.register(commands)
    engine_release.register(commands)
    held_exports.register(commands)
    fit_command.register(commands)
    label_change.register(commands)
    lock.register(commands)
    monitor.register(commands)
    note.register(commands)
    relock.register(commands)
    report_pdf.register(commands)
    retention.register(commands)
    score.register(commands)
    simulate.register(commands)
    standin.register(commands)
    study.register(commands)
    terms.register(commands)
    validate.register(commands)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.run(args)
    except OpenEvalError as error:
        complain(str(error))
        return error.exit_code
    except OSError as error:
        complain(str(error))
        return 2
