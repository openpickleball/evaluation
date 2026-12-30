# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read and write estimates.csv, as METHOD.md section 2 defines it.

It holds what players say of their own rating, so it is private in full. A message names the
line and the rule, and never a code or a value.
"""

import csv
import io
import re
from collections.abc import Collection, Mapping

from . import OpenEvalError
from .dataset import MATCHES_FILE

ESTIMATES_FILE = "estimates.csv"
COLUMNS = ("player", "estimated_rating")
_ESTIMATE = re.compile(r"[2-7]\.[0-9]{2}|8\.00")


class EstimatesError(OpenEvalError):
    """An estimates.csv breaks a rule. No other file of the export is at fault.

    It is no InputError, because a score logs one of those as an unreadable export. problem is the
    line and the rule without the advice, for a deviation that is bound to its export.
    """

    exit_code = 1

    def __init__(self, line: int, reason: str) -> None:
        self.problem = f"{ESTIMATES_FILE}: line {line}: {reason}"
        super().__init__(
            f"{self.problem}. Export again, or leave the file out, and then the report has no "
            "comparison with the players' own estimates"
        )


def parse_estimates(data: bytes, players: Collection[str]) -> dict[str, float]:
    """The estimate of each player in an estimates.csv with these bytes.

    players are those of the matches.csv in the same export.
    """
    try:
        text = data.decode()
    except UnicodeDecodeError as error:
        line = data.count(b"\n", 0, error.start) + 1
        raise EstimatesError(line, "the file must be UTF-8") from None
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    found: dict[str, float] = {}
    line = 1
    try:
        if next(reader, None) != list(COLUMNS):
            raise EstimatesError(line, f"the header must be {','.join(COLUMNS)}")
        line = reader.line_num + 1
        for cells in reader:
            if problem := _problem(cells, players, found):
                raise EstimatesError(line, problem)
            player, estimate = cells
            found[player] = float(estimate)
            line = reader.line_num + 1
    except csv.Error:
        raise EstimatesError(line, "the file is not valid CSV") from None
    return found


def _problem(cells: list[str], players: Collection[str], found: Collection[str]) -> str | None:
    """The first rule that a row breaks, or None."""
    if len(cells) != len(COLUMNS):
        return f"the row must have {len(COLUMNS)} cells"
    player, estimate = cells
    if player not in players:
        return f"player must be a player code of {MATCHES_FILE} in the same export"
    if player in found:
        return "player appears more than once"
    if not _ESTIMATE.fullmatch(estimate):
        return "estimated_rating must be 2.00 to 8.00, with exactly two decimals"
    return None


def estimates_csv(estimates: Mapping[str, float]) -> bytes:
    """The estimates.csv with these estimates, by player code."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    writer.writerows((player, f"{estimates[player]:.2f}") for player in sorted(estimates))
    data = out.getvalue().encode()
    parse_estimates(data, estimates)
    return data
