# SPDX-License-Identifier: AGPL-3.0-or-later
"""The private record of one score run, written before the run computes anything.

METHOD.md section 14 asks that every run is logged. The record also names the
export, so that every later run of the cycle can be held to the same one.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from .cycle_result import SubmitterCheck
from .deviations import RunKind
from .records import Export, Records
from .typed_json import decode


@dataclass(frozen=True)
class RunRecord:
    """One run. deviation_number is null for every other kind of run.

    commit and the package are what ran, and the hashes name the export's three files.
    resamples is null for a run that only listed the submitters. The fields can never change
    once a cycle has locked, because its locked code and newer code read each other's runs.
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
    withheld_sha256: str
    counts_sha256: str
    submitter_check: SubmitterCheck | None
    resamples: int | None

    def is_of(self, export: Export) -> bool:
        """Whether the run read exactly this export."""
        return (self.matches_sha256, self.withheld_sha256, self.counts_sha256) == (
            export.matches_sha256,
            export.withheld_sha256,
            export.counts_sha256,
        )

    def kept_export(self, records: Records) -> Export:
        """The export that the run read, from the records folder."""
        return records.kept_export(
            self.data_version, self.matches_sha256, self.withheld_sha256, self.counts_sha256
        )


def read_run_records(records: Records, cycle: int) -> dict[int, RunRecord]:
    """The logged runs of a cycle by their numbers, in order."""
    return {run: decode(RunRecord, data) for run, data in records.runs(cycle).items()}


def first_scoring_run(runs: Mapping[int, RunRecord]) -> RunRecord | None:
    """The run whose export stands for the cycle: the first locked one, or else the first."""
    locked = [run for run in runs.values() if run.kind == "locked"]
    return next(iter([*locked, *runs.values()]), None)
