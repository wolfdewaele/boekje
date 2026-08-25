from datetime import date

import pytest

from boekje.extract import ReportRow
from boekje.pipeline import apply_edits, row_to_dict, split_row


def _row(**overrides) -> ReportRow:
    data = dict(
        date=date(2026, 4, 1),
        description="BETALING VIA BANCONTACT BOL.COM",
        what="BOL.COM NL3528 BJ UTRECHT",
        amount=47.94,
        include="No",
        kind="card",
        merchant="BOL.COM NL3528 BJ UTRECHT",
        what_source="place",
    )
    data.update(overrides)
    return ReportRow(**data)


def test_split_row_names_amounts_and_repay():
    first, second = split_row(
        _row(),
        first_what="School books",
        first_amount=30,
        first_include=True,
        second_what="Own comics",
        second_include=False,
    )
    assert first.what == "School books"
    assert second.what == "Own comics"
    assert first.amount == 30.0
    assert second.amount == 17.94
    assert first.include == "Yes"
    assert second.include == "No"
    assert first.what_source == "split"
    assert second.what_source == "split"
    assert first.date == second.date == date(2026, 4, 1)


def test_split_keeps_cents_exact():
    first, second = split_row(
        _row(amount=10),
        first_what="A",
        first_amount=3.33,
        first_include=True,
        second_what="B",
        second_include=False,
    )
    assert first.amount == 3.33
    assert second.amount == 6.67
    assert round(first.amount + second.amount, 2) == 10.0


def test_split_rejects_incoming_and_bad_amounts():
    incoming = _row(incoming=True, amount=150)
    with pytest.raises(ValueError, match="Money in"):
        split_row(
            incoming,
            first_what="A",
            first_amount=10,
            first_include=True,
            second_what="B",
            second_include=False,
        )
    with pytest.raises(ValueError, match="full amount"):
        split_row(
            _row(),
            first_what="A",
            first_amount=47.94,
            first_include=True,
            second_what="B",
            second_include=False,
        )
    with pytest.raises(ValueError, match="Name both"):
        split_row(
            _row(),
            first_what="A",
            first_amount=10,
            first_include=True,
            second_what="  ",
            second_include=False,
        )


def test_split_rows_roundtrip_and_export_status():
    first, second = split_row(
        _row(include="Yes"),
        first_what="Milk",
        first_amount=20,
        first_include=True,
        second_what="Chocolate",
        second_include=False,
    )
    payload = [row_to_dict(first), row_to_dict(second)]
    assert payload[0]["status"] == "split"
    assert payload[0]["needs_what"] is False
    rebuilt = apply_edits(payload)
    assert rebuilt[0].amount == 20.0
    assert rebuilt[1].amount == 27.94
    assert rebuilt[0].what == "Milk"
    assert rebuilt[1].include == "No"
