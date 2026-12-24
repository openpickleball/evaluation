# SPDX-License-Identifier: AGPL-3.0-or-later
"""Build commits, and read the remote, without touching the checkout.

A lock and a score each become public in one push. Until then nothing may change
that another command or a person could take for the result.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from . import OpenEvalError
from .paths import git
from .publish import write_public_texts


class CheckoutError(OpenEvalError):
    """The checkout or its remote is not in a state to commit from."""


@dataclass(frozen=True)
class CommitBuilder:
    """Makes commits from checked texts, without the checkout, its index or its branches.

    Nothing leads to these commits until they are pushed.
    """

    top: Path
    folder: Path
    codes: frozenset[str]
    hashes: frozenset[str]

    def commit(self, parent: str, texts: Mapping[str, str], subject: str, body: str) -> str:
        """A signed-off commit that adds the texts to parent, or replaces them there."""
        out = self.folder / parent
        write_public_texts(out, texts, codes=self.codes, hashes=self.hashes)
        index = self.folder / f"{parent}.index"
        git(self.top, "read-tree", parent, index=index)
        for name in texts:
            blob = self._ask("hash-object", "-w", "--no-filters", "--", str(out / name))
            entry = f"100644,{blob},{name}"
            git(self.top, "update-index", "--add", "--cacheinfo", entry, index=index)
        tree = self._ask("write-tree", index=index)
        # The identity is followed by a time, which a sign-off does not have.
        who = self._ask("var", "GIT_COMMITTER_IDENT").rpartition(">")[0]
        message = f"{subject}\n\n{body}\n\nSigned-off-by: {who}>\n"
        return self._ask("commit-tree", tree, "-p", parent, stdin=message.encode())

    def _ask(self, *args: str, stdin: bytes | None = None, index: Path | None = None) -> str:
        return git(self.top, *args, stdin=stdin, index=index).decode().strip()


def check_clean(top: Path) -> None:
    if git(top, "status", "--porcelain", "--untracked-files=all"):
        raise CheckoutError(f"{top} has uncommitted changes or new files")


def check_addresses(top: Path) -> None:
    """Refuse a remote whose push would not go where the guards look.

    No message shows an address, because one can hold a token.
    """
    fetched, pushed = (
        git(top, "remote", "get-url", *push, "--all", "origin").splitlines()
        for push in ((), ("--push",))
    )
    if len(fetched) != 1 or fetched != pushed:
        raise CheckoutError(
            "origin must have one address, for both fetch and push. See git remote -v."
        )


def origin_address(top: Path) -> str | None:
    """The address of origin as it can be shown, or None when that is not certain."""
    listed = git(top, "remote", "get-url", "origin").removesuffix(b"\n")
    try:
        return public_address(listed.decode())
    except UnicodeDecodeError:
        return None


# Only plain characters. An @, a % or an = can be a part of a credential, so with one of them
# outside its place nothing is certain.
_PATH = r"[\w./~+-]*"
_HOST = r"(?:[A-Za-z0-9.-]+|\[[0-9A-Fa-f:.]+\])"
_WITH_SCHEME = re.compile(
    rf"(?P<scheme>https?|ssh|git)://(?:[^@/?#\\\s]*@)?(?P<host>{_HOST})(?P<port>:[0-9]+)?"
    rf"(?P<path>(?:/{_PATH})?)(?:[?#][^@\\\s]*)?"
)
_FILE = re.compile(rf"file://(?:/{_PATH})")
_OF_SSH = re.compile(rf"(?:[^@:/?#\\\s]*@)?(?P<host>{_HOST}):(?P<path>(?!//){_PATH})")
_LOCAL = re.compile(rf"(?:/|\.\.?/|~){_PATH}")


def public_address(address: str) -> str | None:
    """An address of a remote without its user, password, query and fragment.

    None when it is not certain which part is which. A token that is a plain part of the path
    cannot be told from a name.
    """
    if (found := _WITH_SCHEME.fullmatch(address)) is not None:
        return f"{found['scheme']}://{found['host']}{found['port'] or ''}{found['path']}"
    if (found := _OF_SSH.fullmatch(address)) is not None:
        return f"{found['host']}:{found['path']}"
    if _FILE.fullmatch(address) or _LOCAL.fullmatch(address):
        return address
    return None


def parents_of(top: Path, commit: str) -> list[str]:
    """The parents that a commit itself names, also where a shallow clone hides them."""
    header, _, _ = git(top, "cat-file", "commit", commit).partition(b"\n\n")
    lines = header.decode(errors="replace").splitlines()
    return [line.removeprefix("parent ") for line in lines if line.startswith("parent ")]


def adds_only(top: Path, parent: str, commit: str, name: str) -> bool:
    """Whether commit has the files of parent as they are, and this regular file besides."""
    before, after = _entries(top, parent), _entries(top, commit)
    added = after.pop(name.encode(), b"")
    return added.startswith(b"100644 blob ") and before == after


def _entries(top: Path, commit: str) -> dict[bytes, bytes]:
    """The mode, kind and id of every entry of a commit, by its name."""
    listed = git(top, "ls-tree", "-r", "-z", "--full-tree", commit)
    entries = (entry.partition(b"\t") for entry in listed.split(b"\0") if entry)
    return {name: info for info, _, name in entries}


def parse_refs(listed: bytes) -> dict[str, str]:
    """The commit of each ref in the output of git ls-remote."""
    pairs = (line.split("\t") for line in listed.decode().splitlines())
    # An annotated tag is listed twice, and the second line names its commit.
    return {name.removesuffix("^{}"): commit for commit, name in pairs}


def remote_refs(top: Path, *patterns: str) -> dict[str, str]:
    """The commit of every ref on the remote that fits one of the patterns."""
    return parse_refs(git(top, "ls-remote", "origin", *patterns))


def fetch(top: Path, ref_name: str) -> None:
    """Bring the objects of a ref of the remote, which can then be read by their commit.

    No ref or tag is made or moved, not even the remote's branches that git keeps
    up to date by itself, and FETCH_HEAD stays as it was.
    """
    git(top, "fetch", "--no-tags", "--no-write-fetch-head", "--refmap=", "origin", ref_name)
