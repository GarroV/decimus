"""Раздел «Проверки»: что показать и чем это взято.

Ни одной цифры собственного производства. Процент, буква, вычеты, разбивка по
зонам и счётчики классов приезжают из базы такими, какими их положил движок при
завершении проверки, и отсюда идут прямо в шаблон. Арифметики в этом модуле нет
вовсе — это техническая гарантия принципа «оценка считается движком, и только
им», а не обещание: импорт `engine` из `src.web` роняет прогон (контракт
`engine-not-imported` в `lint-imports`).

Свой SQL поверх тех же таблиц здесь тоже не пишется: чтение — `src/db/queries`,
снятие — `src/db/retract` (D086/D089). Второго понятия «удаление» в админке не
заводится.

**«Снятых нет» и «вам их не видно» — разные ответы.** Снятые проверки видит
только администратор истории, и приходит он отдельным подключением
(`DATABASE_RETRACTION_URL`). Когда его нет, страница говорит об этом вслух, а
не показывает молча укороченный список.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date

from src.db import (
    accept,
    country_report_langs,
    mailing_templates,
    move,
    previews,
    queries,
    reports,
    retract,
)
from src.db import letters as letters_store
from src.db.config import load_retraction_settings
from src.db.errors import DatabaseTargetError, DbError, MoveError
from src.db.models import InspectionDetail, InspectionRow, ItemUsage
from src.db.plan_rows import TermsProvider
from src.db.reach import Reach, reach_of
from src.domain.errors import ConfigError as DomainConfigError
from src.domain.models import REPORT_LANGS
from src.domain.permissions import SIDE_HQ, side_of
from src.domain.report_langs import FALLBACK_LANGS, country_of_city
from src.domain.tenants import HQ_TENANT, canonical_tenant
from src.report import current_pdf, documents, info_titles, letter_markup, plan_terms
from src.report.documents import letter as build_letter
from src.report.errors import ReportError
from src.report.letters import TEMPLATES as letter_templates
from src.report.letters import LetterError
from src.report.letters import sources as letter_sources

logger = logging.getLogger(__name__)


def offered_report_langs(head: InspectionRow) -> tuple[str, ...]:
    """Offer the country's configured report languages, not every generator language."""
    try:
        country = head.unit_country or country_of_city(head.city)
        return tuple(country_report_langs.langs_for(country))
    except DomainConfigError:
        logger.warning("Языки отчёта не настроены; предлагаем стандартные RU/EN")
        return FALLBACK_LANGS


@dataclass(frozen=True)
class Registry:
    """Реестр проверок вместе с ответом на вопрос «а всё ли я вижу»."""

    rows: tuple[InspectionRow, ...]
    #: Видны ли снятые проверки. `False` — не «их нет», а «подключение
    #: администратора истории не задано»; страница обязана сказать это словами.
    retracted_visible: bool
    #: Проверки на приёмке (D199) — обойдены, ждут вычитки и подтверждения.
    #: Отдельным списком, а не в `rows`: в историю сети они ещё не входят.
    review: tuple[InspectionRow, ...] = ()
    #: Принятые, прочитанные с отбором по месту, букве, виду и названию — только
    #: когда период не поместился в предел и строки `rows` для отбора неполны.
    #: `None` — `rows` уже всё множество периода, отбор делает экран.
    accepted: tuple[InspectionRow, ...] | None = None
    #: Принятые периода по месту `(страна, город, число)` с отбором по букве, виду
    #: и названию, но без отбора по месту: счётчики стран и «N из M» читают
    #: настоящее число, а не длину первой страницы. `None` — не читалось.
    place_counts: tuple[tuple[str, str, int], ...] | None = None
    #: Записи ждущих приёмки по классам `{id: {класс: число}}`. `None` — не
    #: прочиталось: строка приёмки тогда молчит, а не врёт «без нарушений».
    review_classes: Mapping[str, Mapping[str, int]] | None = field(default=None)

    @property
    def retracted_count(self) -> int:
        return sum(1 for row in self.rows if row.retracted)


def retraction_available() -> bool:
    """Задано ли подключение администратора истории.

    Отдельной функцией, потому что ответ нужен двум местам сразу: реестру
    (показывать ли снятые) и карточке (предлагать ли снятие). Связь с базой
    здесь не проверяется — только наличие настройки; поломка подключения
    вылезет отказом на самом вызове, и переспрашивать её заранее значило бы
    ходить в сеть дважды.

    Задано, но ведёт не в ту базу (`DatabaseTargetError`, #515), — не «функции
    нет», а поломка стенда: отказ уходит наверх и показывается страницей с
    названными базами. Спрятать кнопки снятия здесь значило бы сделать
    расхождение невидимым, а записи через это подключение ушли бы в чужую базу.
    """
    try:
        load_retraction_settings()
    except DatabaseTargetError:
        raise
    except DbError:
        return False
    return True


