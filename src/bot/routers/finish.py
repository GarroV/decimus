"""Завершение проверки: итог, предвычитка, отчёт и письмо (T058, T068).

Порядок ровно такой, как в `docs/06-mvp-bot.md`, шаг 7, и переставлять его
нельзя: сначала итог и список зафиксированного с возможностью поправить, и
только потом PDF файлом и письмо сообщением. Отчёт, собранный до предвычитки,
уходит партнёру с ошибкой, которую аудитор увидел бы за секунду.

Здесь же показываются кадры, оставшиеся без записи (задача T068): аудитор
прислал их, а разбирать не стал и не прокомментировал. Молча выбросить их — это
и есть потеря материала, ради которой задача заведена: на точку уже не
вернуться.

И вторая половина того же — слова, кадра не дождавшиеся (задача T241). С T229
очередь ожидания симметрична, а называлась при завершении одна её сторона:
аудитор сказал о находке, кадр не прислал, и о потере ему не говорил никто.
Оба списка собирает `records.show_records`, сюда они приходят вместе с ним.

Оценка не считается: процент, буква и разбивка приходят из `domain.score()`,
который зовёт движок. Отчёт и письмо собирает блок `report` — здесь только
кадры, потому что токен телеграма есть у одного бота.

Отсюда же завершённая проверка уходит в историю (задача T123, решение D027):
`db.push_inspection`, следом `db.upload_photos`. Место выбрано не случайно —
это единственный момент, когда проверка закончена: у движка признака
«завершена» нет, а после отчёта аудитор может начать новую, и она перепишет
`inspection.json` вместе со всеми находками и идентификаторами кадров.
"""

from __future__ import annotations

import asyncio
import logging
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, FSInputFile, Message

from src import db, domain
from src.domain import completion
from src.domain.config import Settings
from src.domain.errors import ChecklistVersionMismatch, DomainError
from src.domain.handover import HandedOverError
from src.domain.log_ids import log_id
from src.domain.offline import OfflinePending, assert_reconciled
from src.domain.revision import revision
from src.domain.state import read_state
from src.domain.timing import utc_now
from src.domain.translation import untranslated
from src.report import PhotoMissing, ReportError, build_letter_notes, build_pdf, snapshot_text

from .. import item_labels, sealed, sidecar, stops, view
from ..config import walk_url_from_env
from ..errors import BotNotesError, ChangedSinceReviewError
from ..finish_translate import translate_comments
from ..inspection import read_inspection
from ..keyboards import (
    FINISH_BUILD_CALLBACK,
    FINISH_BUILD_NO_PHOTOS_CALLBACK,
    FINISH_EDIT_CALLBACK,
    FINISH_PICK_PREFIX,
    FINISH_RESUME_CALLBACK,
    REPORT_LANG_PREFIX,
    VERSION_KEEP_CALLBACK,
    VERSION_SYNC_CALLBACK,
    edit_keyboard,
    finish_keyboard,
    pick_record_keyboard,
    report_lang_keyboard,
    technical_keyboard,
    version_mismatch_keyboard,
    without_photos_keyboard,
)
from ..lang import chat_ui_lang
from ..material import MaterialStore
from ..photos import download_all
from ..preliminary import remind
from ..report_lang import inspection_country, offered_langs
from ..texts import t
from .records import show_records

logger = logging.getLogger(__name__)

#: Считаем UTF-16 units: эмодзи за пределами BMP не должны протолкнуть длинное
#: письмо в сообщение, которое Telegram откажется принять.
_MESSAGE_TEXT_LIMIT = 4096


async def deliver_letter(message: Message, letter: str, lang: str) -> None:
    """Короткое письмо — сообщением, длинное — полным UTF-8 файлом, без обрезки."""
    text = t("finish.letter", lang, letter=letter)
    if len(text.encode("utf-16-le")) // 2 <= _MESSAGE_TEXT_LIMIT:
        await message.answer(text)
        return
    await message.answer_document(
        BufferedInputFile(letter.encode("utf-8"), filename="letter.txt"),
        caption=t("finish.letter_file", lang),
    )


async def refuse_if_sealed(message: Message, chat_id: int, lang: str) -> bool:
    """Сданную проверку завершение не трогает: отказ и обе двери (D080). `True` — отказано.

    Страж стоит и внутри домена (`domain.guard_writable`), но сюда он не
    доходит до самой записи: аудитору нужен понятный отказ в начале шага, а не
    сообщение «не записалось» в конце.
    """
    if not sealed.is_sealed(chat_id):
        return False
    logger.info("завершение чата %s: проверка сдана — отказ", log_id(chat_id))
    await sealed.refuse(message, lang)
    return True


