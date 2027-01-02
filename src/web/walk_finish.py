"""Общая сборка отчёта для miniapp и запасного завершения через чат.

Native miniapp сначала заполняет сведения и показывает итог движка
(`walk_finish_review`), затем явно подтверждает сдачу. `allow_missing_info`
доступен только при явном пропуске необязательных полей; отсутствие фотографий
этот флаг не разрешает. Повтор того же run с frozen finished_at не собирает
документы повторно.

Запасной путь D422, D449: сводка или сразу отчёт.

`POST /tg/walk/app {op: "finish"}` (адрес и опознание — `walk_settings`). Что
уходит в чат, решает режим человека (`db.finish_modes`, выбирается в настройках
приложения):

* `summary` (по умолчанию) — тот же итог, что даёт `/finish`: зовётся
  `bot.routers.finish.show_summary`, текст и кнопки здесь не пишутся заново.
  Дальше человек подтверждает в чате, и отчёт собирает обычная цепочка бота;
* `report` — отчёт сразу: язык отчёта (из перечня страны, `bot.report_lang`),
  проверка информационной части, затем `bot.routers.finish.deliver` — та же
  функция, что собирает отчёт в чате.

Отличие от бота одно — сообщения уходят не из процесса бота, а отсюда, прямым
запросом к Bot API с тем же токеном; поэтому «Message» здесь — заготовка с
номером чата, привязанная к клиенту Bot API.

Что решено:

* **Сообщение уходит только по явному нажатию человека и его подтверждению в
  приложении (D449) — и только в чат из подписанного initData.** Чужой чат
  назвать нельзя: номер берётся из подписи, а не из тела запроса.
* **Запасной чатовый путь** не запускает конечный автомат бота из веб-процесса.
  Native miniapp сохраняет ответы штатным walk_info и отдельно подтверждает
  пропуск оставшихся полей (D070); старый вызов без такого подтверждения
  по-прежнему требует предварительно заполненные сведения.
* **Очередь ожидания бота** (кадры и слова без пары, `MaterialStore`) тоже в
  памяти бота. Итог из приложения собирается с пустой очередью; кадры,
  присланные в чат без записи, он не назовёт. См. `docs/13-walk-mini-app.md`.
* **Сборка отчёта — в фоне, по одной на чат.** PDF, архив и письмо занимают
  десятки секунд: приложение получает ответ сразу и закрывается, отчёт приходит
  в чат. Вторая сборка того же чата, пока идёт первая, отказывается.
"""

from __future__ import annotations

import asyncio
import contextvars
import logging
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from src.db.busy_lock import WALK_REPORT, Hold, try_hold
from src.domain import get_state, handed_over, set_report_lang
from src.domain.errors import DomainError
from src.domain.handover import HandedOverError
from src.domain.log_ids import log_id
from src.domain.revision import revision

if TYPE_CHECKING:
    from aiogram import Bot
    from aiogram.types import Message

logger = logging.getLogger(__name__)

#: Результат шага: ушёл ли итог в чат.
SENT = "sent"
NO_INSPECTION = "no_inspection"
FAILED = "failed"
#: Проверка сдана — завершение её не трогает (D080).
SEALED = "sealed"
#: Отчёт: сборка запущена; язык не из перечня страны; не заполнены сведения; уже собирается.
STARTED = "started"
LANG_GONE = "lang_gone"
INFO_MISSING = "info_missing"
TECHNICAL_MISSING = "technical_missing"
BUSY = "busy"
COMPLETED = "completed"
STALE = "stale"
READY = "ready"
OFFLINE_PENDING = "offline_pending"

#: Чаты, у которых сейчас собирается отчёт, в этом процессе. Между процессами то же
#: держит замок в базе (`src/db/busy_lock.py`, F-110): он берётся в запросе и
#: отпускается в фоновом потоке сборки, поэтому лежит здесь, рядом с набором.
_building: set[int] = set()
_holds: dict[int, Hold] = {}
_building_lock = threading.Lock()


def _free(chat_id: int) -> None:
    """Освободить чат: убрать из набора и отпустить замок в базе, если он был взят."""
    with _building_lock:
        _building.discard(chat_id)
        hold = _holds.pop(chat_id, None)
    if hold is not None:
        hold.release()


@dataclass(frozen=True)
class ReportStart:
    """Итог запуска отчёта: статус и, для `INFO_MISSING`, сколько полей осталось."""

    status: str
    missing: int = 0


def has_inspection(chat_id: int) -> bool:
    """Есть ли у чата проверка. Нечитаемое состояние — «есть»: отказывать нечем."""
    try:
        return get_state(chat_id) is not None
    except DomainError:
        logger.exception("Завершение из приложения: состояние чата %s не читается", log_id(chat_id))
        return True


