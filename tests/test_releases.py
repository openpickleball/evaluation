# SPDX-License-Identifier: AGPL-3.0-or-later
"""The current release and the decided ships, in throwaway repositories."""

import json
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from conftest import git
from lock_repo import Place
from open_evaluation.commits import fetch, remote_refs
from open_evaluation.cycle_plan import (
    Candidate,
    EngineCandidate,
    InRepositoryCandidate,
    ParametersCandidate,
)
from open_evaluation.package_index import PackageIndex, PackageIndexError, PublishedWheel
from open_evaluation.paths import GitError
from open_evaluation.release import Release, ReleaseFileError
from open_evaluation.releases import (
    ReleasesError,
    ScoredCycle,
    current_release,
    read_score_records,
    shipping_release,
    unmerged_ships,
)
from open_evaluation.score_record import ScoreRecord, score_record_bytes
from test_lock_record import FIRST as LOCK
from test_score_record import NO_CANDIDATE, SHIPPED

MAIN = "refs/heads/main"
LATER = Release("1.2.0", "9" * 64, "v3", "8" * 16)


def release_text(release: Release) -> str:
    return json.dumps(asdict(release), indent=2) + "\n"


def refs(place: Place) -> dict[str, str]:
    return remote_refs(place.repo, MAIN, "refs/tags/cycle-*")


def other(place: Place) -> Path:
    """Another clone, up to date with main, where the work of other people is done."""
    folder = place.folder / "other"
    if not folder.exists():
        git(place.folder, "clone", "-q", str(place.origin), str(folder))
    git(folder, "switch", "-q", "main")
    git(folder, "pull", "-q", "--ff-only")
    return folder


def commit(folder: Path, files: dict[str, str]) -> str:
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)
    git(folder, "add", "-A")
    git(folder, "commit", "-qm", "Change something")
    return git(folder, "rev-parse", "HEAD").strip()


def score(
    place: Place, record: ScoreRecord, *, tag: str | None = None, text: str | None = None
) -> str:
    """Publish a score record as a score does: a commit on main with a branch and a tag."""
    folder = other(place)
    label = f"{record.cycle:02d}"
    git(folder, "switch", "-q", "-c", f"score/cycle-{label}")
    body = score_record_bytes(record).decode() if text is None else text
    made = commit(folder, {f"cycles/{label}/score.json": body})
    name = tag or f"cycle-{label}-score"
    git(folder, "push", "-q", "origin", "HEAD", f"HEAD:refs/tags/{name}")
    return made


def pull_request(place: Place, files: dict[str, str], *, squash: bool = False) -> None:
    """Merge a branch with two commits, of which the second holds the files."""
    folder = other(place)
    git(folder, "switch", "-q", "-c", "work")
    head = git(folder, "rev-parse", "HEAD")
    commit(folder, {"notes.txt": f"Work on {head}"})
    commit(folder, files)
    git(folder, "switch", "-q", "main")
    if squash:
        git(folder, "merge", "-q", "--squash", "work")
        git(folder, "commit", "-qm", "Squash the work")
    else:
        git(folder, "merge", "-q", "--no-ff", "-m", "Merge the work", "work")
    git(folder, "push", "-q", "origin", "main")
    git(folder, "branch", "-q", "-D", "work")


def pin(release: Release) -> dict[str, str]:
    return {"release.json": release_text(release)}


def unmerged(place: Place) -> tuple[int, ...]:
    found = refs(place)
    fetch(place.repo, MAIN)
    return unmerged_ships(place.repo, found[MAIN], read_score_records(place.repo, found))


# The records.


def test_the_records_are_read_from_their_tags_in_cycle_order(place: Place) -> None:
    start = refs(place)[MAIN]
    second = score(place, SHIPPED)
    first = score(place, replace(NO_CANDIDATE, cycle=1))
    # Other tags of a cycle hold no score.
    git(other(place), "push", "-q", "origin", "HEAD:refs/tags/cycle-03-lock")
    before = place.state()
    found = read_score_records(place.repo, refs(place))
    assert list(found) == [1, 2]
    assert found[1] == ScoredCycle(first, start, replace(NO_CANDIDATE, cycle=1))
    assert found[2] == ScoredCycle(second, start, SHIPPED)
    assert place.state() == before


def test_no_score_tag_gives_no_record(place: Place) -> None:
    assert read_score_records(place.repo, refs(place)) == {}


def test_an_annotated_tag_gives_its_commit(place: Place) -> None:
    folder = other(place)
    made = commit(folder, {"cycles/02/score.json": score_record_bytes(SHIPPED).decode()})
    git(folder, "tag", "-a", "-m", "Score", "cycle-02-score")
    git(folder, "push", "-q", "origin", "cycle-02-score")
    assert read_score_records(place.repo, refs(place))[2].commit == made


