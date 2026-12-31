# SPDX-License-Identifier: AGPL-3.0-or-later
"""score.json: the public record of a cycle's locked run, and of the release that it ships.

A ship counts from the moment this file is public (METHOD.md section 9), before
anyone has read the report. So it holds only numbers, hashes and fixed words.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal, NoReturn, get_args

from . import OpenEvalError
from .criteria import GAIN_BAR, NON_INFERIORITY_BAR, Criterion, CriterionName, Outcome
from .cycle_data import MIN_MATCHES
from .intervals import Interval
from .release import Release, same_release
from .typed_json import LEFT_OUT, JsonError, encode, load, read

SCORE_FILE = "score.json"
_REPORT_FILE = "report.md"
FORMAT = 1

_COMMIT = re.compile("[0-9a-f]{40}")
_SHA256 = re.compile("[0-9a-f]{64}")
_FINGERPRINT = re.compile("[0-9a-f]{16}")
_DATA_VERSION = re.compile("[0-9a-f]{12}")
# A version or the name of a parameter set. It has no room for a sentence or for markup.
_NAME = re.compile("[0-9A-Za-z][0-9A-Za-z.!+_-]{0,63}")
_FILE_NAME = re.compile("[0-9A-Za-z][0-9A-Za-z._-]*")

# The criteria of each rule of METHOD.md section 9, in the order of the report.
_RULES: tuple[tuple[CriterionName, ...], ...] = (
    (),
    ("non_inferiority", "stated_reason"),
    ("gain", "non_inferiority", "change_caps"),
)


# What the comparison with the players' own estimates found (section 11): the words of
# rating_gap.Outcome, which is an enum that typed_json does not read.
RatingGap = Literal[
    "not enough data",
    "the calculations disagree",
    "above the range",
    "below the range",
    "no large miss found",
]


class ScoreRecordError(OpenEvalError):
    """A score.json is not valid, or disagrees with itself. The message names the field."""


@dataclass(frozen=True)
class Bound:
    """A two-way interval of locked release minus candidate, and the bar for its low end."""

    bar: float
    estimate: float
    low: float
    high: float


@dataclass(frozen=True)
class ScoredCriterion:
    """A criterion and the numbers that decided it.

    A metric is None when the criterion does not use it, when the matches are on 3 dates or
    fewer and gave no interval, which meets no bar, and when the record says that the numbers are
    withheld.
    """

    name: CriterionName
    passed: bool | None
    brier: Bound | None
    log_loss: Bound | None


@dataclass(frozen=True)
class ScoreRecord:
    """The one result of a cycle. files has the sha256 of each file of its report.

    candidate_predictions_sha256 names the private file that a later engine release has
    to repeat. It is None when the cycle has no candidate, or did not test it. numbers_withheld
    says that the criteria were decided on numbers that the report does not give (METHOD.md
    section 7), so nobody can follow them from here. The candidate then gets counts only, or the
    matches are on too few dates to show an interval. nearly_all_even says that the locked release
    called all but 1 to 19 of the scored matches even, so that the report has counts and no result
    (section 3). The file has each of these two only when it is true. rating_gap is the result of
    the comparison with the players' own estimates (section 11), by which later reports tell
    whether two in a row reopen the decision. The file has it only when the report has the
    comparison.
    """

    format: int
    cycle: int
    lock_commit: str
    decided_at: datetime
    data_version: str
    matches_sha256: str
    scored_matches: int
    candidate_predictions_sha256: str | None
    criteria: tuple[ScoredCriterion, ...]
    outcome: Outcome
    locked_release: Release
    ship: Release | None
    files: dict[str, str]
    numbers_withheld: bool = field(default=False, metadata=LEFT_OUT)
    nearly_all_even: bool = field(default=False, metadata=LEFT_OUT)
    rating_gap: RatingGap | None = field(default=None, metadata=LEFT_OUT)


def scored_criteria(
    criteria: Iterable[Criterion], brier: Interval | None, log_loss: Interval | None
) -> tuple[ScoredCriterion, ...]:
    """The criteria of a decision without their sentences, with the intervals of the report.

    brier and log_loss are what the report shows. An interval that decided and is withheld is None.
    """
    return tuple(_scored(criterion, brier, log_loss) for criterion in criteria)


def _scored(
    criterion: Criterion, brier: Interval | None, log_loss: Interval | None
) -> ScoredCriterion:
    name, passed = criterion.name, criterion.passed
    match name:
        case "gain":
            return ScoredCriterion(
                name, passed, _bound(GAIN_BAR, brier), _bound(GAIN_BAR, log_loss)
            )
        case "non_inferiority":
            return ScoredCriterion(name, passed, _bound(NON_INFERIORITY_BAR, brier), None)
        case _:
            return ScoredCriterion(name, passed, None, None)


def _bound(bar: float, interval: Interval | None) -> Bound | None:
    if interval is None:
        return None
    return Bound(bar, interval.estimate, interval.low, interval.high)


def score_record_bytes(record: ScoreRecord) -> bytes:
    """The score.json of the record. Raises ScoreRecordError when check does."""
    check(record)
    try:
        return encode(record)
    except JsonError as error:
        raise ScoreRecordError(f"{SCORE_FILE}: {error}") from None


def parse_score_record(data: bytes, cycle: int) -> ScoreRecord:
    """The record in the score.json of this cycle, once it agrees with itself."""
    try:
        found = load(data)
        # Another format has other fields, so it is named before they are looked at.
        if found.get("format", FORMAT) != FORMAT:
            _refuse(f"format must be {FORMAT}")
        record = read(ScoreRecord, found)
    except JsonError as error:
        raise ScoreRecordError(f"{SCORE_FILE}: {error}") from None
    check(record)
    if record.cycle != cycle:
        _refuse(f"cycle must be {cycle}, and it is {record.cycle}")
    return record


def check(record: ScoreRecord) -> None:
    """Raise ScoreRecordError when the record disagrees with itself or with the rules."""
    if record.format != FORMAT:
        _refuse(f"format must be {FORMAT}")
    if record.cycle < 1:
        _refuse("cycle must be 1 or more")
    if record.scored_matches < 0:
        _refuse("scored_matches must be 0 or more")
    # The offset is compared, because a time in another zone is written differently.
    if record.decided_at.utcoffset() != timedelta(0) or record.decided_at.microsecond:
        _refuse("decided_at must be in UTC and in whole seconds")
    _check_form("lock_commit", record.lock_commit, _COMMIT)
    _check_form("matches_sha256", record.matches_sha256, _SHA256)
    _check_form("data_version", record.data_version, _DATA_VERSION)
    if not record.matches_sha256.startswith(record.data_version):
        _refuse("data_version must be the start of matches_sha256")
    _check_criteria(record)
    _check_outcome(record)
    if (record.candidate_predictions_sha256 is None) != (not record.criteria):
        _refuse("candidate_predictions_sha256 must be null exactly when there are no criteria")
    if record.candidate_predictions_sha256 is not None:
        _check_form("candidate_predictions_sha256", record.candidate_predictions_sha256, _SHA256)
    check_release("locked_release", record.locked_release)
    if record.ship is not None:
        check_release("ship", record.ship)
        if same_release(record.ship, record.locked_release):
            _refuse("ship must be another release than locked_release")
    _check_nearly_all_even(record)
    _check_rating_gap(record)
    _check_files(record)


def _refuse(problem: str) -> NoReturn:
    raise ScoreRecordError(f"{SCORE_FILE}: {problem}")


def _check_form(field: str, value: str, form: re.Pattern[str]) -> None:
    if not form.fullmatch(value):
        _refuse(f"{field} does not have the right form")


def check_release(field: str, release: Release) -> None:
    """Raise ScoreRecordError unless a record can name the release. field names it in a message."""
    _check_form(f"{field}.engine_version", release.engine_version, _NAME)
    _check_form(f"{field}.wheel_sha256", release.wheel_sha256, _SHA256)
    _check_form(f"{field}.parameter_set", release.parameter_set, _NAME)
    _check_form(f"{field}.parameter_fingerprint", release.parameter_fingerprint, _FINGERPRINT)


def _check_nearly_all_even(record: ScoreRecord) -> None:
    if not record.nearly_all_even:
        return
    if record.scored_matches < MIN_MATCHES:
        _refuse(f"nearly_all_even must be false with fewer than {MIN_MATCHES} scored_matches")
    if record.criteria:
        _refuse("nearly_all_even is true, so there can be no criteria")


def _check_rating_gap(record: ScoreRecord) -> None:
    """A cycle without a result has no comparison. encode does not check the word itself."""
    if record.rating_gap is None:
        return
    if record.rating_gap not in get_args(RatingGap):
        _refuse(f"rating_gap must be one of {', '.join(get_args(RatingGap))}")
    if record.scored_matches < MIN_MATCHES:
        _refuse(f"rating_gap must be left out with fewer than {MIN_MATCHES} scored_matches")
    if record.nearly_all_even:
        _refuse("rating_gap must be left out, because nearly_all_even is true")


def _check_files(record: ScoreRecord) -> None:
    files = record.files
    if _REPORT_FILE not in files:
        _refuse(f"files must name {_REPORT_FILE}")
    if record.nearly_all_even and len(files) > 1:
        _refuse(f"files must name only {_REPORT_FILE}, because nearly_all_even is true")
    if record.scored_matches < MIN_MATCHES and len(files) > 1:
        _refuse(f"files must name only {_REPORT_FILE} with fewer than {MIN_MATCHES} scored_matches")
    for name, digest in files.items():
        # No message repeats a name that is not plain.
        if not _FILE_NAME.fullmatch(name) or name == SCORE_FILE:
            _refuse("files must name the other files of the report, without a folder")
        # typed_json reads the values of a JSON object as they are.
        if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
            _refuse(f"files.{name} must be a sha256")


def _check_criteria(record: ScoreRecord) -> None:
    criteria, withheld = record.criteria, record.numbers_withheld
    if tuple(criterion.name for criterion in criteria) not in _RULES:
        _refuse("criteria must be those of one rule, in their order")
    for criterion in criteria:
        _check_criterion(criterion, withheld)
    # Both criteria test the one interval, each against its own bar.
    briers = {
        None if one.brier is None else (one.brier.estimate, one.brier.low, one.brier.high)
        for one in criteria
        if one.name in ("gain", "non_inferiority")
    }
    if len(briers) > 1:
        _refuse("criteria.gain and criteria.non_inferiority must have the same Brier interval")
    if criteria and record.scored_matches < MIN_MATCHES:
        _refuse(f"scored_matches is below {MIN_MATCHES}, so there can be no criteria")
    if withheld and not criteria:
        _refuse("numbers_withheld must be false when there are no criteria")
    if withheld and any(one.brier or one.log_loss for one in criteria):
        _refuse("numbers_withheld is true, so no criterion can have an interval")


def _check_criterion(criterion: ScoredCriterion, withheld: bool) -> None:
    """Refuse a result that does not follow from the numbers beside it, unless they are withheld."""
    name, brier, log_loss = criterion.name, criterion.brier, criterion.log_loss
    match name:
        case "gain":
            bar, unused, allowed = GAIN_BAR, (), (_clears(brier) or _clears(log_loss),)
        case "non_inferiority":
            bar, unused, allowed = NON_INFERIORITY_BAR, (log_loss,), (_clears(brier),)
        case "change_caps":
            bar, unused, allowed = None, (brier, log_loss), (True, False, None)
        case "stated_reason":
            bar, unused, allowed = None, (brier, log_loss), (True,)
    if withheld and name in ("gain", "non_inferiority"):
        allowed = (True, False)
    if any(bound is not None for bound in unused):
        _refuse(f"criteria.{name} has numbers of a metric that it does not use")
    for bound in (brier, log_loss):
        if bound is not None and bound.bar != bar:
            _refuse(f"criteria.{name} must have the bar {bar}")
        if bound is not None and not bound.low <= bound.high:
            _refuse(f"criteria.{name} has a low that is above its high")
    if criterion.passed not in allowed:
        _refuse(f"criteria.{name}.passed does not follow from its numbers")


def _clears(bound: Bound | None) -> bool:
    return bound is not None and bound.low > bound.bar


def _check_outcome(record: ScoreRecord) -> None:
    if not record.criteria:
        allowed: tuple[Outcome, ...] = ("no_candidate", "too_few_matches")
    elif any(criterion.passed is False for criterion in record.criteria):
        allowed = ("does_not_ship",)
    else:
        allowed = ("superseded", "evidence", "ships")
    if record.outcome not in allowed:
        _refuse(f"outcome must be {' or '.join(allowed)} with these criteria")
    if (record.ship is not None) != (record.outcome == "ships"):
        _refuse("ship must be null exactly when outcome is not ships")
