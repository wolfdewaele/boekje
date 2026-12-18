"""The Claude API key: from the environment / .env, or saved on this computer from the app."""

from __future__ import annotations

import json
import os
from pathlib import Path

from boekje.device import secrets_path


def _saved_key(path: Path | None = None) -> str:
    store = path or secrets_path()
    if not store.exists():
        return ""
    try:
        data = json.loads(store.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    if not isinstance(data, dict):
        return ""
    return str(data.get("anthropic_api_key") or "").strip()


def get_api_key(path: Path | None = None) -> str:
    """Environment (or .env) wins; otherwise the key saved from the app."""
    return os.environ.get("ANTHROPIC_API_KEY", "").strip() or _saved_key(path)


def key_status(path: Path | None = None) -> dict:
    env_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    key = env_key or _saved_key(path)
    if not key and os.environ.get("GEMINI_API_KEY", "").strip():
        # The free option (Gemini, optionally with Tavily search) is set up on the server.
        return {"has_key": True, "source": "env", "hint": "free"}
    if not key:
        return {"has_key": False, "source": None, "hint": ""}
    return {
        "has_key": True,
        "source": "env" if env_key else "app",
        "hint": f"…{key[-4:]}" if len(key) > 8 else "set",
    }


def save_api_key(key: str, path: Path | None = None) -> dict:
    value = (key or "").strip()
    store = path or secrets_path()
    if not value:
        if store.exists():
            store.unlink()
        return key_status(path)
    if not value.startswith("sk-ant-"):
        raise ValueError("That does not look like a Claude API key. It starts with sk-ant-.")
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps({"anthropic_api_key": value}) + "\n", encoding="utf-8")
    try:
        os.chmod(store, 0o600)
    except OSError:
        pass
    return key_status(path)
