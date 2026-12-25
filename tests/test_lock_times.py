# SPDX-License-Identifier: AGPL-3.0-or-later
"""What GitHub's activity log says of a lock, with invented answers from this computer.

The answers go through real HTTP. Only the connection leads to a socket of the test instead
of api.github.com, so what is sent can be read too.
"""

import http.client
import json
import socket
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

import pytest

from lock_repo import at
from open_evaluation import lock_times
from open_evaluation.commits import public_address
from open_evaluation.lock_times import (
    LockTimeError,
    NotOnGitHubError,
    UncountedLockError,
    ask_github,
    is_late,
    parse_activity,
    within,
)

ADDRESS = "https://github.com/openpickleball/evaluation.git"
REF = "refs/heads/lock/cycle-01"
COMMIT, OTHER = "a" * 40, "b" * 40
IN_TIME = datetime(2027, 3, 1, 9, 59, 59, tzinfo=UTC)
WANTED = (
    "GET /repos/openpickleball/evaluation/activity?ref=refs%2Fheads%2Flock%2Fcycle-01"
    "&activity_type=branch_creation&direction=asc&per_page=100 HTTP/1.1"
)


def event(**changes: object) -> dict[str, object]:
    """One event as GitHub lists it, with the fields that are read and some that are not."""
    fields = {
        "id": 1,
        "before": "0" * 40,
        "after": COMMIT,
        "ref": REF,
        "timestamp": "2027-03-01T09:59:59Z",
        "activity_type": "branch_creation",
        "actor": {"login": "somebody"},
    }
    return fields | changes


def reply(body: object, status: str = "200 OK", *headers: str) -> bytes:
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    lines = [f"HTTP/1.1 {status}", f"Content-Length: {len(data)}", "Connection: close", *headers]
    return "\r\n".join(lines).encode() + b"\r\n\r\n" + data


@dataclass
class GitHub:
    """A server on this computer. answer is what it sends, and None is silence."""

    answer: bytes | None = None
    hosts: list[tuple[str, int]] = field(default_factory=list)
    requests: list[str] = field(default_factory=list)
    done: threading.Event = field(default_factory=threading.Event)

    def serve(self, listener: socket.socket) -> None:
        while True:
            try:
                connection, _ = listener.accept()
            except OSError:
                return
            with connection:
                data = b""
                while b"\r\n\r\n" not in data and (more := connection.recv(65536)):
                    data += more
                self.requests.append(data.decode())
                if self.answer is None:
                    self.done.wait(30)
                else:
                    connection.sendall(self.answer)


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch) -> Iterator[GitHub]:
    found = GitHub()
    listener = socket.create_server(("127.0.0.1", 0))
    threading.Thread(target=found.serve, args=(listener,), daemon=True).start()

    def connect(self: http.client.HTTPSConnection) -> None:
        found.hosts.append((self.host, self.port))
        self.sock = socket.create_connection(listener.getsockname(), self.timeout)

    monkeypatch.setattr(http.client.HTTPSConnection, "connect", connect)
    yield found
    found.done.set()
    listener.shutdown(socket.SHUT_RDWR)
    listener.close()


def ask(address: str | None = ADDRESS) -> datetime:
    """Ask as the commands do, with an address that has lost its user and password."""
    return ask_github(address and public_address(address), REF, COMMIT)


def read(*events: object) -> datetime:
    return parse_activity(json.dumps(events).encode(), REF, COMMIT)


# What is asked.


