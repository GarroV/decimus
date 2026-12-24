"""The bot and HTTP finish refusals expose an actionable technical section."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlsplit

import pytest
from test_technical_checks import technical_env  # noqa: F401
from test_web_walk import АУДИТОР
from test_web_walk_app import База, _действие, база  # noqa: F401
from test_web_walk_finish import _клиент, _начать, _режим

from src.bot.config import walk_url_from_env
from src.bot.keyboards import technical_keyboard


def test_bot_link_targets_technical_section_and_keeps_access_restrictions() -> None:
    env = {"BOT_WALK_URL": "https://example.test/tg/walk?lang=ru", "WALK_USERS": "77"}
    assert walk_url_from_env(78, env) is None
    assert technical_keyboard("ru", None) is None
    markup = technical_keyboard("ru", walk_url_from_env(77, env))
    assert markup is not None
    button = markup.inline_keyboard[0][0]
    assert button.text == "Заполнить технические параметры"
    assert button.web_app is not None
    assert parse_qs(urlsplit(button.web_app.url).query) == {"lang": ["ru"], "screen": ["technical"]}


@pytest.mark.parametrize("mode", ["summary", "report", "native"])
def test_http_technical_refusal_identifies_navigation_destination(
    база: База,  # noqa: F811
    domain_env: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    from src.web import walk_finish

    _начать()
    client = _клиент(monkeypatch)
    monkeypatch.setattr(walk_finish, "send_summary", lambda *args: walk_finish.TECHNICAL_MISSING)
    monkeypatch.setattr(
        walk_finish,
        "start_report",
        lambda *args, **kwargs: walk_finish.ReportStart(walk_finish.TECHNICAL_MISSING),
    )
    if mode == "native":
        from src.domain import get_state
        from src.domain.revision import revision

        current = get_state(АУДИТОР)
        assert current is not None
        response = _действие(
            client,
            АУДИТОР,
            op="finish_submit",
            run_id=current.run_id,
            revision=revision(current),
            confirmed=True,
            report_lang="ru",
            skip_missing_info=True,
        )
    else:
        _режим(client, АУДИТОР, mode)
        response = _действие(client, АУДИТОР, op="finish", report_lang="ru")
    assert response.status_code == 409
    assert response.get_json()["reason"] == "technical"


@pytest.mark.asyncio
async def test_bot_refusal_includes_the_direct_section_button(
    technical_env: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from src.bot.routers.finish import deliver

    message = AsyncMock()
    message.chat.id = 77
    monkeypatch.setenv("BOT_WALK_URL", "https://example.test/tg/walk")
    monkeypatch.delenv("WALK_USERS", raising=False)
    await deliver(message, 77, "ru", allow_missing=False)
    message.answer.assert_awaited_once()
    markup = message.answer.await_args.kwargs["reply_markup"]
    assert markup.inline_keyboard[0][0].web_app.url.endswith("?screen=technical")
