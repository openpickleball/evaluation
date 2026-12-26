# SPDX-License-Identifier: AGPL-3.0-or-later
import hashlib
import subprocess
from importlib.metadata import requires
from pathlib import Path

from test_release import RELEASE

ROOT = Path(__file__).resolve().parents[1]
SPDX_LINE = "# SPDX-License-Identifier: AGPL-3.0-or-later"


def test_every_python_file_has_the_spdx_line_first() -> None:
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "*.py"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    files = [ROOT / name for name in listed.split("\0") if name]
    assert files
    missing = [
        str(path.relative_to(ROOT))
        for path in files
        if path.exists() and path.read_text(encoding="utf-8").split("\n")[0] != SPDX_LINE
    ]
    assert missing == []


def test_license_code_is_the_engine_agpl_text() -> None:
    digest = hashlib.sha256((ROOT / "LICENSE-CODE").read_bytes()).hexdigest()
    assert digest == "8d56b405468aad11f87ab5763f901e276e08d9646ff5c8481b1762b6b789e9ed"


def test_license_is_still_cc_by() -> None:
    assert "Attribution 4.0 International" in (ROOT / "LICENSE").read_text(encoding="utf-8")


def test_engine_version_is_pinned_exactly() -> None:
    assert f"openpickleball-engine=={RELEASE.engine_version}" in (requires("open-evaluation") or [])