def test_one_request_goes_to_github_and_tells_it_nothing(
    github: GitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("http_proxy", "https_proxy", "all_proxy", "HTTPS_PROXY", "ALL_PROXY"):
        monkeypatch.setenv(name, "http://proxy.example.org:8080")
    for name in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN"):
        monkeypatch.setenv(name, "a-secret-token")
    monkeypatch.setenv("SSL_CERT_FILE", "/dev/null")
    github.answer = reply([event()])
    assert ask("https://somebody:a-password@github.com/openpickleball/evaluation") == IN_TIME
    assert github.hosts == [("api.github.com", 443)]
    [request] = github.requests
    first, *headers = request.strip().split("\r\n")
    assert first == WANTED
    # Nothing else, so no login, no cookie, no version of a program and no name of a person.
    assert sorted(headers) == [
        "Accept-Encoding: identity",
        "Accept: application/vnd.github+json",
        "Connection: close",
        "Host: api.github.com",
        "User-Agent: Python-urllib",
    ]


@pytest.mark.parametrize(
    "address",
    [
        "https://github.com/openpickleball/evaluation",
        "https://github.com/openpickleball/evaluation/",
        "https://GitHub.com/openpickleball/evaluation.git",
        "ssh://github.com/openpickleball/evaluation.git",
        "ssh://github.com:22/openpickleball/evaluation.git",
        "ssh://ssh.github.com:443/openpickleball/evaluation.git",
        "github.com:openpickleball/evaluation.git",
        "github.com:/openpickleball/evaluation",
        "git@github.com:openpickleball/evaluation.git",
    ],
)
def test_every_address_of_a_repository_on_github_is_understood(
    address: str, github: GitHub
) -> None:
    github.answer = reply([event()])
    assert ask(address) == IN_TIME
    assert github.requests[0].startswith(WANTED)


@pytest.mark.parametrize(
    "address",
    [
        "/srv/evaluation.git",
        "../evaluation.git",
        "file:///srv/github.com/evaluation.git",
        "https://gitlab.com/openpickleball/evaluation.git",
        "https://notgithub.com/openpickleball/evaluation.git",
        "https://github.com.example.org/openpickleball/evaluation.git",
        "example.org:github.com/evaluation.git",
    ],
)
def test_an_origin_that_is_not_on_github_is_told_apart(address: str, github: GitHub) -> None:
    with pytest.raises(NotOnGitHubError, match="not on github.com"):
        ask(address)
    assert github.hosts == []


@pytest.mark.parametrize(
    "address",
    [
        None,
        "https://github.com",
        "https://github.com/openpickleball",
        "https://github.com/openpickleball/evaluation/tree",
        "https://github.com/openpickleball/..",
        "github.com:evaluation.git",
    ],
)
def test_an_address_that_is_not_clear_is_not_taken_for_another_host(
    address: str | None, github: GitHub
) -> None:
    with pytest.raises(LockTimeError) as caught:
        ask(address)
    assert not isinstance(caught.value, NotOnGitHubError)
    assert github.hosts == []


# What gives no time.


@pytest.mark.parametrize(
    ("status", "headers"),
    [
        ("403 rate limit exceeded", ["X-RateLimit-Remaining: 0"]),
        ("429 Too Many Requests", ["Retry-After: 60"]),
        ("404 Not Found", []),
        ("500 Internal Server Error", []),
        ("301 Moved Permanently", ["Location: https://api.github.com/repositories/1/activity"]),
        ("302 Found", ["Location: https://example.org/"]),
        ("307 Temporary Redirect", ["Location: https://example.org/"]),
        ("308 Permanent Redirect", ["Location: https://example.org/"]),
    ],
)
def test_no_other_status_gives_a_time(status: str, headers: list[str], github: GitHub) -> None:
    github.answer = reply([event()], status, *headers)
    with pytest.raises(LockTimeError, match=f"did not say when .* was created.*{status[:3]}"):
        ask()
    # Neither a second try nor the address of a redirect.
    assert github.hosts == [("api.github.com", 443)]


def test_a_time_out_gives_no_time(github: GitHub, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lock_times, "_TIMEOUT", 0.2)
    with pytest.raises(LockTimeError, match="timed out"):
        ask()


def test_no_network_gives_no_time(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(self: http.client.HTTPSConnection) -> None:
        raise socket.gaierror(-2, "Name or service not known")

    monkeypatch.setattr(http.client.HTTPSConnection, "connect", fail)
    with pytest.raises(LockTimeError, match="Name or service not known"):
        ask()


def test_an_answer_that_is_cut_off_gives_no_time(github: GitHub) -> None:
    github.answer = reply([event()])[:-5]
    with pytest.raises(LockTimeError, match="did not say"):
        ask()


def test_a_slow_answer_is_given_up() -> None:
    done = threading.Event()

    def slow(address: str | None, ref: str, commit: str) -> datetime:
        done.wait(60)
        return IN_TIME

    with pytest.raises(LockTimeError, match="no answer within 0.1 seconds"):
        within(0.1, slow)(ADDRESS, REF, COMMIT)
    done.set()
    assert within(30, slow)(ADDRESS, REF, COMMIT) == IN_TIME


def test_a_limit_of_time_keeps_what_the_answer_was() -> None:
    def refuse(address: str | None, ref: str, commit: str) -> datetime:
        raise UncountedLockError(commit)

    with pytest.raises(UncountedLockError, match=COMMIT):
        within(30, refuse)(ADDRESS, REF, COMMIT)


# What an answer says.


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"<html></html>",
        b"\xff",
        b"[" * 100_000,
        b"{}",
        b"null",
        b'{"message": "Not Found"}',
        *(
            json.dumps(events).encode()
            for events in (
                [1],
                [{}],
                [event(after=None)],
                [event(after="")],
                [event(after="A" * 40)],
                [event(ref=None)],
                [event(activity_type=None)],
                [event(timestamp=None)],
                [event(timestamp="yesterday")],
                # Without an offset the moment is not known.
                [event(timestamp="2027-03-01T09:00:00")],
                # One bad event is enough, because it could be the one that is looked for.
                [event(), event(after=None)],
            )
        ),
    ],
)
def test_an_answer_of_another_form_is_refused(data: bytes) -> None:
    with pytest.raises(LockTimeError, match="not of the expected form"):
        parse_activity(data, REF, COMMIT)


