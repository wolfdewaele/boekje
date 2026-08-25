from datetime import date
from pathlib import Path
from zipfile import ZipFile
import re

import pytest

from boekje.enrich import leftover_codes
from boekje.excel import write_report
from boekje.extract import CASH_WHAT, UNKNOWN_WHAT, prepare_rows
from boekje.parse import filter_transactions, load_transactions

REAL_EXPORT = Path(__file__).resolve().parents[1] / "export_BE42736041097954_20260824_1609.csv"


@pytest.mark.skipif(not REAL_EXPORT.exists(), reason="real KBC export is not in the workspace")
def test_real_export_row_counts_and_flags(tmp_path):
    all_rows = load_transactions(REAL_EXPORT)
    assert len(all_rows) == 29
    assert all(txn.amount < 0 for txn in all_rows)

    filtered = filter_transactions(all_rows, date(2026, 4, 1), date(2026, 5, 31))
    assert len(filtered) == 29
    internals = [txn for txn in filtered if txn.description.startswith("AUTOMATISCH SPAREN")]
    assert len(internals) == 2

    rows = prepare_rows(filtered)
    assert len(rows) == 27
    assert not any(r.is_internal_transfer for r in rows)

    cash = [r for r in rows if r.kind == "cash"]
    assert len(cash) == 1
    assert cash[0].what == CASH_WHAT
    assert cash[0].include == "No"

    unknown = [r for r in rows if UNKNOWN_WHAT in r.what]
    assert len(unknown) == 1
    assert unknown[0].needs_ai is False

    groceries = [r for r in rows if r.include == "Yes"]
    assert len(groceries) == 6
    assert all(
        any(token in r.merchant.upper() for token in ("DELHAIZE", "ALDI", "AH "))
        for r in groceries
    )

    codes = leftover_codes(rows)
    assert any("CHARGEPOINT" in code for code in codes)
    assert any(code.startswith("CCV*") for code in codes)

    out = tmp_path / "real_report.xlsx"
    write_report(str(out), rows, date(2026, 4, 1), date(2026, 5, 31))
    expected = round(sum(row.amount for row in rows if row.include == "Yes"), 2)
    with ZipFile(out) as zf:
        workbook = zf.read("xl/workbook.xml").decode("utf-8")
        sheet_names = re.findall(r"<sheet name=\"([^\"]+)\"", workbook)
        assert sheet_names == ["To repay", "Transactions", "Repay summary"]
        summary = zf.read("xl/worksheets/sheet3.xml").decode("utf-8")
        assert str(expected) in summary
