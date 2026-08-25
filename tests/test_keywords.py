from datetime import date
from pathlib import Path

from boekje.extract import prepare_rows
from boekje.keywords import is_clear_brand, is_grocery_or_pharmacy
from boekje.parse import filter_transactions, load_transactions

FIXTURE = Path(__file__).parent / "fixtures" / "sample.csv"


def test_grocery_keywords():
    assert is_grocery_or_pharmacy("AD DELHAIZE ZEDELGEM BE8210 ZEDELGEM")
    assert is_grocery_or_pharmacy("ALDI 03 GENT")
    assert is_grocery_or_pharmacy("AH 3020 BE9000 GENT")
    assert is_grocery_or_pharmacy("APOTHEEK CENTRUM")
    assert not is_grocery_or_pharmacy("MCDONALD'S BE3550 HEUSDEN-ZOLDE")
    assert not is_grocery_or_pharmacy("FRITUUR TOLPOORT")
    assert not is_grocery_or_pharmacy("CHARGEPOINT BE1047 BRUXELLES")


def test_skip_ai_brands():
    assert is_clear_brand("BOL.COM NL3528 BJ UTRECHT")
    assert is_clear_brand("HEMA EV0407 GENT")
    assert is_clear_brand("CAFE DE PLOEG BE9000 GENT")
    assert is_clear_brand("BAKKERIJ AERNOUDT")
    assert not is_clear_brand("CHARGEPOINT BE1047 BRUXELLES")
    assert not is_clear_brand("CCV*CAFETARIA CAMPUS A BE ZWIJNAARDE")
    assert not is_clear_brand("STIEP BVBA BE9000 GENT")


def test_auto_tick_groceries_only():
    rows = prepare_rows(
        filter_transactions(load_transactions(FIXTURE), date(2026, 4, 1), date(2026, 5, 31))
    )
    yes = {r.merchant: r.include for r in rows if r.include == "Yes"}
    assert any("DELHAIZE" in merchant for merchant in yes)
    assert any("ALDI" in merchant for merchant in yes)
    assert any(merchant.startswith("AH ") for merchant in yes)
    no_tick = [r for r in rows if r.include == "No"]
    assert any("MCDONALD" in r.merchant for r in no_tick)
    assert any(r.kind == "cash" for r in no_tick)
    assert any("BASIC-FIT" in r.what for r in no_tick)
