from datetime import date
from pathlib import Path
from zipfile import ZipFile
import re

from fastapi.testclient import TestClient

from app import app
from boekje.pipeline import apply_edits, row_from_dict, row_to_dict, split_row
from boekje.extract import ReportRow

FIXTURE = Path(__file__).parent / "fixtures" / "sample.csv"
client = TestClient(app)


def test_home_page_has_open_output_actions():
    response = client.get("/")
    assert response.status_code == 200
    html = response.text
    assert "Open spreadsheet" in html
    assert "Save this place" in html
    assert "Always tick Repay" in html
    assert 'class="col-place"' in html or ">Place</th>" in html
    assert "Download .xlsx" in html
    assert "Show in folder" in html
    assert "Wolf's boekje" in html
    assert "Looks &amp; name" in html or "Looks & name" in html
    assert "Money in" in html
    assert "Split this expense" in html
    assert "Highest first" in html


def test_inspect_fills_date_range():
    with FIXTURE.open("rb") as handle:
        response = client.post("/api/inspect", files={"file": ("sample.csv", handle, "text/csv")})
    assert response.status_code == 200
    data = response.json()
    assert data["start"] == "2026-03-15"
    assert data["end"] == "2026-05-01"
    assert data["outgoing"] >= 1
    assert data["incoming"] >= 1


def test_preview_hides_internal_and_ticks_groceries():
    with FIXTURE.open("rb") as handle:
        response = client.post(
            "/api/preview",
            files={"file": ("sample.csv", handle, "text/csv")},
            data={"start": "2026-04-01", "end": "2026-05-31", "skip_ai": "true"},
        )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["dropped_internal"] == 1
    assert data["count"] == len(data["rows"])
    assert not any("AUTOMATISCH SPAREN" in row["description"] for row in data["rows"])
    assert any(row["include"] and "DELHAIZE" in row["what"] for row in data["rows"])
    assert any(row["status"] == "cash" and not row["include"] for row in data["rows"])
    assert any("unknown, needs manual entry" in row["what"] for row in data["rows"])
    leftover = next(row for row in data["rows"] if "CHARGEPOINT" in row["what"])
    grocery = next(row for row in data["rows"] if "DELHAIZE ZEDELGEM" in row["what"])
    memo = next(row for row in data["rows"] if row["what"] == "Onderbroeken:)")
    assert leftover["needs_what"] is True
    assert grocery["needs_what"] is False
    assert memo["needs_what"] is False
    incoming = next(row for row in data["rows"] if row["incoming"])
    assert incoming["what"] == "April pocket money"
    assert incoming["include"] is False
    assert incoming["status"] == "incoming"
    assert incoming["needs_what"] is False
    assert incoming["needs_review"] is False
    assert data["incoming_count"] == 1
    assert data["incoming_total"] == 150.0
    assert data["repay_total"] == sum(row["amount"] for row in data["rows"] if row["include"])


def test_export_and_open_write_xlsx(monkeypatch, tmp_path):
    monkeypatch.setattr("app.REPORTS_DIR", tmp_path)

    with FIXTURE.open("rb") as handle:
        preview = client.post(
            "/api/preview",
            files={"file": ("sample.csv", handle, "text/csv")},
            data={"start": "2026-04-01", "end": "2026-05-31", "skip_ai": "true"},
        ).json()

    payload = {"start": preview["start"], "end": preview["end"], "rows": preview["rows"]}
    export = client.post("/api/export", json=payload)
    assert export.status_code == 200
    assert "spreadsheetml" in export.headers["content-type"]

    opened = {}
    monkeypatch.setattr("app._open_path", lambda path: opened.setdefault("path", path))
    response = client.post("/api/open", json=payload)
    assert response.status_code == 200
    info = response.json()
    assert info["ok"] is True
    assert Path(info["path"]).exists()
    assert opened["path"] == Path(info["path"])
    with ZipFile(info["path"]) as zf:
        workbook = zf.read("xl/workbook.xml").decode("utf-8")
        sheet_names = re.findall(r"<sheet name=\"([^\"]+)\"", workbook)
        assert sheet_names == ["To repay", "Transactions", "Repay summary"]
        summary = zf.read("xl/worksheets/sheet3.xml").decode("utf-8")
        expected = round(
            sum(row["amount"] for row in payload["rows"] if row["include"] and not row.get("incoming")),
            2,
        )
        assert str(expected) in summary
        blob = b"".join(zf.read(name) for name in zf.namelist()).decode("utf-8", errors="ignore")
        assert "April pocket money" not in blob


