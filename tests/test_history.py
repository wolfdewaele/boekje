from dataclasses import replace
from datetime import date

import httpx

from boekje import history, share
from boekje.extract import ReportRow


def _row(day, merchant="BASIC-FIT BELGIUM BVBA", amount=29.99, what=None, include="No", kind="transfer", **extra):
    return ReportRow(
        date=day,
        description=f"OVERSCHRIJVING {merchant}",
        what=what if what is not None else merchant,
        amount=amount,
        include=include,
        kind=kind,
        merchant=merchant,
        what_source="place" if what is None else "typed",
        **extra,
    )


def test_learn_then_suggest_last_choice():
    history.learn([_row(date(2026, 1, 17), what="Gym membership", include="Yes")])
    [row] = history.apply_history([_row(date(2026, 2, 17))])
    assert row.what == "Gym membership"
    assert row.include == "Yes"
    assert row.what_source == "history"
    assert row.suggested  # only one earlier decision: still shown for review


def test_recurring_with_consistent_choices_is_automatic():
    history.learn(
        [
            _row(date(2026, 1, 17), what="Gym membership", include="Yes"),
            _row(date(2026, 2, 17), what="Gym membership", include="Yes"),
        ]
    )
    [row] = history.apply_history([_row(date(2026, 3, 17), amount=29.99)])
    assert row.recurring
    assert not row.suggested
    assert row.include == "Yes"


def test_relearning_same_report_does_not_double_count():
    rows = [_row(date(2026, 1, 17), what="Gym", include="Yes")]
    history.learn(rows)
    history.learn(rows)
    assert history.stats()["decisions"] == 1


def test_raw_names_memos_and_cash_are_not_learned():
    history.learn(
        [
            _row(date(2026, 1, 1)),  # What is still the raw name
            replace(_row(date(2026, 1, 2), what="note"), what_source="memo"),
            _row(date(2026, 1, 3), what="cash", kind="cash"),
        ]
    )
    assert history.stats()["places"] == 0


def test_recurring_detected_inside_one_file():
    rows = history.apply_history(
        [_row(date(2026, 1, 5), merchant="MOBILE VIKINGS", amount=15), _row(date(2026, 2, 5), merchant="MOBILE VIKINGS", amount=15)]
    )
    assert all(row.recurring for row in rows)


def test_category_habit_suggests_repay_for_claude_guesses():
    history.learn(
        [
            _row(date(2026, 1, d), merchant=f"SHOP {d}", what="Groceries", include="Yes", category="Groceries")
            for d in (1, 2, 3)
        ]
    )
    guess = replace(_row(date(2026, 2, 1), merchant="NEW SHOP"), what_source="ai", category="Groceries", what="Groceries")
    [row] = history.apply_category_habits([guess])
    assert row.include == "Yes"


def test_send_to_parents_marks_rows_sent(monkeypatch):
    share.save_portal("https://example.supabase.co", "anon")
    share._save_session({"email": "me@example.com", "refresh_token": "r1"})
    calls = []

    def fake_post(url, params=None, headers=None, json=None, timeout=None):
        calls.append(("POST", url))
        return httpx.Response(200, json={"access_token": "a", "refresh_token": "r2"})

    def fake_request(method, url, params=None, headers=None, json=None, timeout=None):
        calls.append((method, url, json))
        if url.endswith("/requests"):
            return httpx.Response(201, json=[{"id": "req-1"}])
        return httpx.Response(201, json=json)

    monkeypatch.setattr(share.httpx, "post", fake_post)
    monkeypatch.setattr(share.httpx, "request", fake_request)
    rows = [_row(date(2026, 1, 17), what="Gym", include="Yes"), _row(date(2026, 1, 18), what="Snacks", include="No")]
    result = share.send_request(rows, date(2026, 1, 1), date(2026, 1, 31), note="januari")
    assert result == {"id": "req-1", "count": 1, "total": 29.99}
    items = calls[-1][2]
    assert [item["what"] for item in items] == ["Gym"]
    assert "description" not in items[0]
    assert share.txn_key(rows[0]) in share.load_sent()
    assert share._session()["refresh_token"] == "r2"
    # sending the same expense again is refused
    try:
        share.send_request(rows, date(2026, 1, 1), date(2026, 1, 31))
    except share.ShareError as exc:
        assert "already sent" in str(exc)
    else:
        raise AssertionError("expected ShareError")


def test_send_requires_setup():
    try:
        share.send_request([_row(date(2026, 1, 1), what="x", include="Yes")], date(2026, 1, 1), date(2026, 1, 2))
    except share.ShareError as exc:
        assert "Settings" in str(exc)
    else:
        raise AssertionError("expected ShareError")
