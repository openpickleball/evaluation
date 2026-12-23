# SPDX-License-Identifier: AGPL-3.0-or-later
"""When a count or a lock may run, from METHOD.md section 8.

The functions behind the commands take a clock, so that tests can set the time.
The commands never pass one, and no option changes it.
"""

from collections.abc import Callable
from datetime import UTC, date, datetime

from . import OpenEvalError

type Clock = Callable[[], datetime]

CLOSING_HOUR = 10
_MONDAY = 0


class SessionError(OpenEvalError):
    """The time is outside the weekly session."""


def utc_now() -> datetime:
    return datetime.now(UTC)


def session_date(now: datetime) -> date:
    """The UTC date of the weekly session that is open now. Raises SessionError if none is.

    Before 10:00 UTC no place on earth has begun the next date, so no match of
    a window that starts tomorrow can have been played.
    """
    if now.utcoffset() is None:
        raise SessionError("the clock gives no time zone")
    utc = now.astimezone(UTC)
    if utc.weekday() != _MONDAY or utc.hour >= CLOSING_HOUR:
        raise SessionError(
            f"this runs on a Monday before {CLOSING_HOUR}:00 UTC only, "
            f"and it is now {utc:%A %Y-%m-%d %H:%M} UTC"
        )
    return utc.date()


def seconds_left(now: datetime) -> float:
    """The seconds from now until the closing time of its UTC date, negative after it."""
    utc = now.astimezone(UTC)
    closing = utc.replace(hour=CLOSING_HOUR, minute=0, second=0, microsecond=0)
    return (closing - utc).total_seconds()
