from datetime import date
from pathlib import Path

from boekje.categories import apply_categories, forget_category, lookup, place_key, upsert_category
from boekje.extract import ReportRow
from boekje.pipeline import row_needs_what

FIXTURE = Path(__file__).parent / "fixtures" / "sample.csv"


def _row(**overrides) -> ReportRow:
    data = dict(
        date=date(2026, 4, 1),
        description="BETALING VIA BANCONTACT STIEP",
        what="STIEP BVBA BE9000 GENT",
        amount=29.61,
        include="No",
        kind="card",
        merchant="STIEP BVBA BE9000 GENT",
        what_source="place",
    )
    data.update(overrides)
    return ReportRow(**data)


def test_place_key_normalizes_spaces():
    assert place_key("  stiep   bvba ") == "STIEP BVBA"


def test_saved_category_overrides_place_what():
    upsert_category("STIEP BVBA BE9000 GENT", "Campus shop", include=True, category="Shop")
    rows = apply_categories([_row()])
    assert rows[0].what == "Campus shop"
    assert rows[0].include == "Yes"
    assert rows[0].what_source == "custom"
    assert rows[0].needs_ai is False


def test_saved_category_does_not_override_memo():
    upsert_category("JORDAN SMITH", "Regular gift", include=False)
    memo_row = _row(
        merchant="JORDAN SMITH",
        what="Onderbroeken:)",
        what_source="memo",
        kind="transfer",
    )
    rows = apply_categories([memo_row])
    assert rows[0].what == "Onderbroeken:)"
    assert rows[0].what_source == "memo"


def test_saved_category_does_not_apply_to_incoming():
    upsert_category("MAMA", "Family transfer", include=True, category="Family")
    incoming = _row(
        merchant="MAMA",
        what="MAMA",
        what_source="place",
        kind="transfer",
        incoming=True,
        include="No",
    )
    rows = apply_categories([incoming])
    assert rows[0].incoming is True
    assert rows[0].include == "No"
    assert rows[0].what == "MAMA"
    assert rows[0].what_source == "place"


def test_upsert_stores_category_separately_from_what():
    entry = upsert_category("BASIC-FIT BELGIUM BVBA", "Gym membership", include=True, category="Gym")
    saved = lookup("BASIC-FIT BELGIUM BVBA")
    assert entry["category"] == "Gym"
    assert entry["what"] == "Gym membership"
    assert saved["category"] == "Gym"
    assert saved["include"] is True


def test_upsert_falls_back_to_what_when_category_blank():
    entry = upsert_category("STIEP BVBA BE9000 GENT", "Campus shop", include=False, category="  ")
    assert entry["category"] == "Campus shop"


def test_forget_category():
    upsert_category("BASIC-FIT BELGIUM BVBA", "Gym", include=False)
    assert lookup("BASIC-FIT BELGIUM BVBA") is not None
    assert forget_category("BASIC-FIT BELGIUM BVBA") is True
    assert lookup("BASIC-FIT BELGIUM BVBA") is None


def test_needs_what_for_place_but_not_memo_or_groceries():
    assert row_needs_what(_row()) is True
    assert row_needs_what(_row(what="Onderbroeken:)", what_source="memo")) is False
    assert row_needs_what(
        _row(
            merchant="AD DELHAIZE ZEDELGEM BE8210 ZEDELGEM",
            what="AD DELHAIZE ZEDELGEM BE8210 ZEDELGEM",
            include="Yes",
        )
    ) is False


def test_preview_applies_saved_category():
    from fastapi.testclient import TestClient
    from app import app

    upsert_category("BASIC-FIT BELGIUM BVBA", "Gym membership", include=False, category="Gym")
    client = TestClient(app)
    with FIXTURE.open("rb") as handle:
        data = client.post(
            "/api/preview",
            files={"file": ("sample.csv", handle, "text/csv")},
            data={"start": "2026-04-01", "end": "2026-05-31", "skip_ai": "true"},
        ).json()
    gym = next(row for row in data["rows"] if "BASIC-FIT" in row["merchant"])
    assert gym["what"] == "Gym membership"
    assert gym["saved_category"] == "Gym"
    assert gym["remembered"] is True
    assert gym["needs_what"] is False
    assert gym["include"] is False


def test_save_category_api_stores_category():
    from fastapi.testclient import TestClient
    from app import app

    client = TestClient(app)
    response = client.post(
        "/api/categories",
        json={
            "merchant": "MOBILE VIKINGS NV",
            "category": "Phone",
            "what": "Mobile plan",
            "include": True,
        },
    )
    assert response.status_code == 200, response.text
    entry = response.json()["entry"]
    assert entry["category"] == "Phone"
    assert entry["what"] == "Mobile plan"
    assert entry["include"] is True
    assert lookup("MOBILE VIKINGS NV")["category"] == "Phone"
