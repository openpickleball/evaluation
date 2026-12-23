# Plan: Start the evaluation package with CI, a wording check and input validation (issue #7)

Risk tier: High. The identifier check and the private-folder guard are what keep personal data out of a public repository, so they are treated as a security control. The change is also a new package with a CI workflow. Everything can be tested without real data.

Approval: this run is autonomous. The maintainer has not separately approved this plan.

Domain skills: `superpowers:test-driven-development`: invoke. Django, Celery, allauth, API, React, Expo, email, design, dataviz: not applicable, because this is a command-line Python package with no web, chart or interface work.

Where issue #7 and `METHOD.md` differ, `METHOD.md` wins:

- `matches.csv` has the 20 columns of section 2, not the issue's 13.
- The identifier check of section 15 replaces the issue's player-name check, because the input holds no names.

## Acceptance criteria

1. `uv sync --locked` installs package `open_evaluation` (under `src/`) and console script `open-eval`, with `openpickleball-engine==1.0.0` pinned exactly.
2. `LICENSE-CODE` holds the AGPL-3.0 text, `LICENSE` is unchanged, and every Python file carries `# SPDX-License-Identifier: AGPL-3.0-or-later`. A test enforces the lines. The README says which license covers what.
3. `ci.yml` runs `uv sync --locked`, `ruff check`, `ruff format --check`, `pytest`, and the wording check over the tracked files and the pull request's title and body. Actions are pinned by sha. It reruns when the title or body is edited.
4. `open-eval check-terms --repo DIR` compares the sha256 of every run of 1 to 3 consecutive word tokens with `checks/forbidden-terms.sha256`, across line breaks and table cells, and in PDF text. It skips exactly `writeup.md`, `reports/` and `preregistration/`. A hit exits 1 and prints the place, never the term or its hash.
5. A missing or empty hash list is stated plainly in the output, and the command can be told to fail on it. Library callers fail on it by default, so `lock` (#9) refuses without a list.
6. `matches.csv` is read and written exactly as section 2 defines it. Rows come back in the engine's order of play. Writing what was read from a canonical file gives the same bytes.
7. `open-eval validate --data DIR` prints counts and `data_version` (the first 12 hex digits of the sha256 of `matches.csv`). The first bad row stops it, exits 1, and is named by `match_id` with the reason. Nothing is returned from a file with a bad row.
8. `withheld.csv`, the second file of section 2, is read and validated when it is present.
9. A data folder that resolves inside the checkout is refused before anything in it is read. This covers symlinks, relative paths, a symlinked file in an outside folder, and other worktrees of the same repository.
10. A report text that contains any player, match, event, club or `S-` code from the input is refused before any file is written. Counts and scores never trigger it.
11. `uv run pytest`, `uv run ruff check` and `uv run open-eval check-terms --repo .` pass locally and in CI.

## Files that change

New:

- `pyproject.toml`, `uv.lock`, `.gitignore`, `LICENSE-CODE`
- `src/open_evaluation/__init__.py`, `cli.py`, `terms.py`, `codes.py`, `dataset.py`, `withheld.py`, `validate.py`, `paths.py`, `publish.py`, `output.py`
- `tests/` with one test file per module, a `conftest.py`, and `test_licenses.py`
- `checks/README.md`
- `.github/workflows/ci.yml`

Edited: `README.md` (the "Layout" rows, one sentence of "What is not here", and "License"). The full rewrite of the README belongs to #11.

Not touched: `LICENSE`, `METHOD.md`, `writeup.md`, `reports/`, `preregistration/`, the existing workflows.

## Order of work

### 1. Skeleton, licenses, CI

- `pyproject.toml`: hatchling, `requires-python = ">=3.12"`, `license = "AGPL-3.0-or-later"`, `license-files = ["LICENSE-CODE"]`, version 0.1.0 read from `__init__.py`. Runtime dependencies: `openpickleball-engine==1.0.0`, `matplotlib`, `typst`, `pypdf`. Dev group: `pytest`, `ruff`. The issue lists `pypdf` as a dev dependency, but `check-terms` reads PDF text when it runs, so it has to be a runtime one.
- Ruff: line length 100, `py312`, rules `E F W I B UP` as in the engine repository.
- `cli.py`: `main(argv: list[str] | None = None) -> int` with argparse. Each module with a command has `register(commands)`, so later issues add commands the same way. Exit codes: 0 fine, 1 the check found a problem, 2 the command could not be run as asked. `--version` prints the package version. Expected errors print one line on stderr, never a traceback.
- `LICENSE-CODE`: the text of the engine repository's `LICENSE`, byte for byte.
- `.gitignore`: `.venv/`, caches, `dist/`, `/standin/`, and `matches.csv` and `withheld.csv` anywhere, as a second net behind the folder guard.
- `ci.yml`: `pull_request` with types `opened, edited, synchronize, reopened`, and `push` to main. `permissions: contents: read`. Three parallel jobs (`lint`, `test`, `wording`), each with a timeout, `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1` with `persist-credentials: false`, `astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951 # v10.4.2` with Python 3.12, and `uv sync --locked`. The title and body reach the wording check as environment variables, never by interpolation into a shell line, because anyone who opens a pull request controls them.

### 2. Wording check: `terms.py`, `checks/README.md`

- Tokens: normalise the text with NFKC (so a ligature in a PDF reads as letters), drop format characters (category `Cf`: soft hyphens, zero-width characters), lowercase, and take runs of letters and digits, `[^\W_]+`. Every other character separates tokens, line breaks, `|`, hyphens and underscores included.
- Two readings: a mark such as `™`, `¹` or `①` becomes a letter or digit under NFKC and would join the word it touches. So every text is read once as above, and once with each character of category `No` or `So`, or that decomposes to a superscript or subscript, replaced by a space first. A hit in either counts, for terms and for codes. `term_hash` uses the first reading only, so a list keeps its hashes.
- `term_hash(term: str) -> str`: the same tokens joined by single spaces, hashed as UTF-8. Raises `ValueError` for zero tokens or more than three, without repeating the term.
- `load_hashes(path) -> frozenset[str]`: one 64-digit hex hash per line; blank lines and `#` comments allowed. A malformed line raises an error that gives its line number and not its content, since the likeliest mistake is pasting a plain term. A missing file, or one with no hashes, raises `MissingHashListError`.
- `find_forbidden(text, hashes) -> list[int]`: the 1-based line on which each match starts.
- `check_text(text, where, hashes)`: raises `ForbiddenTermError` with the place and lines only.
- `scan_repo(root, hashes)`: lists tracked files with `git ls-files -s -z` from the top of the checkout, whatever folder it was given, and reads them from the working tree. It checks each file's path as well as its text. A symlink's own target text is read, never the file it points to. Submodule entries are skipped. A PDF (by suffix or `%PDF-` magic) is read with pypdf, both as extracted and with line-end hyphens joined; a PDF that cannot be read is a failure, not a skip. Anything pypdf raises, or logs at WARNING or above, means that it could not be read, because pypdf only logs a page it cannot decompress. So does a property value that it cannot decode. The PDF's properties (title, author and so on) are checked too. A file that starts with `%PDF-` under another name is also checked as text when it has no NUL byte. The raw bytes of a `.pdf` file are not checked, since a short term could match compressed data by chance. UTF-16 and UTF-32 with a byte order mark are decoded. Other files with a NUL byte are binary and are listed as not checked. Anything else is decoded as UTF-8 with replacement. A tracked file missing from the working tree is listed as not checked.
- Exempt: `writeup.md`, `reports/`, `preregistration/`, matched from the top of the repository only, so `cycles/01/reports/x.md` is checked.
- `open-eval check-terms --repo DIR [--hashes FILE] [--text-env NAME ...] [--require-list]`. The default list is `checks/forbidden-terms.sha256` under the checkout. `--text-env` checks the text in a named environment variable, and a name that is not set is an error. With no list, the command prints that nothing was checked against any term, as a `::warning::` annotation in GitHub Actions, and exits 0, or exits 2 with `--require-list`. A malformed list always exits 2.
- `checks/README.md`: what the list is, its format, the token rule, the one-line command that turns a private file of terms into the list, and that the same pull request should add `--require-list` to `ci.yml`. No list is committed here, not even an empty one, since cycle 1 waits for a real one. No example uses a real term.

### 3. Codes and input: `codes.py`, `dataset.py`, `withheld.py`, `validate.py`

- `codes.py`: whether a text is a player, match, event, club or submitter code. Public codes are `P`, `E`, `C` with 8 characters and `M` with 12, from the Crockford base32 alphabet in uppercase, in groups of four joined by hyphens. A submitter code is `S-` and at least 8 letters or digits, with `-` and `_` allowed. The check character is not verified: `METHOD.md` does not define how it is computed.
  Section 2's table allows any non-empty `match_id`, and its text says every code has this form. The form is required, because section 15's check relies on no code being a bare number.
- `dataset.py`: `COLUMNS` (the 20, in the order of section 2), `SubmittedVia`, `MatchRecord` (the engine's `Match` plus `event`, `club`, `submitted_via`, `submitter`, `submitter_team`), `InputError(match_id, reason, line)`, `parse_matches(data: bytes) -> list[MatchRecord]`, `read_matches(path)`, `write_matches(path, records)`.
- The header must be the 20 columns in order. Cells are taken exactly, with no trimming. Numbers are plain ASCII digits without a leading zero. `played_on` is `YYYY-MM-DD`. `played_at` is a date and time with a UTC offset (`Z` accepted) or empty, with hours up to 23 whatever the Python version accepts. `points_to`, `win_by`, `cap` and `best_of` take only the values in the table. The engine's own `Match.validate` then checks teams, scores and confirmations, and its reason is passed on.
- Submitter rules, from the table: an `app` has an `S-` code and no team; a `user` has a player code or an `S-` code; `submitter_team` is the side the submitter played on, and empty when they did not play.
- Rows are checked in file order, so "first bad row" means the first in the file. Results are sorted with the engine's `ledger_order`. A repeated `match_id` is a bad row. A row whose `match_id` is itself missing or malformed is named by line number. Text that is not UTF-8, broken quoting and a wrong header are errors for the file. Reasons name the column and what is allowed, and do not repeat the cell.
- A file with a header and no rows is valid and has zero matches.
- `write_matches` writes canonical bytes: order of play, `\n` line ends, `confirmed_by` sorted, `played_at` as `isoformat()`. It parses the bytes before writing them, so a file that could not be read back is never written.
- `withheld.py`: the four columns and eight states of section 2. `match_id` is unique and not in `matches.csv`, every row of a chain has the same state, and each `chain_id` is the `match_id` of a row in the file that starts its chain (its own `chain_id` is itself), since section 2 defines `chain_id` as the first match of the chain. The starts are collected in a first pass, so this too is checked in file order. When the file cannot be read to its end, its fault is reported and no row is blamed for a start that may come after it.
- `validate.py`: `validate(data_dir) -> InputSummary` and the command. The version and the rows come from one read of the file, so they always describe the same bytes. It prints the number of matches, players, first and last date, matches by rating format and by match type, withheld matches and chains (or that there is no `withheld.csv`), and the data version. It prints no codes.

### 4. Privacy guards: `paths.py`, `publish.py`

- `paths.py`: `private_path(path) -> Path` resolves symlinks and raises `PrivatePathError` when the result is a checkout root or inside one. The roots are every worktree (`git worktree list --porcelain -z`) of the repositories that hold the current folder and the installed package. Variables such as `GIT_DIR` are removed from git's environment. If a checkout is found and git cannot list its worktrees, the path is refused. A path is also refused when it or any parent holds a `.git` entry, a broken symlink included. This covers other clones, and it is stricter than `METHOD.md`, which only keeps the data out of this repository: any checkout can commit the data by mistake. `validate` calls it on the folder and on each file.
- `publish.py`: `input_codes(records, withheld) -> frozenset[str]`: every code in both files, from every column that holds one. `find_codes(text, codes)` compares token runs, using the tokens of the wording check, so a code is found in any case, across a line break or table cell, with any kind of hyphen, and also written without hyphens. A bare number can never match, because every code starts with its type letter.
- `check_no_codes(text, codes, where)` raises `IdentifierError`, which gives the place and a count, never a code.
- `write_public_texts(out, texts: Mapping[str, str], *, codes, hashes)`: runs both checks on every text and file name, then writes. A name whose resolved path is not strictly inside the resolved folder is refused, whether by `..`, an absolute path or a symlink. If any text or name fails a check, nothing is written; a disk error while writing, such as a name that is already a folder, can leave earlier files. Later issues write every report through it.

### 5. README

- Layout rows for `src/open_evaluation/`, `tests/` and `checks/`. "License": files with an AGPL SPDX line are AGPL-3.0-or-later under `LICENSE-CODE`; everything else is CC BY 4.0 under `LICENSE`. "What is not here": say that the code is being ported into `src/open_evaluation/`.

## Risks

- **The guard misses a path into the checkout.** Riskiest step. The tests use real symlinks, a real second worktree and a relative path.
- **The wording check passes because it has no list.** Hence the warning, `--require-list`, and the library default. Until the maintainer supplies the list, a green wording job proves nothing, and the pull request says so. Nobody can say yet whether the existing files pass the real list.
- **The maintainer hashes terms with a different token rule.** `checks/README.md` gives the rule and a command that uses the package itself.
- **The backend's export differs from the strict form.** `METHOD.md` is the contract, and validation stops loudly.

Not done here: predictions, metrics, stand-in data and `release.json` (#8), `count`, `lock` and `score` (#9), PDF output (#10). `METHOD.md` gives the per-window chain counts no file format, so they are left to #9. The row in LICENSING.md is a separate pull request in `openpickleball/.github`.

## Proof

All test data is synthetic, with invented codes and made-up terms such as "zebra crossing".

| Criterion | Test |
| --- | --- |
| 1, 2 | `test_cli.py`, `test_licenses.py`; `uv sync --locked`; `uv build` holds `LICENSE-CODE` |
| 3 | the pull request's own CI run |
| 4, 5 | `test_terms.py`: line break, table cell, no partial word, PDF, unreadable PDF, exempt paths at the top only, symlink, subfolder, missing, empty and malformed list, no term or hash in the output |
| 6, 7 | `test_dataset.py`, `test_validate.py`: byte-identical round trip, order of play, one bad value per column, first of two bad rows, repeated id |
| 8 | `test_withheld.py` |
| 9 | `test_paths.py` |
| 10 | `test_publish.py`: each kind of code, each variant, numbers and scores pass, nothing written on failure |
| 11 | the gate |

No planned test compares behaviour with `origin/main`, which has no code (`git ls-files '*.py'` prints nothing).

Gate, from the top of the checkout: `uv sync --locked`, `uv run ruff check`, `uv run ruff format --check`, `uv run pytest`, `uv run open-eval check-terms --repo .`.

Live drive, with synthetic files in a folder outside the checkout: `validate` on a good export, on one with a bad row, and on a folder inside the checkout and a symlink into it; `check-terms` on a throwaway repository with a planted made-up term in a Markdown table and in a PDF, with a clean tree, and with no list, a malformed list, and `--require-list`; `--text-env` with text that starts with `--`.

### Red proof: a path can give GitHub a workflow command

Found in the live drive. From the second hit on, `check-terms` started a line of output with the file's path, and GitHub Actions obeys a line that starts with `::`.

`uv run pytest -q tests/test_terms.py`, at `f8974fc` plus the setup correction below:

```text
        lines = "".join(capsys.readouterr()).splitlines()
        assert len(lines) == 3
>       assert not any(line.startswith("::") for line in lines)
E       assert not True

tests/test_terms.py:394: AssertionError
FAILED tests/test_terms.py::test_a_path_cannot_give_github_a_workflow_command
1 failed, 65 passed in 1.18s
```

It is proved there and not at the merge base, because the merge base has no package: a failure there would only be an import error.

Setup correction to a frozen test: as first committed in `f8974fc`, the test failed in its setup, because `git add` reads a leading `:` as pathspec syntax. The `add` fixture now passes `--literal-pathspecs`. No assertion changed. The maintainer approved a setup-only correction on 2026-12-23, in answer to a question on issue #7.

The same cause was then looked for in all output, with `tests/test_output.py`. The runner's source (`ActionCommand.cs`) shows a second form: `##[` is obeyed anywhere in a line, so a prefix does not stop it. `uv run pytest -q tests/test_output.py` before the fix: 39 failed, 72 passed, every failure at an assertion.

- A line break in a path or name started a line with `::` in the warning that there is no hash list (stdout) and in argparse's errors for unknown arguments (stderr).
- `##[error]x` in a path, name or argument was printed as it was by every message that shows one.

One change removes the cause: `output.py` replaces every unprintable character and `##[` with `?`, and all messages are printed through it, argparse's errors included.

### Red proof: findings of the review

`uv run pytest -q` with the new tests and before the fixes: 46 failed, 429 passed.

- Marks (`™`, `¹`, `①`, `½`) that touch a word or a code: nothing found.
- A PDF page with a damaged stream: exit 0. The filter name `/Fl`: a traceback (`DeprecationError`). Document properties, and the text of a file that only starts like a PDF: not checked.
- `played_at` at hour 24: accepted on Python 3.14.
- `withheld.csv`: a later bad row was named before a chain without a start.
- `write_public_texts`: names that lead out of the folder were written there, or failed after the first file was written.
- `private_path`: a folder in another checkout was accepted.

A second review found two more. `uv run pytest -q` before the fixes: 4 failed, 475 passed.

- A title that pypdf cannot decode, such as raw UTF-8 with an `í`, was read as UTF-16, so its term was missed and the file counted as checked.
- A NUL in a path or a file name raised a plain `ValueError`.

A third review found that this covers only some titles in raw UTF-8. pypdf reads others, such as one with a curly quote beside the term, as wrong characters without a complaint, so the term is missed. This is accepted as a known limit and not fixed: such a title breaks the PDF standard, typst writes titles correctly, and section 15 asks for the text of a PDF, which is checked. The check of the properties is an addition to it.
