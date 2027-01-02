"""Synthetic HTTP contract, tenant authorization, explicit capabilities and accounting."""

import json
from dataclasses import replace
from datetime import UTC, datetime

import httpx
import pytest
from test_web_space_model_keys import screen  # noqa: F401
from web_harness import СВОЙ

from src.db import model_connections, model_key, model_usage, service_keys
from src.domain.model_usage import usage_scope
from src.recognize import client, config, transcribe
from src.recognize import deepseek_client as adapter
from src.recognize.errors import ModelKeyRejected, ModelUnavailable, TranscriptionFailed
from src.recognize.pricing import estimate_cost
from src.web import space_model_keys

SCHEMA = {
    "type": "object",
    "required": ["result"],
    "properties": {"result": {"type": "string", "enum": ["ok"]}},
    "additionalProperties": False,
}


def wire(monkeypatch, handler):
    original = httpx.Client

    def create(**kwargs):
        assert kwargs["base_url"] == "https://api.deepseek.com"
        assert kwargs["follow_redirects"] is False
        assert 0 < kwargs["timeout"] <= 60
        return original(**kwargs, transport=httpx.MockTransport(handler))

    monkeypatch.setattr(adapter.httpx, "Client", create)


def response(content='{"result":"ok"}', finish="stop", **message):
    return {
        "choices": [{"finish_reason": finish, "message": {"content": content, **message}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 4},
    }


def test_text_dispatch_and_accounting(monkeypatch):
    calls = []

    def handler(request):
        assert str(request.url) == "https://api.deepseek.com/chat/completions"
        assert request.headers["authorization"] == "Bearer sk-synthetic"
        body = json.loads(request.content)
        assert body["model"] == "deepseek-v4-pro"
        assert body["response_format"] == {"type": "json_object"}
        assert body["thinking"] == {"type": "disabled"}
        assert (
            not {"store", "instructions", "input", "output_config", "reasoning_effort"}
            & body.keys()
        )
        assert json.dumps(SCHEMA) in body["messages"][0]["content"]
        return httpx.Response(200, json=response())

    wire(monkeypatch, handler)
    monkeypatch.setattr(client, "_new_client", lambda *a: pytest.fail("OpenAI fallback"))
    monkeypatch.setattr(model_usage, "record", calls.append)
    cfg = replace(
        config.load_recognize_settings({"OPENAI_API_KEY": "sk-synthetic"}),
        provider="deepseek",
        key_owner="space",
    )
    with usage_scope(tenant="RS"):
        answer = client.ask_model(
            kind="translate",
            instructions="",
            question="words",
            schema=SCHEMA,
            photo=None,
            settings=cfg,
        )
    assert answer.payload == {"result": "ok"}
    assert (calls[0].tenant, calls[0].provider, calls[0].model, calls[0].key_owner) == (
        "RS",
        "deepseek",
        "deepseek-v4-pro",
        "space",
    )
    assert calls[0].input_tokens == 10
    assert estimate_cost(calls[0].model, input_tokens=10, output_tokens=4) is None


@pytest.mark.parametrize(
    "data",
    [
        response(""),
        response("   "),
        response("{"),
        response("[]"),
        response('{"result":"wrong"}'),
        response('{"result":"ok","extra":1}'),
        response(finish="length"),
        response(refusal="refused"),
        {},
        {"choices": []},
    ],
)
def test_invalid_or_refused_response(monkeypatch, data):
    wire(monkeypatch, lambda r: httpx.Response(200, json=data))
    with pytest.raises(ModelUnavailable):
        adapter.ask("synthetic", "deepseek-v4-pro", "", "", SCHEMA, [], 1)


@pytest.mark.parametrize(
    "status,error",
    [
        (401, ModelKeyRejected),
        (403, ModelKeyRejected),
        (302, ModelUnavailable),
        (429, ModelUnavailable),
        (500, ModelUnavailable),
    ],
)
def test_readonly_key_check_no_redirect_or_secret_echo(monkeypatch, status, error):
    calls = []

    def handler(request):
        calls.append((request.method, request.url.path))
        return httpx.Response(
            status, headers={"Location": "https://other.invalid"}, json={"error": "sk-synthetic"}
        )

    wire(monkeypatch, handler)
    with pytest.raises(error) as exc:
        adapter.verify_key("sk-synthetic")
    assert "sk-synthetic" not in str(exc.value)
    assert calls == [("GET", "/models")]


def test_photo_and_voice_refuse_without_network(monkeypatch):
    monkeypatch.setattr(adapter, "_request", lambda *a, **k: pytest.fail("network"))
    cfg = replace(
        config.load_recognize_settings({"OPENAI_API_KEY": "synthetic"}), provider="deepseek"
    )
    with usage_scope(tenant="RS"), pytest.raises(ModelUnavailable):
        client.ask_model(
            kind="recognize", instructions="", question="", schema={}, photo=b"photo", settings=cfg
        )
    with pytest.raises(TranscriptionFailed):
        transcribe.transcribe(b"audio", settings=cfg)


def test_deepseek_save_uses_explicit_provider_and_preserves_old_on_failure(screen, monkeypatch):  # noqa: F811
    login, calls = screen
    web = login("RS", "admin")
    monkeypatch.setattr(
        model_key, "save", lambda tenant, value, **kw: calls.append((tenant, kw["provider"]))
    )
    wire(monkeypatch, lambda r: httpx.Response(200, json={"data": []}))
    form = {"code": "RS", "provider": "deepseek", "secret_api_key": "sk-synthetic"}
    assert (
        web.post("/users/spaces/model-key/save", data=form, headers={"Origin": СВОЙ}).status_code
        == 200
    )
    assert calls == [("RS", "deepseek")]
    calls.clear()

    def wire_failure(*a, **k):
        raise ModelKeyRejected("rejected")

    monkeypatch.setattr(space_model_keys, "verify", wire_failure)
    assert (
        web.post("/users/spaces/model-key/save", data=form, headers={"Origin": СВОЙ}).status_code
        == 400
    )
    assert calls == []
    assert (
        web.post(
            "/users/spaces/model-key/save", data={**form, "code": "GE"}, headers={"Origin": СВОЙ}
        ).status_code
        == 403
    )
    employee = login("RS", "auditor")
    assert employee.post(
        "/users/spaces/model-key/save", data=form, headers={"Origin": СВОЙ}
    ).status_code in {403, 404}


def _deepseek_connection():
    return model_connections.Connection(
        "synthetic-deepseek", "deepseek", "DeepSeek #1", 100, True, "unchecked", "1234", None, 1
    )


def test_catalog_mask_and_capabilities(monkeypatch):
    from src.recognize.availability import for_space

    own = service_keys.KeyStatus("deepseek", "1234", "admin", datetime.now(UTC))
    monkeypatch.setattr(service_keys, "status", lambda name: own)
    monkeypatch.setattr(model_key, "access", lambda tenant: model_key.Access())
    monkeypatch.setattr(model_connections, "rows", lambda tenant: (_deepseek_connection(),))
    available = for_space("RS")
    assert available.available and not available.voice and not available.photo
    view = space_model_keys.View(
        "RS", own, model_key.Access(), True, False, connections=(_deepseek_connection(),)
    )
    assert [p.code for p in view.providers] == ["openai", "anthropic", "deepseek"]
    assert own.masked == "••••1234"
    assert view.keys_url == "https://platform.deepseek.com/api_keys"


def test_timeout_and_health_probe_use_deepseek(monkeypatch):
    from src.health.space_model_keys import check_one

    version = datetime.now(UTC)
    monkeypatch.setattr(
        model_key, "snapshot", lambda tenant: model_key.KeyVersion("synthetic", version, "deepseek")
    )
    notes = []
    monkeypatch.setattr(model_key, "note_probe", lambda *a: notes.append(a))

    def timeout(request):
        raise httpx.ReadTimeout("secret echo", request=request)

    wire(monkeypatch, timeout)
    assert check_one("RS") == "unavailable"
    assert notes == [("RS", "unavailable", version)]


def test_template_shows_selected_provider_mask_and_text_path():
    from jinja2 import Environment, FileSystemLoader

    env = Environment(loader=FileSystemLoader("src/web/templates"), autoescape=True)
    own = service_keys.KeyStatus("deepseek", "1234", "admin", datetime.now(UTC))
    view = space_model_keys.View(
        "RS", own, model_key.Access(), True, False, connections=(_deepseek_connection(),)
    )
    html = env.get_template("users/_model_key.html").render(
        space_model_key=view,
        users_url="/users",
        lang="en",
        t=lambda key, **kw: key,
        url_for=lambda *a, **kw: "/settings",
    )
    assert 'value="deepseek" selected' in html
    assert 'value="RS"' in html and "••••1234" in html
    assert "space_key.deepseek_note" in html
