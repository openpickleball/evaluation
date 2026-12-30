# SPDX-License-Identifier: AGPL-3.0-or-later
"""The results of side-out doubles are those from before singles and rally matches had any.

The hashes come from the code before that change (commit d4a6ab5), on the same matches. Those of
the files in which issue #69 withholds a number come from the code before that issue (d05cf4f),
with only these cells empty: hold_side_out.py makes them, and never from the code under test.
"""

import csv
import hashlib
import io
from dataclasses import replace
from datetime import date
from importlib.metadata import version

import pytest
from open_engine import Config

from mixed_data import LOCK, STOP, mixed_records
from open_evaluation import intervals
from open_evaluation.candidate_sections import build_sections
from open_evaluation.criteria import decide
from open_evaluation.cycle_data import CycleData, build_cycle_data
from open_evaluation.cycle_plan import CyclePlan, ParametersCandidate
from open_evaluation.information import build_information
from open_evaluation.report_csv import csv_files
from open_evaluation.rows import build_table, compare_candidate
from open_evaluation.window import Stop, eligible_dates, find_stop
from report_data import FEW, result_of
from score_data import CFG, NO_CANDIDATE
from test_parity import ENGINES
from test_release import RELEASE

HELD: dict[str, dict[str, str]] = {
    "none": {
        "chains.csv": "f717274154a074664e6a24ae829483c312c077a3417588ba9eeb28bc14da0f88",
        "differences.csv": "2ed9712b485b4bc1f504631b7a4e37b33c46f37b0a4f1d0ff447ba37e30d511b",
        "information.csv": "3a0c45fa1aeb7cf5d5ca4a11d4595bdd093e6a56dab7fdb0696daf11e313faaf",
        "point-share.csv": "4defd294ae6201d0414d46c754ee128b4110cbe3e76de1cccb14110e15f6a08e",
        "reliability.csv": "a578b59fba24fd3c9ed302da90556db97543ebd2fc25e02111c94c72c4fe557d",
        "rows.csv": "edf4e7b0cffd4f188a4ae5f3c0a0d5107d524bd2ea899a3af5d1449fcaf3b54f",
        "scored": "276",
    },
    "candidate": {
        "chains.csv": "f717274154a074664e6a24ae829483c312c077a3417588ba9eeb28bc14da0f88",
        "change-caps.csv": "3cc7e56f741738c2cb790807b633ca712d89f2ccdf4b8fb42fa5e93a3045b6dd",
        "differences.csv": "8d2ec48e701f33c9eac084433d695435389570f78afc1f644bcf9ec2dbe68d2a",
        "information.csv": "2edf270a42b9d4718537a1cfefc85c8451281d351f62985492e8dc27f78f8eb1",
        "point-share.csv": "4defd294ae6201d0414d46c754ee128b4110cbe3e76de1cccb14110e15f6a08e",
        "rating-shifts.csv": "40f682e0257dcf1b2f1528cd77f40d114658befa7b99fac8ce19c06fe1e71c3a",
        "reliability.csv": "a578b59fba24fd3c9ed302da90556db97543ebd2fc25e02111c94c72c4fe557d",
        "rows.csv": "ea1ff02e3114ca5db6eeb631da43636e201d2e72f639ddddb004f3b826b63210",
        "scored": "276",
        "segments.csv": "2006004f0638160efd14e979dafd86d0ec9857efecc52bfd3c560d15ae70e536",
    },
}
# The outcome of the candidate, and whether it passed each criterion.
DECISION = ("does_not_ship", (False, True, True))

pytestmark = pytest.mark.skipif(
    version("openpickleball-engine") not in ENGINES,
    reason=f"the numbers are those of the engines {' and '.join(ENGINES)}",
)


def digest(text: str) -> str:
    """The hash of a CSV file with its numbers to 12 decimals.

    Another machine can give another last digit. The share won by the submitting team is left
    out, because it can now give way to the numbers of the other matches.
    """
    rows = [row for row in csv.reader(io.StringIO(text)) if "submitting_team" not in row]
    cells = [[_rounded(cell) for cell in row] for row in rows]
    return hashlib.sha256(repr(cells).encode()).hexdigest()


def _rounded(cell: str) -> str:
    try:
        return f"{round(float(cell), 12) + 0.0:.12f}" if "." in cell or "e-" in cell else cell
    except ValueError:
        return cell


def cycle(plan: CyclePlan) -> CycleData:
    return build_cycle_data(
        mixed_records(),
        lock_date=LOCK,
        stop=STOP,
        cfg=CFG,
        plan=plan,
        wheel=None,
        locked_version=RELEASE.engine_version,
    )


def candidate_plan() -> CyclePlan:
    changed = {"k_min": 0.2}
    cfg = Config.from_dict({**CFG.to_dict(), "params_version": None, **changed})
    candidate = ParametersCandidate(
        "parameters", RELEASE.parameter_set, changed, cfg.parameter_fingerprint(), RELEASE
    )
    return CyclePlan(1, "parameter-set", candidate, None, False, None, None)


@pytest.mark.parametrize("name", ["none", "candidate"])
def test_every_public_number_is_the_same(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    # The window has few dates, and with this the held numbers have intervals too.
    monkeypatch.setattr(intervals, "LEAST_SHOWN_DATES", 4)
    result = result_of(cycle(NO_CANDIDATE))
    if name == "candidate":
        data = cycle(candidate_plan())
        comparison = compare_candidate(data, FEW)
        sections = build_sections(data)
        decision = decide(
            rule="parameter-set",
            brier=comparison.deciding["brier"],
            log_loss=comparison.deciding["log_loss"],
            caps=next(one.caps for one in sections if one.caps is not None),
            reason=None,
            ships_directly=True,
            still_current=True,
        )
        table = build_table(data, FEW)
        result = replace(
            result,
            data=data,
            table=table,
            comparison=comparison.shown(),
            decision=decision,
            sections=sections,
            information=build_information(data, table, FEW),
        )
    files = csv_files(result)
    for section in result.sections:
        files |= section.files
    found = {file: digest(text) for file, text in files.items() if file.endswith(".csv")}
    found["scored"] = str(len(result.data.scored))
    assert {file: found[file] for file in HELD[name]} == HELD[name]
    if result.decision is not None:
        passed = tuple(one.passed for one in result.decision.criteria)
        assert (result.decision.outcome, passed) == DECISION


def test_the_stopping_date_is_the_same() -> None:
    # A window that starts so early reaches the target in the invented matches.
    start = date(2026, 5, 25)
    dates = eligible_dates([one.match for one in mixed_records()], CFG, start)
    version_read = "a" * 12
    found = find_stop(dates, start, STOP, version_read)
    assert (len(dates), found) == (623, Stop(date(2026, 9, 20), True, STOP, version_read))
