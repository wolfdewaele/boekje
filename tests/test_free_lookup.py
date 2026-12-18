"""The free lookup option: Tavily web search + Gemini, used when no Claude key is set."""

import json as jsonlib
from datetime import date
from pathlib import Path

import httpx
import pytest

from boekje import enrich, free_lookup
from boekje.apikey import key_status
from boekje.enrich import build_items, lookup_rows
from boekje.extract import prepare_rows
from boekje.parse import filter_transactions, load_transactions

FIXTURE = Path(__file__).parent / "fixtures" / "sample.csv"


def _rows():
    return prepare_rows(filter_transactions(load_transactions(FIXTURE), date(2026, 4, 1), date(2026, 5, 31)))


class FakeWeb:
    def __init__(self, gemini_status=200):
        self.gemini_status = gemini_status
        self.searches = []
        self.prompts = []

    def __call__(self, url, headers=None, json=None, timeout=None):
        request = httpx.Request("POST", url)
        if url == free_lookup.TAVILY_URL:
            assert headers["Authorization"] == "Bearer tvly-test"
            self.searches.append(json["query"])
            return httpx.Response(
                200,
                json={"results": [{"title": "Shop site", "url": "https://shop.example", "content": "A bakery in Gent."}]},
                request=request,
            )
        assert url.startswith("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent")
        assert headers["x-goog-api-key"] == "gem-test"
        prompt = json["contents"][0]["parts"][0]["text"]
        self.prompts.append(prompt)
        if self.gemini_status != 200:
            return httpx.Response(self.gemini_status, json={"error": {"message": "quota"}}, request=request)
        payments = jsonlib.loads(prompt[prompt.index('{\n "payments"'):])["payments"]
        answer = {
            "results": [
                {"id": p["id"], "company": "Bakkerij " + p["id"][:4], "what": "Bread", "category": "Food & drink", "confidence": "medium"}
                for p in payments
            ]
        }
        text = "```json\n" + jsonlib.dumps(answer) + "\n```"
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]}, request=request)


@pytest.fixture
def free(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "gem-test")
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")
    web = FakeWeb()
    monkeypatch.setattr(httpx, "post", web)
    return web


def test_free_option_fills_rows_with_web_results(free, tmp_path):
    rows = _rows()
    items = build_items(rows)
    assert items
    updated, stats = lookup_rows(rows, api_key="", cache_path=tmp_path / "lookups.json")
    assert stats["error"] is None
    assert stats["found"] == len(items)
    assert len(free.searches) == len(items)
    assert all(q.endswith(" Belgium") for q in free.searches)
    assert '"web_results"' in free.prompts[0]
    assert "record_lookups" not in free.prompts[0]
    filled = [r for r in updated if r.what_source == "ai"]
    assert filled and all(r.what == "Bread" and r.suggested for r in filled)
    # Cached: asking again costs nothing.
    again, stats2 = lookup_rows(rows, api_key="", cache_path=tmp_path / "lookups.json")
    assert stats2["from_cache"] == len(items) and len(free.prompts) == 1


def test_free_option_without_tavily_skips_search(free, monkeypatch, tmp_path):
    monkeypatch.delenv("TAVILY_API_KEY")
    _, stats = lookup_rows(_rows(), api_key="", cache_path=tmp_path / "l.json")
    assert stats["error"] is None and stats["found"] > 0
    assert free.searches == []
    assert '"web_results"' not in free.prompts[0]


def test_gemini_quota_becomes_a_message(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "gem-test")
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.setattr(httpx, "post", FakeWeb(gemini_status=429))
    rows = _rows()
    updated, stats = lookup_rows(rows, api_key="", cache_path=tmp_path / "l.json")
    assert "free limit" in stats["error"]
    assert updated == rows


def test_claude_key_wins_over_gemini(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "gem-test")
    assert enrich.provider("sk-ant-x")["name"] == "Claude"
    assert enrich.provider("")["name"] == "Gemini"


def test_key_status_counts_the_free_option(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert key_status(tmp_path / "s.json")["has_key"] is False
    monkeypatch.setenv("GEMINI_API_KEY", "gem-test")
    assert key_status(tmp_path / "s.json") == {"has_key": True, "source": "env", "hint": "free"}


def test_search_query_drops_payment_prefix():
    assert free_lookup._query({"shop_text": "CCV*BAKKERIJ JANSSENS"}) == "BAKKERIJ JANSSENS Belgium"
