# Plan: render each cycle report to PDF (issue #10)

Risk tier: Medium. The command writes a public file that can never change once it is on main, and it reads text that people can edit. It decides no result and changes no number. This plan was not separately approved. It was written in an autonomous run, and the limits come from the coordinating session.

Domain skills: test-driven development, invoke. All others (Django, UI, email, payments), not applicable: this is a Python command line package.

## What changed since the issue was written

- `report.md` comes from `report_text.py` (#9). A cycle with fewer than 20 scored matches has only that file, without tables or figures.
- `read_pdf`, `check_text`, `check_no_codes` and `known_codes` exist.
- `check-cycles` already accepts `report.pdf` in `cycles/NN/` and in `cycles/NN/deviation-K/`, and refuses a change once it is on main. Nothing there has to change.
- The words of `report.md` can still be edited on the score branch, and today no command checks an edit for codes.

## Acceptance criteria

1. `open-eval pdf --repo . --records DIR --cycle N` writes `cycles/NN/report.pdf`, and with `--deviation K` the one in `cycles/NN/deviation-K/`. `--records` is needed because the identifier check compares with the codes of the kept exports (METHOD.md, section 15).
2. The reader works from the block format of `report_text.py`: headings of three levels, paragraphs, `- ` lists, pipe tables, images on their own line, bold and code. Anything else fails with the number of its line. Escapes are undone.
3. No text of a report is read as Typst. The words reach a fixed layout file as JSON data.
4. The same report gives the same bytes: no date in the file, a constant timestamp, only the fonts of the pinned packages, no system font, no network, no file from the checkout.
5. The text of the PDF is exactly the text of `report.md` and its figures, in the same order. The command compares the two before it writes, so a lost, cut or added word is an error.
6. `report.md`, the figures and the PDF's text and properties each pass the wording check and the identifier check. The PDF is also read with the hyphens at line ends removed, as CI does.
7. All checks run in memory. A failed run writes nothing and leaves an existing `report.pdf` as it is. A good run replaces it in one step.
8. Nothing is cut off or overlaps: tables with many or long cells, hashes, tall figures, page breaks. A table that cannot fit at the smallest size is an error.
9. No other file of the report changes, and `check-cycles` and `check-terms` pass with the PDF committed.

## Files that change

- `src/open_evaluation/report_blocks.py` (new): reads `report.md` into blocks of words.
- `src/open_evaluation/report_layout.typ` (new): the layout. It reads `report.json` and holds no words of a report.
- `src/open_evaluation/report_pdf.py` (new): renders, compares, checks, writes, and registers the command.
- `src/open_evaluation/report_text.py`: only what the reader has to share, such as the pattern of other blocks.
- `src/open_evaluation/cli.py`: the command.
- `src/open_evaluation/terms.py`: the pages of a PDF one by one, and the reading without line-end hyphens, which the `pdf` command shares with `check-terms`.
- `cycles/README.md`: `report.pdf` in the table, the step after the score, and the sentence that says no command checks an edit for codes.
- `tests/test_report_blocks.py`, `tests/test_report_pdf.py` (new).

No new dependency. No change to `METHOD.md`, `check_cycles.py`, `score.json` or any test that is on main, but for one entry in `tests/test_cli.py` (below).

## Design

**Reader.** Blocks are split at blank lines, and each line keeps its number. A paragraph is one line, as `report_text.paragraph` writes it. A line with a character that is not printable is refused, which covers soft hyphens, zero-width characters and direction marks. Inside a line: a backslash before ASCII punctuation is that mark, a code span is literal, `**` switches bold. Refused: another unescaped `*`, a lone backtick or bold mark, a backslash before anything else, `<` that opens a tag, `~~`, `_` as emphasis, a link or an image inside a line, an entity such as `&amp;`. In a table cell `\|` becomes `|` first, as in GitHub's Markdown. Only `.svg` images are accepted, because text in a pixel image cannot be checked.

**Words.** A block holds words, and a word holds pieces of `text`, `bold`, `code` and `boxed`. A word of more than 24 characters is cut into boxed pieces of 8. Typst can break a line between two boxes and adds no character there, so a hash that is copied from the PDF is the hash.

**Layout.** US Letter, Libertinus Serif and DejaVu Sans Mono (both inside the typst package). DejaVu Sans, for the figures, comes from matplotlib's package, copied to a temporary folder. The layout measures each table: every column has room for its widest unbreakable piece, and the size goes down from 9pt to 6pt until the table fits. Header rows repeat. A figure is never taller than the page. Its alternative text is printed below it, because it has numbers that `report.md` has. Each page has its number.

**Compile.** `typst.compile_with_warnings` with files in memory, an empty temporary folder as root (else a figure could link a file of the checkout), `timestamp=0`, and the standard PDF/UA-1, which makes a character that no font has an error. Any warning is an error too.

**Comparison.** White space is removed on both sides. Each page loses its page number, and a repeated table header at its start. The rest, joined, must equal the text of the blocks, with the `<text>` elements of each figure before its caption. Marks can part a word in `report.md`, and the end of a line can part it in the PDF. So the plain words of the blocks and figures are checked too, before anything is drawn. The comparison then shows that the PDF has those words and nothing else.

**Codes.** `known_codes(store, cycle)`, the same set as for a note, because the words of `report.md` can still be edited. The hash list is the one of the checkout. CI checks the PDF again with the list of main.

## Order of work

1. Reader and its tests. 2. Layout, renderer, comparison and their tests. 3. Command, checks and writing. 4. The README. 5. An end-to-end test on a scored throwaway repository, then an example PDF of a simulated cycle with a candidate, looked at page by page.

## Changed while it was built

- `score` prints no line with the `pdf` command. `test_score_command.py` and `test_score_moments.py`, which are on main, take the last three printed lines as read, push and pull request. The README has the step.
- `test_cli.py`, which is on main, lists every command with its options and has no `pdf`. Its list gets `"pdf": {"--repo", "--records", "--cycle", "--deviation"}`. Brad approved this one entry on 2026-12-25. The test still fails for any other new command or option.
- The reader also refuses a single `~` and a bare `$`, which GitHub can read as marks, and a figure with a picture or foreign object inside, whose text cannot be checked.
- The command first finds the logged run that made the report, and reads its export. Without them it refuses, because `known_codes` leaves out what the records lack.
- The printed commit command takes `report.md` and `report.pdf` together. `<feImage>` in a figure is refused like `<image>`.
- A row of a table stays whole on one page, because a page break inside it mixes the lines of its cells in the text of the PDF. A row that does not fit below its header on one page is an error.
- The reader also refuses more than one space after the `-` of an item, a heading that skips a level, and a text without a word, such as the alternative text of `![ ](a.svg)`.

## Risks

- **Bytes depend on versions.** Another version of typst, or another DejaVu file in matplotlib, can change them. `uv.lock` fixes both. The branch of a report is built on main, so the README runs the command from the checkout that made the score and gives it a worktree of the branch. Then the lock's code and versions render a cycle. A test compares a fixed sample with a stored hash, and is skipped with its reason for any other typst version or font file. CI is a second computer, but both are x86-64 Linux. Other platforms are not proven.
- **pypdf's reading order can change.** Then the comparison fails and nothing is written. The version is locked too.
- **A character no font has, or right-to-left text, in a reason stops the PDF.** The words of `report.md` can be edited until the merge.

## Proof

| Criterion | Test |
| --- | --- |
| 1, 9 | A scored throwaway cycle and a deviation get their PDF. Other files keep their bytes. `check_cycles` and `scan_repo` find no problem |
| 2 | Every bad form fails with its line. All texts of `HOSTILE` in `test_report_text.py` come back as a reader sees them |
| 3 | The same texts, and Typst code such as `#read("...")`, are only text in the PDF |
| 4 | Two renders in processes with another folder, HOME, time zone and SOURCE_DATE_EPOCH, and the stored hash |
| 5 | Real reports: no candidate, candidate, deviation, fewer than 20 matches. A renderer that drops or changes a word is refused |
| 6, 7 | An invented term in the report, in a figure and only in the PDF, also broken at a hyphen, and a code. No file is left, and an old PDF stays |
| 8 | A long hash in a narrow cell, a table that cannot fit, a tall figure. The pages are looked at as images |

Measured before this plan, with a prototype on three rendered reports of `tests/report_data.py`: the comparison held for all 18402, 20349 and 18715 characters. A figure that links a picture reads it from the working folder unless the root is another folder. `h(0pt)` does not allow a line break, and boxes do. PDF/UA-1 refuses a character without a glyph.

## Known limits after the review

There was one review round, and then one verifier. The last fix, a forbidden term that is partly bold and is parted by the end of a line, came after the verifier. It has tests, and no new agent verified it.

- An address that somebody writes by hand with `\_` or `**` in it, and an emoji code such as `:smile:`, are taken as text. GitHub shows them in another way.
- A table whose rows repeat its own header is refused when it runs over a page.
- Text outside the visible area of a figure counts as shown. `score.json` fixes the hash of each figure.
- The PDF has to be made while the export of the score is still kept.
