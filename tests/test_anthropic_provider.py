"""Native Messages protocol, provider refusal and no OpenAI STT fallback."""

import json
from dataclasses import replace

import httpx
import pytest

from src.recognize import anthropic_client as adapter
from src.recognize import config, transcribe
from src.recognize.errors import ModelKeyRejected, ModelUnavailable, TranscriptionFailed


def transport(monkeypatch, handler):
    original = httpx.Client
    monkeypatch.setattr(
        adapter.httpx,
        "Client",
        lambda **kwargs: original(**kwargs, transport=httpx.MockTransport(handler)),
    )


def test_native_vision_and_structured_output(monkeypatch):
    def respond(request):
        assert request.url.path == "/v1/messages"
        assert request.headers["x-api-key"] == "synthetic-space-key"
        assert "authorization" not in request.headers
        body = json.loads(request.content)
        assert body["output_config"]["format"]["schema"] == {"type": "object"}
        assert body["messages"][0]["content"][1]["source"]["media_type"] == "image/png"
        return httpx.Response(
            200,
            json={
                "stop_reason": "end_turn",
                "content": [{"type": "text", "text": '{"ok":true}'}],
                "usage": {"input_tokens": 12, "output_tokens": 4},
            },
        )

    transport(monkeypatch, respond)
    payload, usage = adapter.ask(
        "synthetic-space-key",
        "configured-model",
        "instructions",
        "question",
        {"type": "object"},
        [b"\x89PNGsynthetic"],
        1,
    )
    assert payload == {"ok": True}
    assert usage == {"input": 12, "output": 4}


def test_validation_is_read_only_and_rejected_key_does_not_generate(monkeypatch):
    calls = []

    def respond(request):
        calls.append((request.method, request.url.path))
        return httpx.Response(401, json={"error": {"message": "secret must never escape"}})

    transport(monkeypatch, respond)
    with pytest.raises(ModelKeyRejected) as error:
        adapter.verify_key("synthetic-space-key")
    assert calls == [("GET", "/v1/models")]
    assert "secret" not in str(error.value)


def test_truncated_output_is_refused(monkeypatch):
    transport(monkeypatch, lambda r: httpx.Response(200, json={"stop_reason": "max_tokens"}))
    with pytest.raises(ModelUnavailable):
        adapter.ask("synthetic-space-key", "configured-model", "", "", {}, [], 1)


def test_anthropic_voice_never_calls_openai(monkeypatch):
    monkeypatch.setattr(transcribe, "OpenAI", lambda **k: pytest.fail("OpenAI fallback"))
    cfg = replace(
        config.load_recognize_settings({"OPENAI_API_KEY": "synthetic-space-key"}),
        provider="anthropic",
    )
    with pytest.raises(TranscriptionFailed):
        transcribe.transcribe(b"audio", settings=cfg)


def test_dispatch_uses_native_provider_and_records_space_cost(monkeypatch):
    from src.db import model_usage
    from src.domain.model_usage import usage_scope
    from src.recognize import client

    calls = []
    monkeypatch.setenv("ANTHROPIC_MODEL", "contract-model")
    monkeypatch.setattr(client, "_new_client", lambda cfg: pytest.fail("OpenAI fallback"))
    monkeypatch.setattr(model_usage, "record", calls.append)
    transport(
        monkeypatch,
        lambda request: httpx.Response(
            200,
            json={
                "stop_reason": "end_turn",
                "content": [{"type": "text", "text": '{"ok":true}'}],
                "usage": {"input_tokens": 12, "cache_read_input_tokens": 8, "output_tokens": 4},
            },
        ),
    )
    cfg = replace(
        config.load_recognize_settings({"OPENAI_API_KEY": "synthetic-space-key"}),
        provider="anthropic",
        key_owner="space",
    )
    with usage_scope(tenant="RS"):
        result = client.ask_model(
            kind="translate", instructions="", question="", schema={}, photo=None, settings=cfg
        )
    assert result.payload == {"ok": True}
    assert len(calls) == 1
    assert (calls[0].tenant, calls[0].key_owner, calls[0].model) == (
        "RS",
        "space",
        "contract-model",
    )
    assert calls[0].input_tokens == 20


def test_provider_words_cover_registry_and_match_placeholders():
    from string import Formatter

    from src.web.texts import UI_LANGS
    from src.web.texts_space_model_keys import TEXTS

    def fields(value):
        return {field for _, field, _, _ in Formatter().parse(value) if field is not None}

    for translations in TEXTS.values():
        assert set(UI_LANGS) <= set(translations)
        assert all(translations[language].strip() for language in UI_LANGS)
        assert all(
            fields(translations[language]) == fields(translations["en"]) for language in UI_LANGS
        )
