# SPDX-License-Identifier: AGPL-3.0-or-later
"""METHOD.md names the release that release.json records, and the numbers that the code uses."""

from pathlib import Path

from open_engine import Config

from open_evaluation.release import check_engine, read_release
from open_evaluation.segment_groups import BANDS
from open_evaluation.stability import SETTLE_WITHIN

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


def test_the_method_names_the_numbers_in_rating_points() -> None:
    method = (ROOT / "METHOD.md").read_text(encoding="utf-8")
    start = Config.published(read_release(ROOT / "release.json").parameter_set).default_rating
    assert f"Every player starts at {start}." in method and f"Everyone starts at {start}," in method
    assert f"{', '.join(BANDS[:-1])}, and {BANDS[-1]}, each lower edge inclusive" in method
    assert f"stays within {SETTLE_WITHIN} of its later level" in method
