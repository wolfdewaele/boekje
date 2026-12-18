"""Local web UI for the KBC reimbursement workflow."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.background import BackgroundTask
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from boekje.apikey import key_status, save_api_key
from boekje.categories import forget_category, load_categories, upsert_category
from boekje.enrich import MissingApiKeyError, lookup_rows, pending_lookups, provider
from boekje.excel import write_report
from boekje import cloud, history, share
from boekje.parse import is_savings
from boekje.pipeline import apply_edits, inspect_csv, row_from_dict, row_to_dict, run_pipeline
from boekje.device import settings_path
from boekje.settings import PRESETS, load_settings, save_settings

load_dotenv(ROOT / ".env")

WEB_DIR = ROOT / "web"
PARENT_DIR = ROOT / "docs"
HOSTED = cloud.enabled()
# On the website the disk is read-only except the temp folder; files are only handed out as downloads.
REPORTS_DIR = Path(tempfile.gettempdir()) / "boekje-reports" if HOSTED else ROOT / "reports"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Boekje", docs_url=None, redoc_url=None)

# Routes that make no sense on a shared website (they act on this computer).
LOCAL_ONLY = {"/api/api-key", "/api/open", "/api/open-folder", "/api/portal/sign-in", "/api/portal/sign-out"}
PUBLIC = {"/api/config"}


@app.middleware("http")
async def family_sign_in(request: Request, call_next):
    """On the website: every /api call needs a family sign-in and runs on that person's own data."""
    path = request.url.path
    if not HOSTED or not path.startswith("/api/") or path in PUBLIC:
        return await call_next(request)
    if path in LOCAL_ONLY or (path == "/api/portal" and request.method == "POST"):
        return JSONResponse({"detail": "Not available on the website."}, status_code=404)
    header = request.headers.get("authorization", "")
    token = header[7:].strip() if header.lower().startswith("bearer ") else ""
    try:
        user = await run_in_threadpool(cloud.verify, token)
        await run_in_threadpool(cloud.load_space, user)
    except cloud.CloudError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=exc.status)
    ctx = cloud.activate(user)
    try:
        response = await call_next(request)
    except Exception:
        cloud.deactivate(ctx)
        cloud.save_space(user, save=False)
        raise
    cloud.deactivate(ctx)
    try:
        await run_in_threadpool(cloud.save_space, user, response.status_code < 400)
    except cloud.CloudError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=exc.status)
    return response


class ExportPayload(BaseModel):
    start: date
    end: date
    rows: list[dict] = Field(default_factory=list)


class LookupPayload(BaseModel):
    rows: list[dict] = Field(default_factory=list)
    indices: list[int] | None = None
    force: bool = False


class PortalPayload(BaseModel):
    url: str = ""
    anon_key: str = ""
    page_url: str = ""


class SignInPayload(BaseModel):
    email: str = ""
    password: str = ""


class SendPayload(BaseModel):
    start: date
    end: date
    rows: list[dict] = Field(default_factory=list)
    note: str = ""


class WithdrawPayload(BaseModel):
    id: str


class ApiKeyPayload(BaseModel):
    key: str = ""


class SettingsPayload(BaseModel):
    name: str | None = None
    colors: dict | None = None


class CategoryPayload(BaseModel):
    merchant: str
    what: str = ""
    include: bool = False
    category: str = ""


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


def _report_path(start: date, end: date, attempt: int = 0) -> Path:
    suffix = f" ({attempt + 1})" if attempt else ""
    return REPORTS_DIR / f"boekje-{start.isoformat()}_{end.isoformat()}{suffix}.xlsx"


def _write_payload(payload: ExportPayload) -> Path:
    if payload.start > payload.end:
        raise HTTPException(status_code=400, detail="The start date is after the end date.")
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    rows = apply_edits(payload.rows)
    # Finishing a report teaches Boekje your What/Repay choices for next time.
    history.learn(rows)
    # If last time's file is still open in Excel (locked on Windows), write a numbered copy.
    for attempt in range(20):
        path = _report_path(payload.start, payload.end, attempt)
        try:
            write_report(str(path), rows, payload.start, payload.end)
            return path
        except PermissionError:
            continue
    raise HTTPException(status_code=500, detail="Could not save the spreadsheet. Close it in Excel and try again.")


