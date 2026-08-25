"""Send leftover card-merchant codes to Claude in one batch."""

from __future__ import annotations

import json
import os
from dataclasses import replace

from boekje.extract import ReportRow

DEFAULT_MODEL = "claude-haiku-4-5-20251001"

SYSTEM_PROMPT = """\
You turn raw card-terminal merchant codes into a short plain-language guess.
Return only JSON of the form:
{"results": [{"code": "...", "merchant": "...", "category": "..."}]}
Rules:
- Interpret the merchant name and a broad category (e.g. cafeteria, EV charging, shop).
- Do not invent what was purchased or why the payment was made.
- Keep merchant names concise. Preserve the original `code` exactly.
"""


class MissingApiKeyError(RuntimeError):
    pass


def leftover_codes(rows: list[ReportRow]) -> list[str]:
    seen: set[str] = set()
    codes: list[str] = []
    for row in rows:
        if not row.needs_ai or not row.merchant:
            continue
        if row.merchant in seen:
            continue
        seen.add(row.merchant)
        codes.append(row.merchant)
    return codes


def _format_what(merchant: str, category: str) -> str:
    merchant = merchant.strip()
    category = category.strip()
    if merchant and category:
        return f"{merchant} — {category}"
    return merchant or category


def _parse_response(text: str) -> dict[str, tuple[str, str]]:
    payload = text.strip()
    if payload.startswith("```"):
        payload = re_strip_fence(payload)
    data = json.loads(payload)
    mapping: dict[str, tuple[str, str]] = {}
    for item in data.get("results", []):
        code = (item.get("code") or "").strip()
        if not code:
            continue
        mapping[code] = (
            (item.get("merchant") or "").strip(),
            (item.get("category") or "").strip(),
        )
    return mapping


def re_strip_fence(payload: str) -> str:
    lines = payload.splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines)


def enrich_rows(rows: list[ReportRow], *, skip_ai: bool = False) -> list[ReportRow]:
    codes = leftover_codes(rows)
    if not codes or skip_ai:
        return rows

    api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise MissingApiKeyError(
            "ANTHROPIC_API_KEY is not set, but leftover merchant codes need Claude. "
            "Set the key or rerun with --skip-ai."
        )

    try:
        import anthropic
    except ImportError as exc:
        raise MissingApiKeyError(
            "The anthropic package is not installed. pip install -r requirements.txt"
        ) from exc

    model = os.environ.get("ANTHROPIC_MODEL", DEFAULT_MODEL)
    client = anthropic.Anthropic(api_key=api_key)
    user_prompt = json.dumps({"codes": codes}, ensure_ascii=False)
    message = client.messages.create(
        model=model,
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_prompt}],
    )
    text = "".join(block.text for block in message.content if getattr(block, "type", "") == "text")
    mapping = _parse_response(text)

    enriched: list[ReportRow] = []
    for row in rows:
        if not row.needs_ai or row.merchant not in mapping:
            enriched.append(row)
            continue
        merchant, category = mapping[row.merchant]
        what = _format_what(merchant, category) or row.what
        enriched.append(replace(row, what=what, needs_ai=False, what_source="ai"))
    return enriched
