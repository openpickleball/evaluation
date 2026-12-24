# SPDX-License-Identifier: AGPL-3.0-or-later
"""The package index, with invented answers. Nothing here reaches the network."""

import io
import json
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from email.message import Message
from http.client import IncompleteRead
from typing import Any, Self
from urllib.error import HTTPError, URLError

import pytest

from open_evaluation.package_index import (
    PackageIndexError,
    PublishedWheel,
    ask_pypi,
    parse_answer,
)

ADDRESS = "https://pypi.org/pypi/openpickleball-engine/1.1.0/json"


def listed(**changes: Any) -> dict[str, Any]:
    """One file of a release, with the fields that the index gives and this package reads."""
    fields = {
        "digests": {"md5": "0" * 32, "sha256": "a" * 64},
        "filename": "openpickleball_engine-1.1.0-py3-none-any.whl",
        "packagetype": "bdist_wheel",
        "upload_time": "2027-02-01T10:20:30",
        "upload_time_iso_8601": "2027-02-01T10:20:30.123456Z",
        "yanked": False,
        "yanked_reason": None,
    }
    return fields | changes


def answer(*files: object) -> bytes:
    return json.dumps({"info": {"version": "1.1.0"}, "urls": files}).encode()


WHEEL = PublishedWheel("a" * 64, datetime(2027, 2, 1, 10, 20, 30, 123456, tzinfo=UTC), False)


def test_the_wheels_of_an_answer_are_read_and_no_other_file() -> None:
    source = listed(packagetype="sdist", digests={"sha256": "b" * 64})
    withdrawn = listed(digests={"sha256": "c" * 64}, yanked=True)
    wheels = parse_answer(answer(source, listed(), withdrawn))
    assert wheels == (WHEEL, PublishedWheel("c" * 64, WHEEL.uploaded_at, True))
    assert parse_answer(answer(source)) == ()
    assert parse_answer(answer()) == ()


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"<html></html>",
        b"\xff",
        b"[" * 100_000,
        b"[]",
        b"{}",
        b'{"urls": null}',
        b'{"urls": {}}',
        answer("a file"),
        answer(listed(packagetype=None)),
        answer(listed(digests=None)),
        answer(listed(digests={})),
        answer(listed(digests={"sha256": 5})),
        answer(listed(digests={"sha256": "a" * 63})),
        answer(listed(digests={"sha256": "A" * 64})),
        answer(listed(yanked=None)),
        answer(listed(yanked="false")),
        answer(listed(upload_time_iso_8601=None)),
        answer(listed(upload_time_iso_8601="yesterday")),
        # Without an offset the moment is not known.
        answer(listed(upload_time_iso_8601="2027-02-01T10:20:30")),
        # One bad file is enough, because it could be the one that is looked for.
        answer(listed(), listed(yanked=None)),
    ],
)
def test_an_answer_of_another_shape_is_refused(data: bytes) -> None:
    with pytest.raises(PackageIndexError, match="not of the expected form"):
        parse_answer(data)


class Reply(io.BytesIO):
    """What urlopen gives: a body and the address that it came from in the end."""

    def __init__(self, body: bytes, address: str = ADDRESS) -> None:
        super().__init__(body)
        self.address = address

    def geturl(self) -> str:
        return self.address

    def __enter__(self) -> Self:
        return self


type Ask = Callable[[str, float], Reply]


@pytest.fixture
def reply_with(monkeypatch: pytest.MonkeyPatch) -> Callable[[Ask], None]:
    """Replace the one function that reaches the network."""

    def replace(ask: Ask) -> None:
        monkeypatch.setattr(urllib.request, "urlopen", lambda url, *, timeout: ask(url, timeout))

    return replace


def test_the_index_is_asked_for_one_version_with_a_timeout(
    reply_with: Callable[[Ask], None],
) -> None:
    asked = []

    def ask(url: str, timeout: float) -> Reply:
        asked.append((url, timeout))
        return Reply(answer(listed()))

    reply_with(ask)
    assert ask_pypi("1.1.0") == (WHEEL,)
    [(url, timeout)] = asked
    assert url == ADDRESS
    assert 0 < timeout <= 60


def test_a_version_cannot_change_the_address(reply_with: Callable[[Ask], None]) -> None:
    address = "https://pypi.org/pypi/openpickleball-engine/..%2Fother%3Fa%23b/json"
    asked = []

    def ask(url: str, timeout: float) -> Reply:
        asked.append(url)
        return Reply(answer(), url)

    reply_with(ask)
    assert ask_pypi("../other?a#b") == ()
    assert asked == [address]


def failing(error: Exception) -> Ask:
    def ask(url: str, timeout: float) -> Reply:
        raise error

    return ask


def http_error(code: int) -> HTTPError:
    return HTTPError(ADDRESS, code, "Something", Message(), io.BytesIO())


def test_a_version_that_the_index_does_not_have_gives_none(
    reply_with: Callable[[Ask], None],
) -> None:
    reply_with(failing(http_error(404)))
    assert ask_pypi("1.1.0") is None


@pytest.mark.parametrize(
    "error",
    [
        http_error(403),
        http_error(410),
        http_error(500),
        http_error(503),
        URLError("no route to host"),
        TimeoutError("timed out"),
        ConnectionResetError("reset"),
        IncompleteRead(b"{"),
    ],
)
def test_any_other_failure_says_that_nothing_is_known(
    error: Exception, reply_with: Callable[[Ask], None]
) -> None:
    reply_with(failing(error))
    with pytest.raises(PackageIndexError, match="PyPI did not say .* 1.1.0 .* again later"):
        ask_pypi("1.1.0")


def test_a_failure_while_the_answer_is_read_is_caught_too(
    reply_with: Callable[[Ask], None],
) -> None:
    class Broken(Reply):
        def read(self, *_: object) -> bytes:
            raise TimeoutError("timed out")

    reply_with(lambda url, timeout: Broken(b""))
    with pytest.raises(PackageIndexError, match="PyPI did not say"):
        ask_pypi("1.1.0")


@pytest.mark.parametrize(
    "address", [ADDRESS.replace("https", "http"), "https://example.org/pypi/x/json"]
)
def test_an_answer_from_another_address_is_refused(
    address: str, reply_with: Callable[[Ask], None]
) -> None:
    reply_with(lambda url, timeout: Reply(answer(listed()), address))
    with pytest.raises(PackageIndexError, match="another address"):
        ask_pypi("1.1.0")


def test_an_unreadable_answer_names_the_version(reply_with: Callable[[Ask], None]) -> None:
    reply_with(lambda url, timeout: Reply(b"{}"))
    with pytest.raises(PackageIndexError, match="1.1.0.*not of the expected form"):
        ask_pypi("1.1.0")