@pytest.mark.parametrize(
    ("record", "tag", "text"),
    [
        (SHIPPED, "cycle-02-score", "{}"),
        (SHIPPED, "cycle-02-score", "not JSON"),
        # The folder of the tag's cycle has no score.
        (SHIPPED, "cycle-03-score", None),
        # The file of another cycle, in the right folder.
        (SHIPPED, "cycle-02-score", score_record_bytes(replace(SHIPPED, cycle=3)).decode()),
        # Not a name that a score gives, and one that could stand for two cycles.
        (SHIPPED, "cycle-002-score", None),
        (SHIPPED, "cycle-2-score", None),
        (SHIPPED, "cycle-00-score", None),
    ],
)
def test_a_tag_without_a_valid_record_is_named(
    record: ScoreRecord, tag: str, text: str | None, place: Place
) -> None:
    score(place, record, tag=tag, text=text)
    with pytest.raises(ReleasesError, match=tag):
        read_score_records(place.repo, refs(place))


def test_a_tag_on_a_commit_with_no_parent_or_two_is_refused(place: Place) -> None:
    folder = other(place)
    commit(folder, {"cycles/02/score.json": score_record_bytes(SHIPPED).decode()})
    tree = git(folder, "rev-parse", "HEAD^{tree}").strip()
    for parents in ([], ["-p", "HEAD", "-p", "HEAD^"]):
        made = git(folder, "commit-tree", tree, *parents, "-m", "Score").strip()
        git(folder, "push", "-q", "-f", "origin", f"{made}:refs/tags/cycle-02-score")
        with pytest.raises(ReleasesError, match="cycle-02-score.*one parent"):
            read_score_records(place.repo, refs(place))


# The pins of decided ships.


@pytest.mark.parametrize("squash", [False, True])
def test_a_pin_that_a_pull_request_merged_is_merged(squash: bool, place: Place) -> None:
    score(place, SHIPPED)
    assert unmerged(place) == (2,)
    pull_request(place, {"other.txt": "Not the pin.\n"})
    assert unmerged(place) == (2,)
    pull_request(place, pin(SHIPPED.ship), squash=squash)
    assert unmerged(place) == ()


def test_a_pin_that_is_only_on_a_branch_is_not_merged(place: Place) -> None:
    score(place, SHIPPED)
    folder = other(place)
    git(folder, "switch", "-q", "-c", "pin")
    commit(folder, pin(SHIPPED.ship))
    git(folder, "push", "-q", "origin", "pin")
    assert unmerged(place) == (2,)


def test_a_pin_that_main_never_showed_is_not_merged(place: Place) -> None:
    """A branch put the pin in and took it out again, so main itself never had it."""
    score(place, SHIPPED)
    folder = other(place)
    start = (folder / "release.json").read_text()
    git(folder, "switch", "-q", "-c", "pin")
    commit(folder, pin(SHIPPED.ship))
    commit(folder, {"release.json": start})
    git(folder, "switch", "-q", "main")
    git(folder, "merge", "-q", "--no-ff", "-m", "Merge the pin", "pin")
    git(folder, "push", "-q", "origin", "main")
    assert unmerged(place) == (2,)


def test_a_later_pin_over_a_merged_one_does_not_undo_it(place: Place) -> None:
    score(place, SHIPPED)
    pull_request(place, pin(SHIPPED.ship))
    pull_request(place, pin(LATER))
    assert unmerged(place) == ()
    assert current_release(place.repo, refs(place)[MAIN]) == LATER


def test_only_a_pin_after_the_record_counts(place: Place) -> None:
    before = (place.repo / "release.json").read_text()
    pull_request(place, pin(SHIPPED.ship))
    pull_request(place, {"release.json": before})
    score(place, SHIPPED)
    assert unmerged(place) == (2,)


def test_the_same_release_under_another_set_name_is_the_pin(place: Place) -> None:
    score(place, SHIPPED)
    pull_request(place, pin(replace(SHIPPED.ship, parameter_set="another-name")))
    assert unmerged(place) == ()


@pytest.mark.parametrize("change", ["engine_version", "wheel_sha256", "parameter_fingerprint"])
def test_a_pin_of_another_release_is_not_the_ships(change: str, place: Place) -> None:
    score(place, SHIPPED)
    pull_request(place, pin(replace(SHIPPED.ship, **{change: "0" * 16})))
    assert unmerged(place) == (2,)


def test_an_old_release_file_that_cannot_be_read_is_not_the_pin(place: Place) -> None:
    score(place, SHIPPED)
    pull_request(place, {"release.json": "not JSON"})
    assert unmerged(place) == (2,)
    folder = other(place)
    git(folder, "rm", "-q", "release.json")
    git(folder, "commit", "-qm", "Remove the release")
    git(folder, "push", "-q", "origin", "main")
    assert unmerged(place) == (2,)
    pull_request(place, pin(SHIPPED.ship))
    assert unmerged(place) == ()


def test_only_a_ship_has_a_pin_to_merge(place: Place) -> None:
    score(place, replace(NO_CANDIDATE, cycle=1))
    score(place, replace(SHIPPED, outcome="evidence", ship=None))
    third = replace(SHIPPED, cycle=3, ship=LATER)
    score(place, third)
    assert unmerged(place) == (3,)
    pull_request(place, pin(LATER))
    assert unmerged(place) == ()


