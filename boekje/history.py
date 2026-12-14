"""Learn from every report you finish, and suggest What / Repay next time.

Every time you open or download a spreadsheet, the What text and Repay choice of
each expense is remembered per shop or person (history.json, on this computer).
Next month Boekje fills those in for you:

* a shop you have handled before gets your last What and Repay as a suggestion;
* a recurring payment (same place, similar amount, in two or more months, and
  you always made the same choice) is filled in automatically — no review needed;
* a new shop that Claude put in a category you always (or never) repay gets that
  Repay choice suggested.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import replace
from datetime import date
from pathlib import Path

from boekje.categories import place_key
from boekje import device
from boekje.extract import ReportRow

MAX_DECISIONS = 24
SIMILAR_AMOUNT = 1.2  # largest/smallest amount ratio still counted as "the same bill"
AUTO_AFTER = 2  # consistent decisions before a recurring payment is filled in without review
CATEGORY_MIN = 3  # decisions in a category before its Repay habit is suggested
CATEGORY_SHARE = 0.8


def history_path() -> Path:
    return device.local_dir() / "history.json"


def load_history(path: Path | None = None) -> dict[str, dict]:
    store = path or history_path()
    if not store.exists():
        return {}
    try:
        data = json.loads(store.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): v for k, v in data.items() if isinstance(v, dict) and isinstance(v.get("decisions"), list)}


def save_history(history: dict[str, dict], path: Path | None = None) -> None:
    store = path or history_path()
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps(history, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def _learnable(row: ReportRow) -> bool:
    if row.incoming or row.kind == "cash" or row.is_internal_transfer or not row.merchant:
        return False
    if row.what_source in {"memo", "split", "unknown"}:
        return False
    what = (row.what or "").strip()
    # Still only the bank's raw name: nothing was decided about What.
    return bool(what) and place_key(what) != place_key(row.merchant)


def learn(rows: list[ReportRow], path: Path | None = None) -> int:
    """Remember the What/Repay of finished rows. Re-exporting the same report does not double count."""
    history = load_history(path)
    learned = 0
    for row in rows:
        if not _learnable(row):
            continue
        key = place_key(row.merchant)
        entry = history.setdefault(key, {"merchant": row.merchant, "decisions": []})
        entry["merchant"] = row.merchant
        if row.company:
            entry["company"] = row.company
        if row.category:
            entry["category"] = row.category
        decision = {
            "date": row.date.isoformat(),
            "amount": round(row.amount, 2),
            "what": row.what.strip(),
            "include": row.include == "Yes",
        }
        decisions = [
            d for d in entry["decisions"] if not (d.get("date") == decision["date"] and d.get("amount") == decision["amount"])
        ]
        decisions.append(decision)
        decisions.sort(key=lambda d: d.get("date", ""))
        entry["decisions"] = decisions[-MAX_DECISIONS:]
        learned += 1
    save_history(history, path)
    return learned


def _months(dates: list[str]) -> set[str]:
    return {d[:7] for d in dates if d}


def _similar(amounts: list[float]) -> bool:
    values = [abs(a) for a in amounts if a]
    if len(values) < 2:
        return False
    return max(values) / min(values) <= SIMILAR_AMOUNT


def _category_habits(history: dict[str, dict]) -> dict[str, bool]:
    votes: dict[str, Counter] = {}
    for entry in history.values():
        category = str(entry.get("category") or "").strip().lower()
        if not category:
            continue
        for decision in entry["decisions"]:
            votes.setdefault(category, Counter())[bool(decision.get("include"))] += 1
    habits: dict[str, bool] = {}
    for category, counter in votes.items():
        total = sum(counter.values())
        if total < CATEGORY_MIN:
            continue
        if counter[True] / total >= CATEGORY_SHARE:
            habits[category] = True
        elif counter[False] / total >= CATEGORY_SHARE:
            habits[category] = False
    return habits


def _open(row: ReportRow) -> bool:
    """Rows whose What is still only the shop/person, or that Claude guessed."""
    return (
        not row.incoming
        and row.kind != "cash"
        and bool(row.merchant)
        and row.what_source in {"place", "unknown", "ai"}
    )


def apply_history(rows: list[ReportRow], path: Path | None = None) -> list[ReportRow]:
    history = load_history(path)
    # Recurring = same place in 2+ months with a similar amount (history + this file).
    seen: dict[str, list[tuple[str, float]]] = {}
    for row in rows:
        if row.incoming or not row.merchant or row.kind == "cash":
            continue
        seen.setdefault(place_key(row.merchant), []).append((row.date.isoformat(), row.amount))

    updated: list[ReportRow] = []
    for row in rows:
        key = place_key(row.merchant) if row.merchant else ""
        entry = history.get(key) if key else None
        decisions = entry["decisions"] if entry else []
        here = seen.get(key, [])
        dates = [d.get("date", "") for d in decisions] + [d for d, _ in here]
        amounts = [float(d.get("amount") or 0) for d in decisions] + [a for _, a in here]
        recurring = bool(key) and not row.incoming and len(_months(dates)) >= 2 and _similar(amounts)
        if recurring != row.recurring:
            row = replace(row, recurring=recurring)

        if not decisions or not _open(row):
            updated.append(row)
            continue

        last = decisions[-1]
        recent = decisions[-3:]
        consistent = (
            len(decisions) >= AUTO_AFTER
            and len({d.get("include") for d in recent}) == 1
            and len({d.get("what") for d in recent}) == 1
        )
        auto = recurring and consistent
        updated.append(
            replace(
                row,
                what=str(last.get("what") or row.what),
                include="Yes" if last.get("include") else "No",
                company=row.company or str(entry.get("company") or ""),
                category=row.category or str(entry.get("category") or ""),
                what_source="history",
                needs_ai=False,
                suggested=not auto,
            )
        )
    return updated


def apply_category_habits(rows: list[ReportRow], path: Path | None = None) -> list[ReportRow]:
    """For Claude's guesses: suggest Repay from what you usually do in that category."""
    habits = _category_habits(load_history(path))
    if not habits:
        return rows
    updated: list[ReportRow] = []
    for row in rows:
        habit = habits.get((row.category or "").strip().lower())
        if row.what_source == "ai" and habit is not None:
            row = replace(row, include="Yes" if habit else "No")
        updated.append(row)
    return updated


def stats(path: Path | None = None) -> dict:
    history = load_history(path)
    return {
        "places": len(history),
        "decisions": sum(len(entry["decisions"]) for entry in history.values()),
        "since": min((d.get("date", "") for e in history.values() for d in e["decisions"]), default=None),
    }


def forget_place(merchant: str, path: Path | None = None) -> bool:
    history = load_history(path)
    key = place_key(merchant)
    if key not in history:
        return False
    del history[key]
    save_history(history, path)
    return True


__all__ = [
    "apply_category_habits",
    "apply_history",
    "forget_place",
    "learn",
    "load_history",
    "stats",
]


def _today() -> date:  # pragma: no cover - small seam for tests
    return date.today()
