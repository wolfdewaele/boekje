from datetime import date
from pathlib import Path
from zipfile import ZipFile
import re

import pytest

from boekje.enrich import MissingApiKeyError, enrich_rows, leftover_codes
from boekje.excel import write_report
from boekje.extract import prepare_rows
from boekje.parse import filter_transactions, load_transactions

FIXTURE = Path(__file__).parent / "fixtures" / "sample.csv"


def test_leftover_codes_are_unique_card_merchants():
    rows = prepare_rows(
        filter_transactions(load_transactions(FIXTURE), date(2026, 4, 1), date(2026, 5, 31))
    )
    codes = leftover_codes(rows)
    assert "CHARGEPOINT BE1047 BRUXELLES" in codes
    assert "CCV*CAFETARIA CAMPUS A BE ZWIJNAARDE" in codes
    assert "STIEP BVBA BE9000 GENT" in codes
    assert len(codes) == len(set(codes))
    assert not any("DELHAIZE" in code for code in codes)


def test_excel_has_to_repay_first_and_written_total(tmp_path):
    rows = prepare_rows(
        filter_transactions(load_transactions(FIXTURE), date(2026, 4, 1), date(2026, 5, 31))
    )
    out = tmp_path / "report.xlsx"
    write_report(str(out), rows, date(2026, 4, 1), date(2026, 5, 31))
    repay_rows = [row for row in rows if row.include == "Yes"]
    expected_total = round(sum(row.amount for row in repay_rows), 2)

    with ZipFile(out) as zf:
        names = zf.namelist()
        assert "xl/worksheets/sheet1.xml" in names
        assert "xl/worksheets/sheet2.xml" in names
        assert "xl/worksheets/sheet3.xml" in names
        workbook = zf.read("xl/workbook.xml").decode("utf-8")
        sheet_names = re.findall(r"<sheet name=\"([^\"]+)\"", workbook)
        assert sheet_names == ["To repay", "Transactions", "Repay summary"]
        blob = b"".join(zf.read(name) for name in zf.namelist()).decode("utf-8", errors="ignore")
        assert "Raw description" in blob
        assert "April pocket money" not in blob
        summary = zf.read("xl/worksheets/sheet3.xml").decode("utf-8")
        assert str(expected_total) in summary
        assert "SUMIF" not in summary
        transactions = zf.read("xl/worksheets/sheet2.xml").decode("utf-8")
        assert "Yes" in transactions or "Yes" in blob
        assert "No" in blob


def _april_rows():
    return prepare_rows(
        filter_transactions(load_transactions(FIXTURE), date(2026, 4, 1), date(2026, 5, 31))
    )


def test_enrich_requires_api_key_when_leftovers_exist(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(MissingApiKeyError):
        enrich_rows(_april_rows(), skip_ai=False)


def test_skip_ai_leaves_raw_codes():
    rows = enrich_rows(_april_rows(), skip_ai=True)
    chargepoint = next(r for r in rows if "CHARGEPOINT" in r.merchant)
    assert chargepoint.what == "CHARGEPOINT BE1047 BRUXELLES"