async def show_summary(message: Message, chat_id: int, lang: str, *, store: MaterialStore) -> None:
    """Итог, список зафиксированного, кадры без записи и слова без кадра.

    Отдельными сообщениями, а не одним: список записей, список кадров и
    придержанные слова по отдельности читаются, а склеенные упираются в предел
    длины сообщения телеграма на первой же реальной проверке (двадцать записей —
    это уже за две тысячи знаков).

    Список, кадры и слова показывает `records.show_records` — та же функция, что
    и команда «что записано» (T139). Одна на оба пути намеренно: две копии списка
    разошлись бы молча, ровно как разошлась пометка нетипичной зоны в T147.
    Здесь к ней добавляется то, чего в середине обхода быть не должно, — оценка
    (T162, D072) и кнопки завершения.
    """
    inspection = read_inspection(chat_id)
    if inspection is None:
        await stops.refuse(message, lang, step="finish.summary", key="material.no_inspection")
        return
    # Подпроцесс (26 мс) — в поток, чтобы бот не вставал на время расчёта (T101).
    try:
        score = await asyncio.to_thread(domain.score, chat_id)
    except ChecklistVersionMismatch as exc:
        # Методику переиздали, пока проверка шла (T148). Отказ блока подробен и
        # верен, но написан тому, кто зовёт блок из кода: в чат он уезжал общим
        # текстом последнего рубежа, из которого не видно ни версий, ни выхода
        # (T167). Обе версии — человеку, оба выхода — кнопками, выбор — за ним.
        logger.warning("расхождение версии методики в чате %s: %s", log_id(chat_id), exc)
        await stops.refuse(
            message,
            lang,
            step="finish.summary",
            key="finish.version_mismatch",
            reply_markup=version_mismatch_keyboard(lang),
            recorded=exc.recorded,
            current=exc.current,
        )
        return
    await message.answer(
        t(
            "finish.summary",
            lang,
            pct=view.percent(score.pct),
            grade=score.grade,
            label=score.label(lang),
            total=len(inspection.findings),
            counts=view.counts_line(score.counts),
        )
    )

    await show_records(message, chat_id, lang, store=store)

    await message.answer(
        t("finish.ask", lang),
        reply_markup=finish_keyboard(lang, can_edit=bool(inspection.findings)),
    )


def _reader(photos: Mapping[str, str]) -> Callable[[str], bytes | None]:
    """Как достать байты кадра по его идентификатору телеграма.

    Синхронная функция намеренно: такой её ждёт `db.upload_photos`, и зовётся
    она уже в рабочем потоке. Читается то, что бот скачал для отчёта, — второй
    поход в телеграм за теми же кадрами стоил бы и времени, и лимитов.
    """

    def read(file_id: str) -> bytes | None:
        path = photos.get(file_id)
        if path is None:
            return None
        try:
            return Path(path).read_bytes()
        except OSError:
            # Кадр скачался, но не читается. Молча выдать «кадра нет» нельзя:
            # `upload_photos` перечислит его как потерянный, а причина — здесь.
            logger.exception("кадр %s не прочитался с диска", file_id)
            return None

    return read