def _rows_to_dicts(rows) -> list[dict]:
    store = load_categories()
    sent = share.load_sent()
    out = []
    for row in rows:
        item = row_to_dict(row, store)
        info = sent.get(share.txn_key(row)) if not row.incoming else None
        item["sent"] = info or None
        if info:
            # Already asked for: never ask twice.
            item["include"] = False
            item["needs_review"] = False
            item["suggested"] = False
        out.append(item)
    return out


def _claude_info() -> dict:
    who = provider()
    return {**key_status(), "model": who["model"], "provider": who["name"], "web_search": who["web_search"]}


@app.get("/api/config")
def site_config() -> dict:
    """Public: tells the page whether to ask for a family sign-in."""
    cfg = cloud.config() if HOSTED else {"url": "", "anon_key": ""}
    return {"hosted": HOSTED, "supabase_url": cfg["url"], "supabase_anon_key": cfg["anon_key"]}


@app.get("/mama/config.js")
def parent_page_config() -> Response:
    """The parent page's settings come from the server on the website, from docs/config.js otherwise."""
    if not HOSTED:
        return FileResponse(PARENT_DIR / "config.js", media_type="text/javascript")
    import json

    cfg = cloud.config()
    body = {
        "supabaseUrl": cfg["url"],
        "supabaseAnonKey": cfg["anon_key"],
        "childName": "",
        "payTo": {"name": "", "iban": ""},
        "language": os.environ.get("BOEKJE_PARENT_LANGUAGE", "nl"),
        "appUrl": "/",
    }
    return Response(f"window.BOEKJE_PORTAL = {json.dumps(body)};\n", media_type="text/javascript")


@app.get("/api/status")
def status() -> dict:
    settings = load_settings()
    user = cloud.current()
    if user and not settings_path().exists() and user.name:
        settings = save_settings({"name": user.name})
    claude = _claude_info()
    return {
        "hosted": HOSTED,
        "user": {"email": user.email, "name": user.name, "role": user.role} if user else None,
        "has_api_key": claude["has_key"],
        "claude": claude,
        "portal": share.status(),
        "history": history.stats(),
        "settings": settings,
        "presets": PRESETS,
    }


@app.post("/api/api-key")
def update_api_key(payload: ApiKeyPayload) -> dict:
    try:
        save_api_key(payload.key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "claude": _claude_info()}


@app.get("/api/settings")
def get_settings() -> dict:
    return {"settings": load_settings(), "presets": PRESETS}


@app.post("/api/settings")
def update_settings(payload: SettingsPayload) -> dict:
    body: dict = {}
    if payload.name is not None:
        body["name"] = payload.name
    if payload.colors is not None:
        body["colors"] = payload.colors
    settings = save_settings(body)
    return {"ok": True, "settings": settings}