def sees_retracted(reach: Reach) -> bool:
    """Читать ли снятые для этого читателя: только сторона УК и при заданном подключении.

    Партнёр снятых не видит ни в реестре, ни в карточке — ни проверок УК своей
    страны, ни причин снятия (D516, #580). Снимает проверки УК, ей и смотреть.
    """
    return side_of(reach.tenant) == SIDE_HQ and retraction_available()


#: Сколько ждущих приёмки читать: очередь показывается целиком и старые сверху
#: (D466), поэтому предел выше предела истории — иначе самые давние, ради
#: которых очередь и стоит наверху, отрезались бы первыми.
REVIEW_LIMIT = 1000
#: Сколько проверок читать на сетку «Календаря» (D497): предел выдачи слоя базы,
#: до трёх месяцев сети с запасом.
CALENDAR_LIMIT = 1000


def load_dated(*, reach: Reach, date_from: date, date_to: date) -> tuple[InspectionRow, ...]:
    """Живые проверки охвата с датой обхода в окне — для сетки «Календаря» (D497)."""
    return tuple(
        queries.list_inspections(
            reach=reach, limit=CALENDAR_LIMIT, date_from=date_from, date_to=date_to
        )
    )


def _review_classes(reach: Reach) -> dict[str, dict[str, int]] | None:
    """Записи ждущих приёмки по классам — одним запросом на всю очередь.

    Не прочиталось — `None` и строка в журнал: строка «что внутри» из-за
    второстепенного чтения не роняет реестр, но и «без нарушений» не говорит.
    """
    try:
        return queries.review_class_counts(reach=reach)
    except DbError:
        logger.warning("Записи ждущих приёмки по классам не прочитались", exc_info=True)
        return None


def load_registry(
    *,
    reach: Reach,
    limit: int,
    date_from: date | None = None,
    date_to: date | None = None,
    country: str = "",
    city: str = "",
    grade: str = "",
    kind: str = "",
    q: str = "",
) -> Registry:
    """Проверки в охвате, свежие по дате обхода — первыми, и отдельно — ждущие приёмки.

    Очередь приёмки идёт по тому же охвату, что история (D283, D289): УК видит
    ждущие партнёра, но подтверждать их не может — это решает карточка.

    Период (`date_from`/`date_to`, по дате обхода) сужает только историю:
    очередь приёмки показывается целиком — ждущая не должна потеряться за
    выбранным месяцем.

    Отбор (`country`, `city`, `grade`, `kind`, `q`) читается в базе, а не поверх
    первой страницы: счётчик «Принятых» называет настоящее число проверок по тем
    же условиям, и когда их больше предела, список — последние `limit` из них.
    """
    review = tuple(queries.list_inspections(reach=reach, limit=REVIEW_LIMIT, on_review=True))
    classes = _review_classes(reach)
    narrow = _Narrowing(date_from, date_to, country, city, grade, kind, q)
    if sees_retracted(reach):
        try:
            return _read_history(reach, limit, review, classes, narrow, include_retracted=True)
        except DbError as exc:
            _log_admin_read_failed("реестр", exc)
    return _read_history(reach, limit, review, classes, narrow, include_retracted=False)


@dataclass(frozen=True)
class _Narrowing:
    """Период и отбор реестра — одним значением на оба чтения («Принятые» и счёт)."""

    date_from: date | None
    date_to: date | None
    country: str
    city: str
    grade: str
    kind: str
    q: str

    @property
    def active(self) -> bool:
        return any((self.country, self.city, self.grade, self.kind, self.q))


