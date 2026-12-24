# SPDX-License-Identifier: AGPL-3.0-or-later
"""open-eval exports reads the plans of locked cycles only, and says so."""

from pathlib import Path

from conftest import git
from test_held_exports import Out, out, records

__all__ = ["out", "records"]  # fixtures


def test_the_list_says_that_unlocked_plans_were_not_read(repo: Path, out: Out) -> None:
    git(repo, "commit", "-q", "--allow-empty", "-m", "Start")
    code, lines = out("--repo", str(repo))
    assert code == 0
    assert any("merged and not locked" in line and "not read" in line for line in lines)
