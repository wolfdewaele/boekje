"""The family website: sign-in on every call, and each person's data kept in Supabase."""

import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

import app as app_module
from boekje.device import local_dir as real_local_dir

FIXTURE = Path(__file__).parent / "fixtures" / "sample.csv"
URL = "https://family.supabase.co"


class FakeSupabase:
    """Just enough of Supabase auth + PostgREST for the server's calls."""

    def __init__(self):
        self.users = {
            "tok-wolf": {"id": "u-wolf", "email": "wolf@example.com"},
            "tok-kobe": {"id": "u-kobe", "email": "kobe@example.com"},
            "tok-stranger": {"id": "u-x", "email": "x@example.com"},
        }
        self.members = {"u-wolf": ("child", "Wolf"), "u-kobe": ("child", "Kobe")}
        self.files = {}  # (user_id, name) -> body
        self.requests = []
        self.items = []
        self.calls = []

    def __call__(self, method, url, params=None, headers=None, json=None, timeout=None, **_):
        assert url.startswith(URL)
        path = url[len(URL):]
        self.calls.append((method, path))
        token = (headers or {}).get("Authorization", "")[7:]
        user = self.users.get(token)
        request = httpx.Request(method, url)
        if not user:
            return httpx.Response(401, json={"msg": "bad token"}, request=request)
        uid = user["id"]
        if path == "/auth/v1/user":
            return httpx.Response(200, json=user, request=request)
        if path == "/rest/v1/members":
            member = self.members.get(uid)
            body = [{"role": member[0], "display_name": member[1]}] if member else []
            return httpx.Response(200, json=body, request=request)
        if path == "/rest/v1/user_files" and method == "GET":
            body = [{"name": n, "body": b} for (u, n), b in self.files.items() if u == uid]
            return httpx.Response(200, json=body, request=request)
        if path == "/rest/v1/user_files" and method == "POST":
            for row in json:
                assert row["user_id"] == uid  # RLS: only your own files
                self.files[(uid, row["name"])] = row["body"]
            return httpx.Response(201, request=request)
        if path == "/rest/v1/requests" and method == "POST":
            row = {**json, "id": f"r{len(self.requests) + 1}", "created_by": uid, "status": "open"}
            self.requests.append(row)
            return httpx.Response(201, json=[row], request=request)
        if path == "/rest/v1/request_items" and method == "POST":
            self.items.extend(json)
            return httpx.Response(201, json=json, request=request)
        if path == "/rest/v1/requests" and method == "GET":
            mine = [dict(r, request_items=[i for i in self.items if i["request_id"] == r["id"]]) for r in self.requests if r["created_by"] == uid]
            return httpx.Response(200, json=mine, request=request)
        return httpx.Response(404, json={"message": f"unexpected {method} {path}"}, request=request)


@pytest.fixture
def site(monkeypatch):
    fake = FakeSupabase()
    monkeypatch.setenv("SUPABASE_URL", URL)
    monkeypatch.setenv("SUPABASE_ANON_KEY", "anon")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.setattr(app_module, "HOSTED", True)
    monkeypatch.setattr("boekje.device.local_dir", real_local_dir)
    monkeypatch.setattr(httpx, "request", fake)
    return fake, TestClient(app_module.app)


def auth(token="tok-wolf"):
    return {"Authorization": f"Bearer {token}"}


def build(client, token="tok-wolf"):
    with FIXTURE.open("rb") as handle:
        response = client.post(
            "/api/preview",
            files={"file": ("sample.csv", handle, "text/csv")},
            data={"start": "2026-03-15", "end": "2026-05-01", "skip_ai": "true"},
            headers=auth(token),
        )
    assert response.status_code == 200, response.text
    return response.json()


def test_config_is_public_and_says_hosted(site):
    _, client = site
    data = client.get("/api/config").json()
    assert data == {"hosted": True, "supabase_url": URL, "supabase_anon_key": "anon"}


def test_api_needs_sign_in(site):
    _, client = site
    assert client.get("/api/status").status_code == 401
    assert client.get("/api/status", headers=auth("nope")).status_code == 401


def test_stranger_without_member_row_is_refused(site):
    _, client = site
    response = client.get("/api/status", headers=auth("tok-stranger"))
    assert response.status_code == 403
    assert "family list" in response.json()["detail"]


def test_computer_only_actions_are_off(site):
    _, client = site
    for path in ("/api/open", "/api/open-folder", "/api/api-key", "/api/portal/sign-in"):
        assert client.post(path, json={}, headers=auth()).status_code == 404
    assert client.post("/api/portal", json={}, headers=auth()).status_code == 404


def test_status_uses_member_name_and_saves_it(site):
    fake, client = site
    data = client.get("/api/status", headers=auth("tok-kobe")).json()
    assert data["hosted"] is True
    assert data["user"]["name"] == "Kobe"
    assert data["settings"]["name"] == "Kobe"
    assert data["portal"]["signed_in"] is True
    assert data["claude"]["has_key"] is True
    assert fake.files[("u-kobe", "settings.json")]["name"] == "Kobe"


def test_each_person_has_their_own_memory(site):
    fake, client = site
    saved = client.post(
        "/api/categories",
        json={"merchant": "BAKKERIJ JANSSENS", "what": "Bread", "include": True},
        headers=auth("tok-wolf"),
    )
    assert saved.status_code == 200
    assert "categories.json" in [n for (u, n) in fake.files if u == "u-wolf"]
    assert not [n for (u, n) in fake.files if u == "u-kobe"]
    # Wolf's next request sees it again (loaded from the database, not from disk).
    wolf = json.dumps(fake.files[("u-wolf", "categories.json")])
    assert "Bread" in wolf


def test_export_downloads_and_learns_history(site):
    fake, client = site
    report = build(client)
    rows = report["rows"]
    for row in rows:
        if not row["incoming"]:
            row["include"] = True
            row["what"] = row["what"] or "Something"
    response = client.post(
        "/api/export",
        json={"start": "2026-03-15", "end": "2026-05-01", "rows": rows},
        headers=auth(),
    )
    assert response.status_code == 200
    assert response.content[:2] == b"PK"
    assert ("u-wolf", "history.json") in fake.files


def test_send_uses_the_site_sign_in(site):
    fake, client = site
    report = build(client)
    rows = report["rows"]
    picked = next(i for i, r in enumerate(rows) if not r["incoming"])
    rows[picked]["include"] = True
    rows[picked]["what"] = "Groceries"
    response = client.post(
        "/api/portal/send",
        json={"start": "2026-03-15", "end": "2026-05-01", "rows": rows, "note": ""},
        headers=auth(),
    )
    assert response.status_code == 200, response.text
    assert fake.requests and fake.requests[0]["created_by"] == "u-wolf"
    # The sent list is remembered per person, so the next build unticks it.
    assert ("u-wolf", "sent.json") in fake.files
    again = build(client)
    assert again["rows"][picked]["sent"]
    assert again["rows"][picked]["include"] is False
    listed = client.get("/api/portal/requests", headers=auth()).json()
    assert listed["requests"][0]["id"] == "r1"


def test_parent_page_config_comes_from_server(site):
    _, client = site
    body = client.get("/mama/config.js").text
    assert URL in body and '"appUrl": "/"' in body
    assert client.get("/mama/").status_code == 200