async def archive(
    message: Message,
    chat_id: int,
    photos: Mapping[str, str],
    lang: str,
    *,
    allow_missing: bool,
    report: Path | None = None,
    lost: int = 0,
    source_settings: Settings | None = None,
) -> bool:
    """Отправить завершённую проверку в историю: сама проверка, затем кадры (T123).

    Зовётся ПОСЛЕ того, как отчёт и письмо уже у аудитора, и ни один её исход
    не отменяет сделанного: человек стоит на точке, документ он получил, и
    отказ базы для него — не повод переделывать проверку (D027).

    Четыре исхода, и они разные:

    * `ConfigError` — базы (или хранилища) в этой конфигурации просто нет.
      Работа без базы законна, и сообщать о ней нечего: строка в журнал.
    * `VersionMismatchError` — база в полном порядке, а методику переиздали,
      пока шла проверка (T182). Разбирается ОТДЕЛЬНО и до общей ветки: см. ниже.
    * прочий `DbError` — база есть, но не приняла. Молчать нельзя: аудитор
      иначе останется уверен, что история сохранена, а она нет.
    * успех — ни одного лишнего сообщения.

    Слив и выгрузка вынесены в поток: обе ходят в сеть, а цикл событий
    обслуживает и других аудиторов, и таймеры альбомов (T101).
    """
    try:
        if source_settings is None:
            inspection_id = await asyncio.to_thread(db.push_inspection, chat_id)
        else:
            inspection_id = await asyncio.to_thread(
                db.push_inspection, chat_id, source_settings=source_settings
            )
    except db.ConfigError as exc:
        logger.info("проверка чата %s не сливается в историю: %s", log_id(chat_id), exc)
        # Legacy callers may intentionally operate without a database. A durable
        # delivery must remain pending until its required archive really succeeds.
        return source_settings is None
    except db.VersionMismatchError as exc:
        # Расхождение версии методики — не отказ базы (T182, задача #149). Связь
        # цела, строка не легла из-за того, что методику переиздали между итогом
        # и сливом, и текст «база не ответила» отправил бы аудитора чинить не то.
        # Отличается это ТИПОМ, а не разбором текста: сам текст `PushError`
        # написан тому, кто зовёт блок из кода, и правится вместе с кодом.
        #
        # Текст и клавиатура — те же, что на подсчёте (T167): случай тот же,
        # выходы те же, а вторая формулировка одного и того же разошлась бы с
        # первой молча. Клавиатура здесь обязательна: последняя строка текста
        # называет два выхода, и один из них — кнопка. Без неё сообщение врало
        # бы, а довести проверку до истории аудитору было бы нечем.
        logger.warning("расхождение версии методики на сливе чата %s: %s", log_id(chat_id), exc)
        await stops.refuse(
            message,
            lang,
            step="finish.archive",
            key="finish.version_mismatch",
            reply_markup=version_mismatch_keyboard(lang),
            recorded=exc.recorded,
            current=exc.current,
        )
        return False
    except db.InspectionLimitError as exc:
        # Лимит тестового периода (D755): тип раньше `UnitRefusedError`, от
        # которого он наследует, — иначе текст сказал бы «точки нет в
        # пространстве», а точка есть, места нет.
        logger.warning("слив проверки чата %s отклонён лимитом: %s", log_id(chat_id), exc)
        await stops.refuse(
            message,
            lang,
            step="finish.archive",
            key="finish.limit_reached",
            unit=exc.unit,
            limit=exc.limit,
        )
        return False
    except db.UnitRefusedError as exc:
        # Сторож справочника пространства (#482): база ответила, и ответила
        # «нет». Текст «база не ответила» звал бы подождать и не начинать новую,
        # а повтор здесь не поможет никогда — нужна другая точка или правка
        # справочника в УК. Отличается это типом, как и расхождение версии.
        logger.warning("слив проверки чата %s отклонён сторожем точки: %s", log_id(chat_id), exc)
        await stops.refuse(
            message, lang, step="finish.archive", key="finish.unit_refused", unit=exc.unit
        )
        return False
    except db.DbError:
        logger.exception("слив проверки чата %s не удался", log_id(chat_id))
        await stops.refuse(message, lang, step="finish.archive", key="finish.not_archived")
        return False

    translation_saved = True
    if source_settings is not None:
        try:
            await asyncio.to_thread(snapshot_text.archive, chat_id, source_settings, inspection_id)
        except (db.DbError, OSError):
            logger.exception("Перевод сдачи не перенесён в кэш документов")
            translation_saved = False

    try:
        await asyncio.to_thread(
            db.upload_photos,
            inspection_id,
            fetch=_reader(photos),
            allow_missing=allow_missing,
        )
    except db.ConfigError as exc:
        logger.info("кадры проверки чата %s не выгружаются: %s", log_id(chat_id), exc)
        return False
    except db.PhotosDeferredError as exc:
        # Хранилище лежит (#459, D259: оно на MUSPELHEIM, а тот засыпает).
        # Проверка в истории, кадры в базе строками без ссылки — их дольёт
        # дозагрузка (`photo_backfill`). Аудитору — что делать ничего не надо.
        logger.warning("кадры проверки чата %s отложены до дозагрузки: %s", log_id(chat_id), exc)
        # Кадры, которых телеграм не отдал уже на сдаче (`lost`), дозагрузка
        # вернуть не обещает: за них «догрузим сам» было бы неправдой (ревью #514).
        if lost:
            await message.answer(t("finish.photos_deferred_partial", lang, lost=lost))
        else:
            await message.answer(t("finish.photos_deferred", lang))
        # Отчёт уехал бы в то же лежащее хранилище и ждал бы отказа ещё раз,
        # пока бот, обрабатывающий сообщения по одному, стоит для всех.
        if report is not None:
            logger.warning(
                "отчёт проверки %s в хранилище не выгружен: хранилище недоступно", inspection_id
            )
        return False
    except db.DbError:
        logger.exception("выгрузка кадров проверки чата %s не удалась", log_id(chat_id))
        await message.answer(t("finish.photos_not_archived", lang))
        return False

    if report is None:
        return translation_saved

    # Готовый отчёт уезжает в хранилище (T336, #317). Тот самый файл, что
    # получил аудитор, а не пересобранный: пересборка дала бы второй документ,
    # и «что именно у партнёра на руках» снова остался бы без ответа.
    #
    # Отказ здесь молчит для аудитора намеренно. Отчёт у него уже есть, история
    # записана, и сообщение «не сохранился отчёт» на точке значило бы для него
    # ровно ничего: починить он это не может, а проверка сдана. Цена названа в
    # журнале, и она настоящая — в админке этой проверки документа не будет.
    try:
        data = await asyncio.to_thread(report.read_bytes)
        stored = await asyncio.to_thread(db.upload_report, inspection_id, data=data)
    except db.ConfigError as exc:
        logger.info("отчёт проверки чата %s не выгружается: %s", log_id(chat_id), exc)
        return False
    except (db.DbError, OSError):
        logger.exception("выгрузка отчёта проверки чата %s не удалась", log_id(chat_id))
        return False
    else:
        logger.info(
            "отчёт проверки %s в хранилище: %s (%d байт%s)",
            inspection_id,
            stored.storage_path,
            stored.size_bytes,
            ", уже лежал" if stored.already else "",
        )

    if translation_saved:
        from src.bot import auto_accept

        try:
            await asyncio.to_thread(auto_accept.complete, inspection_id, chat_id, source_settings)
        except db.DbError:
            logger.exception("Автоматическая приёмка отложена; долговечный снимок сохранён")
            await message.answer(t("finish.auto_accept_pending", lang))
            return False
    return translation_saved


