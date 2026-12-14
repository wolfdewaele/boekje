from datetime import date
from pathlib import Path
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from boekje import enrich
from boekje.enrich import (
    build_items,
    clean_description,
    lookup_candidate,
    lookup_rows,
    pending_lookups,
)
from boekje.extract import prepare_rows
from boekje.parse import filter_transactions, load_transactions

FIXTURE = Path(__file__).parent / "fixtures" / "sample.csv"


def _rows():
    return prepare_rows(
        filter_transactions(load_transactions(FIXTURE), date(2026, 4, 1), date(2026, 5, 31))
    )


class FakeMessages:
    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def _tool_answer(results):
    return SimpleNamespace(
        stop_reason="tool_use",
        content=[SimpleNamespace(type="tool_use", name="record_lookups", input={"results": results})],
    )


def _fake(monkeypatch, answers):
    messages = FakeMessages(answers)
    client = SimpleNamespace(messages=messages, beta=SimpleNamespace(messages=messages))
    monkeypatch.setattr(enrich, "_make_client", lambda key: (anthropic, client))
    return messages


def _answer_everything(items):
    return [
        {"id": item["id"], "company": item["shop_text"].title(), "what": f"Guess {n}", "category": "Shopping", "confidence": "medium"}
        for n, item in enumerate(items)
    ]


def test_candidates_cover_cards_transfers_and_unknown_but_not_cash_memo_or_incoming():
    rows = _rows()
    picked = [row for row in rows if lookup_candidate(row)]
    merchants = {row.merchant for row in picked}
    assert "CHARGEPOINT BE1047 BRUXELLES" in merchants  # leftover card code
    assert any("DELHAIZE" in m for m in merchants)  # known brand still gets a clean name
    assert "KBC VERZEKERINGEN NV" in merchants  # standing order
    assert any(row.what_source == "unknown" for row in picked)  # "no clue" memo
    assert not any(row.kind == "cash" for row in picked)
    assert not any(row.incoming for row in picked)
    assert not any(row.what_source == "memo" for row in picked)


def test_items_are_grouped_per_shop_and_scrubbed():
    items = build_items(_rows())
    ids = [item["id"] for item in items]
    assert len(ids) == len(set(ids))
    for item in items:
        for example in item["examples"]:
            assert "XXXX" not in example["bank_text"]
            assert "KBC-DEBETKAART" not in example["bank_text"]
    text = clean_description(
        "DOORLOPENDE BETALINGSOPDRACHT 01-05 OVERSCHRIJVING NAAR BE00 0000 0000 0000 BANKIER"
    )
    assert "BE00" not in text and "[account]" in text


def test_lookup_fills_company_and_guess_and_caches(monkeypatch, tmp_path):
    rows = _rows()
    items = build_items(rows)
    messages = _fake(monkeypatch, [_tool_answer(_answer_everything(items))])
    updated, stats = lookup_rows(rows, api_key="sk-ant-test")
    assert stats["error"] is None
    assert stats["found"] == len(items)
    charge = next(r for r in updated if "CHARGEPOINT" in r.merchant)
    assert charge.what_source == "ai"
    assert charge.what.startswith("Guess")
    assert charge.company == "Chargepoint Be1047 Bruxelles"
    assert pending_lookups(updated) == 0
    # default model gets the refusal fallback beta
    assert messages.calls[0]["model"] == "claude-opus-5-5"
    assert messages.calls[0]["fallbacks"] == "default"
    assert any(tool.get("name") == "web_search" for tool in messages.calls[0]["tools"])

    # second run: everything comes from the cache, no API call
    _fake(monkeypatch, [])
    again, stats2 = lookup_rows(rows, api_key="sk-ant-test")
    assert stats2["from_cache"] == len(items)
    assert stats2["asked"] == 0
    assert next(r for r in again if "CHARGEPOINT" in r.merchant).what == charge.what


def test_pause_turn_is_continued(monkeypatch):
    rows = _rows()
    items = build_items(rows)
    paused = SimpleNamespace(stop_reason="pause_turn", content=[SimpleNamespace(type="text", text="searching")])
    messages = _fake(monkeypatch, [paused, _tool_answer(_answer_everything(items))])
    _, stats = lookup_rows(rows, api_key="sk-ant-test")
    assert stats["error"] is None
    assert len(messages.calls) == 2
    assert messages.calls[1]["messages"][-1]["role"] == "assistant"


def test_api_errors_become_a_message_not_a_crash(monkeypatch):
    rows = _rows()
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    _fake(monkeypatch, [anthropic.APIConnectionError(request=request)])
    updated, stats = lookup_rows(rows, api_key="sk-ant-test")
    assert "internet" in stats["error"]
    assert [r.what for r in updated] == [r.what for r in rows]


def test_missing_key_is_reported(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(enrich.MissingApiKeyError):
        lookup_rows(_rows(), api_key="")


def test_bad_items_are_ignored(monkeypatch):
    rows = _rows()
    _fake(monkeypatch, [_tool_answer([{"id": "NOT A SHOP", "company": "x", "what": "y", "category": "", "confidence": "high"}, {"id": "", "what": ""}])])
    updated, stats = lookup_rows(rows, api_key="sk-ant-test")
    assert stats["found"] == 0
    assert not any(r.what_source == "ai" for r in updated)
