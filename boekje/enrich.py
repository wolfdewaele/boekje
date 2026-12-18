"""Ask Claude who was paid and what was most likely bought.

For every expense that only shows a raw shop code or a name (no memo of your
own, no saved place), Claude identifies the company (searching the web when it
does not recognise the name) and guesses the purchase from the kind of
business, the amount and the date. Answers are remembered on this computer in
lookups.json, so the same shop is never looked up twice.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import replace
from pathlib import Path

from boekje import free_lookup
from boekje.apikey import get_api_key
from boekje.categories import place_key
from boekje.device import lookups_path
from boekje.extract import ReportRow

DEFAULT_MODEL = "claude-opus-5-5"
# Models that accept the server-side refusal fallback ("fallbacks": "default").
FALLBACK_MODELS = {
    "claude-opus-5-5",
    "claude-opus-5",
    "claude-sonnet-5-5",
    "claude-fable-5-1",
    "claude-fable-5-2",
}
FALLBACK_BETA = "server-side-fallback-2026-07-01"
BATCH_SIZE = 20
MAX_EXAMPLES = 3
CONFIDENCE = ("high", "medium", "low")

SYSTEM_PROMPT = """\
You help someone in Belgium remember what they paid for. They exported their \
KBC bank account and want, for every payment, the company that was paid and a \
short guess of what they bought, so they can ask for the money back.

You get payment groups. Each has an `id`, the raw `shop_text` the bank shows \
(for card payments a terminal code such as "CCV*CAFETARIA CAMPUS A BE \
ZWIJNAARDE"; for transfers and direct debits the name of the receiver), the \
payment `kind`, and a few examples with date, amount in euro and the bank's \
description.

For every id return:
- company: the real business name, readable and properly capitalised, with the \
town when it helps (e.g. "ChargePoint", "Delhaize Zedelgem", "Basic-Fit"). \
Payment-processor prefixes such as CCV*, SumUp*, SQ*, ZTL*, PAYPAL*, Mollie, \
Worldline or Stripe are not the business; the name after them usually is. \
Postcodes like BE9000 and city names are locations, not part of the name. For a \
private person, give their name. If you really cannot tell, give the most \
readable version of the raw text.
- what: your best guess of what was bought, 2 to 6 words in plain English, \
specific when the business and amount allow it ("Groceries", "EV charging", \
"Lunch at the campus cafeteria", "Gym membership", "Mobile phone plan", \
"Car insurance", "Bread and pastries"). For a private person write \
"Payment to <name>".
- category: one or two words, such as Groceries, Food & drink, Transport, \
Charging, Shopping, Health, Sport, Subscriptions, Insurance, Housing, Person.
- confidence: "high" when you know the business and what it sells, "medium" \
when you know the business but the purchase is a guess, "low" when you are \
unsure who was paid.

