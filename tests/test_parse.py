from datetime import date
from pathlib import Path

from boekje.parse import filter_transactions, load_transactions

FIXTURE = Path(__file__).parent / "fixtures" / "sample.csv"
REAL_EXPORT = Path(__file__).resolve().parents[1] / "export_BE42736041097954_20260824_1609.csv"


def test_load_fixture_parses_decimal_comma_and_dates():
    rows = load_transactions(FIXTURE)
    chargepoint = next(r for r in rows if "CHARGEPOINT" in r.description)
    assert chargepoint.date == date(2026, 4, 30)
    assert chargepoint.amount == -22.03
    assert chargepoint.counterparty == ""
    assert chargepoint.memo == ""


def test_strips_padded_counterparty_and_memo():
    rows = load_transactions(FIXTURE)
    family = next(r for r in rows if r.counterparty == "FAMILY")
    assert family.memo == "Uniqlo loft and souvenirs"


def test_filters_amount_sign_and_inclusive_dates():
    rows = filter_transactions(
        load_transactions(FIXTURE),
        date(2026, 4, 1),
        date(2026, 4, 30),
    )
    assert any(r.amount < 0 for r in rows)
    assert any(r.amount > 0 for r in rows)
    assert all(date(2026, 4, 1) <= r.date <= date(2026, 4, 30) for r in rows)
    assert not any(r.date.month == 3 for r in rows)
    assert not any(r.date.month == 5 for r in rows)
    incoming = next(r for r in rows if r.amount > 0)
    assert incoming.counterparty == "MAMA"
    assert incoming.amount == 150.0


def test_date_filter_uses_parsed_dates_not_string_order():
    rows = filter_transactions(
        load_transactions(FIXTURE),
        date(2026, 5, 1),
        date(2026, 5, 1),
    )
    dates = {r.date for r in rows}
    assert dates == {date(2026, 5, 1)}


def test_cr_only_line_endings(tmp_path):
    text = FIXTURE.read_text(encoding="utf-8")
    cr_file = tmp_path / "cr.csv"
    cr_file.write_bytes(text.replace("\n", "\r").encode("cp1252"))
    lf_rows = load_transactions(FIXTURE)
    cr_rows = load_transactions(cr_file)
    assert len(cr_rows) == len(lf_rows)
    assert cr_rows[0].amount == lf_rows[0].amount
    assert cr_rows[0].date == lf_rows[0].date