async def warn_untranslated(message: Message, inspection: domain.Inspection, lang: str) -> None:
    """Сказать, что часть отчёта напечатана не на языке отчёта (T186, задача #153).

    Отчёт к этому моменту уже у аудитора, и это не оплошность порядка. Отказ
    здесь означал бы, что человек уезжает с точки без документа из-за
    непереведённого справочного поля: ошибка не его, править данные управляющей
    компании он не может, а партнёру нужен отчёт. Молча же печатать чужой язык
    нельзя — партнёр заметит это первым и будет прав.

    В чат идут коды: они не переводятся, и именно с ними идут в управляющую
    компанию. Сами значения полей — в журнал стенда: аудитору на точке они
    ничего не решают, а тому, кто понесёт правку, нужны дословно.

    Читается методика с диска, поэтому вызов уходит в поток — как и остальные
    обращения к ней из разговора.

    Собственный отказ этой проверки ничего за собой не роняет — по той же
    причине, по которой её не делают отказом: за ней стоят письмо партнёру и
    слив в историю (T123), и уронить их из-за непрочитанной методики было бы
    хуже, чем не прочитать её. Цена известна и названа: предупреждения не
    будет, причина — в журнале.
    """
    codes = {finding.code for finding in inspection.findings}
    zones = {finding.zone for finding in inspection.findings}
    try:
        found = await asyncio.to_thread(
            untranslated, inspection.report_lang, codes=codes, zones=zones
        )
    except (DomainError, OSError):
        logger.exception("язык методики не проверен для чата %s", log_id(message.chat.id))
        return
    if not found:
        return
    labels = await asyncio.to_thread(item_labels.chat_texts, message.chat.id)
    logger.warning(
        "методика не переведена на язык отчёта %s (чат %s): %s",
        inspection.report_lang,
        log_id(message.chat.id),
        "; ".join(f"{one.code}.{one.field} = «{one.text}»" for one in found),
    )
    await message.answer(
        t(
            "finish.untranslated",
            lang,
            lang=inspection.report_lang,
            codes=", ".join(
                dict.fromkeys(
                    item_labels.shown(one.code, lang, chat_id=message.chat.id, texts=labels)
                    for one in found
                )
            ),
        )
    )


def _seal(
    chat_id: int, inspection: domain.Inspection, *, expected_revision: str | None = None
) -> bool:
    """Поставить признак сдачи (T153, #546). Не легла заметка — `False` и журнал.

    Отказ не роняет сдачу: отчёт важнее заметки. Цена названа: `/start` снова
    назовёт проверку незавершённой, а окно #546 на этот раз останется открытым.
    """

    def unchanged() -> bool:
        current = read_inspection(chat_id)
        return (
            current is not None
            and revision(current) == expected_revision
            and not sidecar.handed_over(chat_id)
        )

    try:
        sidecar.mark_handed_over(
            chat_id,
            len(inspection.findings),
            still_current=None if expected_revision is None else unchanged,
        )
    except BotNotesError:
        logger.exception("отметка о сдаче проверки чата %s не записалась", log_id(chat_id))
        return False
    return True


