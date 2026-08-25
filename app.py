"""Local web UI for the KBC reimbursement workflow."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from boekje.enrich import MissingApiKeyError
from boekje.excel import write_report
from boekje.pipeline import apply_edits, inspect_csv, row_to_dict, run_pipeline

load_dotenv(ROOT / ".env")

WEB_DIR = ROOT / "web"
REPORTS_DIR = ROOT / "reports"
REPORTS_DIR.mkdir(exist_ok=True)

app = FastAPI(title="Boekje", docs_url=None, redoc_url=None)


class ExportPayload(BaseModel):
    start: date
    end: date
    rows: list[dict] = Field(default_factory=list)


def _parse_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"expected YYYY-MM-DD, got {value!r}") from exc


def _csv_bytes(upload: UploadFile) -> bytes:
    name = (upload.filename or "").lower()
    if name and not name.endswith(".csv"):
        raise HTTPException(status_code=400, detail="Please upload a KBC CSV export.")
    data = upload.file.read()
    if not data:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    return data


def _open_path(path: Path) -> None:
    if sys.platform == "darwin":
        subprocess.Popen(["open", str(path)], start_new_session=True)
    elif sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["xdg-open", str(path)], start_new_session=True)


def _report_path(start: date, end: date) -> Path:
    return REPORTS_DIR / f"boekje-{start.isoformat()}_{end.isoformat()}.xlsx"


def _write_payload(payload: ExportPayload) -> Path:
    path = _report_path(payload.start, payload.end)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_report(str(path), apply_edits(payload.rows), payload.start, payload.end)
    return path


@app.get("/api/status")
def status() -> dict:
    return {
        "has_api_key": bool(os.environ.get("ANTHROPIC_API_KEY", "").strip()),
    }


@app.post("/api/inspect")
async def inspect(file: UploadFile = File(...)) -> JSONResponse:
    try:
        transactions, date_min, date_max = inspect_csv(_csv_bytes(file))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    outgoing = [txn for txn in transactions if txn.amount < 0]
    return JSONResponse(
        {
            "filename": file.filename,
            "parsed": len(transactions),
            "outgoing": len(outgoing),
            "start": date_min.isoformat() if date_min else None,
            "end": date_max.isoformat() if date_max else None,
        }
    )


@app.post("/api/preview")
async def preview(
    file: UploadFile = File(...),
    start: str = Form(...),
    end: str = Form(...),
    skip_ai: str = Form("true"),
) -> JSONResponse:
    skip = skip_ai.strip().lower() in {"1", "true", "yes", "on"}
    try:
        result = run_pipeline(_csv_bytes(file), _parse_date(start), _parse_date(end), skip_ai=skip)
    except MissingApiKeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    rows = [row_to_dict(row) for row in result.rows]
    repay = sum(row["amount"] for row in rows if row["include"])
    return JSONResponse(
        {
            "filename": file.filename,
            "start": result.start.isoformat(),
            "end": result.end.isoformat(),
            "parsed": result.parsed,
            "kept": result.kept,
            "dropped_internal": result.dropped_internal,
            "count": len(rows),
            "selected": sum(1 for row in rows if row["include"]),
            "needs_review": sum(1 for row in rows if row["needs_review"]),
            "leftover_codes": result.leftover_codes,
            "repay_total": round(repay, 2),
            "skipped_ai": skip,
            "rows": rows,
        }
    )


@app.post("/api/export")
def export_xlsx(payload: ExportPayload) -> FileResponse:
    if not payload.rows:
        raise HTTPException(status_code=400, detail="There are no rows to export.")
    path = _write_payload(payload)
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=path.name,
    )


@app.post("/api/open")
def open_output(payload: ExportPayload) -> dict:
    if not payload.rows:
        raise HTTPException(status_code=400, detail="There are no rows to open.")
    path = _write_payload(payload)
    try:
        _open_path(path)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Could not open {path}: {exc}") from exc
    return {
        "ok": True,
        "path": str(path),
        "filename": path.name,
        "folder": str(path.parent),
    }


@app.post("/api/open-folder")
def open_folder(payload: ExportPayload) -> dict:
    path = _write_payload(payload) if payload.rows else REPORTS_DIR
    folder = path.parent if payload.rows else REPORTS_DIR
    try:
        _open_path(folder)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Could not open folder: {exc}") from exc
    return {"ok": True, "folder": str(folder)}


app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=5057, reload=False)
