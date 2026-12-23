# SPDX-License-Identifier: AGPL-3.0-or-later
"""The open-eval command.

Exit codes: 0 when all is well, 1 when a check found a problem, 2 when the
command could not be run as asked.
"""

import argparse
import logging
import sys

from . import OpenEvalError, __version__, terms, validate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="open-eval", description="Evaluate the OPEN reference rating engine."
    )
    parser.add_argument("--version", action="version", version=f"open-eval {__version__}")
    commands = parser.add_subparsers(title="commands", required=True, metavar="command")
    terms.register(commands)
    validate.register(commands)
    args = parser.parse_args(argv)
    # The commands report a damaged PDF themselves.
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    try:
        return args.run(args)
    except OpenEvalError as error:
        # Every line gets the prefix, because GitHub Actions obeys a line that starts with "::"
        # and a message can start a line with a path from a pull request.
        for line in str(error).splitlines():
            print(f"open-eval: {line}", file=sys.stderr)
        return error.exit_code
    except OSError as error:
        print(f"open-eval: {error}", file=sys.stderr)
        return 2
