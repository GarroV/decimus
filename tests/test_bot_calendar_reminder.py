"""Missing personal calendar access is visible after a successful report, never an audit gate."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from src.bot import calendar_reminder
from src.bot.texts import t
from src.db import bot_links, calendar_store
from src.db.errors import DbError


@pytest.mark.parametrize(
    ("problem", "missing", "expected"),
    [
        (None, True, True),
        (None, False, False),
        ("invalid_grant", False, True),
        ("secret_unreadable", False, True),
        ("http_503", False, False),
    ],
)
def test_missing_or_dead_access_requires_connection(monkeypatch, problem, missing, expected):
    monkeypatch.setattr(
        bot_links,
        "resolve",
        lambda chat: SimpleNamespace(tenant="HQ", role="developer", user_id="synthetic-user"),
    )
    calls = []

    def grant(user_id):
        calls.append(user_id)
        return None if missing else calendar_store.Grant(user_id, "qa@example.org", "s", problem)

    monkeypatch.setattr(calendar_store, "grant_of", grant)
    assert calendar_reminder.needs_connection(123) is expected
    assert calls == ["synthetic-user"]


@pytest.mark.parametrize(("tenant", "role"), [("GE", "admin"), ("HQ", "guest"), ("HQ", "control")])
def test_no_reminder_to_partners_or_readonly_roles(monkeypatch, tenant, role):
    monkeypatch.setattr(
        bot_links,
        "resolve",
        lambda chat: SimpleNamespace(tenant=tenant, role=role, user_id="synthetic-user"),
    )
    monkeypatch.setattr(calendar_store, "grant_of", lambda user: pytest.fail("Not an HQ inspector"))
    assert not calendar_reminder.needs_connection(123)


@pytest.mark.asyncio
@pytest.mark.parametrize("lang", ["ru", "en"])
async def test_personal_message_and_settings_button(monkeypatch, lang):
    monkeypatch.setattr(calendar_reminder, "needs_connection", lambda chat: chat == 123)
    monkeypatch.setattr(calendar_reminder, "web_base", lambda: "https://decimus.example")
    message = SimpleNamespace(answer=AsyncMock())
    assert await calendar_reminder.remind(message, 123, lang)
    args, kwargs = message.answer.call_args
    assert args == (t("finish.calendar_missing", lang),)
    assert (
        kwargs["reply_markup"].inline_keyboard[0][0].url
        == "https://decimus.example/settings?tile=google#calendar"
    )


@pytest.mark.asyncio
async def test_unknown_database_state_does_not_blame_the_inspector(monkeypatch):
    def unavailable(chat):
        raise DbError("synthetic unavailable")

    monkeypatch.setattr(calendar_reminder, "needs_connection", unavailable)
    message = SimpleNamespace(answer=AsyncMock())
    assert not await calendar_reminder.remind(message, 123, "en")
    message.answer.assert_not_called()


@pytest.mark.asyncio
async def test_message_failure_cannot_fail_the_report(monkeypatch):
    monkeypatch.setattr(calendar_reminder, "needs_connection", lambda chat: True)
    monkeypatch.setattr(calendar_reminder, "web_base", lambda: None)
    message = SimpleNamespace(
        answer=AsyncMock(side_effect=RuntimeError("synthetic network failure"))
    )
    assert not await calendar_reminder.remind(message, 123, "en")


@pytest.mark.asyncio
@pytest.mark.parametrize("awaiting", [False, True])
async def test_reminder_follows_the_delivered_pdf_and_letter(domain_env, monkeypatch, awaiting):
    from tests.test_bot_preliminary import WEB, в_истории, отчёт_через_бота

    monkeypatch.setenv("ADMIN_PUBLIC_URL", WEB)
    monkeypatch.setattr(calendar_reminder, "needs_connection", lambda chat: True)
    в_истории(monkeypatch, ждёт_приёмки=awaiting)
    session = await отчёт_через_бота(monkeypatch)
    assert session.documents
    index = session.texts.index(t("finish.calendar_missing", "ru"))
    assert any(text.startswith("Письмо партнёру") for text in session.texts[:index])
    if awaiting:
        assert session.last_text.startswith("Это предварительный отчёт")
    else:
        assert session.last_text == t("finish.calendar_missing", "ru")
