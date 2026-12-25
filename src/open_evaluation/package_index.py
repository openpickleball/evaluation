# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the package index has published of the engine.

The functions behind the commands take the index, so that tests never reach the
network. The commands never pass one, and no option changes it.
"""

import json
import re
import ssl
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from http.client import HTTPException
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import quote

from . import OpenEvalError
from .release import DISTRIBUTION

_TIMEOUT = 30.0  # seconds
_NOT_FOUND = 404
_SHA256 = re.compile("[0-9a-f]{64}")


class PackageIndexError(OpenEvalError):
    """The index gave no usable answer, so nothing is known about the version."""


@dataclass(frozen=True)
class PublishedWheel:
    """A wheel on the index. withdrawn is what the index calls yanked."""

    sha256: str
    uploaded_at: datetime
    withdrawn: bool


# The wheels of a version, or None when the index does not have the version.
type PackageIndex = Callable[[str], Sequence[PublishedWheel] | None]


def ask_pypi(version: str) -> tuple[PublishedWheel, ...] | None:
    """The engine's wheels of this version on PyPI, or None when it has no such version.

    Raises PackageIndexError for every other answer, because a guess could decide a ship.
    """
    # Installed for this whole process, where no other code asks anything of the network.
    urllib.request.install_opener(own_opener())
    address = f"https://pypi.org/pypi/{DISTRIBUTION}/{quote(version, safe='')}/json"
    try:
        with urllib.request.urlopen(address, timeout=_TIMEOUT) as reply:
            found, data = reply.geturl(), reply.read()
    except (OSError, HTTPException) as error:
        if isinstance(error, HTTPError) and error.code == _NOT_FOUND:
            _check_address(error.geturl(), address, version)
            return None
        raise PackageIndexError(
            f"PyPI did not say whether it has version {version} of {DISTRIBUTION}: "
            f"{error}. Run this again later."
        ) from error
    _check_address(found, address, version)
    try:
        return parse_answer(data)
    except PackageIndexError as error:
        raise PackageIndexError(f"version {version} of {DISTRIBUTION}: {error}") from None


def own_opener(*handlers: urllib.request.BaseHandler) -> urllib.request.OpenerDirector:
    """Ask without a proxy, and trust the system's certificates only.

    The environment can name a proxy and other certificates, and no variable may change
    who answers. So the paths are the ones that OpenSSL was built with. handlers are more of
    the caller's own.
    """
    paths = ssl.get_default_verify_paths()
    file, folder = Path(paths.openssl_cafile), Path(paths.openssl_capath)
    if not file.is_file() and not folder.is_dir():
        raise PackageIndexError(
            f"this system has no certificates at {file} or {folder}, so nothing can show who "
            "gives an answer. Install the system's CA certificates."
        )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    try:
        context.load_verify_locations(
            cafile=file if file.is_file() else None, capath=folder if folder.is_dir() else None
        )
    except OSError as error:
        raise PackageIndexError(f"the system's certificates cannot be read: {error}") from error
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=context), *handlers
    )


def _check_address(found: str, asked: str, version: str) -> None:
    """Refuse a redirect. It could leave HTTPS, or lead to the answer about something else."""
    if found != asked:
        raise PackageIndexError(
            f"PyPI sent the question about version {version} of {DISTRIBUTION} to another address"
        )


def parse_answer(data: bytes) -> tuple[PublishedWheel, ...]:
    """The wheels in PyPI's JSON about one version of a package."""
    try:
        files = json.loads(data)["urls"]
        if not isinstance(files, list):
            raise TypeError("urls is not a list")
        return tuple(_wheel(file) for file in files if _is_wheel(file))
    except (ValueError, TypeError, KeyError, RecursionError):
        raise PackageIndexError(
            "PyPI's answer is not of the expected form, so nothing can be read from it"
        ) from None


def _is_wheel(file: Any) -> bool:
    kind = file["packagetype"]
    if not isinstance(kind, str):
        raise TypeError("packagetype is not text")
    return kind == "bdist_wheel"


def _wheel(file: Any) -> PublishedWheel:
    """One listed wheel. Raises ValueError, TypeError or KeyError for anything else."""
    digest, withdrawn = file["digests"]["sha256"], file["yanked"]
    uploaded_at = datetime.fromisoformat(file["upload_time_iso_8601"])
    if not _SHA256.fullmatch(digest):
        raise ValueError("not a sha256")
    if not isinstance(withdrawn, bool):
        raise TypeError("yanked is not true or false")
    if uploaded_at.utcoffset() is None:
        raise ValueError("the upload time has no UTC offset")
    return PublishedWheel(digest, uploaded_at, withdrawn)
