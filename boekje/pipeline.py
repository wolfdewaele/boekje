"""Shared CSV → report-row pipeline for the CLI and the web UI."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date

from boekje.categories import apply_categories, load_categories, lookup, place_key
from boekje.enrich import enrich_rows, leftover_codes, lookup_candidate, pending_lookups
from boekje.extract import UNKNOWN_WHAT, ReportRow, prepare_rows
from boekje.history import apply_category_habits, apply_history
from boekje.keywords import is_grocery_or_pharmacy
from boekje.parse import Transaction, filter_transactions, load_transactions_from_bytes


@dataclass
class PipelineResult:
    parsed: int
    kept: int
    dropped_internal: int
    start: date
    end: date
    rows: list[ReportRow]
    leftover_codes: list[str]
    pending_lookups: int
    date_min: date | None
    date_max: date | None


def inspect_csv(raw: bytes) -> tuple[list[Transaction], date | None, date | None]:
    transactions = load_transactions_from_bytes(raw)
    dated = [txn for txn in transactions if txn.amount != 0]
    if not dated:
        return transactions, None, None
    return transactions, min(txn.date for txn in dated), max(txn.date for txn in dated)


def run_pipeline(raw: bytes, start: date, end: date, *, skip_ai: bool) -> PipelineResult:
    transactions, date_min, date_max = inspect_csv(raw)
    filtered = filter_transactions(transactions, start, end)
    dropped = sum(1 for txn in filtered if txn.description.startswith("AUTOMATISCH SPAREN"))
    rows = apply_categories(prepare_rows(filtered))
    rows = apply_history(rows)
    rows = enrich_rows(rows, skip_ai=skip_ai)
    rows = apply_category_habits(rows)
    return PipelineResult(
        parsed=len(transactions),
        kept=len(filtered),
        dropped_internal=dropped,
        start=start,
        end=end,
        rows=rows,
        leftover_codes=leftover_codes(rows),
        pending_lookups=pending_lookups(rows),
        date_min=date_min,
        date_max=date_max,
    )


def row_status(row: ReportRow) -> str:
    if row.incoming:
        return "incoming"
    if row.what_source == "split":
        return "split"
    if row.what_source == "custom":
        return "custom"
    if row.what_source == "ai":
        return "ai"
    if row.what_source == "history":
        return "recurring" if row.recurring and not row.suggested else "history"
    if row.kind == "cash":
        return "cash"
    if UNKNOWN_WHAT in (row.what or "") or row.what_source == "unknown":
        return "unknown"
    if row.needs_ai:
        return "leftover"
    if row.include == "Yes":
        return "grocery"
    if row.kind in {"transfer", "direct_debit"}:
        return "transfer"
    return row.kind or "other"


def row_needs_what(row: ReportRow) -> bool:
    if row.incoming:
        return False
    if row.what_source in {"memo", "custom", "ai", "split", "typed", "history"}:
        return False
    if is_grocery_or_pharmacy(f"{row.merchant} {row.what} {row.description}"):
        return False
    return row.what_source in {"place", "unknown"} or row.kind == "cash"


def row_to_dict(row: ReportRow, categories: dict[str, dict] | None = None) -> dict:
    status = row_status(row)
    needs_what = row_needs_what(row)
    store = categories if categories is not None else load_categories()
    saved = {} if row.incoming else (lookup(row.merchant, store) or {})
    remembered = bool(saved) or (row.what_source == "custom" and not row.incoming)
    return {
        "date": row.date.isoformat(),
        "description": row.description,
        "what": row.what,
        "amount": round(row.amount, 2),
        "include": row.include == "Yes",
        "kind": row.kind,
        "merchant": row.merchant,
        "place_key": place_key(row.merchant),
        "needs_ai": row.needs_ai,
        "needs_what": needs_what,
        "needs_review": needs_what or status in {"cash", "unknown", "leftover"} or bool(row.suggested),
        "suggested": bool(row.suggested),
        "recurring": bool(row.recurring),
        "category": row.category,
        "status": status,
        "what_source": row.what_source,
        "remembered": remembered,
        "saved_category": str(saved.get("category") or saved.get("what") or ""),
        "incoming": bool(row.incoming),
        "company": row.company,
        "confidence": row.confidence,
        "can_lookup": lookup_candidate(row),
    }


def row_from_dict(payload: dict) -> ReportRow:
    include = payload.get("include")
    if isinstance(include, str):
        include_flag = include.strip().lower() in {"yes", "true", "1"}
    else:
        include_flag = bool(include)
    return ReportRow(
        date=date.fromisoformat(str(payload["date"])[:10]),
        description=str(payload.get("description") or ""),
        what=str(payload.get("what") or ""),
        amount=abs(float(payload["amount"])),
        include="Yes" if include_flag else "No",
        kind=str(payload.get("kind") or ""),
        merchant=str(payload.get("merchant") or ""),
        needs_ai=bool(payload.get("needs_ai")),
        what_source=str(payload.get("what_source") or "place"),
        incoming=bool(payload.get("incoming")),
        company=str(payload.get("company") or ""),
        confidence=str(payload.get("confidence") or ""),
        category=str(payload.get("category") or ""),
        suggested=bool(payload.get("suggested")),
        recurring=bool(payload.get("recurring")),
    )


def apply_edits(rows: list[dict]) -> list[ReportRow]:
    return [row_from_dict(item) for item in rows]


def _cents(amount: float) -> int:
    return int(round(float(amount) * 100))


def split_row(
    row: ReportRow,
    *,
    first_what: str,
    first_amount: float,
    first_include: bool,
    second_what: str,
    second_include: bool,
) -> tuple[ReportRow, ReportRow]:
    if row.incoming:
        raise ValueError("Money in cannot be split.")
    first_label = (first_what or "").strip()
    second_label = (second_what or "").strip()
    if not first_label or not second_label:
        raise ValueError("Name both parts before splitting.")
    total_cents = _cents(row.amount)
    first_cents = _cents(first_amount)
    if first_cents <= 0 or first_cents >= total_cents:
        raise ValueError("Each part must be more than 0 and less than the full amount.")
    second_cents = total_cents - first_cents
    first = replace(
        row,
        what=first_label,
        amount=first_cents / 100,
        include="Yes" if first_include else "No",
        needs_ai=False,
        what_source="split",
    )
    second = replace(
        row,
        what=second_label,
        amount=second_cents / 100,
        include="Yes" if second_include else "No",
        needs_ai=False,
        what_source="split",
    )
    return first, second


def with_edits(row: ReportRow, *, what: str | None = None, include: bool | None = None) -> ReportRow:
    updated = row
    if what is not None:
        updated = replace(updated, what=what)
    if include is not None:
        updated = replace(updated, include="Yes" if include else "No")
    return updated
