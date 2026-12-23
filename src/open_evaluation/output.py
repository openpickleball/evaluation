# SPDX-License-Identifier: AGPL-3.0-or-later
"""Print messages that can hold text from outside, such as the path of a file.

GitHub Actions obeys a line of output that starts with "::", and "##[" anywhere
in a line. Anyone who opens a pull request can choose the paths in it, so every
message is printed from here.
"""

import sys


def one_line(text: str) -> str:
    """The text with every line break, other unprintable character and "##[" made harmless."""
    return "".join(char if char.isprintable() else "?" for char in text).replace("##[", "?")


def say(message: str, *, warning: bool = False) -> None:
    """Print a message on stdout. It must start with words of ours, not with outside text.

    With warning, GitHub Actions shows it as an annotation.
    """
    print(f"{'::warning::' if warning else ''}{one_line(message)}")


def complain(message: str) -> None:
    """Print a message on stderr."""
    print(f"open-eval: {one_line(message)}", file=sys.stderr)