def test_export_keeps_split_parts(monkeypatch, tmp_path):
    monkeypatch.setattr("app.REPORTS_DIR", tmp_path)

    with FIXTURE.open("rb") as handle:
        preview = client.post(
            "/api/preview",
            files={"file": ("sample.csv", handle, "text/csv")},
            data={"start": "2026-04-01", "end": "2026-05-31", "skip_ai": "true"},
        ).json()

    grocery = next(row for row in preview["rows"] if "DELHAIZE ZEDELGEM" in row["what"])
    original = row_from_dict(grocery)
    first, second = split_row(
        original,
        first_what="Milk and bread",
        first_amount=5,
        first_include=True,
        second_what="Own chocolate",
        second_include=False,
    )
    rows = [
        row
        for row in preview["rows"]
        if not (
            row["date"] == grocery["date"]
            and row["what"] == grocery["what"]
            and row["amount"] == grocery["amount"]
        )
    ]
    rows.extend([row_to_dict(first), row_to_dict(second)])
    payload = {"start": preview["start"], "end": preview["end"], "rows": rows}
    export = client.post("/api/export", json=payload)
    assert export.status_code == 200
    opened = {}
    monkeypatch.setattr("app._open_path", lambda path: opened.setdefault("path", path))
    response = client.post("/api/open", json=payload)
    assert response.status_code == 200
    with ZipFile(response.json()["path"]) as zf:
        blob = b"".join(zf.read(name) for name in zf.namelist()).decode("utf-8", errors="ignore")
        assert "Milk and bread" in blob
        assert "Own chocolate" in blob


def test_row_roundtrip_preserves_include_and_what():
    original = ReportRow(
        date=date(2026, 4, 1),
        description="raw",
        what="Delhaize groceries",
        amount=9.04,
        include="Yes",
        kind="card",
        merchant="AD DELHAIZE",
    )
    payload = row_to_dict(original)
    payload["what"] = "Weekly shop"
    payload["include"] = False
    rebuilt = row_from_dict(payload)
    assert rebuilt.what == "Weekly shop"
    assert rebuilt.include == "No"
    assert apply_edits([payload])[0].amount == 9.04
    incoming_payload = row_to_dict(
        ReportRow(
            date=date(2026, 4, 2),
            description="OVERSCHRIJVING VAN MAMA",
            what="April pocket money",
            amount=150,
            include="No",
            kind="transfer",
            merchant="MAMA",
            incoming=True,
        )
    )
    assert incoming_payload["incoming"] is True
    assert row_from_dict(incoming_payload).incoming is True


def _preview():
    with FIXTURE.open("rb") as handle:
        response = client.post(
            "/api/preview",
            files={"file": ("sample.csv", handle, "text/csv")},
            data={"start": "2026-04-01", "end": "2026-05-31", "skip_ai": "true"},
        )
    assert response.status_code == 200, response.text
    return response.json()


def test_preview_reports_lookups_and_suggestion_fields():
    data = _preview()
    assert data["pending_lookups"] > 0
    row = data["rows"][0]
    for key in ("company", "confidence", "can_lookup", "suggested", "recurring", "category", "sent"):
        assert key in row


def test_lookup_without_key_is_a_clear_400(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    data = _preview()
    response = client.post("/api/lookup", json={"rows": data["rows"]})
    assert response.status_code == 400
    assert "API key" in response.json()["detail"]


def test_api_key_is_saved_locally_and_never_returned(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert client.post("/api/api-key", json={"key": "nope"}).status_code == 400
    response = client.post("/api/api-key", json={"key": "sk-ant-test-1234567890"})
    assert response.status_code == 200
    claude = response.json()["claude"]
    assert claude["has_key"] and claude["source"] == "app"
    assert "sk-ant-test" not in response.text
    status = client.get("/api/status").json()
    assert status["has_api_key"]
    client.post("/api/api-key", json={"key": ""})
    assert not client.get("/api/status").json()["has_api_key"]


def test_export_learns_choices_for_next_time(tmp_path):
    data = _preview()
    rows = data["rows"]
    gym = next(row for row in rows if row["merchant"] == "BASIC-FIT BELGIUM BVBA")
    gym["what"] = "Gym membership"
    gym["what_source"] = "typed"
    gym["include"] = True
    response = client.post("/api/export", json={"start": data["start"], "end": data["end"], "rows": rows})
    assert response.status_code == 200
    again = _preview()
    gym2 = next(row for row in again["rows"] if row["merchant"] == "BASIC-FIT BELGIUM BVBA")
    assert gym2["what"] == "Gym membership"
    assert gym2["include"] is True
    assert gym2["status"] in {"history", "recurring"}


def test_send_to_parents_needs_setup():
    data = _preview()
    response = client.post("/api/portal/send", json={"start": data["start"], "end": data["end"], "rows": data["rows"]})
    assert response.status_code == 400
    assert "Settings" in response.json()["detail"]