def _read_history(
    reach: Reach,
    limit: int,
    review: tuple[InspectionRow, ...],
    classes: dict[str, dict[str, int]] | None,
    narrow: _Narrowing,
    *,
    include_retracted: bool,
) -> Registry:
    """Принятые периода: страница строк и счёт по месту — под одной ролью чтения."""
    rows = tuple(
        queries.list_inspections(
            reach=reach,
            limit=limit,
            include_retracted=include_retracted,
            date_from=narrow.date_from,
            date_to=narrow.date_to,
        )
    )
    counts = queries.count_by_place(
        reach=reach,
        include_retracted=include_retracted,
        date_from=narrow.date_from,
        date_to=narrow.date_to,
        grade=narrow.grade,
        kind=narrow.kind,
        q=narrow.q,
    )
    # Период поместился в предел — `rows` и есть всё множество, отбор сделает экран.
    # Не поместился — отбираем в базе: иначе страна или буква, которых нет среди
    # последних `limit` проверок сети, показали бы пустой список при ненулевом счёте.
    accepted = None
    if len(rows) >= limit and narrow.active:
        accepted = tuple(
            queries.list_inspections(
                reach=reach,
                limit=limit,
                include_retracted=include_retracted,
                date_from=narrow.date_from,
                date_to=narrow.date_to,
                country=narrow.country,
                city=narrow.city,
                grade=narrow.grade,
                kind=narrow.kind,
                q=narrow.q,
            )
        )
    return Registry(
        rows=rows,
        retracted_visible=include_retracted,
        review=review,
        accepted=accepted,
        place_counts=tuple((c, g, n) for (c, g), n in sorted(counts.items())),
        review_classes=classes,
    )


def _log_admin_read_failed(where: str, exc: DbError) -> None:
    """Сбой подключения администратора истории — в лог, а экран живёт дальше.

    Настройка необязательная, и ронять из-за неё главный экран нельзя (#307):
    21.09.2026 неверный адрес этого подключения давал 503 «База недоступна» на
    всём реестре при живой базе, а в логе не было ни строки. Экран читается
    обычной ролью — без снятых, — а причина уходит сюда, чтобы её было где
    найти. Если лежит сама база, обычное чтение упадёт следом и честно даст 503.
    """
    logger.warning(
        "%s: чтение под администратором истории не удалось, показано без снятых: %s",
        where,
        exc,
    )


def load_card(inspection_id: str, *, reach: Reach) -> InspectionDetail | None:
    """Проверка целиком: шапка, разбивка оценки, находки, информационная часть.

    `None` — проверки у тенанта нет. Тем же `None` отвечает снятая проверка,
    когда снятые не видны: «такой проверки нет» и «вам её не видно» снаружи
    неразличимы намеренно (`queries.get_inspection`).

    Проверку на приёмке (D199) карточка показывает: это и есть экран, на
    котором её вычитывают и подтверждают.
    """
    if sees_retracted(reach):
        try:
            return queries.get_inspection(
                inspection_id, reach=reach, include_retracted=True, include_on_review=True
            )
        except DbError as exc:
            _log_admin_read_failed("карточка проверки", exc)
    return queries.get_inspection(inspection_id, reach=reach, include_on_review=True)


#: Языки, на которых письмо вообще может быть собрано. Берутся у МЕТОДИКИ
#: (`domain.models.REPORT_LANGS`), а не перечисляются здесь: свой список
#: предложил бы человеку язык, которого в методике нет, и переключение
#: кончалось бы отказом сборщика на ровном месте. Языку ИНТЕРФЕЙСА он не
#: равен и равным не станет: интерфейс и письмо — разные языки (`CLAUDE.md`).
LETTER_LANGS = REPORT_LANGS

#: Шаблоны письма на выбор отправителя (D664) — перечень сборщика, а не свой список.
LETTER_TEMPLATES = letter_templates


@dataclass(frozen=True)
class Letter:
    """Письмо партнёру по записанной проверке — или причина, по которой его нет.

    Три состояния, а не два, и средним из них всё и держится. Письмо может
    собраться и при этом НЕ годиться к отправке: движок печатает связный,
    подписанный текст с верной оценкой, а шапка в нём пустая, срок подставлен
    расчётом вместо ответа аудитора или половина находок на языке записи.
    Такое письмо выглядит готовым — именно поэтому «собралось» и «можно
    отправлять» здесь разные поля, и второе показывается на экране рядом с
    текстом, а не выводится человеком из вида письма.
    """

    #: Текст письма. `None` — собрать не вышло, причина в `failure`.
    text: str | None
    #: Язык, на котором письмо собрано. По умолчанию — язык ОТЧЁТА проверки, а
    #: не язык интерфейса: партнёру пишут на его языке, а не на языке того, кто
    #: открыл админку.
    lang: str | None
    #: Откуда взята методика той версии, которой помечена проверка: снимок или
    #: боевой каталог. Человеку это важно — письмо, собранное по сегодняшней
    #: методике, несло бы партнёру другую букву под прежней датой.
    source: str | None
    #: Можно ли это отправлять как есть.
    ready: bool
    #: Что именно не восстановилось — кодами полей сборщика (`COVER_FIELDS`,
    #: `PLAN_DUE_FIELD`, `FINDING_TEXT_FIELD`, `BLANK_TEXT_FIELD`). Словами их
    #: называет уже интерфейс, на своём языке: `status` сборщика написан
    #: по-английски для инструмента модели, и на экране он был бы чужим языком
    #: посреди русской страницы.
    caveats: tuple[str, ...]
    #: Почему письма нет вовсе. Слова сборщика, без путей с диска.
    failure: str | None

    @property
    def built(self) -> bool:
        return self.text is not None


