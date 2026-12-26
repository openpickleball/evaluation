# SPDX-License-Identifier: AGPL-3.0-or-later
"""METHOD.md section 4 names the release that release.json records."""

from pathlib import Path

from open_engine import Config

from open_evaluation.release import check_engine, read_release

ROOT = Path(__file__).parent.parent


def test_the_method_names_the_recorded_release() -> None:
    release = read_release(ROOT / "release.json")
    digest = check_engine(release, ROOT / "uv.lock").installed_files_sha256
    method = (ROOT / "METHOD.md").read_text(encoding="utf-8")
    [named] = [line for line in method.splitlines() if line.startswith("The release that cycle 1")]
    first = named.partition(". ")[0]
    assert first == (
        f"The release that cycle 1 will lock is engine {release.engine_version} "
        f"(`openpickleball-engine=={release.engine_version}`, "
        f"wheel sha256 `{release.wheel_sha256}`, installed-files digest `{digest}`) "
        f'with the published parameter set `Config.published("{release.parameter_set}")`, '
        f"parameter fingerprint `{release.parameter_fingerprint}`"
    )
    assert f"parameter fingerprint `{Config().parameter_fingerprint()}`" in method