def test_an_answer_that_is_not_in_order_of_time_is_refused() -> None:
    first, second = event(), event(timestamp="2027-03-01T10:00:00Z")
    assert read(first, second) == read(first, first) == IN_TIME
    with pytest.raises(LockTimeError, match="not in order of time"):
        read(second, first)


def test_a_time_with_another_offset_is_read_as_utc() -> None:
    found = read(event(timestamp="2027-03-01T10:59:59+01:00"))
    assert found == IN_TIME and found.tzinfo is UTC


def test_an_answer_without_the_creation_gives_no_time() -> None:
    others = [event(ref="refs/heads/lock/cycle-010"), event(activity_type="push")]
    for events in ([], others):
        with pytest.raises(LockTimeError, match=f"lists no creation of {REF}"):
            read(*events)


def test_a_branch_that_was_deleted_and_pushed_again_keeps_its_first_time() -> None:
    again = event(timestamp="2027-04-01T09:00:00Z")
    # Somebody pushed other work under the name later. The lock was there before.
    other = event(timestamp="2027-05-01T09:00:00Z", after=OTHER)
    assert read(event(), again) == read(event(), other) == read(event(), again, other) == IN_TIME


def test_a_branch_that_got_another_name_keeps_its_first_time() -> None:
    renamed = event(timestamp="2027-04-01T09:00:00Z", ref="refs/heads/old/cycle-01")
    assert read(event(), renamed) == IN_TIME


def test_a_branch_that_got_the_name_of_the_lock_was_created_then() -> None:
    before = event(timestamp="2027-02-28T09:00:00Z", ref="refs/heads/work")
    assert read(before, event(timestamp="2027-03-01T10:00:00Z")) == at(date(2027, 3, 1), 10)


def test_a_branch_that_was_first_created_at_another_commit_shows_that_the_lock_never_counts() -> (
    None
):
    earlier = event(timestamp="2027-02-22T09:00:00Z", after=OTHER)
    for events in ([earlier], [earlier, event()]):
        with pytest.raises(UncountedLockError, match=f"first created at {OTHER}"):
            read(*events)


def test_a_full_page_is_enough_because_the_first_event_is_on_it() -> None:
    again = event(timestamp="2027-04-01T09:00:00Z")
    assert read(event(), *[again] * 99) == IN_TIME


# When a lock is late.


@pytest.mark.parametrize(
    ("published", "late"),
    [
        (IN_TIME, False),
        (datetime(2027, 3, 1, 9, 59, 59, 999_999, tzinfo=UTC), False),
        (at(date(2027, 3, 1), 10), True),
        (at(date(2027, 3, 2), 9), True),
    ],
)
def test_a_lock_is_late_from_ten_on(published: datetime, late: bool) -> None:
    assert is_late(published, date(2027, 3, 1)) == late


def test_the_limit_of_time_is_short() -> None:
    assert 0 < lock_times._TIMEOUT <= 60
