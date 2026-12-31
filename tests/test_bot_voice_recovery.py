"""Voice refusal must leave the original photo usable by the requested typed fallback."""

import json
import os
import time

import pytest
from bot_harness import (
    CHAT_ID,
    callback_query,
    feed,
    make_bot,
    manual,
    photo_message,
    stub_classify,
    stub_manual,
    stub_search,
    stub_transcribe,
    text_message,
    voice_message,
)

from src.bot import frame_copies, sidecar
from src.bot.app import build_dispatcher
from src.bot.config import BotSettings
from src.bot.routers import record
from src.domain import get_state, start_inspection
from src.recognize.errors import ModelLimitReached, SpaceModelUnavailable


@pytest.mark.asyncio
@pytest.mark.parametrize("restart", [False, True])
@pytest.mark.parametrize("failure", [SpaceModelUnavailable("No key"), ModelLimitReached()])
async def test_failed_voice_typed_fallback_keeps_photo_after_restart(
    domain_env, tmp_path, monkeypatch, failure, restart
):
    start_inspection(CHAT_ID, "Synthetic unit", "planned", "ru")
    stub_transcribe(monkeypatch, failure)
    transcriber = record.transcribe
    monkeypatch.setenv("FRAMES_DIR", str(tmp_path / "copies"))

    def refusing(audio, **kw):
        from src.domain.config import check_environment
        from src.domain.engine import chat_dir

        source = next(chat_dir(CHAT_ID, check_environment()).glob("voice-input-*.json"))
        saved = json.loads(source.read_text())["items"]["original-voice"]
        assert saved["photos"] == ["original-photo"]
        assert saved["state"] == "received"
        copy = frame_copies.copy_path(tmp_path / "copies", CHAT_ID, "original-voice").with_suffix(
            ".ogg"
        )
        assert copy.read_bytes() == audio
        return transcriber(audio, **kw)

    monkeypatch.setattr(record, "transcribe", refusing)
    stub_manual(monkeypatch, (manual("CLN05", ("D1",), "Synthetic item"),))
    stub_search(monkeypatch, ())
    seen = stub_classify(monkeypatch, SpaceModelUnavailable("All providers unavailable"))
    bot, session = make_bot()
    settings = BotSettings(token="unused-in-tests", mode="polling")
    dp = build_dispatcher(settings)
    await feed(dp, bot, photo_message("original-photo", message_id=501))
    await feed(dp, bot, voice_message("original-voice"))
    assert seen == []
    assert not get_state(CHAT_ID).findings
    # A new dispatcher loses all in-memory material/proposal queues.
    if restart:
        dp = build_dispatcher(settings)
    await feed(dp, bot, text_message("Synthetic human observation", message_id=503))
    assert seen, "The requested typed fallback never reached the original photo"
    assert "original-photo" in [f.file_id for f in sidecar.read(CHAT_ID).frames]
    assert not get_state(CHAT_ID).findings
    assert session.keyboard_data(), "No manual choice after model refusal"
    await feed(dp, bot, callback_query("rec:zm:hot_kitchen"))
    await feed(dp, bot, callback_query("rec:mi:0"))
    saved = get_state(CHAT_ID).findings
    assert len(saved) == 1
    assert saved[0].text == "Synthetic human observation"
    assert saved[0].photos == ["original-photo"]


def test_voice_copy_uses_existing_retention_and_cannot_cross_runs(
    domain_env, tmp_path, monkeypatch
):
    from src.bot import voice_intake

    start_inspection(CHAT_ID, "Synthetic unit", "planned", "ru")
    monkeypatch.setenv("FRAMES_DIR", str(tmp_path / "copies"))
    run = voice_intake.receive(CHAT_ID, 1, "voice-old", photos=("photo-old",))
    voice_intake.mark(CHAT_ID, run, "voice-old", "awaiting_text")
    frame_copies.keep_voice(CHAT_ID, "voice-old", b"synthetic-original")
    copy = frame_copies.copy_path(tmp_path / "copies", CHAT_ID, "voice-old").with_suffix(".ogg")
    expired = time.time() - frame_copies.KEEP_SEC - 10
    os.utime(copy, (expired, expired))
    assert frame_copies.sweep(tmp_path / "copies") == 1
    assert not copy.exists()
    start_inspection(CHAT_ID, "Another synthetic unit", "planned", "ru")
    assert voice_intake.pending(CHAT_ID) is None


@pytest.mark.asyncio
async def test_info_voice_quota_leaves_typed_field_available(domain_env, monkeypatch):
    from test_bot_info_part import дойти_до_информационной_части, записано

    from src.bot import voice_intake

    start_inspection(CHAT_ID, "Synthetic unit", "planned", "ru")
    stub_transcribe(monkeypatch, ModelLimitReached())
    bot, _session = make_bot()
    dp = build_dispatcher(BotSettings(token="unused-in-tests", mode="polling"))
    await дойти_до_информационной_части(dp, bot)
    await feed(dp, bot, voice_message("info-original"))
    assert not записано()
    assert voice_intake.pending(CHAT_ID) is None
    await feed(dp, bot, text_message("Original human answer"))
    assert записано()["INF01"] == "Original human answer"