def test_a_main_that_is_not_here_is_an_error_and_not_an_answer(place: Place) -> None:
    score(place, SHIPPED)
    found = refs(place)
    records = read_score_records(place.repo, found)
    pull_request(place, pin(SHIPPED.ship))
    main = refs(place)[MAIN]
    with pytest.raises(GitError):
        unmerged_ships(place.repo, main, records)
    with pytest.raises(GitError):
        current_release(place.repo, main)


def test_the_current_release_is_mains(place: Place) -> None:
    head = refs(place)[MAIN]
    release = current_release(place.repo, head)
    assert release_text(release) == (place.repo / "release.json").read_text()
    # A change in the checkout is not merged.
    (place.repo / "release.json").write_text(release_text(LATER))
    assert current_release(place.repo, head) == release


@pytest.mark.parametrize("text", [None, "{}"])
def test_a_main_without_a_valid_release_is_refused(text: str | None, place: Place) -> None:
    place.merge({"release.json": text})
    with pytest.raises(ReleaseFileError, match="release.json"):
        current_release(place.repo, refs(place)[MAIN])


# Whether a candidate can ship directly.

BUILT_ON = Release("1.0.0", "1" * 64, "v1", LOCK.locked_release.parameter_fingerprint)
WHEEL = "3" * 64
ENGINE = EngineCandidate("engine", "v1.1.0", "1.1.0", WHEEL, "v2", None, "4" * 16, BUILT_ON)
PARAMETERS = ParametersCandidate("parameters", "v2", None, "4" * 16, BUILT_ON)
IN_REPOSITORY = InRepositoryCandidate(
    "in_repository", "weights", {"w": 0.4}, "0.1.0", "9" * 64, BUILT_ON
)
DAY_BEFORE = LOCK.locked_at - timedelta(days=1)


def never(version: str) -> None:
    raise AssertionError(f"the index was asked for {version}")


def index_of(*wheels: PublishedWheel) -> PackageIndex:
    def ask(version: str) -> tuple[PublishedWheel, ...]:
        assert version == "1.1.0"
        return wheels

    return ask


def published(
    sha256: str = WHEEL, uploaded_at: datetime = DAY_BEFORE, withdrawn: bool = False
) -> PublishedWheel:
    return PublishedWheel(sha256, uploaded_at, withdrawn)


def test_a_published_engine_with_a_published_set_can_ship() -> None:
    for index in (index_of(published()), index_of(published("0" * 64), published())):
        assert shipping_release(ENGINE, LOCK, index) == Release("1.1.0", WHEEL, "v2", "4" * 16)


def test_the_wheel_must_have_been_published_by_the_lock() -> None:
    second = timedelta(seconds=1)
    at_the_lock = index_of(published(uploaded_at=LOCK.locked_at))
    assert shipping_release(ENGINE, LOCK, at_the_lock) is not None
    after = index_of(published(uploaded_at=LOCK.locked_at + second))
    assert shipping_release(ENGINE, LOCK, after) is None


@pytest.mark.parametrize(
    "index",
    [
        lambda version: None,
        index_of(),
        index_of(published("0" * 64)),
        index_of(published(withdrawn=True)),
        # No one wheel has all of it.
        index_of(published("0" * 64), published(withdrawn=True)),
        index_of(published(uploaded_at=datetime(2030, 1, 1, tzinfo=UTC)), published("0" * 64)),
    ],
)
def test_an_engine_that_the_index_did_not_offer_cannot_ship(index: PackageIndex) -> None:
    assert shipping_release(ENGINE, LOCK, index) is None


def test_a_published_set_of_the_locked_engine_can_ship() -> None:
    expected = Release("1.0.0", "1" * 64, "v2", "4" * 16)
    assert shipping_release(PARAMETERS, LOCK, never) == expected


@pytest.mark.parametrize(
    "version",
    [
        "1.1.0rc1",
        "1.1.0a1",
        "1.1.0.dev2",
        "1.1.0.post1",
        "1.1.0+local",
        "1!1.1.0",
        "v1.1.0",
        "1.1.",
        "1..1",
        ".1",
        "1.1.0\n",
        "\u0661.1.0",
        "",
    ],
)
def test_a_version_that_is_not_final_cannot_ship_and_is_not_asked_for(version: str) -> None:
    assert shipping_release(replace(ENGINE, engine_version=version), LOCK, never) is None


@pytest.mark.parametrize(
    "candidate",
    [
        None,
        IN_REPOSITORY,
        replace(ENGINE, parameters={"default_rating": 3.6}),
        replace(PARAMETERS, parameters={"default_rating": 3.6}),
    ],
)
def test_no_other_candidate_can_ship_and_the_index_is_not_asked(
    candidate: Candidate | None,
) -> None:
    assert shipping_release(candidate, LOCK, never) is None


def test_an_index_that_does_not_answer_gives_no_decision() -> None:
    def broken(version: str) -> None:
        raise PackageIndexError("PyPI did not say")

    with pytest.raises(PackageIndexError):
        shipping_release(ENGINE, LOCK, broken)
