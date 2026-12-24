# SPDX-License-Identifier: AGPL-3.0-or-later
"""Only the address that was asked can say that a version does not exist."""

import io
from collections.abc import Callable
from email.message import Message
from urllib.error import HTTPError

import pytest

from open_evaluation.package_index import PackageIndexError, ask_pypi
from test_package_index import ADDRESS, Ask, failing, reply_with  # noqa: F401  (a fixture)


@pytest.mark.parametrize(
    "address",
    [
        ADDRESS.replace("https", "http"),
        ADDRESS.replace("1.1.0", "1.2.0"),
        "https://example.org/missing",
    ],
)
def test_a_not_found_from_another_address_says_nothing_about_the_version(
    address: str,
    reply_with: Callable[[Ask], None],  # noqa: F811
) -> None:
    reply_with(failing(HTTPError(address, 404, "Not Found", Message(), io.BytesIO())))
    with pytest.raises(PackageIndexError, match="another address"):
        ask_pypi("1.1.0")


def test_a_not_found_from_the_address_that_was_asked_gives_none(
    reply_with: Callable[[Ask], None],  # noqa: F811
) -> None:
    reply_with(failing(HTTPError(ADDRESS, 404, "Not Found", Message(), io.BytesIO())))
    assert ask_pypi("1.1.0") is None
