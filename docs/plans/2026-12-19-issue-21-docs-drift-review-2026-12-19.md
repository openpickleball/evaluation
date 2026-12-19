# Plan: Docs drift review 2026-12-19 (issue #21)

Risk tier: Low. Three wording edits in Markdown, no code, no numbers changed.

Domain skills: `humanizer`: not applicable, because the exact text is fixed below. Django, API, React, Expo, email and design skills: not applicable, because no code or UI changes.

## Acceptance criteria

1. `writeup.md`, "Not pre-registered" bullet in the limitations section, no longer says the results are evidence for a later pre-registered test. It says they are evidence for the next evaluation, not a validation, and links `preregistration/README.md` and `METHOD.md`.
2. `reports/initial-2026-11/summary.md` and `reports/initial-2026-11/technical-report.md` each gain a note dated 2026-12-19 saying the pre-registered test was withdrawn on 2026-12-05 and will not be scored. Their original text is unchanged (owner decision, 2026-12-19). The technical report is not in the issue; the sweep for the same claim found it, and the owner approved adding it.
3. No text implies `METHOD.md` is final: it is a draft until its first cycle locks.
4. Every link added resolves from the file it is in.

## Files that change

- `writeup.md`: replace the last sentence of the bullet with: "Every result here is evidence for the next evaluation, not a validation. The pre-registered test planned after this evaluation was [withdrawn](preregistration/README.md) and will not be scored. The next evaluation will run under [`METHOD.md`](METHOD.md), which is a draft until its first cycle locks."
  The text gives no withdrawal date, because `writeup.md` line 5 and "Traceability" list every number that does not come from a report. (Revised in review; the first version gave the date and said "planned earlier".)
- `reports/initial-2026-11/summary.md`: after the paragraph "A pre-registered test on matches played after a locked plan ...", add the note as its own paragraph.
- `reports/initial-2026-11/technical-report.md`: after the **Status** paragraph, add the same note.

The note, for both reports:

> **Note added 2026-12-19:** the pre-registered test planned after this report was [withdrawn on 2026-12-05](../../preregistration/README.md) and will not be scored. The next evaluation will run on matches that players submit through OPEN, under [`METHOD.md`](../../METHOD.md), which is a draft until its first cycle locks.

## Order of work

1. Edit `writeup.md`.
2. Add the two notes.
3. Run the checks under Proof.

## Risks

- Rewriting a published report. The report diffs must contain added lines only.
- Not changed: `preregistration/` (kept as a record), `README.md` (already current), and the other "not pre-registered" status lines, which are still true.

## Proof

The repository has no test suite, linter or app. These checks stand in for the gate, run from the repository root:

```
git diff --check
git diff --numstat -- reports
grep -rnE 'later pre-registered|next, pre-registered' --include='*.md' writeup.md reports
test -f preregistration/README.md && test -f METHOD.md
```

- Criterion 1: the `grep` finds nothing in `writeup.md`. It still finds the original sentence in `technical-report.md`, which stays by design.
- Criterion 2: `--numstat` shows 0 deleted lines for both reports.
- Criteria 3 and 4: read the diff; resolve each added link relative to its file.

Measured on `origin/main` before the change: the `grep` finds `writeup.md:380` and `technical-report.md:3`.
