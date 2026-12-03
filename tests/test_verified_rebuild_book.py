"""The public study rows and the genuine three-paper build are different test layers."""
import csv
import json
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "cases" / "verified_rebuilds"


def test_study_denominators_and_locked_editions():
    with (CASES / "study" / "ledger.csv").open(encoding="utf-8", newline="") as f:
        rows = {r["id"]: r for r in csv.DictReader(f)}
    assert len(rows) == len({r["sha256"] for r in rows.values()}) == 227
    assert len({r["venue"] for r in rows.values()}) == 9
    eligible = [r for r in rows.values() if r["layout_diag_available_on_both"] == "True"]
    assert (len(eligible), sum(r["full_layout_diag_unchanged"] == "True" for r in eligible)) == (134, 82)
    words = [r for r in rows.values() if r["anchor"] == "native-word"]
    assert len(words) == 138
    assert all(r["covered_word_clipaware"] == "True" and r["hidden_word_clipaware"] == "False" for r in words)
    assert sum(r["comparable_pair"] == "True" for r in rows.values()) == 66
    for edition in json.loads((CASES / "editions.json").read_text()).values():
        row = rows[edition["sample"]]
        assert (edition["sha256"], edition["url"], edition["page"]) == (row["sha256"], row["url"], int(row["page"]))


def test_no_partial_release_on_bad_source(tmp_path):
    pytest.importorskip("pymupdf")
    from cases.verified_rebuilds import review

    (tmp_path / "freeinit.pdf").write_bytes(b"not the locked source")
    with pytest.raises(ValueError, match="wrong source"):
        review.run(tmp_path, tmp_path / "book")
    assert not (tmp_path / "book").exists()
    (tmp_path / "book").mkdir()
    with pytest.raises(FileExistsError):
        review.run(tmp_path, tmp_path / "book")


@pytest.mark.skipif(not os.environ.get("FIGUREFLOW_VERIFIED_PDFS"), reason="requires the three locked paper PDFs")
def test_three_locked_case_rebuilds(tmp_path):
    pytest.importorskip("pymupdf")
    from cases.verified_rebuilds import review

    out = tmp_path / "proof"
    path = review.run(Path(os.environ["FIGUREFLOW_VERIFIED_PDFS"]), out)
    evidence = json.loads((out / "acceptance.json").read_text())
    assert path.is_file() and len(evidence) == 3
    for family in evidence.values():
        assert family["passed"]
        assert len(family["challenges"]["checks"]) == 5
        assert all(x["passed"] for x in family["challenges"]["checks"].values())
        assert all(m["mae_255"] == 0 for m in family["printed_page_240dpi"].values())
