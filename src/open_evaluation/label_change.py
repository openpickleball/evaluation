# SPDX-License-Identifier: AGPL-3.0-or-later
"""Show that an engine release changes only a label, so that it can ship without a cycle.

METHOD.md section 9, "A change of a label only". The new release and the current one have to
give exactly the same ratings and predictions, on made-up matches and on the newest export
that is still held.
"""

import json
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

from . import OpenEvalError
from .candidate import ENGINE_SCRIPT
from .dataset import MATCHES_FILE
from .engine_run import without_codes
from .release import Release

# How long after the last match the shown RD of every player is compared. Nothing else shows
# how the RD of a player who never returns has grown.
DAYS_AWAY = (0, 90, 400)
# It prints whether each match counted, with a hash over every stored rating and RD after it.
# So no rating leaves the process, and nothing is rounded. The text of a float is exact too,
# and it is the same for every NaN.
_TRACE_SCRIPT = f"""\
{ENGINE_SCRIPT}
import hashlib, struct
from datetime import timedelta
from open_engine import RatingEngine, prequential_predictions
from open_evaluation.dataset import read_matches
found = cfg.parameter_fingerprint()
if found != sys.argv[4]:
    sys.exit(f"its parameters have the fingerprint {{found}}, not {{sys.argv[4]}}")
ledger = [record.match for record in read_matches(Path(sys.argv[5]))]
engine = RatingEngine(cfg)

def digest(numbers):
    found = hashlib.sha256()
    for name, player in sorted(engine.players.items()):
        for form, state in sorted(player.ratings.items(), key=lambda one: one[0].value):
            values = numbers(name, form, state)
            found.update(f"{{name}}|{{form.value}}|".encode() + struct.pack(">2d", *values))
    return found.hexdigest()

def shown(day):
    return digest(lambda name, form, _: (0.0, engine.player_summary(name, form, day).rd))

states = {{}}
for match in ledger:
    counted = engine.record(match).counted
    states[match.match_id] = [counted, digest(lambda name, form, one: (one.rating, one.rd))]
predictions = prequential_predictions(ledger, cfg=cfg, burn_in_matches=0, mode="scheduled")
last = max(match.played_on for match in ledger)
print(json.dumps({{
    "states": states,
    "predictions": {{
        one.match_id: [float(one.expected).hex(), float(one.win_probability).hex()]
        for one in predictions
    }},
    "shown": [shown(last + timedelta(days=days)) for days in json.loads(sys.argv[6])],
}}))
"""


class LabelChangeError(OpenEvalError):
    """The release cannot ship this way, or the check of it cannot be made here."""


@dataclass(frozen=True)
class Trace:
    """What one engine makes of a ledger, in a form that only shows whether another does the same.

    states has whether each match counted and a hash of all ratings and RDs after it, and
    predictions the share and the win probability of each predicted match. Both are by match id.
    shown has a hash of the shown RDs for each of DAYS_AWAY.
    """

    states: Mapping[str, tuple[bool, str]]
    predictions: Mapping[str, tuple[str, str]]
    shown: tuple[str, ...]


@dataclass(frozen=True)
class Differences:
    """In how many matches two engines differ. All of it has to be exactly equal.

    counted and predicted are the matches that only one of them counted or predicted, and states
    those after which any rating or RD differs. shares and win_probabilities are among the
    matches that both predicted. shown_after are those of DAYS_AWAY at which a shown RD differs.
    """

    matches: int
    counted: int
    states: int
    predicted: int
    shares: int
    win_probabilities: int
    shown_after: tuple[int, ...]

    @property
    def any(self) -> bool:
        numbers = (self.counted, self.states, self.predicted, self.shares, self.win_probabilities)
        return any(numbers) or bool(self.shown_after)


def run_engine(folder: Path, release: Release, matches: bytes, called: str) -> Trace:
    """What the engine in folder makes of a matches.csv, in a process of its own.

    called names the engine in a message. Raises LabelChangeError when it is not one with the
    parameters of the release, or cannot run this package's code.
    """
    # Only this user can read the folder, and it is gone afterwards.
    with tempfile.TemporaryDirectory() as name:
        path = Path(name) / MATCHES_FILE
        path.write_bytes(matches)
        # -I keeps the current folder and the environment out, and -B writes nothing.
        command = [sys.executable, "-I", "-B", "-c", _TRACE_SCRIPT]
        arguments = [
            str(folder),
            release.parameter_set,
            "null",
            release.parameter_fingerprint,
            str(path),
            json.dumps(DAYS_AWAY),
        ]
        result = subprocess.run([*command, *arguments], capture_output=True, text=True)
    if result.returncode != 0:
        last = (result.stderr.strip().splitlines() or ["no message"])[-1]
        _refuse(f"{called} failed: {without_codes(last)}")
    try:
        found = json.loads(result.stdout)
        return Trace(
            states={one: (counted, sha256) for one, (counted, sha256) in found["states"].items()},
            predictions={one: (share, win) for one, (share, win) in found["predictions"].items()},
            shown=tuple(found["shown"]),
        )
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        _refuse(f"{called} printed something other than what the comparison needs")


def _refuse(problem: str) -> NoReturn:
    raise LabelChangeError(problem) from None


def compare(one: Trace, other: Trace) -> Differences:
    """How two traces of the same matches differ."""
    ids = one.states.keys() | other.states.keys()
    states = [(one.states.get(name), other.states.get(name)) for name in ids]
    both = one.predictions.keys() & other.predictions.keys()
    predictions = [(one.predictions[name], other.predictions[name]) for name in both]
    pairs = zip(DAYS_AWAY, one.shown, other.shown, strict=True)
    return Differences(
        matches=len(ids),
        counted=sum(first is None or last is None or first[0] != last[0] for first, last in states),
        states=sum(first is None or last is None or first[1] != last[1] for first, last in states),
        predicted=len(one.predictions.keys() ^ other.predictions.keys()),
        shares=sum(first[0] != last[0] for first, last in predictions),
        win_probabilities=sum(first[1] != last[1] for first, last in predictions),
        shown_after=tuple(days for days, first, last in pairs if first != last),
    )
