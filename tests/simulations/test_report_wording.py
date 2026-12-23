# SPDX-License-Identifier: AGPL-3.0-or-later
"""The wording check of METHOD.md section 15, on texts that the command writes unchecked."""

from pathlib import Path

import pytest
from small import small_results

from open_evaluation.simulations.report import CSV_NAMES, REPORT_NAME, csv_files, markdown
from open_evaluation.terms import HASH_LIST, ForbiddenTermError, check_text, load_hashes, term_hash

ROOT = Path(__file__).parents[2]


def test_the_report_holds_no_forbidden_term() -> None:
    hashes = load_hashes(ROOT / HASH_LIST)
    results = small_results()
    texts = {REPORT_NAME: markdown(results), **csv_files(results)}
    assert texts.keys() == {REPORT_NAME, *CSV_NAMES}
    for name, text in texts.items():
        check_text(text, name, hashes)


def test_the_check_reads_the_words_of_the_report() -> None:
    with pytest.raises(ForbiddenTermError):
        check_text(markdown(small_results()), REPORT_NAME, {term_hash("closed groups")})
