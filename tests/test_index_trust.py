# SPDX-License-Identifier: AGPL-3.0-or-later
"""No variable of the environment changes who answers for the package index.

A proxy or another list of trusted certificates could answer in its place, and the answer
decides whether a candidate ships. The connection is stopped before it reaches the network.
"""

import http.client
import ssl
import urllib.request
from pathlib import Path

import pytest

from open_evaluation.package_index import PackageIndexError, ask_pypi

AUTHORITY = """\
-----BEGIN CERTIFICATE-----
MIIBmzCCAUGgAwIBAgIUId+HZS6PS1tKNv8Efn9tZHEWkyMwCgYIKoZIzj0EAwIw
IjEgMB4GA1UEAwwXSW52ZW50ZWQgdGVzdCBhdXRob3JpdHkwIBcNMjYxMjI0MDIz
MDQwWhgPMjEyNjExMzAwMjMwNDBaMCIxIDAeBgNVBAMMF0ludmVudGVkIHRlc3Qg
YXV0aG9yaXR5MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEXNrj7NUw8DR7T3MB
/IFPEJt4GJRhNehGFo+77nLKhoq/S+cZI7JLYNenZiDoSFwL06dqIu6dfotbYHaG
uRuLfaNTMFEwHQYDVR0OBBYEFNB0kkPvFrjBMFEHiKbimqf1PNWAMB8GA1UdIwQY
MBaAFNB0kkPvFrjBMFEHiKbimqf1PNWAMA8GA1UdEwEB/wQFMAMBAf8wCgYIKoZI
zj0EAwIDSAAwRQIhAMyQFa3rCrbjmQfFzT5JVGNEOtXYmtcOT19hDv/LW12rAiBW
v3NWboVuWo0MeFo3kwTZMY8knDv0/imwCBZsHOZFQA==
-----END CERTIFICATE-----
"""


@pytest.fixture
def connections(monkeypatch: pytest.MonkeyPatch) -> list[http.client.HTTPSConnection]:
    """The connections that the question opens. Each stops before it leaves this machine."""
    opened: list[http.client.HTTPSConnection] = []

    def connect(self: http.client.HTTPSConnection) -> None:
        opened.append(self)
        raise ConnectionRefusedError("stopped by the test")

    # The library keeps an opener from the first question on, with its proxy and certificates.
    monkeypatch.setattr(urllib.request, "_opener", None)
    monkeypatch.setattr(http.client.HTTPSConnection, "connect", connect)
    monkeypatch.setattr(http.client.HTTPConnection, "connect", connect)
    return opened


@pytest.mark.parametrize("name", ["https_proxy", "HTTPS_PROXY"])
def test_a_proxy_of_the_environment_is_not_asked(
    name: str, connections: list[http.client.HTTPSConnection], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(name, "http://proxy.example.org:3128")
    with pytest.raises(PackageIndexError, match="stopped by the test"):
        ask_pypi("1.1.0")
    assert [one.host for one in connections] == ["pypi.org"]


def test_a_certificate_of_the_environment_is_not_trusted(
    connections: list[http.client.HTTPSConnection], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    file = tmp_path / "authority.pem"
    file.write_text(AUTHORITY)
    monkeypatch.setenv("SSL_CERT_FILE", str(file))
    monkeypatch.setenv("SSL_CERT_DIR", str(tmp_path))
    with pytest.raises(PackageIndexError, match="stopped by the test"):
        ask_pypi("1.1.0")
    context = connections[0]._context
    trusted = context.get_ca_certs(binary_form=True)
    assert ssl.PEM_cert_to_DER_cert(AUTHORITY) not in trusted
    # The answer is still only taken from the host that was asked.
    assert context.verify_mode is ssl.CERT_REQUIRED
    assert context.check_hostname


def test_without_the_certificates_of_the_system_nothing_is_asked(
    connections: list[http.client.HTTPSConnection], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    none = str(tmp_path / "missing")
    paths = ssl.DefaultVerifyPaths(None, None, "SSL_CERT_FILE", none, "SSL_CERT_DIR", none)
    monkeypatch.setattr(ssl, "get_default_verify_paths", lambda: paths)
    with pytest.raises(PackageIndexError, match="certificates"):
        ask_pypi("1.1.0")
    assert connections == []
