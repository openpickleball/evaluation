# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pull requests in a small throwaway repository, as CI sees them.

It has no remote, so nothing that a check of them does can reach a network. Score and
lock tags are made here, without a score or a lock.
"""

import hashlib
import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from conftest import git
from open_evaluation.check_cycles import check_cycles
from open_evaluation.cycle_plan import standard_plan
from open_evaluation.release import Release
from open_evaluation.score_record import ScoreRecord, score_record_bytes
from test_score_record import NO_CANDIDATE

REPORT = {"report.md": "# Cycle\n", "rows.csv": "row,brier\n", "calibration.svg": "<svg/>\n"}


def release_text(release: Release) -> str:
    return json.dumps(asdict(release), indent=2) + "\n"


def locked_files(cycle: int) -> dict[str, str]:
    plan, rule = standard_plan(cycle, "no_plan_merged")
    folder = f"cycles/{cycle:02d}"
    return {
        f"{folder}/plan.md": plan,
        f"{folder}/cycle.json": rule,
        f"{folder}/lock.md": "A lock.\n",
    }


def with_report(record: ScoreRecord, report: Mapping[str, str] = REPORT) -> ScoreRecord:
    """The record of a run that wrote this report."""
    files = {name: hashlib.sha256(text.encode()).hexdigest() for name, text in report.items()}
    return replace(record, files=files)


FIRST_RECORD = with_report(replace(NO_CANDIDATE, cycle=1))


@dataclass(frozen=True)
class Proposals:
    """The repository. Its branch main is what the pull requests go into."""

    repo: Path

    def commit(self, files: Mapping[str, str | None], parent: str = "main") -> str:
        """A commit on parent with these files, checked out. None deletes one."""
        git(self.repo, "switch", "-q", "--detach", parent)
        for name, text in files.items():
            path = self.repo / name
            if text is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
        return self._commit_all()

    def _commit_all(self) -> str:
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "Change something")
        return git(self.repo, "rev-parse", "HEAD").strip()

    def problems_here(self) -> list[str]:
        """What the check finds in what the checkout holds now, as one commit more."""
        self._commit_all()
        return check_cycles(self.repo, "HEAD^1")

    def merge(self, files: Mapping[str, str | None]) -> str:
        """Put the files on main, as a merged pull request does."""
        made = self.commit(files)
        git(self.repo, "branch", "-f", "main", made)
        return made

    def tag(self, name: str, commit: str = "main") -> None:
        git(self.repo, "tag", name, commit)

    def lock(self, cycle: int = 1) -> None:
        self.tag(f"cycle-{cycle:02d}-lock", self.merge(locked_files(cycle)))

    def score(self, record: ScoreRecord = FIRST_RECORD) -> dict[str, str]:
        """Tag the record as a score does, and give the file that the tag holds."""
        folder = f"cycles/{record.cycle:02d}"
        files = {f"{folder}/score.json": score_record_bytes(record).decode()}
        self.tag(f"cycle-{record.cycle:02d}-score", self.commit(files))
        return files

    def problems(self, files: Mapping[str, str | None]) -> list[str]:
        """What the check finds in a pull request with these files.

        It is checked as CI does before the merge, on the merge commit, and as the one
        commit that a squash puts on main, against the commit before it.
        """
        squashed = self.commit(files)
        found = check_cycles(self.repo, "HEAD^1")
        made = git(
            self.repo,
            "commit-tree",
            f"{squashed}^{{tree}}",
            *("-p", "main", "-p", squashed, "-m", "Merge it"),
        )
        git(self.repo, "switch", "-q", "--detach", made.strip())
        assert check_cycles(self.repo, "HEAD^1") == found
        return found
