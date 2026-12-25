"""Событие срока отчёта в календаре проверяющего: свести календарь с проверками (D740, #1590).

**Один проход сводит, а не реагирует.** Задача бота (`src/bot/calendar_loader.py`) раз в
несколько минут сравнивает проверки УК с тем, что записано в `calendar_events`:

* проверки нет в календаре → событие создаётся;
* дата проверки или пиццерия сменились (`move_inspection`, исправление в вебе) → событие
  сдвигается или переименовывается;
* проверка снята (отклонена) — роль приложения её больше не видит — → событие удаляется.

Так сбой Google не ломает завершение проверки (оно к календарю не обращается вовсе), перенос
и снятие подхватываются с любого входа (веб, MCP, бот) без правки каждого, а упавший вызов
повторяется на следующем проходе.

**Сбой не молчит и не бесконечен.** Код причины пишется в лог процесса и в журнал действий.
Мёртвый доступ (`invalid_grant` — человек отозвал его у Google, и т. п.) помечается на
подключении: человеку на экране «Настроек» видно «календарь отключён или не ответил —
переподключите», а задача его пропускает до переподключения. Временный сбой (сеть, 5xx) только
записывается и повторяется. Людям — ни в боте, ни в почте — ничего не отправляется.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from src.db import calendar_store, secret_crypto
from src.db.errors import DbError
from src.domain.report_deadline import event_title, report_due_date

from .client import (
    CLIENT_CONFIG_CODES,
    DEAD_GRANT_CODES,
    DUPLICATE_CODES,
    GONE_CODES,
    CalendarError,
    ClientKeys,
    Opener,
    access_token,
    create_event,
    day_events,
    delete_event,
    get_event,
    keys_from_env,
    update_event,
)
from .slots import SlotError, SlotPolicy, choose_slot, timed_body

logger = logging.getLogger(__name__)

#: Сверх мёртвых кодов Google: ключ из базы не открылся (сменили `SECRETS_KEY`) — переподключение.
UNREADABLE = "secret_unreadable"
DEAD_CODES = tuple(sorted(DEAD_GRANT_CODES | {UNREADABLE}))

#: События, у которых срок прошёл больше суток назад, не заводятся: напоминать поздно.
STALE_DAYS = 1
#: Сколько вызовов Google за проход: остальное — следующим. Один проход не должен висеть часами.
MAX_CALLS_PER_PASS = 60
BUDGET_EXHAUSTED = "call_budget_exhausted"
#: Доля прохода на одного человека: чтобы календарь с вечными конфликтами слотов
#: не выжигал общий бюджет и остальные люди не ждали его каждые 5 минут.
MAX_CALLS_PER_USER = 20


@dataclass
class PassResult:
    created: int = 0
    updated: int = 0
    deleted: int = 0
    failed: int = 0
    skipped_users: list[str] = field(default_factory=list)


LinkFor = Callable[[str], str | None]


class _Budget:
    """Bound physical requests, including token refresh and conflict recovery."""

    def __init__(self, opener: Opener) -> None:
        self.opener = opener
        self.used = 0

    @property
    def exhausted(self) -> bool:
        return self.used >= MAX_CALLS_PER_PASS

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        if self.exhausted:
            raise CalendarError(BUDGET_EXHAUSTED)
        self.used += 1
        return self.opener(*args, **kwargs)


class _Tokens:
    """Короткие ключи доступа на проход: по одному на человека, сбой запоминается."""

    def __init__(self, keys: ClientKeys, opener: Opener) -> None:
        self._keys, self._opener = keys, opener
        self._tokens: dict[str, str | None] = {}
        self._dead: set[str] = set()

    def get(self, user_id: str) -> str | None:
        if user_id not in self._tokens:
            self._tokens[user_id] = self._fetch(user_id)
        return self._tokens[user_id]

    def is_dead(self, user_id: str) -> bool:
        """Доступ человека мёртв насовсем (отозван, ключ не открылся); временный сбой — нет."""
        return user_id in self._dead

    def _fetch(self, user_id: str) -> str | None:
        try:
            refresh = calendar_store.refresh_token_of(user_id)
        except secret_crypto.SecretCryptoError:
            logger.warning("календарь: ключ человека %s не открылся", _short(user_id))
            self._dead.add(user_id)
            _fail(user_id, UNREADABLE, mark=True)
            return None
        if refresh is None:
            return None
        try:
            return access_token(self._keys, refresh, opener=self._opener)
        except CalendarError as сбой:
            if сбой.code == BUDGET_EXHAUSTED:
                return None
            if сбой.code in DEAD_GRANT_CODES:
                self._dead.add(user_id)
            _fail(user_id, сбой.code, mark=сбой.code not in CLIENT_CONFIG_CODES)
            return None


def _short(user_id: str) -> str:
    return user_id[:8]


def _fail(user_id: str, code: str, *, inspection_id: str | None = None, mark: bool) -> None:
    """Сбой: лог, журнал и пометка на подключении (экран скажет «переподключите»)."""
    logger.warning("календарь: сбой у %s — %s", _short(user_id), code)
    calendar_store.journal_problem(user_id, code, inspection_id=inspection_id)
    if mark:
        try:
            calendar_store.mark_problem(user_id, code)
        except DbError:
            logger.warning("календарь: пометка сбоя не записана", exc_info=True)


def _description(link: str | None, lang: str) -> str:
    if link is None:
        return ""
    return ("Проверка в Decimus: " if lang == "ru" else "Inspection in Decimus: ") + link


def run_pass(
    *,
    today: date,
    keys: ClientKeys | None = None,
    link_for: LinkFor = lambda _id: None,
    opener: Opener = urllib.request.urlopen,
    inspection_id: str | None = None,
    refresh_slot: bool = False,
) -> PassResult:
    """Один проход. Без клиента Google в окружении — пропуск (законная настройка стенда)."""
    if refresh_slot and inspection_id is None:
        raise ValueError("refresh_slot requires one inspection_id")
    результат = PassResult()
    ключи = keys or keys_from_env()
    if ключи is None:
        logger.info("календарь: нет GOOGLE_CLIENT_ID/SECRET — проход пропущен")
        return результат
    budget = _Budget(opener)
    токены = _Tokens(ключи, budget)

    for сирота in [] if inspection_id is not None else calendar_store.orphans():
        if budget.exhausted:
            return результат
        токен = токены.get(сирота.user_id)
        if токен is None:
            if budget.exhausted:
                return результат
            if токены.is_dead(сирота.user_id):
                # Доступ мёртв насовсем: событие снять нечем, его уберёт сам человек.
                calendar_store.forget_event(сирота.inspection_id)
            # Временный сбой (сеть, 5xx): запись остаётся до следующего прохода.
            continue
        try:
            delete_event(токен, сирота.event_id, opener=budget)
        except CalendarError as сбой:
            if сбой.code == BUDGET_EXHAUSTED:
                return результат
            результат.failed += 1
            _fail(сирота.user_id, сбой.code, inspection_id=сирота.inspection_id, mark=False)
            continue
        calendar_store.forget_event(сирота.inspection_id)
        результат.deleted += 1

    порог = today - timedelta(days=calendar_store.WORK_WINDOW_DAYS)
    потрачено: dict[str, int] = {}
    #: Занятость дня читается раз на (человек, дата) за проход; созданный слот
    #: дописывается сюда же, чтобы следующая проверка того же дня его видела.
    занятость: dict[tuple[str, date], tuple[str, list[dict[str, Any]]]] = {}
    for кандидат in calendar_store.candidates(since=порог, dead=DEAD_CODES):
        if inspection_id is not None and кандидат.inspection_id != inspection_id:
            continue
        срок = report_due_date(кандидат.inspection_date)
        название = event_title(кандидат.unit, кандидат.inspection_date, кандидат.ui_lang)
        if (
            not refresh_slot
            and кандидат.event_id
            and кандидат.event_due == срок
            and кандидат.event_title == название
        ):
            continue
        if not кандидат.event_id and срок < today - timedelta(days=STALE_DAYS):
            continue
        if budget.exhausted:
            break
        if потрачено.get(кандидат.user_id, 0) >= MAX_CALLS_PER_USER:
            continue
        до = budget.used
        try:
            шаг = _candidate(
                кандидат, срок, название, токены, budget, занятость, link_for, результат
            )
        except DbError:
            # Отказ базы — общий для всех: проход встаёт, как и раньше.
            raise
        except Exception:
            # Неожиданный сбой одной проверки не останавливает проход для остальных.
            logger.exception("календарь: сбой проверки %s", кандидат.inspection_id)
            результат.failed += 1
            шаг = "next"
        finally:
            потрачено[кандидат.user_id] = потрачено.get(кандидат.user_id, 0) + budget.used - до
        if шаг == "stop":
            break
    return результат


def _candidate(
    кандидат: Any,
    срок: date,
    название: str,
    токены: _Tokens,
    budget: _Budget,
    занятость: dict[tuple[str, date], tuple[str, list[dict[str, Any]]]],
    link_for: LinkFor,
    результат: PassResult,
) -> str:
    """One candidate: "stop" ends the pass (budget), "next" moves on."""
    токен = токены.get(кандидат.user_id)
    if токен is None:
        if budget.exhausted:
            return "stop"
        if кандидат.user_id not in результат.skipped_users:
            результат.skipped_users.append(кандидат.user_id)
        return "next"
    try:
        try:
            policy = SlotPolicy(
                start_hour=int(os.environ.get("CALENDAR_WORK_START_HOUR", "8")),
                end_hour=int(os.environ.get("CALENDAR_WORK_END_HOUR", "17")),
                preferred_hour=int(os.environ.get("CALENDAR_PREFERRED_HOUR", "9")),
            )
            ключ_дня = (кандидат.user_id, срок)
            if ключ_дня not in занятость:
                занятость[ключ_дня] = day_events(токен, срок, opener=budget)
            timezone, events = занятость[ключ_дня]
            start, end = choose_slot(
                срок, timezone, events, own_id=кандидат.event_id, policy=policy
            )
            тело = timed_body(
                title=название,
                description=_description(link_for(кандидат.inspection_id), кандидат.ui_lang),
                start=start,
                end=end,
                timezone=timezone,
            )
        except (SlotError, ValueError, OverflowError) as exc:
            code = str(exc) if isinstance(exc, SlotError) else "calendar_slot_config"
            raise CalendarError(code) from exc
        номер, создано = _push(
            токен,
            кандидат.event_id,
            тело,
            budget,
            user_id=кандидат.user_id,
            inspection_id=кандидат.inspection_id,
        )
    except CalendarError as сбой:
        if сбой.code == BUDGET_EXHAUSTED:
            return "stop"
        результат.failed += 1
        _fail(кандидат.user_id, сбой.code, inspection_id=кандидат.inspection_id, mark=False)
        return "next"
    events.append({"id": номер, "start": тело["start"], "end": тело["end"]})
    calendar_store.remember_event(
        кандидат.inspection_id, кандидат.user_id, event_id=номер, due=срок, title=название
    )
    calendar_store.clear_problem(кандидат.user_id)
    if создано:
        результат.created += 1
    else:
        результат.updated += 1
    return "next"


def _event_identity(user_id: str, inspection_id: str, predecessor: str = "") -> str:
    # Hex is a subset of Calendar's base32hex alphabet (0-9, a-v).
    source = json.dumps(["decimus-calendar-v1", user_id, inspection_id, predecessor])
    return "d" + hashlib.sha256(source.encode()).hexdigest()


def _push(
    token: str,
    event_id: str | None,
    body: dict[str, Any],
    opener: Opener,
    *,
    user_id: str,
    inspection_id: str,
) -> tuple[str, bool]:
    """Keep creation identity across failed DB writes and lost HTTP responses."""
    if event_id:
        try:
            update_event(token, event_id, body, opener=opener)
            return event_id, False
        except CalendarError as exc:
            if exc.code not in GONE_CODES:
                raise
    owner = _event_identity(user_id, inspection_id)
    desired = _event_identity(user_id, inspection_id, event_id or "")
    # Deleted IDs can remain tombstones. Successors are deterministic too, so
    # failed remember_event never turns a replacement into another new event.
    for _ in range(8):
        payload = {**body, "id": desired, "extendedProperties": {"private": {"decimus": owner}}}
        try:
            return create_event(token, payload, opener=opener), True
        except CalendarError as exc:
            if exc.code not in DUPLICATE_CODES:
                raise
        try:
            existing = get_event(token, desired, opener=opener)
        except CalendarError as exc:
            if exc.code not in GONE_CODES:
                raise
            desired = _event_identity(user_id, inspection_id, desired)
            continue
        if existing.get("status") == "cancelled":
            desired = _event_identity(user_id, inspection_id, desired)
            continue
        properties = existing.get("extendedProperties")
        private = properties.get("private") if isinstance(properties, dict) else None
        organizer = existing.get("organizer")
        if (
            existing.get("id") != desired
            or not isinstance(private, dict)
            or private.get("decimus") != owner
            or not isinstance(organizer, dict)
            or organizer.get("self") is not True
        ):
            raise CalendarError("event_identity_conflict")
        update_event(token, desired, body, opener=opener)
        return desired, False
    raise CalendarError("event_tombstone_limit")
