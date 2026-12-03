"""Безопасная ссылка на источник проверки (`source_ref`).

Одна проверка для всех экранов: реестр, карточка, панель. Ссылка, которую Python и
браузер читают по-разному, ссылкой не считается и выводится текстом.
"""

from __future__ import annotations

from urllib.parse import urlsplit


def looks_like_link(ref: str) -> bool:
    return ref.strip().lower().startswith(("http://", "https://"))


def safe_link(ref: str) -> str:
    """Ссылка, которую Python и браузер читают одинаково, иначе пусто.

    Не ссылка: обратная косая, пробельные и управляющие символы, userinfo
    (`user@host`), пустой хост. `https://evil.example\\@buildin.ai` Python читает
    как хост buildin.ai, а браузер как evil.example — такой адрес не показываем.
    """
    ref = ref.strip()
    if not looks_like_link(ref):
        return ""
    if "\\" in ref or any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in ref):
        return ""
    try:
        parts = urlsplit(ref)
        host = parts.hostname
        has_userinfo = parts.username is not None or parts.password is not None
    except ValueError:
        return ""
    return "" if has_userinfo or not host else ref
