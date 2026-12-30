# SPDX-License-Identifier: AGPL-3.0-or-later
"""Make the hashes that test_side_out_unchanged.py holds, from the code before issue #69.

It runs on a copy of that code, takes its output, and empties only the cells that the rule of
METHOD.md, section 7, withholds. It works out for itself which ones those are, so no hash comes
from the code under test. The command is in the plan of issue #69, under Proof.
"""

import csv
import io
import json
from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace

from open_engine import Match

import open_evaluation
import test_side_out_unchanged as held
from open_evaluation import intervals
from open_evaluation.candidate_sections import build_sections
from open_evaluation.cycle_data import CycleData
from open_evaluation.eligibility import eligible, with_fewest_earlier
from open_evaluation.engine_run import Prediction
from open_evaluation.information import build_information
from open_evaluation.report_csv import csv_files
from open_evaluation.rows import build_table, compare_candidate
from report_data import FEW, result_of
from score_data import NO_CANDIDATE

type Side = Mapping[str, Prediction]
GROUPS = {"0": (0, 0), "1 to 4": (1, 4), "5 or more": (5, 10**9)}


def few(count: int) -> bool:
    return 0 < count < 20


def relations(matches: Iterable[Match], ours: Side, theirs: Side) -> dict[str, int]:
    """In how many of these matches each relation of the rule stands out."""
    pairs = [(ours[one.match_id], theirs[one.match_id]) for one in matches]

    def many(stands_out: Callable[[Prediction, Prediction], bool]) -> int:
        return sum(stands_out(a, b) for a, b in pairs)

    other = many(lambda a, b: (a.win_probability > 0.5) != (b.win_probability > 0.5))
    other_share = many(lambda a, b: (a.expected >= 0.5) != (b.expected >= 0.5))
    return {
        "matches": len(pairs),
        "not even, ours": many(lambda a, b: abs(a.win_probability - 0.5) > 1e-6),
        "not even, theirs": many(lambda a, b: abs(b.win_probability - 0.5) > 1e-6),
        "exactly even, ours": many(lambda a, b: a.win_probability == 0.5),
        "exactly even, theirs": many(lambda a, b: b.win_probability == 0.5),
        "another chance": many(lambda a, b: abs(a.win_probability - b.win_probability) > 1e-6),
        "another share": many(lambda a, b: abs(a.expected - b.expected) > 1e-6),
        "another favourite": other,
        "the same favourite": len(pairs) - other,
        "another favourite by share": other_share,
        "the same favourite by share": len(pairs) - other_share,
    }


def hides(found: Mapping[str, int]) -> bool:
    return any(few(count) for name, count in found.items() if "favourite" in name)


def emptied(text: str, withheld: Callable[[Mapping[str, str]], bool]) -> str:
    """The CSV file without the numbers of these rows. Their counts stay."""
    rows = list(csv.DictReader(io.StringIO(text)))
    out = io.StringIO()
    writer = csv.DictWriter(out, rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        if withheld(row):
            ends = ("two_way_low", "two_way_high", "by_date_low", "by_date_high")
            row |= dict.fromkeys(("value", *ends), "")
            if "hidden" in row:
                row["hidden"] = "withheld"
        writer.writerow(row)
    return out.getvalue()


def experience(data: CycleData) -> dict[str, dict[str, int]]:
    fewest = {one.match_id: count for one, count in with_fewest_earlier(data.ledger, data.cfg)}
    common = [
        one
        for one in eligible(data.ledger, data.cfg, burn_in=0)
        if one.match_id in data.locked and one.match_id in data.default
    ]
    return {
        name: relations(
            [one for one in common if low <= fewest[one.match_id] <= high],
            data.locked,
            data.default,
        )
        for name, (low, high) in GROUPS.items()
    }


def show(name: str) -> None:
    data = held.cycle(NO_CANDIDATE if name == "none" else held.candidate_plan())
    table, sections = build_table(data, FEW), ()
    result = result_of(held.cycle(NO_CANDIDATE))
    found = {"defaults": relations(table.common, data.locked, data.default)}
    if data.candidate is not None:
        comparison = compare_candidate(data, FEW)
        sections = build_sections(data)
        found["candidate"] = relations(comparison.common, data.locked, data.candidate)
        result = replace(
            result,
            data=data,
            table=table,
            comparison=comparison.shown(),
            decision=held.decide(
                rule="parameter-set",
                brier=comparison.deciding["brier"],
                log_loss=comparison.deciding["log_loss"],
                caps=next(one.caps for one in sections if one.caps is not None),
                reason=None,
                ships_directly=True,
                still_current=True,
            ),
            sections=sections,
            information=build_information(data, table, FEW),
        )
    groups = experience(data)
    print(name, json.dumps(found | groups, indent=1))
    files = csv_files(result)
    for section in sections:
        files |= section.files
    systems = {
        system
        for system, key in (("Engine defaults", "defaults"), ("Candidate", "candidate"))
        if key in found and hides(found[key])
    }
    by_favourite = ("accuracy", "favourite_bias")
    for file in ("rows.csv", "differences.csv"):
        files[file] = emptied(
            files[file], lambda row: row["row"] in systems and row["metric"] in by_favourite
        )
    files["information.csv"] = emptied(
        files["information.csv"],
        lambda row: (
            row["table"] == "experience"
            and (row["side"], row["measure"]) == ("Engine defaults", "accuracy")
            and int(row["count"]) >= 20
            and hides(groups[row["group"]])
        ),
    )
    hashes = {
        file: held.digest(text) for file, text in sorted(files.items()) if file[-4:] == ".csv"
    }
    # A file that is not held, such as groups.csv, is not looked at.
    changed = {file: one for file, one in hashes.items() if held.HELD[name].get(file, one) != one}
    print(json.dumps({"changed": changed}, indent=1))


def main() -> None:
    print("the code under", open_evaluation.__file__)
    intervals.LEAST_SHOWN_DATES = 4
    for name in ("none", "candidate"):
        show(name)


if __name__ == "__main__":
    main()
