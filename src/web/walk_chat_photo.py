"""Кадр, снятый в чате бота, для мини-аппа обхода (#1933).

Кадр из чата хранится идентификатором Telegram (`file_id`), а скачать его умеет
только Bot API: `getFile` отдаёт путь, затем файл берётся по нему. Веб делает это
тем же токеном, которым проверяет подпись `initData` (`WalkSettings.bot_token`),
и отдаёт кадр через общий адрес показа с той же проверкой владельца.

Сеть здесь одна и подменяется параметром `opener`, чтобы тесты её не касались.
Любой сбой — `None`: экран показывает прежнюю заглушку «фото из чата», а в журнал
идёт причина без адреса с токеном.
"""

from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)

API = "https://api.telegram.org/bot{token}/getFile?file_id={file_id}"
FILE_API = "https://api.telegram.org/file/bot{token}/{path}"
TIMEOUT_SEC = 8
#: Предел скачивания Bot API — 20 МБ; кадр с камеры телефона заметно меньше.
MAX_BYTES = 20 * 1024 * 1024

#: Идентификатор Telegram: латиница, цифры, «-» и «_». Всё прочее (путь, ссылка) не пускаем.
_FILE_ID = re.compile(r"[A-Za-z0-9_-]{8,256}")
#: Путь файла, который отдаёт `getFile`: `photos/file_12.jpg`.
_FILE_PATH = re.compile(r"[A-Za-z0-9_./-]{1,256}")

Opener = Callable[..., Any]


def is_chat_file_id(ref: str) -> bool:
    """Похоже ли на идентификатор Telegram, а не на путь или ссылку мини-аппа."""
    return _FILE_ID.fullmatch(ref) is not None


def fetch_chat_photo(
    token: str, file_id: str, *, opener: Opener = urllib.request.urlopen
) -> bytes | None:
    """Байты кадра из чата или `None`, если взять не удалось."""
    if not is_chat_file_id(file_id):
        return None
    try:
        with opener(
            API.format(token=token, file_id=urllib.parse.quote(file_id)), timeout=TIMEOUT_SEC
        ) as response:
            answer = json.loads(response.read(65536))
        path = answer["result"]["file_path"] if answer.get("ok") else None
        if not isinstance(path, str) or _FILE_PATH.fullmatch(path) is None or ".." in path:
            logger.info("Обход: Bot API не отдал путь кадра чата")
            return None
        with opener(
            FILE_API.format(token=token, path=path), timeout=TIMEOUT_SEC
        ) as response:
            data: bytes = response.read(MAX_BYTES + 1)
    except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError) as exc:
        logger.warning("Обход: кадр чата не получен — %s", type(exc).__name__)
        return None
    if not data or len(data) > MAX_BYTES:
        return None
    return data
