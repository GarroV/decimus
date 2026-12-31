"""Stand-only Telegram/object transport. No network clients or human recipients."""

import asyncio
import json
from datetime import UTC, datetime
from itertools import count
from pathlib import Path

import aiogram
from aiogram.client.session.base import BaseSession
from aiogram.types import Chat, Message

_receipt = Path("/fixture/synthetic-sends.json")
SENT = json.loads(_receipt.read_text()) if _receipt.exists() else []
_ids = count(9000)
_bot = aiogram.Bot


class SyntheticSession(BaseSession):
    async def close(self):
        return None

    async def make_request(self, bot, method, timeout=None):  # noqa: ASYNC109 — aiogram protocol
        name = type(method).__name__
        if name not in {"SendMessage", "SendDocument", "SendPhoto", "EditMessageText"}:
            raise AssertionError("Unexpected outbound transport: " + name)
        if int(method.chat_id) != 4242:
            raise AssertionError("Only the synthetic inspection recipient is allowed")
        from src.domain import get_state

        item = {"method": name, "chat": method.chat_id, "run": get_state(4242).run_id}
        if name == "SendDocument":
            data = await asyncio.to_thread(Path(method.document.path).read_bytes)
            assert data.startswith(b"%PDF")
            item["bytes"] = len(data)
        SENT.append(item)
        await asyncio.to_thread(_receipt.write_text, json.dumps(SENT))
        return Message(
            message_id=next(_ids), date=datetime.now(UTC), chat=Chat(id=4242, type="private")
        ).as_(bot)

    async def stream_content(
        self,
        url,
        headers=None,
        timeout=30,  # noqa: ASYNC109 — aiogram protocol
        chunk_size=65536,
        raise_for_status=True,
    ):
        del url, headers, timeout, chunk_size, raise_for_status
        yield b""  # Empty chunk preserves the async generator transport protocol.
        raise AssertionError("Synthetic transport never downloads Telegram files")


def synthetic_bot(token, **kwargs):
    return _bot(token, session=SyntheticSession(), **kwargs)


class SyntheticObjects:
    def put(self, key, data, *, content_type):
        assert content_type in {"application/pdf", "image/jpeg"}
        path = Path("/fixture/objects") / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return "s3://synthetic-offline/" + key

    def delete(self, key):
        (Path("/fixture/objects") / key).unlink(missing_ok=True)


def install():
    from src.db import photos, reports

    aiogram.Bot = synthetic_bot
    for module in (photos, reports):
        module.load_storage_settings = lambda: None
        module.S3PhotoStorage = lambda *args, **kwargs: SyntheticObjects()
