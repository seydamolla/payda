"""Pytest checks for PDF, teacher key, board JSON, and T04 batch rendering."""
from __future__ import annotations

import pytest

from tests.pdf_quality import run


@pytest.fixture(scope="module")
def pdf_report() -> dict:
    return run()


def test_all_artifacts_rendered_and_t04_batch_valid(pdf_report: dict) -> None:
    assert pdf_report["sources_total"] == 18
    assert pdf_report["pdfs_checked"] == 72
    assert pdf_report["boards_checked"] == 36
    assert pdf_report["t04_batch"]["eval_v2_pages"] == 24
    assert pdf_report["t04_batch"]["library_json_pages"] == 24
    assert pdf_report["t04_batch"]["order_verified"] is True


def test_pdf_core_checks_zero_failures(pdf_report: dict) -> None:
    assert pdf_report["failures_total"] == 0, f"Unexpected PDF/board failures: {pdf_report['failures']}"
    assert pdf_report["failures"] == []
