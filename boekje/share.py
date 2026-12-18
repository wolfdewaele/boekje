"""Send the repay list to the parent page (Supabase), and read back what they did.

Only the ticked expenses travel: date, What, shop and amount. The bank file,
descriptions and everything else stay on this computer.

Settings (this computer only):
* portal.json    -> {"url", "anon_key", "page_url"}             (not secret)
* secrets.json   -> "supabase": {"email", "refresh_token"}      (your sign-in)
* sent.json      -> which transactions were already sent, so they are never asked twice
"""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

import httpx

from boekje.categories import place_key
from boekje import cloud, device
from boekje.device import secrets_path
from boekje.extract import ReportRow

TIMEOUT = 20.0


class ShareError(RuntimeError):
    pass


# ------------------------------------------------------------------ storage

def _read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_json(path: Path, data: dict, private: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if private:
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


def portal_path() -> Path:
    return device.local_dir() / "portal.json"


def sent_path() -> Path:
    return device.local_dir() / "sent.json"


def load_portal() -> dict:
    if cloud.enabled():
        return {**cloud.config(), "page_url": "/mama/"}
    data = _read_json(portal_path())
    return {
        "url": str(data.get("url") or "").strip().rstrip("/"),
        "anon_key": str(data.get("anon_key") or "").strip(),
        "page_url": str(data.get("page_url") or "").strip(),
    }


def save_portal(url: str, anon_key: str, page_url: str = "") -> dict:
    url = (url or "").strip().rstrip("/")
    if anon_key == "__keep__":
        anon_key = load_portal()["anon_key"]
    if url and not url.startswith("https://"):
        raise ShareError("The Supabase URL starts with https:// (find it under Project Settings → API).")
    _write_json(
        portal_path(),
        {"url": url, "anon_key": (anon_key or "").strip(), "page_url": (page_url or "").strip()},
    )
    return status()


def _session() -> dict:
    data = _read_json(secrets_path()).get("supabase")
    return data if isinstance(data, dict) else {}


def _save_session(session: dict | None) -> None:
    secrets = _read_json(secrets_path())
    if session:
        secrets["supabase"] = session
    else:
        secrets.pop("supabase", None)
    _write_json(secrets_path(), secrets, private=True)


def status() -> dict:
    portal = load_portal()
    user = cloud.current()
    session = {"refresh_token": "hosted", "email": user.email} if user else _session()
    return {
        "configured": bool(portal["url"] and portal["anon_key"]),
        "signed_in": bool(session.get("refresh_token")),
        "email": session.get("email", ""),
        "url": portal["url"],
        "anon_key_set": bool(portal["anon_key"]),
        "page_url": portal["page_url"],
    }


# ------------------------------------------------------------------- sent rows

def txn_key(row: ReportRow) -> str:
    who = place_key(row.merchant) or place_key(row.description)[:48]
    return f"{row.date.isoformat()}|{row.amount:.2f}|{who}"


def load_sent() -> dict[str, dict]:
    return {k: v for k, v in _read_json(sent_path()).items() if isinstance(v, dict)}


def mark_sent(keys: list[str], request_id: str, sent_on: str) -> None:
    sent = load_sent()
    for key in keys:
        sent[key] = {"request_id": request_id, "sent_on": sent_on, "status": "open"}
    _write_json(sent_path(), sent)


def update_sent_status(requests: list[dict]) -> None:
    """Copy your parents' decisions (paid / rejected line / question) into sent.json."""
    sent = load_sent()
    changed = False
    for request in requests:
        request_status = str(request.get("status") or "open")
        for item in request.get("request_items") or []:
            entry = sent.get(str(item.get("txn_key") or ""))
            if not entry or str(entry.get("request_id")) != str(request.get("id")):
                continue
            status = "rejected" if item.get("approved") is False else request_status
            if entry.get("status") != status:
                entry["status"] = status
                changed = True
    if changed:
        _write_json(sent_path(), sent)


# --------------------------------------------------------------------- HTTP

def _portal_or_fail() -> dict:
    portal = load_portal()
    if not portal["url"] or not portal["anon_key"]:
        raise ShareError("Connect the parent page first: Settings → Parents.")
    return portal


def _auth_request(portal: dict, grant: str, body: dict) -> dict:
    try:
        response = httpx.post(
            f"{portal['url']}/auth/v1/token",
            params={"grant_type": grant},
            headers={"apikey": portal["anon_key"], "Content-Type": "application/json"},
            json=body,
            timeout=TIMEOUT,
        )
    except httpx.HTTPError as exc:
        raise ShareError("Could not reach the parent page. Check your internet connection.") from exc
    if response.status_code >= 400:
        try:
            detail = response.json()
            message = detail.get("error_description") or detail.get("msg") or detail.get("message") or response.text
        except ValueError:
            message = response.text
        if grant == "refresh_token":
            _save_session(None)
            raise ShareError("Your parent-page sign-in expired. Sign in again under Settings → Parents.")
        raise ShareError(f"Sign-in failed: {message}")
    return response.json()


def sign_in(email: str, password: str) -> dict:
    portal = _portal_or_fail()
    if not email or not password:
        raise ShareError("Fill in your email and password.")
    data = _auth_request(portal, "password", {"email": email.strip(), "password": password})
    _save_session({"email": email.strip(), "refresh_token": data["refresh_token"]})
    return status()


def sign_out() -> dict:
    _save_session(None)
    return status()


def _access_token(portal: dict) -> str:
    user = cloud.current()
    if user:
        return user.token
    session = _session()
    if not session.get("refresh_token"):
        raise ShareError("Sign in to the parent page first: Settings → Parents.")
    data = _auth_request(portal, "refresh_token", {"refresh_token": session["refresh_token"]})
    session["refresh_token"] = data.get("refresh_token", session["refresh_token"])
    _save_session(session)
    return data["access_token"]


def _rest(method: str, table: str, *, params: dict | None = None, body=None, token: str, portal: dict):
    headers = {
        "apikey": portal["anon_key"],
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }
    try:
        response = httpx.request(
            method,
            f"{portal['url']}/rest/v1/{table}",
            params=params,
            headers=headers,
            json=body,
            timeout=TIMEOUT,
        )
    except httpx.HTTPError as exc:
        raise ShareError("Could not reach the parent page. Check your internet connection.") from exc
    if response.status_code >= 400:
        try:
            message = response.json().get("message") or response.text
        except ValueError:
            message = response.text
        if "row-level security" in message.lower():
            message = "your account is not set up as the child in the members table (see PARENTS.md)."
        raise ShareError(f"The parent page refused this: {message}")
    return response.json() if response.content else None


# ------------------------------------------------------------------ actions

def send_request(rows: list[ReportRow], start: date, end: date, note: str = "") -> dict:
    portal = _portal_or_fail()
    picked = [row for row in rows if row.include == "Yes" and not row.incoming]
    if not picked:
        raise ShareError("Tick at least one expense to send.")
    sent = load_sent()
    already = [row for row in picked if txn_key(row) in sent]
    if already:
        raise ShareError(
            f"{len(already)} ticked expense(s) were already sent to your parents. Untick them first."
        )
    token = _access_token(portal)
    total = round(sum(row.amount for row in picked), 2)
    created = _rest(
        "POST",
        "requests",
        body={
            "period_start": start.isoformat(),
            "period_end": end.isoformat(),
            "total": total,
            "note": (note or "").strip()[:500],
        },
        token=token,
        portal=portal,
    )
    request = created[0] if isinstance(created, list) else created
    items = [
        {
            "request_id": request["id"],
            "txn_key": txn_key(row),
            "date": row.date.isoformat(),
            "what": row.what.strip() or row.merchant,
            "shop": (row.company or row.merchant or "").strip(),
            "amount": round(row.amount, 2),
        }
        for row in picked
    ]
    _rest("POST", "request_items", body=items, token=token, portal=portal)
    mark_sent([item["txn_key"] for item in items], request["id"], date.today().isoformat())
    return {"id": request["id"], "count": len(items), "total": total}


def list_requests() -> list[dict]:
    portal = _portal_or_fail()
    token = _access_token(portal)
    data = _rest(
        "GET",
        "requests",
        params={"select": "*,request_items(*)", "order": "created_at.desc", "limit": "50"},
        token=token,
        portal=portal,
    )
    requests = data if isinstance(data, list) else []
    update_sent_status(requests)
    return requests


def withdraw_request(request_id: str) -> None:
    """Delete an open request (e.g. sent by mistake) so its expenses can be sent again."""
    portal = _portal_or_fail()
    token = _access_token(portal)
    _rest("DELETE", "requests", params={"id": f"eq.{request_id}", "status": "eq.open"}, token=token, portal=portal)
    sent = {k: v for k, v in load_sent().items() if str(v.get("request_id")) != str(request_id)}
    _write_json(sent_path(), sent)