@app.post("/api/inspect")
async def inspect(file: UploadFile = File(...)) -> JSONResponse:
    try:
        transactions, date_min, date_max = inspect_csv(_csv_bytes(file))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    outgoing = [
        txn for txn in transactions if txn.amount < 0 and not is_savings(txn.description)
    ]
    incoming = [txn for txn in transactions if txn.amount > 0]
    return JSONResponse(
        {
            "filename": file.filename,
            "parsed": len(transactions),
            "outgoing": len(outgoing),
            "incoming": len(incoming),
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
        # Building never goes online; earlier Claude answers are filled in for free.
        result = run_pipeline(_csv_bytes(file), _parse_date(start), _parse_date(end), skip_ai=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    report_rows = result.rows
    ai_error = None
    ai_stats = None
    if not skip and pending_lookups(report_rows):
        try:
            report_rows, ai_stats = lookup_rows(report_rows)
            report_rows = history.apply_category_habits(report_rows)
            ai_error = ai_stats["error"]
        except MissingApiKeyError as exc:
            ai_error = str(exc)

    rows = _rows_to_dicts(report_rows)
    repay = sum(row["amount"] for row in rows if row["include"] and not row["incoming"])
    incoming_total = sum(row["amount"] for row in rows if row["incoming"])
    return JSONResponse(
        {
            "filename": file.filename,
            "start": result.start.isoformat(),
            "end": result.end.isoformat(),
            "parsed": result.parsed,
            "kept": result.kept,
            "dropped_internal": result.dropped_internal,
            "count": len(rows),
            "selected": sum(1 for row in rows if row["include"] and not row["incoming"]),
            "needs_review": sum(1 for row in rows if row["needs_review"] and not row["incoming"]),
            "incoming_count": sum(1 for row in rows if row["incoming"]),
            "incoming_total": round(incoming_total, 2),
            "leftover_codes": result.leftover_codes,
            "repay_total": round(repay, 2),
            "skipped_ai": skip,
            "pending_lookups": pending_lookups(report_rows),
            "ai_error": ai_error,
            "ai_stats": ai_stats,
            "rows": rows,
        }
    )


@app.post("/api/lookup")
def lookup(payload: LookupPayload) -> dict:
    """Ask Claude about the given rows (all candidates, or only `indices`)."""
    try:
        rows = [row_from_dict(item) for item in payload.rows]
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=f"Bad row data: {exc}") from exc
    picked = range(len(rows)) if payload.indices is None else [i for i in payload.indices if 0 <= i < len(rows)]
    subset = [rows[i] for i in picked]
    try:
        updated, stats = lookup_rows(subset, force=payload.force)
    except MissingApiKeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    updated = history.apply_category_habits(updated)
    for index, row in zip(picked, updated):
        rows[index] = row
    return {
        "rows": _rows_to_dicts(rows),
        "stats": stats,
        "pending_lookups": pending_lookups(rows),
    }


@app.post("/api/categories")
def save_category(payload: CategoryPayload) -> dict:
    try:
        entry = upsert_category(
            payload.merchant,
            payload.what,
            payload.include,
            category=payload.category,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "entry": entry}


@app.post("/api/categories/forget")
def delete_category(payload: CategoryPayload) -> dict:
    forgotten = forget_category(payload.merchant)
    forgotten = history.forget_place(payload.merchant) or forgotten
    return {"ok": True, "forgotten": forgotten}


@app.post("/api/export")
def export_xlsx(payload: ExportPayload) -> FileResponse:
    if not payload.rows:
        raise HTTPException(status_code=400, detail="There are no rows to export.")
    path = _write_payload(payload)
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=path.name,
        background=BackgroundTask(path.unlink, missing_ok=True) if HOSTED else None,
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


def _share_call(func, *args, **kwargs):
    try:
        return func(*args, **kwargs)
    except share.ShareError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/portal")
def portal_status() -> dict:
    return share.status()


@app.post("/api/portal")
def portal_save(payload: PortalPayload) -> dict:
    return _share_call(share.save_portal, payload.url, payload.anon_key, payload.page_url)


@app.post("/api/portal/sign-in")
def portal_sign_in(payload: SignInPayload) -> dict:
    return _share_call(share.sign_in, payload.email, payload.password)


@app.post("/api/portal/sign-out")
def portal_sign_out() -> dict:
    return share.sign_out()


@app.post("/api/portal/send")
def portal_send(payload: SendPayload) -> dict:
    if payload.start > payload.end:
        raise HTTPException(status_code=400, detail="The start date is after the end date.")
    rows = apply_edits(payload.rows)
    result = _share_call(share.send_request, rows, payload.start, payload.end, payload.note)
    history.learn(rows)
    return {"ok": True, **result}


@app.get("/api/portal/requests")
def portal_requests() -> dict:
    return {"requests": _share_call(share.list_requests)}


@app.post("/api/portal/withdraw")
def portal_withdraw(payload: WithdrawPayload) -> dict:
    _share_call(share.withdraw_request, payload.id)
    return {"ok": True}


app.mount("/mama", StaticFiles(directory=PARENT_DIR, html=True), name="parents")
app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=5057, reload=False)
