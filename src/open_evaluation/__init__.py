# SPDX-License-Identifier: AGPL-3.0-or-later
"""Evaluation of the OPEN reference rating engine, as METHOD.md defines it."""

__version__ = "0.1.0"


class OpenEvalError(Exception):
    """An expected error. The command prints it as one line and exits with exit_code."""

    exit_code = 2