def _unseal(chat_id: int, sealed: bool, run_id: str = "") -> None:
    """Отчёт не собрался — снять печать, поставленную перед сборкой (#546)."""
    if not sealed:
        return
    try:
        with domain.holding_notes(chat_id):
            if domain.run_id(chat_id) != run_id:
                return
            sidecar.unmark_handed_over_locked(chat_id)
    except BotNotesError:
        logger.exception("печать проверки чата %s не снялась", log_id(chat_id))


async def deliver(
    message: Message,
    chat_id: int,
    lang: str,
    *,
    allow_missing: bool,
    expected_revision: str | None = None,
) -> None:
    """Собрать отчёт и письмо, отдать их в чат и записать проверку в историю.

    Кадры скачиваются заранее и отдаются `report` готовой картой: `build_pdf`
    синхронный и выполняется в рабочем потоке, а качать из него нельзя — там нет
    цикла событий. Карта же держит правило «где лежит кадр» в одном месте.

    `expected_revision` — отпечаток проверки, который аудитор видел в итоге
    (мини-апп): сверяется под замком заметок, прямо перед печатью (#1407).

    Временная папка с кадрами живёт до конца работы, а не до отдачи PDF: та же
    карта нужна выгрузке кадров в хранилище (T123). Скачивать их второй раз
    значило бы платить телеграму дважды за один и тот же кадр.
    """
    bot = message.bot
    inspection = read_inspection(chat_id)
    if bot is None or inspection is None:
        await stops.refuse(message, lang, step="finish.build", key="material.no_inspection")
        return
    if await refuse_if_sealed(message, chat_id, lang):
        return
    try:
        assert_reconciled(chat_id)
    except OfflinePending:
        await stops.refuse(message, lang, step="finish.offline", key="finish.offline_pending")
        return
    from src.domain.technical import TechnicalRefused, assert_complete

    try:
        assert_complete(chat_id)
    except TechnicalRefused:
        await stops.refuse(
            message,
            lang,
            step="finish.build",
            key="finish.technical_pending",
            reply_markup=technical_keyboard(lang, walk_url_from_env(chat_id)),
        )
        return
    source_revision = revision(inspection)
    if expected_revision is not None and expected_revision != source_revision:
        await stops.refuse(message, lang, step="finish.seal", key="finish.changed_since_review")
        return
    await message.answer(t("finish.building", lang))
    finish_candidate = utc_now()
    try:
        sealed = _seal(chat_id, inspection, expected_revision=source_revision)
    except OfflinePending:
        await stops.refuse(message, lang, step="finish.offline", key="finish.offline_pending")
        return
    except ChangedSinceReviewError:
        await stops.refuse(message, lang, step="finish.seal", key="finish.changed_since_review")
        return
    if not sealed:
        raise DomainError("Проверка не запечатана; сдача отменена")
    try:
        job = await asyncio.to_thread(
            completion.snapshot, chat_id, inspection.run_id, source_revision
        )
        from src.domain.offline import clients as prepared_clients

        # Prepared runs were explicitly reviewed as written. Optional inference must
        # never extend the finalization critical path or silently change that review.
        translate_failed = 0
        if not prepared_clients(chat_id, job):
            translate_failed = await asyncio.to_thread(
                translate_comments, chat_id, inspection, source_settings=job
            )
        if translate_failed:
            await message.answer(t("finish.autotranslate_failed", lang, count=translate_failed))
        inspection = read_state(chat_id, job) or inspection
        country = await asyncio.to_thread(inspection_country, inspection)
        await asyncio.to_thread(completion.finish_snapshot, chat_id, job, finish_candidate)
    except BaseException:
        _unseal(chat_id, sealed, inspection.run_id)
        raise
    refs = [ref for finding in inspection.findings for ref in finding.photos]
    refs += [ref for field in inspection.info.values() for ref in field.photos]
    technical = inspection.technical_snapshot or {"checks": inspection.technical_checks.values()}
    refs += [ref for check in technical.get("checks", []) for ref in check.get("photos", [])]
    with tempfile.TemporaryDirectory(prefix="bot-report-") as tmp:
        # Кадры живут только на время сборки: своего хранилища фотографий у
        # продукта нет (`docs/06-mvp-bot.md`, технические требования), хватает
        # идентификатора телеграма.
        pdf_delivered = False
        try:
            found = await download_all(bot, refs, Path(tmp))
            try:
                pdf = await asyncio.to_thread(
                    build_pdf,
                    chat_id,
                    fetch_photo=found.get,
                    allow_missing_photos=allow_missing,
                    finished_at=finish_candidate,
                    country=country,
                    source_settings=job,
                )
            except PhotoMissing as exc:
                # Решение «собрать без кадра» принимает аудитор, а не код: отчёт без
                # доказательства партнёр справедливо оспорит.
                await stops.refuse(
                    message,
                    lang,
                    step="finish.build",
                    key="finish.photos_missing",
                    reply_markup=without_photos_keyboard(lang),
                    reason=exc,
                )
                _unseal(chat_id, sealed, inspection.run_id)
                return
            except ReportError:
                # Текст движка — для того, кто чинит стенд: в нём внутренности
                # рендерера, пути во временный каталог и совет поставить системные
                # библиотеки (T151). Аудитору на точке нужен не он.
                logger.exception("отчёт чата %s не собрался", log_id(chat_id))
                await stops.refuse(message, lang, step="finish.build", key="finish.pdf_failed")
                _unseal(chat_id, sealed, inspection.run_id)
                return

            filename = pdf.name
            pdf = await asyncio.to_thread(completion.prepare, chat_id, job, pdf, found)
            await message.answer_document(FSInputFile(pdf, filename=filename))
            pdf_delivered = True
            await asyncio.to_thread(completion.mark, chat_id, job, "delivered")
            await asyncio.to_thread(
                completion.publish_finished, chat_id, job, inspection.run_id, source_revision
            )
            inspection = read_state(chat_id, job) or inspection
        except BaseException:
            if not pdf_delivered:
                _unseal(chat_id, sealed, inspection.run_id)
            raise
        # Archive is mandatory; optional follow-up messages cannot skip it.
        archived = await archive(
            message,
            chat_id,
            found,
            lang,
            allow_missing=allow_missing,
            report=pdf,
            lost=len(set(refs) - set(found)),
            source_settings=job,
        )
        if archived:
            await asyncio.to_thread(completion.mark, chat_id, job, "archived")
        # Сразу под документом, а не до сборки: предупреждение говорит о том,
        # что в этом самом файле напечатано, и читается вместе с ним.
        await warn_untranslated(message, inspection, lang)
        # Отчёт у аудитора. Проверка запечатана ещё до сборки (#546); если печать
        # тогда не легла — последняя попытка теперь, как было до #546.
        if not sealed:
            _seal(chat_id, inspection)
        # Накопитель непокрытых формулировок уезжает в свою историю вместе с
        # проверкой (T269, #228): собранное относится к ней, а следующая
        # обязана начинаться с пустого накопителя — иначе слова прошлой точки
        # посчитались бы в этой. Перенос локальный, базы не касается, поэтому
        # стоит здесь, а не в сливе в историю (`archive`): без базы слив
        # законно не делается вовсе, а сигнал терять нельзя — ради этого
        # накопитель и лежит рядом с заметками, а не в базе.
        #
        # Отказ здесь ничего за собой не роняет по той же причине, что и
        # отметка о сдаче: отчёт уже у аудитора. Цена названа: накопитель
        # останется открытым и доедет до истории следующим завершением.
        try:
            await asyncio.to_thread(
                domain.archive_uncovered, chat_id, expected_run_id=inspection.run_id
            )
        except (DomainError, OSError):
            logger.exception("накопитель чата %s не уехал в историю", log_id(chat_id))
        try:
            letter = await asyncio.to_thread(build_letter_notes, chat_id, source_settings=job)
        except ReportError:
            # Свой текст, а не тот же: отчёт аудитор к этому моменту уже
            # получил, и «отчёт не собрался» было бы неправдой (T151).
            logger.exception("письмо чата %s не собралось", log_id(chat_id))
            await message.answer(t("finish.letter_failed", lang))
        else:
            await deliver_letter(message, letter.text, lang)
            # Обратная связь аудитора записана не на языке письма: в письме и в PDF
            # её нет, и молчать об этом нельзя (D663) — отдельным сообщением под
            # письмом, чтобы не попасть в текст, который копируют партнёру.
            if letter.feedback_skipped:
                await message.answer(
                    t(
                        "finish.feedback_skipped",
                        lang,
                        recorded=letter.feedback_lang,
                        letter_lang=inspection.report_lang,
                    )
                )

        # Последним сообщением: отчёт предварительный, принять его надо в вебе. После
        # слива, а не до: ссылка ведёт на строку истории, которой до него нет.
        await remind(message, chat_id, lang)


