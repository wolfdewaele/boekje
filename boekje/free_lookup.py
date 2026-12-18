"""The free lookup: Tavily searches the web, Google Gemini (free tier) reads it.

Used when no Claude key is set but GEMINI_API_KEY is. For every unknown shop
Boekje runs one Tavily search (about 1,000 free searches a month) and hands
the top results to Gemini, which answers in the same format as Claude.
Without TAVILY_API_KEY, Gemini guesses from what it already knows.

Only shop names, dates, amounts and bank text without card or account
numbers are sent. Google may use free-tier data to improve its products.
"""

from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor

import httpx

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
TAVILY_URL = "https://api.tavily.com/search"
TIMEOUT = 60.0
SNIPPET = 300


class FreeLookupError(RuntimeError):
    pass


def gemini_key() -> str:
    return os.environ.get("GEMINI_API_KEY", "").strip()


def tavily_key() -> str:
    return os.environ.get("TAVILY_API_KEY", "").strip()


def gemini_model() -> str:
    return os.environ.get("GEMINI_MODEL", "").strip() or DEFAULT_GEMINI_MODEL


# --------------------------------------------------------------------- search

def _query(item: dict) -> str:
    shop = str(item.get("shop_text") or "").strip()
    for prefix in ("CCV*", "SUMUP *", "SUMUP*", "SQ *", "SQ*", "ZTL*", "PAYPAL *", "PAYPAL*"):
        if shop.upper().startswith(prefix):
            shop = shop[len(prefix):].strip()
    return f"{shop} Belgium"


def search_shop(item: dict, key: str) -> list[dict]:
    """One basic Tavily search (1 credit). Errors just mean: no web results."""
    try:
        response = httpx.post(
            TAVILY_URL,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={"query": _query(item), "search_depth": "basic", "max_results": 3},
            timeout=20.0,
        )
    except httpx.HTTPError:
        return []
    if response.status_code != 200:
        return []
    results = response.json().get("results") or []
    return [
        {
            "title": str(r.get("title") or "")[:120],
            "url": str(r.get("url") or ""),
            "text": str(r.get("content") or "")[:SNIPPET],
        }
        for r in results[:3]
        if isinstance(r, dict)
    ]


def add_search_results(items: list[dict], key: str) -> list[dict]:
    if not key:
        return items
    with ThreadPoolExecutor(max_workers=4) as pool:
        found = list(pool.map(lambda item: search_shop(item, key), items))
    return [{**item, "web_results": web} if web else item for item, web in zip(items, found)]


# --------------------------------------------------------------------- Gemini

def _prompt(system: str, items: list[dict]) -> str:
    system = system.split("When you are done, call record_lookups")[0].strip()
    return (
        f"{system}\n\n"
        "Some payment groups include `web_results` from a web search for the shop name; "
        "use them when they clearly match, ignore them when they do not.\n\n"
        "Answer with JSON only, no other text, in exactly this shape:\n"
        '{"results": [{"id": "...", "company": "...", "what": "...", "category": "...", '
        '"confidence": "high|medium|low"}]}\n'
        "with one result for every id.\n\n"
        + json.dumps({"payments": items}, ensure_ascii=False, indent=1)
    )


def _error_text(response: httpx.Response) -> str:
    try:
        return str(response.json().get("error", {}).get("message") or response.text)
    except ValueError:
        return response.text


def ask_gemini(system: str, items: list[dict], key: str, model: str | None = None) -> str:
    """Return Gemini's raw text answer (expected to be the JSON above)."""
    model = model or gemini_model()
    try:
        response = httpx.post(
            GEMINI_URL.format(model=model),
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},
            json={"contents": [{"role": "user", "parts": [{"text": _prompt(system, items)}]}]},
            timeout=TIMEOUT,
        )
    except httpx.HTTPError as exc:
        raise FreeLookupError("Could not reach Gemini. Check your internet connection.") from exc
    if response.status_code in (400, 401, 403) and "key" in _error_text(response).lower():
        raise FreeLookupError("Gemini did not accept the API key. Check GEMINI_API_KEY.")
    if response.status_code == 404:
        raise FreeLookupError(f"The Gemini model {model} is not available. Set GEMINI_MODEL to another one.")
    if response.status_code == 429:
        raise FreeLookupError("Gemini's free limit is used up for now. Try again later (it resets daily).")
    if response.status_code >= 400:
        raise FreeLookupError(f"Gemini answered with an error: {_error_text(response)[:200]}")
    data = response.json()
    candidates = data.get("candidates") or []
    if not candidates:
        raise FreeLookupError("Gemini declined to look these payments up.")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    return "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict) and not p.get("thought"))
