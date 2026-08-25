from datetime import date
from pathlib import Path
from zipfile import ZipFile

from fastapi.testclient import TestClient

from app import app
from boekje.pipeline import apply_edits, row_from_dict, row_to_dict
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


def test_inspect_fills_date_range():
    with FIXTURE.open("rb") as handle:
        response = client.post("/api/inspect", files={"file": ("sample.csv", handle, "text/csv")})
    assert response.status_code == 200
    data = response.json()
    assert data["start"] == "2026-03-15"
    assert data["end"] == "2026-05-01"
    assert data["outgoing"] >= 1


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
        assert "SUMIF(Transactions!E:E" in zf.read("xl/worksheets/sheet2.xml").decode("utf-8")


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