def build_finish_router(store: MaterialStore) -> Router:
    """Роутер завершения: команда `/finish` и кнопки под итогом.

    `store` — очередь ожидания: при завершении называются не только кадры без
    записи, но и слова, кадра не дождавшиеся (T241). Живёт она в памяти
    процесса, поэтому приходит сюда сборкой диспетчера, а не читается здесь.
    """
    router = Router(name="finish")

    def chat_of(callback: CallbackQuery) -> tuple[Message, int, str] | None:
        message = callback.message
        if not isinstance(message, Message):
            return None
        chat_id = message.chat.id
        return message, chat_id, chat_ui_lang(chat_id)

    @router.message(Command("finish"))
    async def on_finish(message: Message) -> None:
        chat_id = message.chat.id
        lang = chat_ui_lang(chat_id)
        if await refuse_if_sealed(message, chat_id, lang):
            return
        await show_summary(message, chat_id, lang, store=store)

    @router.callback_query(F.data == VERSION_SYNC_CALLBACK)
    async def on_version_sync(callback: CallbackQuery) -> None:
        """Перевести проверку на действующую методику — по явному нажатию (T167).

        Перевод меняет то, чем проверка будет измеряться, поэтому он и в блоке
        `domain` сделан отдельным вызовом, а не поведением подсчёта. След
        остаётся в самой проверке: отвечать «по какой методике это посчитали»
        придётся тогда, когда логов стенда уже не будет.
        """
        await callback.answer()
        here = chat_of(callback)
        if here is None:
            return
        message, chat_id, lang = here
        if await refuse_if_sealed(message, chat_id, lang):
            return
        try:
            # Подпроцесса тут нет, но есть чтение и запись файла проверки под
            # блокировкой — в поток по той же причине, что и подсчёт (T101).
            inspection = await asyncio.to_thread(domain.sync_checklist_version, chat_id)
        except HandedOverError:
            await sealed.refuse(message, lang)
            return
        except DomainError:
            logger.exception(
                "перевод проверки чата %s на действующую методику не удался", log_id(chat_id)
            )
            await stops.refuse(
                message, lang, step="finish.version", key="finish.version_sync_failed"
            )
            return
        await message.answer(t("finish.version_synced", lang, current=inspection.checklist_version))
        # Тупик кончается там же, где начался: аудитор снова видит итог и кнопки
        # завершения, а не остаётся с одним сообщением о переводе.
        await show_summary(message, chat_id, lang, store=store)

    @router.callback_query(F.data == VERSION_KEEP_CALLBACK)
    async def on_version_keep(callback: CallbackQuery) -> None:
        """Второй выход: вернуть прежнюю версию методики. Делается не в боте.

        Бот тут ничего не переставляет — он говорит, в каком положении осталась
        проверка и что она никуда не делась. Решение принято человеком, и
        подталкивать его ко второму нажатию нечем.
        """
        await callback.answer()
        here = chat_of(callback)
        if here is None:
            return
        message, chat_id, lang = here
        inspection = read_inspection(chat_id)
        if inspection is None:
            await stops.refuse(message, lang, step="finish.version", key="material.no_inspection")
            return
        await message.answer(t("finish.version_kept", lang, recorded=inspection.checklist_version))

    @router.callback_query(F.data == FINISH_EDIT_CALLBACK)
    async def on_edit(callback: CallbackQuery) -> None:
        await callback.answer()
        here = chat_of(callback)
        if here is None:
            return
        message, chat_id, lang = here
        inspection = read_inspection(chat_id)
        if inspection is None or not inspection.findings:
            await message.answer(t("finish.empty", lang))
            return
        await message.answer(
            t("finish.pick_edit", lang),
            reply_markup=pick_record_keyboard([f.n for f in inspection.findings]),
        )

    @router.callback_query(F.data.startswith(FINISH_PICK_PREFIX))
    async def on_pick(callback: CallbackQuery) -> None:
        await callback.answer()
        here = chat_of(callback)
        if here is None:
            return
        message, chat_id, lang = here
        raw = (callback.data or "").removeprefix(FINISH_PICK_PREFIX)
        inspection = read_inspection(chat_id)
        finding = None if inspection is None or not raw.isdigit() else inspection.finding(int(raw))
        if finding is None:
            await message.answer(t("edit.gone", lang, n=raw))
            return
        await message.answer(
            view.record_lines([finding], lang, chat_id=chat_id),
            reply_markup=edit_keyboard(finding.n, lang),
        )

    async def open_info(message: Message, state: FSMContext, chat_id: int, lang: str) -> None:
        """Язык отчёта назначен — дальше как раньше: информационная часть, потом `deliver`.

        Импорт местный и намеренно: информационная часть зовёт `deliver` из
        этого же модуля, и на верхнем уровне два модуля ссылались бы друг на
        друга. Разрывается связь здесь, в одной строке, а не переносом сборки
        отчёта в третий модуль — её подменяют тесты по имени
        `src.bot.routers.finish.build_pdf`.
        """
        from .info import start_info

        await start_info(message, state, chat_id, lang)

    async def apply_report_lang(
        message: Message, state: FSMContext, chat_id: int, lang: str, report_lang: str
    ) -> None:
        """Назначить язык отчёта и открыть информационную часть.

        Язык задаётся ДО неё: значения полей («да», «нет», слова даты) пишутся
        словами на языке отчёта, и сменить язык после значило бы получить в
        одном отчёте два языка.
        """
        try:
            await asyncio.to_thread(domain.set_report_lang, chat_id, report_lang)
        except HandedOverError:
            await sealed.refuse(message, lang)
            return
        except DomainError:
            logger.exception("язык отчёта %s не задан в чате %s", report_lang, log_id(chat_id))
            await stops.refuse(
                message, lang, step="finish.report_lang", key="finish.report_lang_failed"
            )
            return
        await open_info(message, state, chat_id, lang)

    @router.callback_query(F.data == FINISH_BUILD_CALLBACK)
    async def on_build(callback: CallbackQuery, state: FSMContext) -> None:
        """«Сформировать предварительный отчёт»: язык отчёта, затем информационная часть.

        Порядок задан решениями D069 и D070 (задача T158): «Завершить» →
        подтверждение → информационная часть → PDF и письмо. Собранный раньше
        документ ответов на эти вопросы не содержит, и заметил бы это партнёр,
        а не аудитор. Сама сборка стоит за последним вопросом — `deliver`
        зовётся оттуда.

        С D415 перед информационной частью стоит язык отчёта: на старте его не
        спрашивают. Языков у страны пиццерии больше одного — спрашиваем кнопками;
        ровно один — берём молча.
        """
        await callback.answer()
        here = chat_of(callback)
        if here is None:
            return
        message, chat_id, lang = here
        if await refuse_if_sealed(message, chat_id, lang):
            return
        inspection = read_inspection(chat_id)
        if inspection is None:
            await stops.refuse(message, lang, step="finish.build", key="material.no_inspection")
            return
        langs = await offered_langs(inspection)
        if len(langs) == 1:
            await apply_report_lang(message, state, chat_id, lang, langs[0])
            return
        await message.answer(
            t("finish.ask_report_lang", lang), reply_markup=report_lang_keyboard(langs)
        )

    @router.callback_query(F.data.startswith(REPORT_LANG_PREFIX))
    async def on_report_lang(callback: CallbackQuery, state: FSMContext) -> None:
        """Язык отчёта выбран кнопкой. Берётся только из перечня страны пиццерии.

        Перечень считается заново, а не читается из данных кнопки: кнопка могла
        остаться от прошлой проверки, и подставить с неё язык, которого у этой
        пиццерии нет, значило бы напечатать партнёру не тот отчёт.
        """
        await callback.answer()
        here = chat_of(callback)
        if here is None:
            return
        message, chat_id, lang = here
        if await refuse_if_sealed(message, chat_id, lang):
            return
        inspection = read_inspection(chat_id)
        if inspection is None:
            await stops.refuse(
                message, lang, step="finish.report_lang", key="material.no_inspection"
            )
            return
        chosen = (callback.data or "").removeprefix(REPORT_LANG_PREFIX)
        if chosen not in await offered_langs(inspection):
            await stops.refuse(
                message, lang, step="finish.report_lang", key="finish.report_lang_gone"
            )
            return
        await apply_report_lang(message, state, chat_id, lang, chosen)

    @router.callback_query(F.data == FINISH_BUILD_NO_PHOTOS_CALLBACK)
    async def on_build_without_photos(callback: CallbackQuery) -> None:
        """Пересборка без кадров. Информационную часть заново не спрашиваем:
        она уже пройдена — эта кнопка появляется после неудавшейся сборки."""
        await callback.answer()
        here = chat_of(callback)
        if here is None:
            return
        message, chat_id, lang = here
        await deliver(message, chat_id, lang, allow_missing=True)

    @router.callback_query(F.data == FINISH_RESUME_CALLBACK)
    async def on_resume(callback: CallbackQuery) -> None:
        await callback.answer()
        here = chat_of(callback)
        if here is None:
            return
        message, _, lang = here
        await message.answer(t("finish.resumed", lang))

    return router
