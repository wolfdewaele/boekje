"""Classify KBC rows and fill the 'what' field without calling AI."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import date

from boekje.keywords import is_clear_brand, is_grocery_or_pharmacy
from boekje.parse import Transaction

CASH_WHAT = "cash withdrawal, unknown further use"
UNKNOWN_WHAT = "unknown, needs manual entry"

# Dutch ("... OM 12.32 UUR SHOP MET KBC-DEBETKAART") and English ("... AT 12.32 TIME SHOP WITH KBC DEBIT CARD").
CARD_MERCHANT_RE = re.compile(r"(?:\bUUR|\d\s+TIME)\s+(.+?)\s+(?:MET|WITH)\b", re.IGNORECASE)
SCHULDEISER_RE = re.compile(
    r"(?:SCHULDEISER|CREDITOR)\s*:\s*(.+?)"
    r"(?:\s+REF\.?\s*SCHULDEISER|\s+CREDITOR\s+REF|\s+MANDAATREFERTE|\s+MANDATE\s+REF|\s+MEDEDELING|\s+REFERENCE|$)",
    re.IGNORECASE,
)
UNKNOWN_MEMO_RE = re.compile(
    r"(no clue|geen idee|geen flauw|\bidk\b|weet het niet|\?{2,})",
    re.IGNORECASE,
)
# Real words: at least one vowel and a letter, not a long digit-heavy code.
WORD_RE = re.compile(r"[A-Za-zÀ-ÿ]{3,}")
VOWEL_RE = re.compile(r"[AEIOUYÀ-ÿ]", re.IGNORECASE)


@dataclass
class ReportRow:
    date: date
    description: str
    what: str
    amount: float
    include: str = "No"
    kind: str = ""
    merchant: str = ""
    needs_ai: bool = False
    is_internal_transfer: bool = False
    what_source: str = "place"
    incoming: bool = False
    company: str = ""
    confidence: str = ""
    category: str = ""
    suggested: bool = False
    recurring: bool = False


# KBC's transaction types, in Dutch and in the English export.
KIND_PREFIXES = (
    ("internal", ("AUTOMATISCH SPAREN", "AUTOMATIC SAVINGS")),
    ("cash", ("GELDOPNEMING", "CASH WITHDRAWAL")),
    ("card", ("BETALING VIA", "PAYMENT VIA")),
    ("direct_debit", ("EUROPESE DOMICILIERING", "EUROPEAN DIRECT DEBIT")),
    (
        "transfer",
        (
            "INSTANTOVERSCHRIJVING",
            "OVERSCHRIJVING",
            "DOORLOPENDE BETALINGSOPDRACHT",
            "SENDING MONEY",
            "INSTANT CREDIT TRANSFER",
            "CREDIT TRANSFER",
            "STANDING ORDER",
        ),
    ),
)


def classify_kind(description: str) -> str:
    text = description.strip().upper()
    for kind, prefixes in KIND_PREFIXES:
        if text.startswith(prefixes):
            return kind
    return "other"


def extract_card_merchant(description: str) -> str:
    match = CARD_MERCHANT_RE.search(description)
    return match.group(1).strip() if match else ""


def extract_schuldeiser(description: str) -> str:
    match = SCHULDEISER_RE.search(description)
    return match.group(1).strip() if match else ""


def is_unknown_memo(memo: str) -> bool:
    return bool(memo and UNKNOWN_MEMO_RE.search(memo))


def is_payment_reference(memo: str) -> bool:
    """True for structured payment refs, not human-written memos."""
    tokens = [tok.strip(".,;:()[]") for tok in memo.split() if tok.strip(".,;:()[]")]
    if not tokens:
        return False

    def is_code(token: str) -> bool:
        if token.isdigit() and len(token) >= 6:
            return True
        has_digit = any(ch.isdigit() for ch in token)
        has_alpha = any(ch.isalpha() for ch in token)
        if has_digit and has_alpha and len(token) >= 8:
            return True
        return False

    code_tokens = [tok for tok in tokens if is_code(tok)]
    word_tokens = [
        tok
        for tok in tokens
        if WORD_RE.search(tok) and VOWEL_RE.search(tok) and not is_code(tok)
    ]
    if not code_tokens:
        return False
    # Mostly codes with at most a filler word like "pay"
    return len(code_tokens) >= max(1, len(word_tokens))


def memo_kind(memo: str) -> str:
    text = (memo or "").strip()
    if not text:
        return "empty"
    if is_unknown_memo(text):
        return "unknown"
    if is_payment_reference(text):
        return "payment_ref"
    return "human"


def _unknown_label(counterparty: str) -> str:
    if counterparty:
        return f"{UNKNOWN_WHAT} ({counterparty})"
    return UNKNOWN_WHAT


def _apply_include(row: ReportRow) -> ReportRow:
    if row.kind == "cash" or row.is_internal_transfer:
        return replace(row, include="No")
    haystack = " ".join(part for part in (row.merchant, row.description, row.what) if part)
    if is_grocery_or_pharmacy(haystack):
        return replace(row, include="Yes")
    return replace(row, include="No")


def _incoming_row(txn: Transaction, kind: str, amount: float) -> ReportRow:
    merchant = txn.counterparty
    if kind == "card":
        merchant = extract_card_merchant(txn.description) or merchant
    elif kind == "direct_debit" and not merchant:
        merchant = extract_schuldeiser(txn.description)

    memo_status = memo_kind(txn.memo)
    if memo_status == "human":
        what = txn.memo
        what_source = "memo"
    elif memo_status == "unknown":
        what = _unknown_label(merchant or txn.counterparty)
        what_source = "unknown"
    else:
        what = merchant or "Money in"
        what_source = "place"

    return ReportRow(
        date=txn.date,
        description=txn.description,
        what=what,
        amount=amount,
        include="No",
        kind=kind,
        merchant=merchant,
        needs_ai=False,
        what_source=what_source,
        incoming=True,
    )


def row_from_transaction(txn: Transaction) -> ReportRow | None:
    kind = classify_kind(txn.description)
    amount = abs(txn.amount)

    if kind == "internal":
        return ReportRow(
            date=txn.date,
            description=txn.description,
            what="",
            amount=amount,
            kind=kind,
            is_internal_transfer=True,
        )

    if txn.amount > 0:
        return _incoming_row(txn, kind, amount)

    if kind == "cash":
        return _apply_include(
            ReportRow(
                date=txn.date,
                description=txn.description,
                what=CASH_WHAT,
                amount=amount,
                kind=kind,
                merchant=extract_card_merchant(txn.description),
                what_source="cash",
            )
        )

    memo_status = memo_kind(txn.memo)

    if kind in {"transfer", "direct_debit", "other"}:
        merchant = txn.counterparty
        if kind == "direct_debit" and not merchant:
            merchant = extract_schuldeiser(txn.description)

        if memo_status == "human":
            what = txn.memo
            what_source = "memo"
        elif memo_status == "unknown":
            what = _unknown_label(merchant or txn.counterparty)
            what_source = "unknown"
        else:
            what = merchant or txn.description
            what_source = "place"

        return _apply_include(
            ReportRow(
                date=txn.date,
                description=txn.description,
                what=what,
                amount=amount,
                kind=kind,
                merchant=merchant,
                what_source=what_source,
            )
        )

    # Card payments
    merchant = extract_card_merchant(txn.description)
    if memo_status == "human":
        what = txn.memo
        what_source = "memo"
        needs_ai = False
    elif memo_status == "unknown":
        what = _unknown_label(merchant)
        what_source = "unknown"
        needs_ai = False
    else:
        what = merchant or txn.description
        what_source = "place"
        needs_ai = bool(merchant) and not is_clear_brand(merchant)

    return _apply_include(
        ReportRow(
            date=txn.date,
            description=txn.description,
            what=what,
            amount=amount,
            kind=kind,
            merchant=merchant,
            needs_ai=needs_ai,
            what_source=what_source,
        )
    )


def prepare_rows(transactions: list[Transaction]) -> list[ReportRow]:
    rows: list[ReportRow] = []
    for txn in transactions:
        row = row_from_transaction(txn)
        if row is None or row.is_internal_transfer:
            continue
        rows.append(row)
    rows.sort(key=lambda item: (item.date, item.description))
    return rows
