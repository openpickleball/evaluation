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
    check_cycles,
    count,
    engine_release,
    lock,
    score,
    standin,
    terms,
    validate,
)
from .output import complain, one_line
from .simulations import command as simulate


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        super().error(one_line(message))


def main(argv: list[str] | None = None) -> int:
    parser = _Parser(prog="open-eval", description="Evaluate the OPEN reference rating engine.")
    parser.add_argument("--version", action="version", version=f"open-eval {__version__}")
    commands = parser.add_subparsers(title="commands", required=True, metavar="command")
    check_cycles.register(commands)
    count.register(commands)
    engine_release.register(commands)
    lock.register(commands)
    score.register(commands)
    simulate.register(commands)
    standin.register(commands)
    terms.register(commands)
    validate.register(commands)
    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except OpenEvalError as error:
        complain(str(error))
        return error.exit_code
    except OSError as error:
        complain(str(error))
        return 2
