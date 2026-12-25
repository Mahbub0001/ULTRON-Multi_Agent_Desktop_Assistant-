"""Tests for Gemini client reuse, dead-model cooldowns, and ladder hygiene."""

from __future__ import annotations

from core import gemini


def test_dead_models_not_at_front_of_ladders():
    for tier in (gemini.FAST, gemini.SMART, gemini.SEARCH, gemini.REASONING):
        ladder = gemini._LADDERS[tier]
        assert ladder[0] == "gemini-2.5-flash"
        assert "gemini-2.5-flash-lite" not in ladder
        assert "gemini-flash-latest" not in ladder


def test_client_is_reused_for_same_key_and_timeout(monkeypatch):
    created = []

    class FakeClient:
        def __init__(self, api_key, http_options):
            created.append((api_key, http_options.timeout))

    import google.genai as genai_mod
    monkeypatch.setattr(genai_mod, "Client", FakeClient)
    gemini._clients.clear()

    c1 = gemini.client(timeout_ms=10_000, key="test-key-123")
    c2 = gemini.client(timeout_ms=10_000, key="test-key-123")
    assert c1 is c2
    assert len(created) == 1


def test_404_and_503_trigger_cooldown(monkeypatch):
    gemini._cooldown.clear()
    calls = []

    class FakeModels:
        def generate_content(self, model, contents, config=None):
            calls.append(model)
            if model == "dead-model":
                raise RuntimeError("404 NOT_FOUND: model removed")
            if model == "down-model":
                raise RuntimeError("503 UNAVAILABLE: high demand")
            return gemini._Reply("OK")

    class FakeClient:
        models = FakeModels()

    monkeypatch.setattr(gemini, "client", lambda timeout_ms=10000, key="": FakeClient())
    monkeypatch.setitem(gemini._LADDERS, "probe", ("dead-model", "down-model", "good-model"))

    r1 = gemini.call("hi", tier="probe", key="k")
    assert r1.text == "OK"
    assert calls == ["dead-model", "down-model", "good-model"]
    assert gemini._cooling("dead-model") is True
    assert gemini._cooling("down-model") is True

    calls.clear()
    r2 = gemini.call("hi", tier="probe", key="k")
    assert r2.text == "OK"
    assert calls == ["good-model"]  # dead & down skipped immediately!