def stored_letter_bodies(tenant_code: str) -> dict[str, dict[str, str]]:
    """Тексты письма из админки УК (D608) — только для проверок пространства УК.

    Письмо по проверке партнёра его же пространства собирается по встроенному тексту: шаблон
    УК не его. Не прочиталось — встроенный текст со строкой в журнал: письмо из-за
    второстепенной настройки не теряется, а человек видит тот же текст, что был до админки.
    """
    if canonical_tenant(tenant_code) != HQ_TENANT:
        return {}
    try:
        return mailing_templates.bodies()
    except DbError:
        logger.warning("Шаблоны писем УК не прочитались, письмо по встроенному", exc_info=True)
        return {}


def load_letter(
    detail: InspectionDetail, *, lang: str | None = None, template: int | None = None
) -> Letter:
    """Письмо партнёру по уже прочитанной проверке.

    Проверку сюда передают, а не читают второй раз: карточку экран берёт всё
    равно, и второе чтение той же строки означало бы, что шапка над письмом и
    само письмо собраны по двум разным снимкам одной проверки.

    **Пересборка, а не хранение.** Письмо в базе не лежит: его формирует и
    отправляет человек из почты (Q010, D035), а система держит историю
    проверок. Поэтому текст собирается заново — движком, по методике ТОЙ
    версии, которой помечена проверка, и только после того, как посчитанное
    движком сошлось с записанным в базе.

    **Своей сборки здесь нет ни строки.** Правило целиком живёт в
    `src/report/letters.py` — там же, откуда его берёт MCP. Второй экземпляр
    разошёлся бы с первым молча, а увидел бы это партнёр: у него на руках
    оказалось бы письмо, не совпадающее с тем, что система считает отправленным.

    Отказ сборщика страницу не роняет и в 500-ю не превращается: методики той
    версии может не оказаться на диске, и это обычный исход, а не поломка кода.
    Причина говорится словами.
    """
    try:
        собранное = build_letter(
            detail,
            lang=lang,
            papers=letter_sources(),
            template=template,
            bodies=stored_letter_bodies(detail.inspection.tenant_code),
            reach=reach_of(detail.inspection.tenant_code),
        )
    except (LetterError, ReportError, DbError) as отказ:
        return Letter(
            text=None, lang=None, source=None, ready=False, caveats=(), failure=str(отказ)
        )
    # Сборщик отдаёт словарь свободной формы — он написан для инструмента
    # модели, где значения уезжают в JSON. Перечень невосстановленного
    # разбирается здесь по факту, а не по обещанию: пустой кортеж на месте
    # непонятного значения означал бы «всё восстановилось», то есть ровно ту
    # ложь, ради предотвращения которой перечень и заведён.
    сырое = собранное.get("not_restored")
    не_восстановлено = tuple(str(код) for код in сырое) if isinstance(сырое, list) else ()
    return Letter(
        text=str(собранное["letter"]),
        lang=str(собранное["lang"]),
        source=str(собранное["methodology"]),
        ready=bool(собранное["ready_to_send"]),
        caveats=не_восстановлено,
        failure=None,
    )


def accept_card(inspection_id: str, *, tenant: str, actor: str) -> dict[str, str]:
    """Подтвердить проверку своего пространства на приёмке (D199).

    Отказ — `AcceptError` блока `db`; проверка чужого пространства отвечает
    им же, тем же «нет», что несуществующая. Сроки строк экшн-плана, если запрос
    заведётся, берутся у движка (`report.plan_terms`), своих чисел здесь нет.
    """
    terms = plan_terms_for(reach_of(tenant))
    accept.accept_inspection(inspection_id, tenant=tenant, actor=actor, terms=terms)
    try:
        return documents.prepare(inspection_id, reach=reach_of(tenant))
    except (DbError, ReportError, OSError):
        logger.warning("Документы принятой проверки не подготовлены", exc_info=True)
        return {language: "retry" for language in documents.PREPARED_LANGS}


