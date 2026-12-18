"""Hosted mode: Boekje as one family website (e.g. on Vercel).

Turned on when SUPABASE_URL and SUPABASE_ANON_KEY are set on the server.
Then every /api call needs the person's Supabase sign-in, and the files the
local app keeps on disk (remembered shops, history, Claude answers, settings,
sent list) live per person in the `user_files` table instead.

Each request gets its own temporary folder: the person's files are downloaded
into it, the normal code runs on them, and changed files are uploaded again.
The bank file itself is only read in memory and never stored.
"""

from __future__ import annotations

import contextvars
import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import httpx

TIMEOUT = 20.0
# Files that may be stored online. secrets.json and portal.json stay unused here.
SYNCED = ("categories.json", "settings.json", "lookups.json", "history.json", "sent.json")


class CloudError(RuntimeError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


@dataclass
class User:
    id: str
    email: str
    token: str
    role: str = ""
    name: str = ""
    folder: Path | None = None
    hashes: dict[str, str] = field(default_factory=dict)


_current: contextvars.ContextVar[User | None] = contextvars.ContextVar("boekje_user", default=None)


def config() -> dict:
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = os.environ.get("SUPABASE_ANON_KEY", "").strip()
    return {"url": url, "anon_key": key}


def enabled() -> bool:
    cfg = config()
    return bool(cfg["url"] and cfg["anon_key"])


def current() -> User | None:
    return _current.get()


def folder() -> Path | None:
    user = _current.get()
    return user.folder if user else None


# ---------------------------------------------------------------------- HTTP

def _headers(token: str) -> dict:
    return {
        "apikey": config()["anon_key"],
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }


def _request(method: str, path: str, token: str, extra: dict | None = None, **kwargs) -> httpx.Response:
    headers = {**_headers(token), **(extra or {})}
    try:
        return httpx.request(method, f"{config()['url']}{path}", headers=headers, timeout=TIMEOUT, **kwargs)
    except httpx.HTTPError as exc:
        raise CloudError("Could not reach the database. Try again in a moment.", 502) from exc


def verify(token: str) -> User:
    """Check the sign-in with Supabase and look up the person's family role."""
    if not token:
        raise CloudError("Please sign in.", 401)
    response = _request("GET", "/auth/v1/user", token)
    if response.status_code != 200:
        raise CloudError("Your sign-in expired. Please sign in again.", 401)
    data = response.json()
    user = User(id=str(data.get("id") or ""), email=str(data.get("email") or ""), token=token)
    member = _request(
        "GET", "/rest/v1/members", token, params={"select": "role,display_name", "user_id": f"eq.{user.id}"}
    )
    if member.status_code != 200:
        raise CloudError("Could not read the family list. Run supabase/setup.sql again (see WEBSITE.md).", 502)
    rows = member.json()
    if not rows:
        raise CloudError("Your account is not in the family list yet. Ask Wolf to add you (see WEBSITE.md).", 403)
    user.role = str(rows[0].get("role") or "")
    user.name = str(rows[0].get("display_name") or "")
    return user


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_space(user: User) -> None:
    """Download the person's files into a fresh temp folder (blocking: run it in a thread)."""
    response = _request(
        "GET", "/rest/v1/user_files", user.token, params={"select": "name,body", "user_id": f"eq.{user.id}"}
    )
    if response.status_code != 200:
        raise CloudError("Could not load your saved data.", 502)
    user.folder = Path(tempfile.mkdtemp(prefix="boekje-"))
    for row in response.json():
        name = str(row.get("name") or "")
        if name not in SYNCED:
            continue
        data = (json.dumps(row.get("body"), indent=1, ensure_ascii=False) + "\n").encode("utf-8")
        (user.folder / name).write_bytes(data)
        user.hashes[name] = _digest(data)


def activate(user: User) -> contextvars.Token:
    """Make this person's folder the one Boekje reads and writes for the rest of the request."""
    return _current.set(user)


def deactivate(token: contextvars.Token) -> None:
    _current.reset(token)


def save_space(user: User, save: bool = True) -> None:
    """Upload files that changed during the request, then delete the temp folder."""
    try:
        if save and user.folder:
            changed = []
            for name in SYNCED:
                path = user.folder / name
                if not path.exists():
                    continue
                data = path.read_bytes()
                if user.hashes.get(name) == _digest(data):
                    continue
                try:
                    body = json.loads(data.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    continue
                changed.append({"user_id": user.id, "name": name, "body": body})
            if changed:
                # Upsert: insert new files, overwrite the ones that exist.
                response = _request(
                    "POST",
                    "/rest/v1/user_files",
                    user.token,
                    extra={"Prefer": "resolution=merge-duplicates,return=minimal"},
                    params={"on_conflict": "user_id,name"},
                    json=changed,
                )
                if response.status_code >= 400:
                    raise CloudError("Could not save your changes. Try again.", 502)
    finally:
        if user.folder:
            shutil.rmtree(user.folder, ignore_errors=True)
