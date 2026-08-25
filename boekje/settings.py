"""Name and colours for this computer only."""

from __future__ import annotations

import json
import re
from pathlib import Path

from boekje.device import settings_path

DEFAULT_NAME = "Wolf"

DEFAULT_COLORS = {
    "accent": "#215c45",
    "paper": "#f3eee4",
    "ink": "#1c241c",
    "sheet": "#fffcf7",
}

PRESETS = {
    "forest": dict(DEFAULT_COLORS),
    "ocean": {
        "accent": "#1d4e89",
        "paper": "#eef3f8",
        "ink": "#152033",
        "sheet": "#f7fafc",
    },
    "wine": {
        "accent": "#8b2942",
        "paper": "#f6eee8",
        "ink": "#2a181c",
        "sheet": "#fffaf7",
    },
    "night": {
        "accent": "#6aae8a",
        "paper": "#1b1f1c",
        "ink": "#e8eee9",
        "sheet": "#242a26",
    },
}


def normalize_name(name: str) -> str:
    text = (name or "").strip()
    text = re.sub(r"['’]s$", "", text, flags=re.IGNORECASE).strip()
    return text or DEFAULT_NAME


def boekje_title(name: str) -> str:
    return f"{normalize_name(name)}'s boekje"


def _valid_hex(value: str, fallback: str) -> str:
    text = (value or "").strip()
    if re.fullmatch(r"#?[0-9A-Fa-f]{6}", text):
        return text if text.startswith("#") else f"#{text}"
    return fallback


def default_settings() -> dict:
    return {
        "name": DEFAULT_NAME,
        "title": boekje_title(DEFAULT_NAME),
        "colors": dict(DEFAULT_COLORS),
        "device_local": True,
    }


def load_settings(path: Path | None = None) -> dict:
    store = path or settings_path()
    settings = default_settings()
    if store.exists():
        try:
            data = json.loads(store.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {}
        if isinstance(data, dict):
            if data.get("name"):
                settings["name"] = normalize_name(str(data["name"]))
            colors = data.get("colors")
            if isinstance(colors, dict):
                merged = dict(DEFAULT_COLORS)
                for key, fallback in DEFAULT_COLORS.items():
                    merged[key] = _valid_hex(str(colors.get(key, fallback)), fallback)
                settings["colors"] = merged
    settings["title"] = boekje_title(settings["name"])
    settings["device_local"] = True
    return settings


def save_settings(payload: dict, path: Path | None = None) -> dict:
    current = load_settings(path)
    if "name" in payload:
        current["name"] = normalize_name(str(payload.get("name") or ""))
    colors = payload.get("colors")
    if isinstance(colors, dict):
        merged = dict(current["colors"])
        for key, fallback in DEFAULT_COLORS.items():
            if key in colors:
                merged[key] = _valid_hex(str(colors[key]), fallback)
        current["colors"] = merged
    current["title"] = boekje_title(current["name"])
    current["device_local"] = True
    store = path or settings_path()
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps(current, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return current