Search the web only for names you do not recognise; well-known chains need no \
search. Do not invent precise items you cannot know: prefer "Groceries" over a \
made-up shopping list. When you are done, call record_lookups once, with one \
result for every id you were given."""

RECORD_TOOL = {
    "name": "record_lookups",
    "description": "Save the company and purchase guess for every payment group. Call it once, at the end.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["results"],
        "properties": {
            "results": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["id", "company", "what", "category", "confidence"],
                    "properties": {
                        "id": {"type": "string"},
                        "company": {"type": "string"},
                        "what": {"type": "string"},
                        "category": {"type": "string"},
                        "confidence": {"type": "string", "enum": list(CONFIDENCE)},
                    },
                },
            }
        },
    },
}

CARD_TAIL_RE = re.compile(r"\s+(?:MET\s+KBC-?DEBETKAART|WITH\s+KBC\s+DEBIT\s+CARD).*$", re.IGNORECASE)
CARD_NUMBER_RE = re.compile(r"\b\d{4}\s?\d{2}X{2}\s?X{4}\s?\d{4}\b", re.IGNORECASE)
IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[0-9A-Z]{4}){2,7}(?:\s?[0-9A-Z]{1,3})?\b")


class MissingApiKeyError(RuntimeError):
    pass


class LookupFailed(RuntimeError):
    pass


# ---------------------------------------------------------------- candidates

def lookup_candidate(row: ReportRow) -> bool:
    """Expenses whose What is still only the shop/person name, or marked unknown."""
    if row.incoming or row.kind == "cash" or row.is_internal_transfer:
        return False
    if not row.merchant:
        return False
    return row.what_source in {"place", "unknown"}


def leftover_codes(rows: list[ReportRow]) -> list[str]:
    """Card-terminal codes that are not a recognisable brand (shown as 'Merchant code')."""
    seen: set[str] = set()
    codes: list[str] = []
    for row in rows:
        if not row.needs_ai or not row.merchant or row.merchant in seen:
            continue
        seen.add(row.merchant)
        codes.append(row.merchant)
    return codes


def pending_lookups(rows: list[ReportRow]) -> int:
    return len({place_key(row.merchant) for row in rows if lookup_candidate(row)})


def clean_description(text: str) -> str:
    """Drop card numbers and account numbers before anything leaves this computer."""
    cleaned = CARD_TAIL_RE.sub("", text or "")
    cleaned = CARD_NUMBER_RE.sub("", cleaned)
    cleaned = IBAN_RE.sub("[account]", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def build_items(rows: list[ReportRow]) -> list[dict]:
    groups: dict[str, dict] = {}
    for row in rows:
        if not lookup_candidate(row):
            continue
        key = place_key(row.merchant)
        group = groups.setdefault(
            key,
            {"id": key, "shop_text": row.merchant, "kind": row.kind or "other", "examples": []},
        )
        if len(group["examples"]) < MAX_EXAMPLES:
            group["examples"].append(
                {
                    "date": row.date.isoformat(),
                    "amount_eur": round(row.amount, 2),
                    "bank_text": clean_description(row.description),
                }
            )
    return list(groups.values())


# --------------------------------------------------------------------- cache

def load_cache(path: Path | None = None) -> dict[str, dict]:
    store = path or lookups_path()
    if not store.exists():
        return {}
    try:
        data = json.loads(store.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): v for k, v in data.items() if isinstance(v, dict) and v.get("what")}


def save_cache(cache: dict[str, dict], path: Path | None = None) -> None:
    store = path or lookups_path()
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps(cache, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _normalize_result(item: dict) -> dict | None:
    if not isinstance(item, dict):
        return None
    what = str(item.get("what") or "").strip()
    if not what:
        return None
    confidence = str(item.get("confidence") or "").strip().lower()
    return {
        "company": str(item.get("company") or "").strip(),
        "what": what,
        "category": str(item.get("category") or "").strip(),
        "confidence": confidence if confidence in CONFIDENCE else "low",
    }


def apply_lookups(rows: list[ReportRow], found: dict[str, dict]) -> list[ReportRow]:
    if not found:
        return rows
    updated: list[ReportRow] = []
    for row in rows:
        result = found.get(place_key(row.merchant)) if lookup_candidate(row) else None
        if not result:
            updated.append(row)
            continue
        updated.append(
            replace(
                row,
                what=result["what"],
                company=result.get("company", ""),
                confidence=result.get("confidence", ""),
                category=result.get("category", "") or row.category,
                needs_ai=False,
                what_source="ai",
                suggested=True,
            )
        )
    return updated


def apply_cached(rows: list[ReportRow], path: Path | None = None) -> list[ReportRow]:
    """Fill in earlier Claude answers without going online."""
    return apply_lookups(rows, load_cache(path))


# --------------------------------------------------------------------- Claude

def _model() -> str:
    return os.environ.get("ANTHROPIC_MODEL", "").strip() or DEFAULT_MODEL


def provider(api_key: str | None = None) -> dict:
    """Who answers the lookups: Claude when a Claude key is set, else the free Gemini option."""
    key = api_key if api_key is not None else get_api_key()
    if key:
        return {"name": "Claude", "model": _model(), "web_search": True}
    if free_lookup.gemini_key():
        return {"name": "Gemini", "model": free_lookup.gemini_model(), "web_search": bool(free_lookup.tavily_key())}
    return {"name": "Claude", "model": _model(), "web_search": False}


def _lookup_free(todo: list[dict], stats: dict) -> list[dict]:
    """Free option: Tavily web results + Gemini. Returns raw results; errors go into stats."""
    raw: list[dict] = []
    key = free_lookup.gemini_key()
    for start in range(0, len(todo), BATCH_SIZE):
        batch = free_lookup.add_search_results(todo[start : start + BATCH_SIZE], free_lookup.tavily_key())
        stats["asked"] += len(batch)
        try:
            text = free_lookup.ask_gemini(SYSTEM_PROMPT, batch, key)
        except free_lookup.FreeLookupError as exc:
            stats["error"] = str(exc)
            break
        results = _parse_text_results(text)
        if not results:
            stats["error"] = "Gemini did not return any results. Try again."
            break
        raw.extend(results)
    return raw


def _web_search_tool(model: str) -> dict:
    # Dynamic-filtering web search needs Claude 4.6 or later.
    legacy = model.startswith(("claude-3", "claude-haiku-4-5", "claude-sonnet-4-5", "claude-opus-4-5", "claude-opus-4-1", "claude-sonnet-4-", "claude-opus-4-0"))
    if model.startswith("claude-sonnet-4-6"):
        legacy = False
    return {
        "type": "web_search_20250305" if legacy else "web_search_20260318",
        "name": "web_search",
        "max_uses": 8,
    }


def _make_client(api_key: str):
    try:
        import anthropic
    except ImportError as exc:  # pragma: no cover - requirements install it
        raise MissingApiKeyError(
            "The anthropic package is not installed. Start Boekje with the Start file so it installs."
        ) from exc
    if not api_key:
        from boekje import cloud

        if cloud.enabled():
            raise MissingApiKeyError(
                "No lookup key is set for the website. Add ANTHROPIC_API_KEY or GEMINI_API_KEY in Vercel (see WEBSITE.md)."
            )
        raise MissingApiKeyError(
            "Add your Claude API key first: click Settings and paste it under “Claude”."
        )
    return anthropic, anthropic.Anthropic(api_key=api_key, timeout=180.0, max_retries=2)


def _friendly_error(anthropic, exc: Exception, model: str) -> LookupFailed:
    if isinstance(exc, anthropic.AuthenticationError):
        return LookupFailed("Claude did not accept the API key. Check it under Settings.")
    if isinstance(exc, anthropic.PermissionDeniedError):
        return LookupFailed("This API key is not allowed to use Claude. Check your Claude Console account.")
    if isinstance(exc, anthropic.NotFoundError):
        return LookupFailed(f"The model {model} is not available for this API key.")
    if isinstance(exc, anthropic.RateLimitError):
        return LookupFailed("Claude is busy right now. Try again in a minute.")
    if isinstance(exc, anthropic.APIConnectionError):
        return LookupFailed("Could not reach Claude. Check your internet connection.")
    if isinstance(exc, anthropic.APIStatusError):
        message = getattr(exc, "message", "") or str(exc)
        if "credit balance" in message.lower():
            return LookupFailed("Your Claude account has no credit left. Top it up in the Claude Console.")
        return LookupFailed(f"Claude answered with an error: {message}")
    return LookupFailed(f"Claude lookup failed: {exc}")


def _parse_text_results(text: str) -> list[dict]:
    match = re.search(r"\{.*\}", text or "", re.DOTALL)
    if not match:
        return []
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return []
    results = data.get("results") if isinstance(data, dict) else None
    return results if isinstance(results, list) else []


def _results_from(message) -> list[dict] | None:
    for block in message.content:
        if getattr(block, "type", "") == "tool_use" and getattr(block, "name", "") == "record_lookups":
            payload = block.input if isinstance(block.input, dict) else {}
            results = payload.get("results")
            return results if isinstance(results, list) else []
    text = "".join(getattr(b, "text", "") for b in message.content if getattr(b, "type", "") == "text")
    results = _parse_text_results(text)
    return results or None


def _ask_claude(anthropic, client, items: list[dict], model: str, *, web_search: bool) -> list[dict]:
    tools = [_web_search_tool(model), RECORD_TOOL] if web_search else [RECORD_TOOL]
    messages: list[dict] = [
        {
            "role": "user",
            "content": "Identify these payments and call record_lookups:\n"
            + json.dumps({"payments": items}, ensure_ascii=False, indent=1),
        }
    ]
    request = {
        "model": model,
        "max_tokens": 16000,
        "system": SYSTEM_PROMPT,
        "tools": tools,
        "tool_choice": {"type": "auto"},
    }
    if model in FALLBACK_MODELS:
        request["betas"] = [FALLBACK_BETA]
        request["fallbacks"] = "default"

    for _ in range(6):
        if "betas" in request:
            message = client.beta.messages.create(messages=messages, **request)
        else:
            message = client.messages.create(messages=messages, **request)
        if message.stop_reason == "refusal":
            raise LookupFailed("Claude declined to look these payments up.")
        results = _results_from(message)
        if results is not None:
            return results
        messages.append({"role": "assistant", "content": message.content})
        if message.stop_reason != "pause_turn":
            # Finished without recording: nudge once more.
            messages.append({"role": "user", "content": "Now call record_lookups with one result per id."})
    raise LookupFailed("Claude did not return any results. Try again.")


def lookup_rows(
    rows: list[ReportRow],
    *,
    force: bool = False,
    api_key: str | None = None,
    cache_path: Path | None = None,
) -> tuple[list[ReportRow], dict]:
    """Fill What/company for every candidate row. Never raises for API trouble:
    the error is returned in stats so the report keeps working."""
    cache = load_cache(cache_path)
    items = build_items(rows)
    stats = {"asked": 0, "found": 0, "from_cache": 0, "error": None}
    found: dict[str, dict] = {}

    todo: list[dict] = []
    for item in items:
        if not force and item["id"] in cache:
            found[item["id"]] = cache[item["id"]]
            stats["from_cache"] += 1
        else:
            todo.append(item)

    key = api_key if api_key is not None else get_api_key()
    if todo and not key and free_lookup.gemini_key():
        wanted = {item["id"] for item in todo}
        for item in _lookup_free(todo, stats):
            result = _normalize_result(item)
            item_id = str(item.get("id") or "").strip() if isinstance(item, dict) else ""
            if result and item_id in wanted:
                found[item_id] = result
                cache[item_id] = result
                stats["found"] += 1
        save_cache(cache, cache_path)
        return apply_lookups(rows, found), stats

    if todo:
        anthropic, client = _make_client(key)
        model = _model()
        web_search = os.environ.get("BOEKJE_WEB_SEARCH", "1").strip().lower() not in {"0", "false", "no", "off"}
        for start in range(0, len(todo), BATCH_SIZE):
            batch = todo[start : start + BATCH_SIZE]
            stats["asked"] += len(batch)
            try:
                try:
                    raw = _ask_claude(anthropic, client, batch, model, web_search=web_search)
                except anthropic.BadRequestError as exc:
                    if not web_search or "web_search" not in str(exc).lower():
                        raise
                    # Web search is switched off for this organisation: go without it.
                    web_search = False
                    raw = _ask_claude(anthropic, client, batch, model, web_search=False)
            except LookupFailed as exc:
                stats["error"] = str(exc)
                break
            except Exception as exc:  # noqa: BLE001 - any SDK/network error becomes a message
                stats["error"] = str(_friendly_error(anthropic, exc, model))
                break
            wanted = {item["id"] for item in batch}
            for item in raw:
                result = _normalize_result(item)
                item_id = str(item.get("id") or "").strip() if isinstance(item, dict) else ""
                if result and item_id in wanted:
                    found[item_id] = result
                    cache[item_id] = result
                    stats["found"] += 1
        save_cache(cache, cache_path)

    return apply_lookups(rows, found), stats


def enrich_rows(rows: list[ReportRow], *, skip_ai: bool = False) -> list[ReportRow]:
    """Pipeline step: always reuse earlier answers; ask Claude unless skip_ai."""
    if skip_ai:
        return apply_cached(rows)
    updated, stats = lookup_rows(rows)
    if stats["error"]:
        raise LookupFailed(stats["error"])
    return updated
