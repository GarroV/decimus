"""Actual engine, durable completion and PDF; only external delivery/archive are synthetic."""

import asyncio
from types import SimpleNamespace

import pytest
from bot_harness import CHAT_ID, make_bot, text_message
from openai import OpenAIError
from test_report_photos import кадр

from src import domain
from src.bot import finish_translate
from src.bot.routers import finish
from src.db import model_key, model_usage
from src.db.errors import AccessError
from src.domain import completion
from src.domain.state import read_state
from src.recognize import client


@pytest.mark.parametrize("outage", [False, True], ids=["no-key", "provider-down"])
def test_saved_evidence_score_and_completed_pdf_survive_ai_failure(domain_env, monkeypatch, outage):
    domain.start_inspection(
        CHAT_ID, unit="Synthetic-1", kind="planned", report_lang="ru", speech_lang="ru"
    )
    domain.add_finding(
        CHAT_ID,
        "CLN05",
        "D1",
        "hot_kitchen",
        "Synthetic observation",
        comment="Original remark",
        photos=["photo-1"],
    )
    domain.set_info(CHAT_ID, "INF01", "Original strengths")
    domain.set_info(CHAT_ID, "INF06", "Original growth")
    original = domain.set_report_lang(CHAT_ID, "en")
    before = domain.score(CHAT_ID)
    frame = кадр(domain_env.parent / "synthetic-evidence.jpg")
    image = frame.read_bytes()
    monkeypatch.setattr(finish_translate.translate_modes, "chosen_translate_mode", lambda _: "auto")
    monkeypatch.setattr(model_usage, "record", lambda _: None)
    monkeypatch.setattr(client, "note_call", lambda _: None)
    monkeypatch.setattr(client, "ensure_within_cap", lambda **_: None)
    attempts = []

    def effective(_):
        if not outage:
            raise AccessError("No key configured")
        return model_key.Credential("synthetic-1", "hq")

    monkeypatch.setattr(model_key, "effective", effective)

    def refused(**_):
        attempts.append("openai")
        raise OpenAIError("Synthetic network failure")

    monkeypatch.setattr(
        client, "_new_client", lambda _: SimpleNamespace(responses=SimpleNamespace(create=refused))
    )

    async def download(*_):
        return {"photo-1": str(frame)}

    archived = []

    async def archive(*args, **kw):
        settings = kw["source_settings"]
        completion.validate(CHAT_ID, settings)
        archived.append(read_state(CHAT_ID, settings))
        return True

    monkeypatch.setattr(finish, "download_all", download)
    monkeypatch.setattr(finish, "archive", archive)
    bot, session = make_bot()
    asyncio.run(finish.deliver(text_message("finish").as_(bot), CHAT_ID, "en", allow_missing=False))
    done = domain.get_state(CHAT_ID)
    assert done.finished_at is not None
    assert done.findings == original.findings == archived[0].findings
    assert done.info == original.info == archived[0].info
    assert frame.read_bytes() == image
    assert domain.score(CHAT_ID) == before
    assert len(session.documents) == 1
    assert any("translat" in text.lower() for text in session.texts)
    if outage:
        assert attempts and set(attempts) == {"openai"}
    else:
        assert attempts == []
