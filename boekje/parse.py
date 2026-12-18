"""Ingest a KBC 'Alle uitgaven' CSV into a consistent row shape."""

from __future__ import annotations

import io
import math
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import pandas as pd

REQUIRED_COLUMNS = (
    "Datum",
    "Omschrijving",
    "Bedrag",
    "Naam tegenpartij",
    "Vrije mededeling",
)
# KBC exports in English (app or KBC Touch set to English) use these names.
COLUMN_ALIASES = {
    "Date": "Datum",
    "Description": "Omschrijving",
    "Amount": "Bedrag",
    "Counterparty name": "Naam tegenpartij",
    "Free-format reference": "Vrije mededeling",
}
SAVINGS_PREFIXES = ("AUTOMATISCH SPAREN", "AUTOMATIC SAVINGS")


def is_savings(description: str) -> bool:
    """KBC's automatic transfer to your own savings account (not a real expense)."""
    return description.strip().upper().startswith(SAVINGS_PREFIXES)


@dataclass(frozen=True)
class Transaction:
    date: date
    amount: float
    description: str
    counterparty: str
    memo: str


def _decode_bytes(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace")


def _normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _clean(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    return str(value).strip()


def _parse_amount(value) -> float:
    text = _clean(value).replace(" ", "").replace("\u00a0", "")
    if not text:
        raise ValueError("empty amount")
    if "," in text and "." in text:
        # 1.234,56 European thousands
        text = text.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"[-+]?\d{1,3}(?:\.\d{3})+", text):
        # 1.234 (thousands dot, no decimals)
        text = text.replace(".", "")
    else:
        text = text.replace(",", ".")
    return float(text)


def _parse_date(value) -> date:
    text = _clean(value)
    return datetime.strptime(text, "%d/%m/%Y").date()


def load_transactions_from_bytes(raw: bytes) -> list[Transaction]:
    text = _normalize_newlines(_decode_bytes(raw))
    df = pd.read_csv(
        io.StringIO(text),
        sep=";",
        dtype=str,
        keep_default_na=False,
    )
    df.columns = [str(col).strip() for col in df.columns]
    if "Datum" not in df.columns:
        df = df.rename(columns=COLUMN_ALIASES)
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"CSV is missing columns: {', '.join(missing)}")

    rows: list[Transaction] = []
    for _, raw_row in df.iterrows():
        rows.append(
            Transaction(
                date=_parse_date(raw_row["Datum"]),
                amount=_parse_amount(raw_row["Bedrag"]),
                description=_clean(raw_row["Omschrijving"]),
                counterparty=_clean(raw_row["Naam tegenpartij"]),
                memo=_clean(raw_row["Vrije mededeling"]),
            )
        )
    return rows


def load_transactions(path: str | Path) -> list[Transaction]:
    return load_transactions_from_bytes(Path(path).read_bytes())


def filter_transactions(
    transactions: list[Transaction],
    start: date,
    end: date,
) -> list[Transaction]:
    if start > end:
        raise ValueError("start date must be on or before end date")
    return [
        txn
        for txn in transactions
        if txn.amount != 0 and start <= txn.date <= end
    ]
