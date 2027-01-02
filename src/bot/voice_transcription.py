"""Voice transport/STT adapter: keep originals and expose a recoverable typed path."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

from aiogram import Bot
from aiogram.types import Message

from src.recognize.errors import ModelLimitReached, RecognizeError

from . import frame_copies, view, voice_intake
from .lang import chat_voice_lang
from .texts import t
from .usage import chat_usage


async def hear(
    message: Message,
    file_id: str,
    lang: str,
    *,
    photos: tuple[str, ...],
    fetch: Callable[[Bot, str], Awaitable[bytes | None]],
    transcribe: Callable[..., str],
) -> str | None:
    run = voice_intake.receive(message.chat.id, message.message_id, file_id, photos=photos)

    async def refuse(text: str) -> None:
        voice_intake.mark(message.chat.id, run, file_id, "awaiting_text")
        if photos:
            text += "\n" + t("record.voice_deferred", lang)
        await message.answer(text)

    bot = message.bot
    raw = None if bot is None else await fetch(bot, file_id)
    if raw is None:
        await refuse(t("record.voice_not_downloaded", lang))
        return None
    await asyncio.to_thread(frame_copies.keep_voice, message.chat.id, file_id, raw)
    try:
        with chat_usage(message.chat.id):
            heard = await asyncio.to_thread(
                lambda: transcribe(raw, lang=chat_voice_lang(message.chat.id))
            )
    except ModelLimitReached:
        await refuse(t("record.model_limit", lang))
        return None
    except RecognizeError as exc:
        await refuse(t("record.voice_failed", lang, reason=f"{exc}."))
        return None
    voice_intake.mark(message.chat.id, run, file_id, "transcribed")
    await message.answer(t("record.heard", lang, note=view.shorten(heard)))
    return heard
