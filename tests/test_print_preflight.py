"""Pytest gate for 300 DPI monochrome print preflight."""
from __future__ import annotations

from tests.print_preflight import run


def test_print_preflight_300dpi_grayscale(tmp_path) -> None:
    report = run(out_dir=tmp_path)
    assert report["pdfs_checked"] == 5
    assert report["total_pages"] >= 9
    assert report["failures_total"] == 0, [
        (r["file"], r["failures"]) for r in report["results"] if r["failures"]
    ]
    for r in report["results"]:
        assert set(r["used_fonts"]).issubset(set(r["embedded_fonts"]))
        assert "Helvetica" not in r["embedded_fonts"]
        for p in r["pages_info"]:
            assert p["border_min_px"] == 255
            assert 0.005 <= p["ink_coverage"] <= 0.25
            assert p["dark_pixels"] > 500