def plan_terms_for(reach: Reach) -> TermsProvider:
    """Поставщик сроков записей для строк плана: проверку читает охват, считает движок."""
    return plan_terms.provider(
        lambda ident: queries.get_inspection(ident, reach=reach, include_on_review=True),
        papers=letter_sources(),
    )


def retract_card(inspection_id: str, *, tenant: str, reason: str) -> retract.Retraction:
    """Снять проверку из истории. Отказ — `RetractionError` блока `db`.

    Своей проверки причины здесь нет: обязательность причины — правило снятия
    (D089), и живёт оно в `src/db/retract.py`. Продублированное здесь, оно
    разошлось бы с оригиналом при первой же правке.
    """
    return retract.retract_inspection(inspection_id, tenant=tenant, reason=reason)


def load_geography(*, reach: Reach) -> dict[str, tuple[str, str]]:
    """География точек `{название: (страна, город)}` — для отбора реестра.

    Отказ базы здесь — не повод не показать реестр: без географии отбор по
    стране и городу просто не предлагается, а список проверок остаётся.
    """
    try:
        return queries.unit_geography(reach=reach)
    except DbError as exc:
        logger.warning("география точек недоступна, отбор по месту не показан: %s", exc)
        return {}


def load_item_usage(*, reach: Reach, code: str, checklist: str) -> ItemUsage | None:
    """Как часто пункт нарушают — для панели «Методики» (D197). `None` — база молчит.

    Сводка — подсказка к правке, а не часть методики: без неё пункт правится
    так же, поэтому отказ базы не роняет экран, а называется на нём строкой.
    """
    try:
        return queries.item_usage(reach=reach, code=code, checklist=checklist)
    except DbError as exc:
        logger.warning("сводка пункта %s недоступна: %s", code, exc)
        return None


def load_edition_since(*, reach: Reach, version: str) -> date | None:
    """С какого дня сборка в работе — для справки карточки (D218). `None` — база молчит.

    Справка — подсказка, а не документ: отказ базы карточку не роняет.
    """
    try:
        return queries.edition_first_used(reach=reach, version=version)
    except DbError as exc:
        logger.warning("первая проверка по сборке %s недоступна: %s", version, exc)
        return None


def move_card(
    inspection_id: str, *, tenant: str, new_date: str, new_unit_id: str, reason: str, actor: str
) -> bool:
    """Перенести проверку по дате и пиццерии (D195). Отказ — `MoveError`.

    Здесь только разбор даты из формы. Обязательность причины, запрет на
    отклонённую и чужую пиццерию — правила переноса, они живут в
    `src/db/move.py` и в самой базе.
    """
    try:
        дата = date.fromisoformat((new_date or "").strip())
    except ValueError:
        raise MoveError(
            "Дата не указана или указана не в формате ГГГГ-ММ-ДД", code="move_date_invalid"
        ) from None
    return move.move_inspection(
        inspection_id,
        tenant=tenant,
        new_date=дата,
        new_unit_id=new_unit_id,
        reason=reason,
        actor=actor,
    )


def load_moves(inspection_id: str, *, reach: Reach) -> tuple[move.MoveRecord, ...]:
    """История переносов карточки, свежие первыми."""
    return move.list_moves(inspection_id, reach=reach)


def load_units(*, reach: Reach) -> tuple[tuple[str, str], ...]:
    """Пиццерии справочника для выбора при переносе: `(id, название)` по алфавиту."""
    return tuple(
        sorted(
            ((ид, имя) for имя, ид in queries.unit_ids(reach=reach).items()),
            key=lambda x: x[1],
        )
    )


def saved_letter(
    inspection_id: str, *, lang: str | None = None
) -> letters_store.SavedLetter | None:
    """Зафиксированное письмо этой проверки — или `None`, если его не фиксировали.

    Разница с `load_letter` не в источнике, а в смысле. `load_letter` собирает
    ЗАГОТОВКУ: она пересобирается каждый раз и от пересборки меняется — правка
    методики, новый шаблон, другая версия движка. Здесь — то, что человек
    прочитал, поправил и подтвердил как отправляемое, и оно не меняется ничем.

    Показывать их одинаково нельзя: у партнёра на руках лежит один-единственный
    текст, и выдать за него сегодняшнюю заготовку значит ответить на вопрос
    «что мы отправили» правдоподобной неправдой.
    """
    return letters_store.latest_letter(inspection_id, lang=lang)