def _stub_message(bot: Bot, chat_id: int) -> Message:
    """Сообщение-заготовка: номер чата и клиент Bot API, остального отсюда не нужно."""
    from aiogram.types import Chat, Message

    return Message(message_id=0, date=datetime.now(UTC), chat=Chat(id=chat_id, type="private")).as_(
        bot
    )


async def _send_summary(token: str, chat_id: int) -> None:
    # Лениво: цепочка `bot.routers.finish` тянет отчёт и PDF, а вебу без запроса
    # завершения они не нужны.
    from aiogram import Bot

    from src.bot.lang import chat_ui_lang
    from src.bot.material import MaterialStore
    from src.bot.routers.finish import show_summary

    bot = Bot(token)
    try:
        await show_summary(
            _stub_message(bot, chat_id), chat_id, chat_ui_lang(chat_id), store=MaterialStore()
        )
    finally:
        await bot.session.close()


def send_summary(token: str, chat_id: int) -> str:
    """Отправить итог в чат человека. `SENT` или причина, по которой не вышло."""
    if not has_inspection(chat_id):
        return NO_INSPECTION
    try:
        if handed_over(chat_id):
            return SEALED
        from src.domain.offline import OfflinePending, assert_reconciled

        try:
            assert_reconciled(chat_id)
        except OfflinePending:
            return OFFLINE_PENDING
        from src.domain.technical import TechnicalRefused, assert_complete

        try:
            assert_complete(chat_id)
        except TechnicalRefused:
            return TECHNICAL_MISSING
    except DomainError:
        logger.exception("Завершение из приложения: чат %s — заметки не читаются", log_id(chat_id))
        return FAILED
    try:
        asyncio.run(_send_summary(token, chat_id))
    except Exception:  # — сеть, Bot API, расчёт: любой сбой — отказ словами экрана
        logger.exception("Завершение из приложения: итог в чат %s не ушёл", log_id(chat_id))
        return FAILED
    logger.info("Завершение из приложения: итог ушёл в чат %s", log_id(chat_id))
    return SENT


async def _deliver_report(token: str, chat_id: int, expected_revision: str | None = None) -> None:
    from aiogram import Bot

    from src.bot.lang import chat_ui_lang
    from src.bot.routers.finish import deliver
    from src.bot.texts import t

    lang = chat_ui_lang(chat_id)
    bot = Bot(token)
    try:
        try:
            await deliver(
                _stub_message(bot, chat_id),
                chat_id,
                lang,
                allow_missing=False,
                expected_revision=expected_revision,
            )
        except Exception:  # — человек уже вышел из приложения: молчать нельзя
            logger.exception("Завершение из приложения: отчёт чата %s не собрался", log_id(chat_id))
            await bot.send_message(chat_id, t("finish.pdf_failed", lang))
    finally:
        await bot.session.close()


def _run_report(token: str, chat_id: int, expected_revision: str | None = None) -> None:
    try:
        asyncio.run(_deliver_report(token, chat_id, expected_revision))
        logger.info("Завершение из приложения: сборка отчёта чата %s закончена", log_id(chat_id))
    except Exception:  # — даже письмо об отказе не ушло: остаётся журнал
        logger.exception(
            "Завершение из приложения: отчёт чата %s — сбой без ответа в чат", log_id(chat_id)
        )
    finally:
        _free(chat_id)


def _offered(chat_id: int) -> list[str] | None:
    """Языки отчёта этой проверки; `None` — проверки нет. Лениво, как и остальная цепочка бота."""
    from src.bot.report_lang import langs_for_inspection

    inspection = get_state(chat_id)
    return None if inspection is None else langs_for_inspection(inspection)


def offered_report_langs(chat_id: int) -> list[str]:
    """Языки отчёта по стране пиццерии этой проверки; нет проверки или она нечитаема — пусто."""
    try:
        return _offered(chat_id) or []
    except DomainError:
        logger.warning(
            "Завершение из приложения: языки отчёта чата %s", log_id(chat_id), exc_info=True
        )
        return []


def _missing_info(chat_id: int, ui_lang: str) -> int:
    """Сколько полей информационной части не заполнено — те же, что спросил бы бот."""
    from src.bot.info import fields_to_ask

    return len(fields_to_ask(ui_lang, chat_id=chat_id))


