# SPDX-License-Identifier: AGPL-3.0-or-later
"""The private record of one score run, written before the run computes anything.

METHOD.md section 14 asks that every run is logged. The record also names the
export, so that every later run of the cycle can be held to the same one.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime

from .cycle_result import SubmitterCheck
from .deviations import RefusalCause, RunKind
from .records import Export, Records
from .typed_json import decode


@dataclass(frozen=True)
class RunRecord:
    """One run. deviation_number is null for every other kind of run.

    commit and the package are what ran, and the hashes name the export's files.
    estimates_sha256 is null for an export without the players' own estimates.
    resamples is null for a run that only listed the submitters or was refused. refusal is
    why the locked code could not start, and null for every run that did. The fields can
    never change once a cycle has locked, because its locked code and newer code read each
    other's runs.
    """

    kind: RunKind
    started_at: datetime
    reason: str | None
    deviation_number: int | None
    commit: str
    package_version: str
    package_sha256: str
    data_version: str
    matches_sha256: str
    counts_sha256: str
    submitter_check: SubmitterCheck | None
    resamples: int | None
    refusal: RefusalCause | None = None
    estimates_sha256: str | None = None

    @property
    def is_deviation_look(self) -> bool:
        """Whether this only listed the submitters for a deviation, on an export of its own."""
        return self.kind == "submitters" and self.reason is not None

    def is_of(self, export: Export) -> bool:
        """Whether the run read exactly this export."""
        return (self.matches_sha256, self.counts_sha256, self.estimates_sha256) == (
            export.matches_sha256,
            export.counts_sha256,
            export.estimates_sha256,
        )

    def kept_export(self, records: Records) -> Export:
        """The export that the run read, from the records folder."""
        return records.kept_export(
            self.data_version, self.matches_sha256, self.counts_sha256, self.estimates_sha256
        )


def read_run_records(records: Records, cycle: int) -> dict[int, RunRecord]:
    """The logged runs of a cycle by their numbers, in order."""
    return {run: decode(RunRecord, data) for run, data in records.runs(cycle).items()}


def first_run(runs: Mapping[int, RunRecord]) -> tuple[int, RunRecord] | None:
    """The run whose export the cycle keeps, with its number.

    A look for a deviation can read an export of its own, so it does not count. Nor does a
    refused run: its export may be one that no locked code can read.
    """
    counted = (one for one in runs.items() if one[1].kind != "refused")
    return next((one for one in counted if not one[1].is_deviation_look), None)


def runs_to_compare(
    runs: Mapping[int, RunRecord], matches_sha256: str | None, public: Collection[int] = ()
) -> tuple[RunRecord, ...]:
    """The runs whose export can stand for a cycle, because a public report was made from it.

    That is a run on the export of the public result, whose hash this is. Without a result they
    are the runs of the public deviations, by their numbers, the last one first. Without either,
    or when this log lacks the last one, it is the run that stands for a cycle without a report.
    """
    if matches_sha256 is None and public:
        numbered = {run.deviation_number: run for run in runs.values()}
        if max(public) in numbered:
            return tuple(numbered[one] for one in sorted(public, reverse=True) if one in numbered)
    found = first_scoring_run(
        {
            number: run
            for number, run in runs.items()
            if matches_sha256 is None or run.matches_sha256 == matches_sha256
        }
    )
    return () if found is None else (found,)


def first_scoring_run(runs: Mapping[int, RunRecord]) -> RunRecord | None:
    """The run whose export stands for the cycle: the first locked one, or else the first."""
    locked = next((run for run in runs.values() if run.kind == "locked"), None)
    first = first_run(runs)
    return locked or (None if first is None else first[1])
