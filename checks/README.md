# Checks

`open-eval check-terms` reads the tracked files, and in CI each pull request's title and body, for terms that public files here must not contain ([METHOD.md, section 15](../METHOD.md)). It skips `writeup.md`, `reports/` and `preregistration/`, which are published records.

## The hash list

The list is `checks/forbidden-terms.sha256`. It holds hashes, so it names nothing itself:

- one sha256 per line, as 64 hexadecimal digits
- blank lines and lines that start with `#` are ignored

Never put a term in the list, a comment, an issue or a commit message.

**The list is not here yet.** Until the maintainer adds it, the check passes with a warning and proves nothing.

## What is hashed

A term is one to three words. Its hash is the sha256 of its words in lowercase, joined by single spaces, in UTF-8. Words are runs of letters and digits. Every other character separates words, including line breaks, hyphens, underscores and `|`, so `Zebra-Crossing` and a table row with `zebra` and `crossing` in neighbouring cells both match the term "zebra crossing". Marks such as `™`, `¹` and `①` also separate words, although a word that includes one, such as `CO₂`, still matches the term "CO2". Plurals and other forms are separate terms.

## Making the list

Keep the terms in a private file outside every checkout, one per line. In the command below, `~/private/terms.txt` and the folder `~/private` are examples: replace them with your own. Run it from the top of this repository:

```sh
uv run python -c 'import sys; from open_evaluation.terms import term_hash; print("\n".join(sorted({term_hash(line) for line in sys.stdin if line.strip()})))' < ~/private/terms.txt > ~/private/forbidden-terms.sha256 && mv ~/private/forbidden-terms.sha256 checks/forbidden-terms.sha256
```

The list is moved into place only when every term could be hashed. A term with more than three words stops the command.

Use this command rather than `sha256sum`, which would hash the line break and the capitals too.

The pull request that adds the list should also add `--require-list` to the `check-terms` line in `.github/workflows/ci.yml`, so that the check fails if the list ever goes missing.

Then confirm that the list is read:

```sh
uv run open-eval check-terms --repo . --require-list
```
