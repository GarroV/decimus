"""#1933: кадр из чата бота в мини-аппе обхода — берётся у Bot API, сеть подменена.

Доступ — ядро: кадр чата отдаётся только хозяину проверки, на которой он висит, а
идентификатор, которого в его проверке нет, не доходит до Telegram вовсе.
"""

from __future__ import annotations

import io
import json
import urllib.error
from typing import Any

import pytest
from test_web_walk_write import JPEG, АУДИТОР, Клиент, клиент  # noqa: F401

from src.domain import get_state, set_info, start_inspection
from src.web import walk_chat_photo, walk_write

FILE_ID = "AgACAgIAAxkBAAIBq2Chat_photo-01"


class _Ответ(io.BytesIO):
    def __enter__(self) -> _Ответ:
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()


def _telegram(calls: list[str], *, ok: bool = True, path: str = "photos/file_1.jpg"):
    def opener(url: str, timeout: float = 0) -> _Ответ:
        calls.append(url)
        if "/getFile?" in url:
            body = {"ok": True, "result": {"file_path": path}} if ok else {"ok": False}
            return _Ответ(json.dumps(body).encode())
        return _Ответ(JPEG)

    return opener


def test_fetcher_asks_get_file_then_downloads_by_returned_path() -> None:
    calls: list[str] = []

    data = walk_chat_photo.fetch_chat_photo("T0KEN", FILE_ID, opener=_telegram(calls))

    assert data == JPEG
    assert calls == [
        f"https://api.telegram.org/botT0KEN/getFile?file_id={FILE_ID}",
        "https://api.telegram.org/file/botT0KEN/photos/file_1.jpg",
    ]


@pytest.mark.parametrize("ref", ["walk:abc", "../etc/passwd", "a/b", "short", "http://x.y/z", ""])
def test_fetcher_never_touches_network_for_non_telegram_ids(ref: str) -> None:
    calls: list[str] = []

    assert walk_chat_photo.fetch_chat_photo("T0KEN", ref, opener=_telegram(calls)) is None
    assert calls == []


def test_fetcher_refuses_refused_get_file_and_traversal_path() -> None:
    assert walk_chat_photo.fetch_chat_photo("T", FILE_ID, opener=_telegram([], ok=False)) is None
    assert (
        walk_chat_photo.fetch_chat_photo("T", FILE_ID, opener=_telegram([], path="../../x")) is None
    )


def test_fetcher_swallows_network_error() -> None:
    def broken(*_: Any, **__: Any) -> Any:
        raise urllib.error.URLError("down")

    assert walk_chat_photo.fetch_chat_photo("T", FILE_ID, opener=broken) is None


def test_chat_photo_is_shown_to_owner_only_and_only_when_on_their_inspection(
    клиент: Клиент,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[str] = []

    def fake(token: str, file_id: str, **_: Any) -> bytes | None:
        asked.append(file_id)
        return JPEG

    monkeypatch.setattr(walk_write, "fetch_chat_photo", fake)

    assert клиент.показ(FILE_ID).status_code == 404, (
        "кадра нет на проверке — Telegram не спрашиваем"
    )
    assert asked == []

    set_info(АУДИТОР, "INF08", "Caption", photos=[FILE_ID])
    свой = клиент.показ(FILE_ID)
    assert свой.status_code == 200 and свой.data == JPEG
    assert свой.headers["Cache-Control"] == "no-store"
    assert asked == [FILE_ID]

    start_inspection(777, unit="Белград-2", kind="planned", report_lang="ru", ui_lang="ru")
    assert Клиент(клиент.c, user_id=777).показ(FILE_ID).status_code == 404
    assert get_state(АУДИТОР) is not None


def test_chat_photo_unavailable_gives_404_so_screen_keeps_placeholder(
    клиент: Клиент,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(walk_write, "fetch_chat_photo", lambda *a, **k: None)
    set_info(АУДИТОР, "INF08", "Caption", photos=[FILE_ID])

    assert клиент.показ(FILE_ID).status_code == 404
