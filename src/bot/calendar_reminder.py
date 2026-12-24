"""Personal calendar setup reminder after a successfully delivered HQ inspection report."""

from __future__ import annotations

import asyncio
import logging

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from src.db import bot_links, calendar_store
from src.db.errors import DbError
from src.domain.log_ids import log_id
from src.domain.permissions import role_may
from src.domain.tenants import HQ_TENANT, canonical_tenant
from src.gcal.sync import DEAD_CODES

from .preliminary import web_base
from .texts import t

log = logging.getLogger(__name__)


def needs_connection(chat_id: int) -> bool:
    """Unknown DB state is an error; a temporary Google failure is not missing consent."""
    binding = bot_links.resolve(chat_id)
    if (
        binding is None
        or canonical_tenant(binding.tenant) != HQ_TENANT
        or not role_may(binding.role, binding.tenant, "inspection.conduct")
    ):
        return False
    grant = calendar_store.grant_of(binding.user_id)
    return grant is None or grant.problem in DEAD_CODES


async def remind(message: Message, chat_id: int, lang: str) -> bool:
    """Address only the completing inspector; never delay or undo a delivered report."""
    try:
        needed = await asyncio.to_thread(needs_connection, chat_id)
    except DbError:
        log.warning("Calendar connection status unavailable for %s", log_id(chat_id))
        return False
    if not needed:
        return False
    base = web_base()
    keyboard = (
        InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=t("finish.calendar_connect", lang),
                        url=f"{base}/settings?tile=google#calendar",
                    )
                ]
            ]
        )
        if base
        else None
    )
    try:
        await message.answer(t("finish.calendar_missing", lang), reply_markup=keyboard)
    except Exception:
        log.exception("Calendar connection reminder failed for %s", log_id(chat_id))
        return False
    return True
