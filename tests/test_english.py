"""KBC also exports in English (app language English), with CR line endings."""

from datetime import date
from pathlib import Path

from boekje.enrich import clean_description
from boekje.pipeline import run_pipeline

FIXTURE = Path(__file__).parent / "fixtures" / "english.csv"


def _result():
    return run_pipeline(FIXTURE.read_bytes(), date(2026, 12, 1), date(2026, 12, 31), skip_ai=True)


def test_english_export_is_read():
    result = _result()
    assert result.parsed == 7
    assert result.dropped_internal == 1  # AUTOMATIC SAVINGS
    by_amount = {round(r.amount, 2): r for r in result.rows}
    card = by_amount[8.2]
    assert card.kind == "card"
    assert card.merchant == "CAFETARIA CAMPUS ARDOY BE9052 ZWIJNAARDE"
    debit = by_amount[29.99]
    assert debit.kind == "direct_debit" and debit.merchant == "BASIC-FIT BELGIUM BVBA"
    assert by_amount[20.0].kind == "cash"
    assert by_amount[50.0].incoming


def test_own_message_becomes_the_description():
    rows = {round(r.amount, 2): r for r in _result().rows}
    assert rows[4.0].kind == "transfer"
    assert rows[12.5].what == "Pizza avond" and rows[12.5].what_source == "memo"


def test_card_number_is_stripped_in_english():
    text = "PAYMENT VIA BANCONTACT 01-12 AT 11.23 TIME SHOP BE9000 GENT WITH KBC DEBIT CARD 5127 88XX XXXX 0000 CARDHOLDER: X"
    assert "5127" not in clean_description(text)
    assert "CARDHOLDER" not in clean_description(text)
