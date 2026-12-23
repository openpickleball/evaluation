# SPDX-License-Identifier: AGPL-3.0-or-later
"""The open-eval command.

Exit codes: 0 when all is well, 1 when a check found a problem, 2 when the
command could not be run as asked.
"""

import argparse

from . import __version__


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="open-eval", description="Evaluate the OPEN reference rating engine."
    )
    parser.add_argument("--version", action="version", version=f"open-eval {__version__}")
    parser.add_subparsers(title="commands", required=True, metavar="command")
    parser.parse_args(argv)
    return 0
