from datetime import date
from pathlib import Path

from boekje.extract import (
    CASH_WHAT,
    UNKNOWN_WHAT,
    extract_card_merchant,
    extract_schuldeiser,
    memo_kind,
    prepare_rows,
    row_from_transaction,
)
from boekje.parse import Transaction, filter_transactions, load_transactions

FIXTURE = Path(__file__).parent / "fixtures" / "sample.csv"


def _rows():
    return prepare_rows(
        filter_transactions(load_transactions(FIXTURE), date(2026, 4, 1), date(2026, 5, 31))
    )


def test_uur_met_card_merchant():
    desc = (
        "BETALING VIA DEBIT MASTERCARD        04-05 30-04-2026 OM 12.32 UUR "
        "CHARGEPOINT BE1047 BRUXELLES MET KBC-DEBETKAART 5127 88XX XXXX 0000"
    )
    assert extract_card_merchant(desc) == "CHARGEPOINT BE1047 BRUXELLES"


def test_apple_pay_merchant():
    desc = (
        "BETALING VIA MAESTRO                 07-04 02-04-2026 OM 12.07 UUR "
        "CCV*CAFETARIA CAMPUS A BE ZWIJNAARDE MET APPLE PAY 6703 42XX XXXX 0000"
    )
    assert extract_card_merchant(desc) == "CCV*CAFETARIA CAMPUS A BE ZWIJNAARDE"


def test_schuldeiser_extraction():
    desc = (
        "EUROPESE DOMICILIERING               17-04 SCHULDEISER     : "
        "BASIC-FIT BELGIUM BVBA REF. SCHULDEISER: NOA00000000-0120 "
        "MANDAATREFERTE  : A00000000 MEDEDELING      : 19-04-2026 / 16-05-2026"
    )
    assert extract_schuldeiser(desc) == "BASIC-FIT BELGIUM BVBA"


def test_memo_kinds():
    assert memo_kind("") == "empty"
    assert memo_kind("Onderbroeken:)") == "human"
    assert memo_kind("Uniqlo loft and souvenirs") == "human"
    assert memo_kind("Wero DR. EXAMPLE BV") == "human"
    assert memo_kind("No clue meer hvl het was") == "unknown"
    assert memo_kind("geen idee") == "unknown"
    assert memo_kind("M03135424MQUFRC8 332848521 pay") == "payment_ref"


def test_internal_transfers_are_dropped():
    rows = _rows()
    assert not any("AUTOMATISCH SPAREN" in r.description for r in rows)
    internals = [
        txn
        for txn in filter_transactions(load_transactions(FIXTURE), date(2026, 4, 1), date(2026, 5, 31))
        if txn.description.startswith("AUTOMATISCH SPAREN")
    ]
    assert len(internals) == 1
    assert row_from_transaction(internals[0]).is_internal_transfer


def test_cash_withdrawal_category():
    cash = next(r for r in _rows() if r.kind == "cash")
    assert cash.what == CASH_WHAT
    assert cash.include == "No"
    assert cash.needs_ai is False


def test_unknown_memo_is_not_sent_to_ai():
    unknown = next(r for r in _rows() if UNKNOWN_WHAT in r.what)
    assert "ALEX" in unknown.what
    assert unknown.needs_ai is False


def test_human_memo_used_as_what():
    rows = _rows()
    assert any(r.what == "Uniqlo loft and souvenirs" for r in rows)
    assert any(r.what == "Onderbroeken:)" for r in rows)
    assert any(r.what == "Wero DR. EXAMPLE BV" for r in rows)


def test_payment_ref_falls_back_to_counterparty():
    vikings = next(r for r in _rows() if r.merchant == "Mobile Vikings")
    assert vikings.what == "Mobile Vikings"
    assert vikings.needs_ai is False


def test_direct_debit_uses_schuldeiser_when_counterparty_empty():
    debit = next(r for r in _rows() if r.kind == "direct_debit")
    assert debit.what == "BASIC-FIT BELGIUM BVBA"
    assert debit.merchant == "BASIC-FIT BELGIUM BVBA"


def test_transfer_without_memo_uses_counterparty():
    jordan = next(r for r in _rows() if r.what == "JORDAN SMITH")
    assert jordan.needs_ai is False


def test_leftover_card_codes_need_ai_clear_brands_do_not():
    rows = _rows()
    chargepoint = next(r for r in rows if "CHARGEPOINT" in r.merchant)
    cafeteria = next(r for r in rows if r.merchant.startswith("CCV*"))
    stiep = next(r for r in rows if r.merchant.startswith("STIEP"))
    delhaize = next(r for r in rows if "DELHAIZE ZEDELGEM" in r.merchant)
    bol = next(r for r in rows if r.merchant.startswith("BOL.COM"))
    mcdonalds = next(r for r in rows if "MCDONALD" in r.merchant)
    assert chargepoint.needs_ai
    assert cafeteria.needs_ai
    assert stiep.needs_ai
    assert not delhaize.needs_ai
    assert not bol.needs_ai
    assert not mcdonalds.needs_ai
