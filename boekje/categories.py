"""Saved What-labels for recurring merchants / counterparties."""

from __future__ import annotations

import json
import re
from dataclasses import replace
from pathlib import Path

from boekje.device import categories_path
from boekje.extract import ReportRow


def place_key(merchant: str) -> str:
    return re.sub(r"\s+", " ", (merchant or "").strip()).upper()


def load_categories(path: Path | None = None) -> dict[str, dict]:
    store = path or categories_path()
    if not store.exists():
        return {}
    try:
        data = json.loads(store.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(key): value for key, value in data.items() if isinstance(value, dict)}


def save_categories(categories: dict[str, dict], path: Path | None = None) -> None:
    store = path or categories_path()
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps(categories, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def lookup(merchant: str, categories: dict[str, dict] | None = None) -> dict | None:
    store = categories if categories is not None else load_categories()
    key = place_key(merchant)
    if not key:
        return None
    if key in store:
        return store[key]
    for saved_key, entry in store.items():
        if len(saved_key) < 8:
            continue
        if key.startswith(saved_key) or saved_key.startswith(key):
            return entry
    return None


def upsert_category(
    merchant: str,
    what: str,
    include: bool,
    category: str = "",
    path: Path | None = None,
) -> dict:
    key = place_key(merchant)
    if not key:
        raise ValueError("This row has no shop or person to remember.")
    label = (what or "").strip()
    if not label:
        raise ValueError("Fill in What before saving this place.")
    group = (category or "").strip() or label
    categories = load_categories(path)
    entry = {
        "merchant": (merchant or "").strip(),
        "category": group,
        "what": label,
        "include": bool(include),
    }
    categories[key] = entry
    save_categories(categories, path)
    return entry


def forget_category(merchant: str, path: Path | None = None) -> bool:
    key = place_key(merchant)
    categories = load_categories(path)
    if key not in categories:
        return False
    del categories[key]
    save_categories(categories, path)
    return True


def apply_categories(rows: list[ReportRow], categories: dict[str, dict] | None = None) -> list[ReportRow]:
    store = categories if categories is not None else load_categories()
    if not store:
        return rows
    applied: list[ReportRow] = []
    for row in rows:
        if row.incoming or row.what_source in {"memo", "split"}:
            applied.append(row)
            continue
        entry = lookup(row.merchant, store)
        if not entry:
            applied.append(row)
            continue
        applied.append(
            replace(
                row,
                what=str(entry.get("what") or row.what),
                include="Yes" if entry.get("include") else "No",
                needs_ai=False,
                what_source="custom",
            )
        )
    return applied