def start_report(
    token: str,
    chat_id: int,
    report_lang: str | None,
    ui_lang: str,
    *,
    allow_missing_info: bool = False,
    expected_run_id: str | None = None,
    expected_revision: str | None = None,
) -> ReportStart:
    """Запустить сборку отчёта. Ничего не отправляется, пока не пройдены все проверки.

    Порядок: проверка есть → язык из перечня страны (перечень считается заново, а
    не берётся из запроса) → информационная часть заполнена → в чате не идёт
    другая сборка → язык назначен → сборка в фоне. Отказ на любом шаге до
    последнего состояния проверки не меняет.
    """
    try:
        if expected_run_id is not None:
            inspection = get_state(chat_id)
            if inspection is None:
                return ReportStart(NO_INSPECTION)
            if inspection.run_id != expected_run_id:
                return ReportStart(STALE)
            if inspection.finished_at is not None:
                return ReportStart(COMPLETED)
            with _building_lock:
                if chat_id in _building:
                    return ReportStart(BUSY)
            if expected_revision is not None and revision(inspection) != expected_revision:
                return ReportStart(STALE)
        offered = _offered(chat_id)
        if offered is None:
            return ReportStart(NO_INSPECTION)
        if handed_over(chat_id):
            return ReportStart(SEALED)
        from src.domain.offline import OfflinePending, assert_reconciled

        try:
            assert_reconciled(chat_id)
        except OfflinePending:
            return ReportStart(OFFLINE_PENDING)
        from src.domain.technical import TechnicalRefused, assert_complete

        try:
            assert_complete(chat_id)
        except TechnicalRefused:
            return ReportStart(TECHNICAL_MISSING)
        chosen = report_lang or (offered[0] if len(offered) == 1 else None)
        if chosen is None or chosen not in offered:
            return ReportStart(LANG_GONE)
        missing = _missing_info(chat_id, ui_lang)
        if missing and not allow_missing_info:
            return ReportStart(INFO_MISSING, missing)
        with _building_lock:
            if chat_id in _building:
                return ReportStart(BUSY)
            _building.add(chat_id)
        hold = try_hold(WALK_REPORT, str(chat_id))
        if not hold.acquired:
            _free(chat_id)
            return ReportStart(BUSY)
        with _building_lock:
            _holds[chat_id] = hold
    except DomainError:
        logger.exception(
            "Завершение из приложения: чат %s — состояние не читается", log_id(chat_id)
        )
        return ReportStart(FAILED)
    try:
        try:
            set_report_lang(chat_id, chosen)
        except HandedOverError:
            # Сдали между проверкой выше и записью: сборку не начинаем.
            _free(chat_id)
            return ReportStart(SEALED)
        # Поток не наследует контекст сам: без копии сборка ушла бы в базу без
        # пространства человека и получила бы отказ (F-037, `src/db/space.py`).
        threading.Thread(
            target=contextvars.copy_context().run,
            args=(_run_report, token, chat_id, expected_revision),
            name=f"walk-report-{chat_id}",
            daemon=True,
        ).start()
    except Exception:  # — до запуска потока: освободить чат, иначе он заперт навсегда
        logger.exception("Завершение из приложения: отчёт чата %s не запущен", log_id(chat_id))
        _free(chat_id)
        return ReportStart(FAILED)
    logger.info("Завершение из приложения: сборка отчёта чата %s запущена", log_id(chat_id))
    return ReportStart(STARTED)


def report_status(chat_id: int, expected_run_id: str) -> str:
    """HTTP acceptance/seal alone is not proof that a report was delivered."""
    inspection = get_state(chat_id)
    if inspection is None:
        return NO_INSPECTION
    if inspection.run_id != expected_run_id:
        return STALE
    if inspection.finished_at is not None:
        return COMPLETED
    with _building_lock:
        if chat_id in _building:
            return STARTED
    return SEALED if handed_over(chat_id) else READY


def prepare_report(chat_id: int, report_lang: str, expected_run_id: str) -> ReportStart:
    """Choose the report language before typed info answers, without delivery."""
    from src.domain import while_open

    initial = get_state(chat_id)
    if initial is None:
        return ReportStart(NO_INSPECTION)
    if initial.run_id != expected_run_id:
        return ReportStart(STALE)
    if initial.finished_at is not None:
        return ReportStart(COMPLETED)
    with _building_lock:
        if chat_id in _building:
            return ReportStart(BUSY)
    hold = try_hold(WALK_REPORT, str(chat_id))
    if not hold.acquired:
        return ReportStart(BUSY)
    try:
        with while_open(chat_id):
            current = get_state(chat_id)
            if current is None:
                return ReportStart(NO_INSPECTION)
            if current.run_id != expected_run_id:
                return ReportStart(STALE)
            if current.finished_at is not None:
                return ReportStart(COMPLETED)
            if report_lang not in (_offered(chat_id) or []):
                return ReportStart(LANG_GONE)
            set_report_lang(chat_id, report_lang)
        return ReportStart(READY)
    except HandedOverError:
        return ReportStart(SEALED)
    finally:
        hold.release()