def remember_letter(
    inspection_id: str, *, tenant: str, body: str, lang: str, saved_by: str
) -> letters_store.SavedLetter:
    """Зафиксировать письмо так, как его подтвердил человек.

    Своей проверки текста здесь нет ни строки — она в `src/db/letters.py`, там
    же, где запись. Вторая копия правил разошлась бы с первой молча.

    Разметка письма чистится здесь, при сохранении (`letter_markup`): через эту
    функцию идут и «Сохранить», и «Сохранить черновик на почте». Письмо из одной
    разметки без слов уходит в запись пустым — и запись отказывает своим
    правилом «в нём нет текста», а не лежит в истории «отправленным».
    """
    return letters_store.save_letter(
        inspection_id,
        tenant=tenant,
        body=letter_markup.for_saving(body),
        lang=lang,
        saved_by=saved_by,
    )


@dataclass(frozen=True)
class InfoLine:
    """Одно поле информационной части для экрана: вопрос и ответ рядом.

    Код без вопроса человеку ничего не говорит, а ответ «Да» без вопроса не
    значит вовсе ничего (замечание владельца 28.09). Вопрос берётся из методики
    той версии, которой помечена проверка; нет её — `question` пуст, и экран
    говорит это словами, а не подставляет формулировку другой версии.
    """

    code: str
    question: str | None
    answer: str
    shown_photos: tuple[str, ...] = ()
    missing_photos: int = 0
    photos_known: bool = True


def load_info(
    detail: InspectionDetail,
    *,
    lang: str,
    photo_map: Mapping[str, previews.FindingShots] | None = None,
    photos_known: bool = True,
) -> tuple[tuple[InfoLine, ...], str]:
    """Поля информационной части с формулировками вопросов и исход поиска методики.

    Язык вопроса — язык интерфейса, если методика на нём заведена, иначе язык
    отчёта: вопрос — подпись вокруг ответа, а ответ показывается дословно,
    как записан (`InfoRow`). Своего правила подписей здесь нет — оно общее с
    MCP и живёт в `src/report/info_titles.py`.
    """
    язык = lang if lang in REPORT_LANGS else detail.inspection.report_lang
    подписи, исход = info_titles.titles(
        detail.inspection.checklist_version, lang=язык, papers=letter_sources()
    )
    строки = []
    for row in detail.info:
        кадры = (photo_map or {}).get(row.code, previews.FindingShots((), 0))
        строки.append(
            InfoLine(
                code=row.code,
                question=подписи.get(row.code.strip().upper()),
                answer=row.text,
                shown_photos=кадры.shown,
                missing_photos=кадры.missing,
                photos_known=photos_known,
            )
        )
    return tuple(строки), исход


def load_info_previews(inspection_id: str, *, reach: Reach) -> dict[str, previews.FindingShots]:
    """Кадры информационных ответов одной проверкой охвата, без внутренних путей S3."""
    return previews.info_previews(inspection_id, reach=reach)


def load_report(inspection_id: str, *, reach: Reach) -> reports.ReportRef | None:
    """Последний сохранённый PDF проверки (D204) — ссылка, без самого файла."""
    return reports.latest_report(inspection_id, reach=reach)


def report_name(head: InspectionRow, *, lang: str | None = None) -> str:
    """Единое безопасное имя PDF для скачивания и почтового вложения."""
    return current_pdf.report_name(head, lang=lang)


def report_bytes(ref: reports.ReportRef) -> bytes:
    """Байты выбранной сохранённой версии; актуальность проверяет `ensure_report`."""
    return reports.fetch_report(ref)


def ensure_report(
    detail: InspectionDetail, *, reach: Reach, lang: str | None = None
) -> reports.ReportRef:
    """Общий актуальный PDF для скачивания и почты; старые версии остаются историей."""
    return current_pdf.ensure_report(detail, reach=reach, lang=lang)


def load_previews(inspection_id: str, *, reach: Reach) -> dict[str, previews.FindingShots]:
    """Кадры записей проверки (D219): показываемые и сколько показать нечем."""
    return previews.finding_previews(inspection_id, reach=reach)


def preview_bytes(inspection_id: str, photo_id: str, *, reach: Reach) -> bytes | None:
    """Сжатая копия одного кадра — или `None`, если её у этой проверки нет."""
    return previews.preview_bytes(inspection_id, photo_id, reach=reach)
