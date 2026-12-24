"""Каталог инструментов MCP: чем агент партнёра может спросить у базы проверок и чем поправить.

Декларация, а не логика: имя, текст для агента, JSON Schema аргументов и
ссылка на обработчик. Читающие проверки инструменты (`kind=KIND_INSPECTIONS`)
ссылаются на `src.mcp.tools`, инструменты методики (`kind=KIND_CHECKLIST`) —
на `src.mcp.checklist_tools`, а карта синонимов формулировок, открытая тем
же правом методики, — на `src.mcp.phrases` (T294). Сам разбор аргументов,
чтение, правка и отказы остаются там — этот файл только описывает, что наружу
видно.

**У инструментов нет аргумента `tenant`.** Арендатора называет не собеседник,
а личный токен запроса (`src/mcp/config.py`): схема, объявившая `tenant`,
позволила бы агенту назвать код соседа и прочитать чужую историю проверок —
то самое свойство, которое `src/mcp/tools.py` и `src/db/queries.py` держат на
своей стороне (T110). Здесь оно проверяется тестами, а не комментарием.

**У инструментов методики нет и аргумента `store`.** Хранилище версий
подставляет точка входа сервера, а не собеседник: агент называет коды
пунктов и зон, а не путь к хранилищу на диске.

Импорта `src.db` в этом файле нет и не будет: обработчики читает
`src.mcp.tools`, а он сам тянет `src.db.queries` (и с ним `psycopg`) лениво,
внутри функций, а не при импорте модуля — жадный импорт здесь один раз уже
ронял сбор `tests/` в окружении без этой зависимости.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from src.ratings.snapshot import MCP_CHUNK_BYTES

from . import (
    checklist_source,
    checklist_tools,
    checklists_tools,
    dodois_read,
    letter_save,
    move,
    phrases,
    plans,
    ratings_read,
    ratings_tools,
    retraction,
    tools,
)
from .annotations import annotations_for
from .confirm import TOKEN_ARGUMENT, requires_confirmation
from .import_catalogue import IMPORT_TOOLS
from .lang_fields import text_properties

#: Инструменты проверок: обработчику нужен только код арендатора.
KIND_INSPECTIONS = "inspections"

#: Инструменты методики: обработчику нужно ещё и хранилище версий, а сам
#: доступ к ним открывается отдельной настройкой (`MCP_CHECKLIST_TENANTS`).
#: Вид объявлен здесь, а не угадывается по имени: угадывание по имени однажды
#: открыло бы правку методики новому инструменту, которого никто не проверял.
KIND_CHECKLIST = "checklist"

#: Снятие проверки из истории (T211, D086/D089). Третий вид, а не «инструмент
#: проверок, который пишет»: правило блока — у всего, что не объявлено
#: методикой, обработчик обязан лежать в модуле чтения, где записи нет вовсе
#: (`tests/test_mcp_server.py`). Отдельный вид не ослабляет это правило, а
#: делает исключение из него ЕДИНСТВЕННЫМ, названным и пересчитываемым: тем же
#: тестом проверяется, что инструмент такого вида ровно один.
#:
#: Право на него личное и спрашивается на входе (`rpc._call_tool`), как и у
#: методики: обработчик, забывший спросить о правах, был бы дырой, которую
#: видно только чтением всех обработчиков подряд.
KIND_RETRACTION = "retraction"

#: Чтение исходника эталона (T315, D132). Четвёртый вид, а не «инструмент
#: методики, который только читает»: вид решает, КАКОЕ хранилище подставит
#: транспорт, а подставленное хранилище здесь и есть право. Инструменты этого
#: вида открыты всякому токену — чек-лист пишет управляющая компания, но
#: проверяемый обязан видеть, по какому эталону его проверяют, — и правки в них
#: нет вовсе: обработчики живут отдельным модулем `src.mcp.checklist_source`, и
#: это проверяется снаружи (`tests/test_mcp_catalogue.py`).
KIND_CHECKLIST_SOURCE = "checklist_source"

#: Загрузка исторических проверок поштучно (D305–D310). Пятый вид, и второе
#: названное исключение из правила «запись только у методики»: инструменты
#: этого вида заводят, правят и удаляют загруженные ЧЕРНОВИКИ и подтверждают
#: их. Право — по арендатору (`MCP_IMPORT_TENANTS`), спрашивается на входе
#: (`rpc._call_tool`); обработчики — только в `src.mcp.imports`, а заслон
#: «только загруженный черновик своего пространства» стоит в замке строки
#: (`src/db/imports.py`). Описания — в `import_catalogue.py`.
KIND_IMPORT = "import"

#: Загрузка рейтингов РС/РКО (D320). Шестой вид: пишет, но не в проверки и не в
#: методику, а в схему `ratings`. Открыт только токену УК — заслон на входе
#: (`rpc._call_tool`), обработчик живёт своим модулем `src.mcp.ratings_tools`.
KIND_RATINGS = "ratings"

#: Чтение рейтингов РС/РКО, карт и агрегаторов (D420). Седьмой вид, и он открыт
#: ВСЯКОМУ токену — рейтинги видят все (D327), — но с охватом: партнёр получает
#: страны своего пространства, УК — все. Охват ставит обработчик
#: (`src.mcp.ratings_read`), а не вход: заслон входа отличает токены, а охват
#: решает, какие строки отдать. Записи в этом виде нет вовсе.
KIND_RATINGS_READ = "ratings_read"

#: Исправление даты и пиццерии проверки (D195). Восьмой вид: правит шапку, а не
#: документ, через ту же db-функцию, что веб. Право — действие матрицы
#: `inspection.move` (`policy.KIND_ACTIONS`); обработчик — `src.mcp.move`.
KIND_MOVE = "move"

#: Электронный план исправлений (#1168, D620). Девятый вид: читает и пишет план теми же
#: дверьми, что веб (`src.db.action_plans`, `src.db.plan_flow`). Право решает действие
#: каждого инструмента (`policy`): чтение — `view.actions`, вердикты УК — `plan.manage`,
#: работа партнёра — `plan.submit`; охват — по токену. Обработчики — `src.mcp.plans`.
KIND_PLAN = "plan"

#: Сохранение письма партнёру в проверку (D665). Десятый вид: пишет в историю писем
#: тем же путём, что кнопка «Сохранить» на сайте, и обязан знать автора (из токена).
#: Право — действие матрицы `inspection.letter` (`policy.KIND_ACTIONS`); обработчик —
#: `src.mcp.letter_save`. Чтение письма (`inspection_letter`) — обычный вид проверок.
KIND_LETTER = "letter"


@dataclass(frozen=True)
class ToolSpec:
    """Одна запись каталога: как агент видит инструмент и что вызывается внутри."""

    name: str
    description: str
    input_schema: dict[str, object]
    handler: Callable[..., dict[str, object]]
    kind: str = KIND_INSPECTIONS
    #: Инструмент читает историю проверок из базы.
    #:
    #: Объявляется отдельно от `kind`, а не выводится из него, и это не
    #: дублирование. Перебор в `tests/test_mcp_no_history.py` («пусто и
    #: «читать неоткуда» — не одно и то же») шёл по `kind ==
    #: KIND_INSPECTIONS`. Инструмент методики, который тоже ходит в базу
    #: (`photo_cue_suggestions`, T165), по виду в этот перебор не попадает и
    #: проехал бы мимо заслона молча — а стенд с намеренно не поднятой базой
    #: у продукта есть, и на нём такой инструмент ответил бы «промахов не
    #: найдено» вместо «читать неоткуда».
    history: bool = False
    #: Инструмент методики (`kind=KIND_CHECKLIST`), которому обязателен код
    #: чек-листа, когда его наводят в пространство партнёра (волна 1, #340).
    #:
    #: По умолчанию `True`: правящий инструмент без кода в чужом для эталона
    #: пространстве не должен молча уйти неизвестно куда — отказ обязан
    #: назвать причину (`rpc.NAME_THE_CHECKLIST`). Но `checklists` и
    #: `checklist_meta` — читатели уровня хранилища, а не уровня чек-листа: им
    #: код не нужен, чтобы ответить (`checklists` — перечень, `checklist_meta`
    #: без кода читает применённый к проду). Тот же общий заслон отказал бы
    #: партнёру даже в перечне его собственных чек-листов, которого он
    #: спросил, чтобы код УЗНАТЬ, — испортив дверь, которой этот код и
    #: называют (preflight Н1).
    needs_checklist: bool = True
    #: Инструмент методики (`kind=KIND_CHECKLIST`) МЕНЯЕТ хранилище, а не
    #: только читает его (волна 1, ревью Task 2, круг 2: `needs_checklist`
    #: для этого не годится — он решает другой вопрос, обязателен ли код, а
    #: не пишет ли инструмент).
    #:
    #: По умолчанию `True` — намеренно, в ту же сторону, что у
    #: `needs_checklist`: если новый инструмент методики забудут
    #: классифицировать, он получит отказ `rpc.ETALON_READONLY_FOR_PARTNER`
    #: на код эталона, а не тихий доступ к чужому хранилищу. Цена ошибки в
    #: эту сторону — лишний, но честный отказ на чтение; цена в обратную —
    #: партнёрский токен правит эталон под видом чтения, потому что кто-то
    #: забыл явно сказать, что инструмент пишет. `False` стоит только у
    #: инструментов, которые ничего не меняют: `checklists`, `checklist_meta`
    #: и содержимое методики (`checklist_versions`, `checklist_items`,
    #: `checklist_item`, `scoring`, `route`, `photo_cues`,
    #: `photo_cue_suggestions`, `uncovered_phrases`, `learned_phrases`) —
    #: именно этот список и держит `tests/test_mcp_catalogue.py` в
    #: `ИМЕНА_ЧИТАЮЩИХ_МЕТОДИКУ`, а не угадывает его отсюда.
    writes: bool = True
    #: Описание эффекта для ответа-подтверждения уровня «спросить человека»
    #: (`confirm.py`, F-130, #1006): методика всей сети, указатель прода,
    #: необратимое. Пустая строка — подтверждение всё равно есть у каждого
    #: правящего инструмента (`confirm.requires_confirmation`, по классу из
    #: `annotations.py`), но уровня «если человек уже попросил ровно это —
    #: повторить сразу». Аргумент-токен дописывается в схему ниже, одним местом.
    confirm_effect: str = ""


_CONFIRMATION_PROPERTY: dict[str, object] = {
    "type": "string",
    "description": (
        "Confirmation token. Omit it on the first call: the server will not "
        "perform the action, it answers with what would change and a token. "
        "Show that to the person; only if they agree, repeat the SAME call "
        "with this token. A token fits exactly one tool with exactly those "
        "arguments and expires in minutes."
    ),
}


def _date_property(*, meaning: str) -> dict[str, object]:
    """Свойство-дата: единый формат и единый смысл фильтра для всех инструментов.

    Формат называется явно (ГГГГ-ММ-ДД), а не оставлен на догадку агента: у
    инструментов по обе стороны один и тот же разбор дат (`tools._parse_date`),
    и молча угаданный порядок дня и месяца дал бы фильтр за другой период.
    """
    return {
        "type": "string",
        "description": (
            f"{meaning} Format: YYYY-MM-DD. Filters by the date the inspection "
            "itself took place (the day the unit was visited), not by the date "
            "the record was pushed into the database — those two dates differ "
            "whenever a backlog of past inspections is pushed in one batch."
        ),
    }


#: Предел выдачи. Число потолка сюда не попадает: он живёт ровно в одном
#: месте, `src.db.queries.MAX_LIMIT`, и второй экземпляр здесь разошёлся бы с
#: ним при первой же правке одного файла без другого.
_LIMIT_PROPERTY: dict[str, object] = {
    "type": "integer",
    "minimum": 1,
    "description": (
        "Maximum number of rows to return. The server enforces its own upper "
        "cap on this value; a limit above that cap is rejected with an "
        "explicit error, not silently clamped down to it."
    ),
}

_UNIT_FILTER_PROPERTY: dict[str, object] = {
    "type": "string",
    "description": "Restrict results to this unit (pizzeria) name. Omit to include all units.",
}

_UNIT_REQUIRED_PROPERTY: dict[str, object] = {
    "type": "string",
    "description": "Name of the unit (pizzeria) whose inspection history to read.",
}

_INSPECTION_ID_PROPERTY: dict[str, object] = {
    "type": "string",
    "description": (
        "Identifier of the inspection to read, as returned in the 'id' field "
        "of list_inspections entries. Must be a UUID."
    ),
}

_BATCH_IDS_PROPERTY: dict[str, object] = {
    "type": "array",
    "items": {"type": "string"},
    "minItems": 2,
    "description": (
        "Identifiers (UUID, from list_inspections) of the accepted inspections that go "
        "into one letter: one country, no more than 7 days between the earliest and "
        "the latest inspection date."
    ),
}

_FINDINGS_UNIT_PROPERTY: dict[str, object] = {
    "type": "string",
    "description": "Name of the unit (pizzeria) whose recorded findings to read.",
}


def _code_property(*, meaning: str) -> dict[str, object]:
    """Свойство-код: единый тип для кодов пунктов чек-листа и зон, разный смысл текста.

    Коды связывают сущности, формулировки — никогда: у каждого места
    использования свой смысл (какой пункт читать, какой пункт править, какую
    зону завести), и общий текст стёр бы это различие.
    """
    return {
        "type": "string",
        "description": meaning,
    }


#: Версия методики для чтения — одна и та же в checklist_items и
#: checklist_item: по умолчанию читается та версия, по которой движок сегодня
#: считает проверки, а не последняя записанная (для неё есть tip в
#: checklist_versions).
_CHECKLIST_VERSION_PROPERTY: dict[str, object] = {
    "type": "string",
    "description": (
        "Checklist version to read from, as returned by checklist_versions "
        "('version' field). Omit to read the version the audit engine "
        "currently scores inspections by (checklist_versions calls that one "
        "'current'; it may differ from 'latest', the most recently stored "
        "one)."
    ),
}

#: Какой чек-лист. Хранилище несёт их много (T341, D183), и каждый инструмент
#: методики обязан уметь сказать, о каком речь. Не назван — тот, что применён к
#: проду: старые вызовы агента продолжают работать слово в слово, а новые
#: называют чек-лист явно.
_CHECKLIST_CODE_PROPERTY: dict[str, object] = {
    "type": "string",
    "description": (
        "Code of the checklist to work with, as returned by checklists "
        "('checklist' field). Omit to work with the checklist currently "
        "applied to production — the one inspections are scored against. The "
        "code never changes: it is what ties a checklist to the inspections "
        "already scored by it."
    ),
}

#: Имя набора методики — общее для всех шести правящих инструментов: назвать
#: один раз, дальше оно наследуется от предыдущей версии.
_VERSION_NAME_PROPERTY: dict[str, object] = {
    "type": "string",
    "description": (
        "Name of the checklist set this change belongs to (lowercase Latin "
        "letters, digits, hyphen and underscore only, no trailing date — the "
        "system stamps the publication date itself, e.g. 'imf'). Name it "
        "once; every later change inherits the name from the version it "
        "builds on, so it only needs to be repeated to start a new named "
        "set."
    ),
}

#: Пояснение к правке — общее для всех шести правящих инструментов: одна
#: фраза для человека, читающего журнал, а не место для данных.
_NOTE_PROPERTY: dict[str, object] = {
    "type": "string",
    "description": (
        "Reason for this change, in one short phrase. Recorded in the "
        "checklist audit journal for a human to read later; it is not part "
        "of the checklist itself."
    ),
}

#: Список зон — общий для add_checklist_item и edit_checklist_item: один и
#: тот же формат кодов, один и тот же смысл `*`.
_ZONES_PROPERTY: dict[str, object] = {
    "type": "string",
    "description": (
        "Comma-separated zone codes this item applies to (e.g. "
        "'fridge,freezer'), or '*' for all zones."
    ),
}

#: Срок устранения — общий для add_checklist_item и edit_checklist_item.
_DAYS_PROPERTY: dict[str, object] = {
    "type": "integer",
    "description": "Deadline to fix a violation of this item, in days.",
}

#: Роль информационного поля в письме и отчёте (D663) — общая для add_checklist_item
#: и edit_checklist_item. Связь с письмом идёт кодом пункта, а не его текстом.
_LETTER_ROLE_PROPERTY: dict[str, object] = {
    "type": "string",
    "enum": ["strengths", "growth", "none"],
    "description": (
        "Role of an information item in the partner letter and the report "
        "(D663): 'strengths' puts the auditor's answer into the letter as "
        "'what is going well' and into the report's Feedback block; 'growth' "
        "does the same for 'what to work on'; 'none' removes the role. The "
        "auditor's text goes in as written. Omit to keep the current value. "
        "Meaningful only for items of kind info."
    ),
}

#: Классы критичности — общие для add_checklist_item и edit_checklist_item;
#: обязательность в схеме решает `required`, а не эта строка.
_LEVELS_PROPERTY: dict[str, object] = {
    "type": "string",
    "description": (
        "Semicolon-separated severity classes this item may be scored at, "
        "e.g. 'D1;D2'. These are the managing company's own criticality "
        "classes (from its own audit criteria), not a general severity "
        "scale."
    ),
}

_CUE_PHRASE_PROPERTY: dict[str, object] = {
    "type": "string",
    "description": (
        "The cue phrase — what an auditor says or a photo shows, in the "
        "wording the map carries. It is the row's identity: rows of this map "
        "are named by their phrase, in full and word for word, because the "
        "map has no codes of its own on that side."
    ),
}

_CUE_CODES_PROPERTY: dict[str, object] = {
    "type": "array",
    "items": {"type": "string"},
    "description": (
        "One entry per cell the row names: every column of that section's "
        "table except the phrase itself and the zone column (a table of "
        "phrase plus candidates takes exactly one entry). photo_cues returns "
        "them in order as 'columns' and 'cells' — build the call from there. "
        "Put several codes in one entry separated by commas, in the order "
        "they should be offered; write a dash for a code column this object "
        "has no question in, and repeat a management company's own column "
        "(where it records who entered the row) as it stands. In a code "
        "column, entities are linked by code, never by wording. The zone "
        "column is not named here at all and keeps what is recorded for the "
        "row: the zone is the management company's to set in the map."
    ),
}


#: Одна фраза о поле `methodologies` на три инструмента ряда (D365): справка,
#: а не запрет — оценка каждой проверки верна по своей методике.
_METHODOLOGIES_NOTE = (
    "The `methodologies` field is reference information: it groups the "
    "inspections by the checklist and scoring rules they were scored "
    "under. Each score is correct under its own methodology and is taken "
    "as recorded, so averaging, ranking and comparing across groups is "
    "valid."
)


#: Визит без балла (D794): историческая проверка, у которой в старом отчёте нет процента.
_NO_SCORE_NOTE = (
    "Some historical entries are visits WITHOUT a score (`no_score: true`): the "
    "pizzeria was visited on that date but the old report gives no percentage, so "
    "`pct` and `grade` are null (not zero) and `no_score_reason` plus `source_ref` "
    "say why and where it came from. Count them as visits only: leave them out of "
    "any average, trend, ranking or before/after comparison."
)


TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec(
        name="configure_checklist",
        description=(
            "Edit a checklist edition through the same validated version store as the "
            "website constructor. Patch sections: items (item code to string fields, except "
            "id/kind), scoring (complete scoring configuration, recursively merged), "
            "technical (checkpoint configuration; checks replaces the list). Creates an "
            "unpublished edition; publication remains explicit. Expected version prevents "
            "stale writes."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "patch": {
                    "type": "object",
                    "properties": {
                        "items": {"type": "object"},
                        "scoring": {"type": "object"},
                        "technical": {"type": "object"},
                    },
                    "additionalProperties": False,
                },
                "expected_version": {"type": "string"},
                "version_name": _VERSION_NAME_PROPERTY,
                "note": _NOTE_PROPERTY,
            },
            "required": ["patch"],
            "additionalProperties": False,
        },
        handler=checklist_tools.configure_checklist,
        kind=KIND_CHECKLIST,
        confirm_effect="Сохранит настройки чек-листа новой неопубликованной версией.",
    ),
    ToolSpec(
        name="list_inspections",
        description=(
            "These are our own on-site checklist inspections, not the Dodo ratings RS/RKO "
            "(those live in ratings_summary, ratings_units and ratings_unit_periods). "
            "List recorded inspections for the caller's tenant, most recent "
            "first. Each entry carries the score (percentage, letter grade) "
            "and finding count exactly as they were recorded when that "
            "inspection was completed — nothing is recalculated here. "
            "Optionally filter by unit name and by the date range the "
            "inspections took place in. " + _METHODOLOGIES_NOTE + " " + _NO_SCORE_NOTE
        ),
        input_schema={
            "type": "object",
            "properties": {
                "unit": _UNIT_FILTER_PROPERTY,
                "date_from": _date_property(
                    meaning="Only include inspections on or after this date."
                ),
                "date_to": _date_property(
                    meaning="Only include inspections on or before this date."
                ),
                "limit": _LIMIT_PROPERTY,
            },
            "required": [],
            "additionalProperties": False,
        },
        handler=tools.list_inspections,
        history=True,
    ),
    ToolSpec(
        name="unit_history",
        description=(
            "These are our own on-site checklist inspections, not the Dodo ratings RS/RKO "
            "(those live in ratings_summary, ratings_units and ratings_unit_periods). "
            "Read the recorded score history of one unit (pizzeria), most "
            "recent inspection first — a series of percentages and letter "
            "grades exactly as recorded at the time of each inspection. No "
            "trend, average, or difference between entries is computed here; "
            "the caller compares the series itself. " + _METHODOLOGIES_NOTE + " " + _NO_SCORE_NOTE
        ),
        input_schema={
            "type": "object",
            "properties": {
                "unit": _UNIT_REQUIRED_PROPERTY,
                "limit": _LIMIT_PROPERTY,
            },
            "required": ["unit"],
            "additionalProperties": False,
        },
        handler=tools.unit_history,
        history=True,
    ),
    ToolSpec(
        name="network_summary",
        description=(
            "Summarize the caller's tenant network over a date range: how "
            "many inspections and units, total findings, the distribution of "
            "recorded letter grades, and the best- and worst-scoring recorded "
            "inspections. No average score is computed — that number was "
            "never recorded by the audit engine, so it is not invented here. "
            "Visits without a score count as inspections but are left out of the "
            "grade distribution and of best/worst. " + _METHODOLOGIES_NOTE
        ),
        input_schema={
            "type": "object",
            "properties": {
                "date_from": _date_property(
                    meaning="Only include inspections on or after this date."
                ),
                "date_to": _date_property(
                    meaning="Only include inspections on or before this date."
                ),
            },
            "required": [],
            "additionalProperties": False,
        },
        handler=tools.network_summary,
        history=True,
    ),
    ToolSpec(
        name="get_inspection",
        description=(
            "Read one recorded inspection of the caller's tenant in full: its "
            "header, the score breakdown (percentage, letter grade, "
            "deductions, per-check counts, per-zone breakdown), every "
            "recorded finding, and the information part — the answers the "
            "auditor gave at the end of the walk, among them the action plan "
            "deadline the partner was given. All of it exactly as the audit "
            "engine stored it when the inspection was completed, with nothing "
            "recalculated here. Each information field carries its checklist "
            "code and the wording of that item in the methodology version the "
            "inspection was scored by; 'title' is null when that version is "
            "not on this machine — wording from another version would be a "
            "different question under the same date. Read 'status' before "
            "concluding anything from an empty information part: it says "
            "whether these answers were recorded at all. Returns "
            "found: false, with no error, when the id does not match "
            "any inspection of this tenant (including one that belongs to "
            "another tenant). " + _NO_SCORE_NOTE
        ),
        input_schema={
            "type": "object",
            "properties": {
                "id": _INSPECTION_ID_PROPERTY,
                "lang": {
                    "type": "string",
                    "description": (
                        "Language of the information field titles, as a "
                        "two-letter code (for example 'ru' or 'en'). Omit to "
                        "use the language the report was issued in. Titles "
                        "only: the auditor's own answers and the findings are "
                        "returned word for word and are never translated. A "
                        "language the methodology does not carry is rejected "
                        "with an explicit error rather than quietly answered "
                        "in another language."
                    ),
                },
            },
            "required": ["id"],
            "additionalProperties": False,
        },
        handler=tools.get_inspection,
        history=True,
    ),
    ToolSpec(
        name="findings_by_unit",
        description=(
            "These are our own on-site checklist inspections, not the Dodo ratings RS/RKO "
            "(those live in ratings_summary, ratings_units and ratings_unit_periods). "
            "List the recorded findings of one unit (pizzeria) across all its "
            "inspections, most recent inspection first, exactly as each "
            "finding was recorded. No repeat count, grouping by code, or "
            "share is computed here — that number was never recorded by the "
            "audit engine, so the caller summarizes the returned rows itself."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "unit": _FINDINGS_UNIT_PROPERTY,
                "limit": _LIMIT_PROPERTY,
            },
            "required": ["unit"],
            "additionalProperties": False,
        },
        handler=tools.findings_by_unit,
        history=True,
    ),
    ToolSpec(
        name="inspection_letter",
        description=(
            "Read the partner letter of one recorded inspection of the caller's "
            "tenant, as text for a human to paste into mail and send. If people "
            "have saved a letter for this inspection (on the site or with "
            "save_inspection_letter), THAT letter is returned (source: 'saved', "
            "with 'saved_by', 'saved_at' and 'version'): it is what people read "
            "and agreed on, so show it as it is and never present a rebuilt "
            "template in its place. 'lang' picks the language: the latest saved "
            "letter in it; omit it for the latest saved letter in any language. "
            "Without a saved letter, or with fresh=true, the letter is built "
            "from the template (source: 'template') by the audit engine, not "
            "here, on the exact methodology version the inspection was scored "
            "by — never on today's methodology, which would silently restate "
            "the partner's grade. The score the engine computes is checked "
            "against the one recorded in the inspection: a mismatch is "
            "refused, not returned. For the template 'lang' defaults to the "
            "language the report was issued in; the auditor's own wording of "
            "each finding is never translated, so a letter asked for in "
            "another language comes out mixed: header and zone names "
            "translated, findings as recorded. Read 'ready_to_send' and "
            "'not_restored' of a template before passing the text on: fields "
            "the read layer cannot return leave gaps that the engine fills "
            "with a blank line, and findings recorded in another language are "
            "listed there too, with both languages named in 'status'. A saved "
            "letter is plain lines plus <b> <i> <s> <a href> markup, with "
            "& < > escaped; keep that markup when you save a reworked text. "
            "Returns found: false, with no error, when the id does not match "
            "any inspection of this tenant. A current inspection uploaded "
            "through import_* gets a letter like any other; a historical one "
            "is refused (its score is from the old report)."
            " For a template the auditor's feedback (strengths and growth areas of "
            "the pizzeria) goes into the letter as written, never translated: "
            "if it is recorded in a language other than the letter's, it is "
            "NOT inserted and 'not_restored' lists "
            "'auditor feedback not in the letter language' — add a translation "
            "by hand or build the letter in the language it was written in. "
            "'template' (1 or 2) picks the template's order of that feedback."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "id": _INSPECTION_ID_PROPERTY,
                "lang": {
                    "type": "string",
                    "description": (
                        "Language of the letter, as a two-letter code (for "
                        "example 'ru' or 'en'). Omit for the latest saved "
                        "letter in any language, or, for a template, the "
                        "language the report was issued in. A language the "
                        "methodology does not carry is rejected with an "
                        "explicit error rather than quietly answered in "
                        "another language."
                    ),
                },
                "fresh": {
                    "type": "boolean",
                    "description": (
                        "true: ignore the saved letter and build a new "
                        "template from the recorded inspection (the saved "
                        "one stays untouched). Default false."
                    ),
                },
                "template": {
                    "type": "integer",
                    "enum": [1, 2],
                    "description": (
                        "Letter template (D664). 1 (default): the auditor's "
                        "positive feedback right after the grade, the "
                        "violations after them, the growth areas after the "
                        "violations. 2: the violations as usual and both "
                        "feedback parts at the end, before the thanks. The "
                        "feedback text is the auditor's own, inserted as "
                        "written; a part with no text has no block."
                    ),
                },
            },
            "required": ["id"],
            "additionalProperties": False,
        },
        handler=tools.inspection_letter,
        history=True,
    ),
    ToolSpec(
        name="save_inspection_letter",
        description=(
            "Save the partner letter into one recorded inspection of the "
            "caller's space, the same way the Save button on the site does: "
            "the text is cleaned to the site's letter markup (plain lines "
            "plus <b> <i> <s> <a href>, anything else is stripped), and it is "
            "stored as a NEW version with the signed-in person as author; "
            "earlier versions stay in the history. Afterwards it is what "
            "inspection_letter returns, and the site shows it in the "
            "inspection card, from where it goes to Gmail drafts. Nothing is "
            "sent to anyone. Call it ONLY after the person has seen the "
            "final text and said yes explicitly; show the text in the "
            "person's words, never inspection ids, item codes or other "
            "codes. 'text' is the whole letter, not a patch. Same rights as "
            "saving on the site: a role that cannot save the letter there "
            "cannot here. An inspection of another space is refused like a "
            "missing one; so are an inspection still under review, one "
            "uploaded through import_*, and an empty text. 'lang' is the "
            "language the text is written in (default: the report language); "
            "versions are kept per language."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "id": _INSPECTION_ID_PROPERTY,
                "text": {
                    "type": "string",
                    "description": (
                        "The whole letter, as the person approved it: plain "
                        "lines, optionally <b> <i> <s> <a href> markup."
                    ),
                },
                "lang": {
                    "type": "string",
                    "description": (
                        "Two-letter code of the language the text is written "
                        "in. Omit for the language the report was issued in."
                    ),
                },
            },
            "required": ["id", "text"],
            "additionalProperties": False,
        },
        handler=letter_save.save_inspection_letter,
        kind=KIND_LETTER,
    ),
    ToolSpec(
        name="batch_letter",
        description=(
            "Read ONE joint partner letter for several recorded inspections of one country "
            "of the caller's space, as text for a human to paste into mail and send. "
            "Rule, enforced here and not only on the site: at least two inspections, all "
            "accepted, all of the caller's space and ONE country, and no more than 7 days "
            "between the earliest and the latest inspection date; a selection that breaks "
            "it is refused with the reason, never trimmed silently. If people saved a "
            "joint letter for exactly this set (on the site or with save_batch_letter), "
            "THAT letter is returned (source: 'saved'): show it as it is. Otherwise, or "
            "with fresh=true, it is built from the recorded inspections (source: "
            "'template'): every inspection goes through the same path as the single "
            "letter - the methodology version it was scored by, the engine's score "
            "checked against the recorded one - and the recorded score is what the "
            "letter prints. If any inspection fails the check there is no letter and "
            "the refusal names which one and why. The results table, the one-sentence "
            "summary and the 'what to do' block are built by code from the facts; the "
            "auditor's wording is inserted as recorded, never translated. One 'fix by' "
            "date for the whole letter, computed like the single letter's, from the "
            "latest inspection ('plan_due'). Read 'ready_to_send', 'not_restored' and "
            "'caveat_units' before passing the text on; 'partners' with more than one "
            "name is a warning to check recipients. Nothing is sent to anyone."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "ids": _BATCH_IDS_PROPERTY,
                "lang": {
                    "type": "string",
                    "description": "Two-letter code of the letter language. Omit for the "
                    "report language of the latest inspection.",
                },
                "fresh": {
                    "type": "boolean",
                    "description": "true: ignore the saved joint letter and build a new "
                    "template. Default false.",
                },
                "template": {
                    "type": "integer",
                    "enum": [1, 2],
                    "description": "Order of the auditors' feedback per pizzeria, as in "
                    "inspection_letter: 1 strengths before findings and growth areas after, "
                    "2 both at the end.",
                },
            },
            "required": ["ids"],
            "additionalProperties": False,
        },
        handler=tools.batch_letter,
        history=True,
    ),
    ToolSpec(
        name="save_batch_letter",
        description=(
            "Save the joint partner letter for several inspections of one country, the "
            "same way the Save button of the joint-letter window on the site does: the "
            "text is cleaned to the letter markup (plain lines plus <b> <i> <s> <a href>), "
            "stored as a NEW version with the signed-in person as author, earlier "
            "versions stay. Afterwards each included inspection card on the site shows "
            "'included in the joint letter'. Nothing is sent. Call it ONLY after the "
            "person has seen the final text and said yes explicitly. 'text' is the whole "
            "letter. The same selection rule as batch_letter is checked again, and the "
            "same rights as saving a single letter apply; an inspection of another space "
            "is refused like a missing one."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "ids": _BATCH_IDS_PROPERTY,
                "text": {
                    "type": "string",
                    "description": "The whole letter, as the person approved it.",
                },
                "lang": {
                    "type": "string",
                    "description": "Two-letter code of the language the text is written "
                    "in. Omit for the report language of the latest inspection.",
                },
            },
            "required": ["ids", "text"],
            "additionalProperties": False,
        },
        handler=letter_save.save_batch_letter,
        kind=KIND_LETTER,
    ),
    # --- методика: чтение --------------------------------------------------
    ToolSpec(
        name="checklist_source",
        description=(
            "Read the checklist the caller is audited against: its items "
            "(what is checked), the violation classes each item can produce "
            "(D1/D2/D3), the days allowed to fix each one, and the zones with "
            "their share of the score. This is the managing company's "
            "reference document, readable by every tenant and editable by "
            "none through this tool — the editing tools are separate and "
            "separately granted. Defaults to the version the audit engine "
            "scores by today; name an older version to read the one an older "
            "report was scored against. Criteria text is omitted here: read "
            "one item's criteria with checklist_source_item."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "version": _CHECKLIST_VERSION_PROPERTY,
                "process": {
                    "type": "string",
                    "description": (
                        "Case-insensitive substring filter on the process "
                        "name (matches either the Russian or the English "
                        "text). Omit to include every process."
                    ),
                },
            },
            "required": [],
            "additionalProperties": False,
        },
        handler=checklist_source.checklist_source,
        kind=KIND_CHECKLIST_SOURCE,
    ),
    ToolSpec(
        name="checklist_source_item",
        description=(
            "Read one item of the checklist the caller is audited against, "
            "together with the D1/D2/D3 criteria that decide which class a "
            "violation of it falls into. Those conditions are the only source "
            "of that class — it is never derived from the wording. Items are "
            "addressed by code; the codes come from checklist_source."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "code": _code_property(meaning="The checklist item to read."),
                "version": _CHECKLIST_VERSION_PROPERTY,
            },
            "required": ["code"],
            "additionalProperties": False,
        },
        handler=checklist_source.checklist_source_item,
        kind=KIND_CHECKLIST_SOURCE,
    ),
    ToolSpec(
        name="checklist_versions",
        description=(
            "List every stored checklist version, newest first. Versions are "
            "never deleted: a report scored a year ago must stay explainable, "
            "so a version stays listed forever once it has been used. "
            "'current' is the version the audit engine scores inspections by "
            "today; 'latest' is the most recently stored version, which a "
            "checklist-editing tool builds on by default unless told "
            "otherwise — the two differ whenever a stored change has not "
            "been published yet."
        ),
        input_schema={
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        handler=checklist_tools.checklist_versions,
        kind=KIND_CHECKLIST,
        writes=False,
    ),
    ToolSpec(
        name="checklist_items",
        description=(
            "List the checklist items of one methodology version, in file "
            "order, together with the version's zones. Items are returned "
            "without their D1/D2/D3 criteria text, which can run to a full "
            "page — read one item's criteria with checklist_item. Rows carry "
            "the managing company's own columns exactly as the audit engine "
            "reads them; nothing here is derived or renamed. Optionally "
            "filter by version and by a case-insensitive substring match on "
            "the process name."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "version": _CHECKLIST_VERSION_PROPERTY,
                "process": {
                    "type": "string",
                    "description": (
                        "Case-insensitive substring filter on the process "
                        "name (matches either the Russian or the English "
                        "text). Omit to include every process."
                    ),
                },
            },
            "required": [],
            "additionalProperties": False,
        },
        handler=checklist_tools.checklist_items,
        kind=KIND_CHECKLIST,
        writes=False,
    ),
    ToolSpec(
        name="checklist_item",
        description=(
            "Read one checklist item together with its D1/D2/D3 criteria — "
            "the only source of what makes a finding D1 versus D2 versus D3 "
            "for this item; the class is never guessed from a photo, it is "
            "read off these written criteria. Fails with an explicit error "
            "if the code does not exist in the given version."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "code": _code_property(
                    meaning=(
                        "Code of the checklist item to read (e.g. 'CLN05'), "
                        "as it appears in checklist_items."
                    )
                ),
                "version": _CHECKLIST_VERSION_PROPERTY,
            },
            "required": ["code"],
            "additionalProperties": False,
        },
        handler=checklist_tools.checklist_item,
        kind=KIND_CHECKLIST,
        writes=False,
    ),
    # --- методика: правка пунктов -------------------------------------------
    ToolSpec(
        name="add_checklist_item",
        description=(
            "Add a checklist item. The change is stored as a NEW checklist "
            "version next to the current one — the live methodology the "
            "engine scores by is never modified in place. The new version is "
            "not published automatically: the engine keeps scoring by the "
            "current version until publish_checklist_version is called on "
            "it. The version is only stored if the audit engine itself "
            "accepts the resulting checklist (it re-validates it and "
            "re-scores a probe inspection with it); if the engine refuses, "
            "the call returns a refusal and no version is created. Passing "
            "criteria matters in practice: without it the engine refuses the "
            "checklist outright, because judging a violation's class from a "
            "photo without written criteria is exactly the guesswork this "
            "checklist exists to rule out."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "process": {
                    "type": "string",
                    "description": ("Process (technological step) this item checks, in Russian."),
                },
                "question_ru": {
                    "type": "string",
                    "description": ("Checklist question text shown to the auditor, in Russian."),
                },
                "levels": _LEVELS_PROPERTY,
                "code": _code_property(
                    meaning=(
                        "Item code (Latin letters, digits and underscore, "
                        "e.g. 'CLN05'). Omit to have the engine assign one "
                        "automatically from the process name."
                    )
                ),
                **text_properties(
                    "process", "Process name", "Omit to leave the {title} text blank."
                ),
                **text_properties(
                    "question", "Checklist question text", "Omit to leave the {title} text blank."
                ),
                "zones": _ZONES_PROPERTY,
                "days": _DAYS_PROPERTY,
                "criteria": {
                    "type": "string",
                    "description": (
                        "D1/D2/D3 criteria text for this item — what makes a "
                        "finding D1 versus D2 versus D3. Without it the "
                        "engine refuses the checklist outright: a violation "
                        "class judged from a photo with no written criteria "
                        "would be guessed, not derived from the managing "
                        "company's own rules."
                    ),
                },
                "kind": {
                    "type": "string",
                    "enum": list(checklist_tools.ITEM_KINDS),
                    "description": (
                        "Kind of item: 'violation' (a checkable violation "
                        "found during an inspection), 'info' (informational, "
                        "not scored), or 'aggregate' (rolls up other items). "
                        "There is no 'off' here on purpose — disabling an "
                        "item is remove_checklist_item, not a kind, so a "
                        "disabled item shows up in the journal as one clear "
                        "action instead of two different ways to reach the "
                        "same state."
                    ),
                },
                "letter_role": _LETTER_ROLE_PROPERTY,
                "version_name": _VERSION_NAME_PROPERTY,
                "note": _NOTE_PROPERTY,
            },
            "required": ["process", "question_ru", "levels"],
            "additionalProperties": False,
        },
        handler=checklist_tools.add_checklist_item,
        kind=KIND_CHECKLIST,
    ),
    ToolSpec(
        name="edit_checklist_item",
        description=(
            "Edit fields of an existing checklist item. Only the fields "
            "named in the call change; every other field is carried over "
            "unchanged from the version this edit builds on. As with every "
            "checklist-editing tool, the change is stored as a NEW checklist "
            "version — the live methodology is never modified in place, the "
            "new version is not published automatically (publish_checklist_"
            "version does that), and it is only stored once the audit "
            "engine accepts the resulting checklist; otherwise the call "
            "returns a refusal and no version is created. There is no "
            "'kind' or enable/disable argument here on purpose: switching an "
            "item off or on is remove_checklist_item / restore_checklist_"
            "item, so those stay visible in the journal by their own name "
            "instead of as a field edit."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "code": _code_property(meaning="Code of the checklist item to edit."),
                "process": {
                    "type": "string",
                    "description": (
                        "New process (technological step) name in Russian. "
                        "Omit to keep the current value."
                    ),
                },
                **text_properties("process", "New process name", "Omit to keep the current value."),
                "question_ru": {
                    "type": "string",
                    "description": (
                        "New checklist question text in Russian. Omit to keep the current value."
                    ),
                },
                **text_properties(
                    "question", "New checklist question text", "Omit to keep the current value."
                ),
                "levels": _LEVELS_PROPERTY,
                "zones": _ZONES_PROPERTY,
                "days": _DAYS_PROPERTY,
                "criteria": {
                    "type": "string",
                    "description": (
                        "New D1/D2/D3 criteria text for this item. Omit to keep the current value."
                    ),
                },
                "letter_role": _LETTER_ROLE_PROPERTY,
                "version_name": _VERSION_NAME_PROPERTY,
                "note": _NOTE_PROPERTY,
            },
            "required": ["code"],
            "additionalProperties": False,
        },
        handler=checklist_tools.edit_checklist_item,
        kind=KIND_CHECKLIST,
    ),
    ToolSpec(
        name="remove_checklist_item",
        description=(
            "Disable a checklist item. By default the item stays in the "
            "file, marked disabled: it is no longer offered during "
            "inspections, but it stays visible and can be brought back with "
            "restore_checklist_item. hard removes the row entirely instead — "
            "no trace of the edit remains in the file, and bringing the item "
            "back means restoring it from an earlier version. As with every "
            "checklist-editing tool, the change is stored as a NEW checklist "
            "version, is not published automatically (publish_checklist_"
            "version does that), and is only stored once the audit engine "
            "accepts the resulting checklist."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "code": _code_property(meaning="Code of the checklist item to disable."),
                "hard": {
                    "type": "boolean",
                    "description": (
                        "Delete the item's row outright instead of disabling "
                        "it. Default: false — the item stays in the file, "
                        "disabled, and restore_checklist_item can bring it "
                        "back; hard removal leaves no trace, and undoing it "
                        "means restoring an earlier version instead."
                    ),
                },
                "version_name": _VERSION_NAME_PROPERTY,
                "note": _NOTE_PROPERTY,
            },
            "required": ["code"],
            "additionalProperties": False,
        },
        handler=checklist_tools.remove_checklist_item,
        kind=KIND_CHECKLIST,
        confirm_effect=(
            "Отключит пункт чек-листа (с hard — удалит строку целиком): сохранится как новая "
            "версия."
        ),
    ),
    ToolSpec(
        name="restore_checklist_item",
        description=(
            "Re-enable a checklist item previously disabled by "
            "remove_checklist_item. Does not apply to an item removed with "
            "hard=true — that row no longer exists and can only be "
            "recovered by reading it from an earlier version. As with every "
            "checklist-editing tool, the change is stored as a NEW checklist "
            "version, is not published automatically (publish_checklist_"
            "version does that), and is only stored once the audit engine "
            "accepts the resulting checklist."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "code": _code_property(meaning="Code of the checklist item to re-enable."),
                "version_name": _VERSION_NAME_PROPERTY,
                "note": _NOTE_PROPERTY,
            },
            "required": ["code"],
            "additionalProperties": False,
        },
        handler=checklist_tools.restore_checklist_item,
        kind=KIND_CHECKLIST,
    ),
    # --- методика: правка зон -----------------------------------------------
    ToolSpec(
        name="add_zone",
        description=(
            "Add a physical zone (e.g. a fridge or a freezer). Zone shares "
            "weight the score, sum to 100%, and are the managing company's "
            "own decision — the engine will not silently redistribute them, "
            "so this call must say explicitly what to do with them: "
            "equal_shares rebalances every zone's share equally; share sets "
            "only the new zone's weight and leaves the others untouched, "
            "which means the shares no longer sum to 100% afterwards, and a "
            "checklist whose zone shares do not add up is one the engine "
            "refuses — no version is stored in that case. Uneven shares are "
            "set by editing zones.csv by hand instead. As with every "
            "checklist-editing tool, the change is stored as a NEW checklist "
            "version and is not published automatically (publish_checklist_"
            "version does that)."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "code": _code_property(
                    meaning=(
                        "Code of the new zone (Latin letters, digits and "
                        "underscore, e.g. 'fridge')."
                    )
                ),
                "name_ru": {
                    "type": "string",
                    "description": "Zone name in Russian.",
                },
                **text_properties("name", "Zone name", "Omit to leave the {title} name blank."),
                "share": {
                    "type": "number",
                    "description": (
                        "Weight to assign to the new zone, as a percentage. "
                        "Leaves every other zone's share untouched, so the "
                        "shares will not sum to 100% afterwards — use "
                        "equal_shares instead unless the remaining shares "
                        "are about to be fixed by hand; a checklist whose "
                        "zone shares do not sum to 100% is refused by the "
                        "engine."
                    ),
                },
                "equal_shares": {
                    "type": "boolean",
                    "description": (
                        "Rebalance every zone, including the new one, to an "
                        "equal share of 100%. Use this instead of share to "
                        "keep the shares summing to 100% automatically."
                    ),
                },
                "version_name": _VERSION_NAME_PROPERTY,
                "note": _NOTE_PROPERTY,
            },
            "required": ["code", "name_ru"],
            "additionalProperties": False,
        },
        handler=checklist_tools.add_zone,
        kind=KIND_CHECKLIST,
    ),
    ToolSpec(
        name="remove_zone",
        description=(
            "Remove a physical zone. The removed zone's share must go "
            "somewhere, and the engine will not decide that on the managing "
            "company's behalf: equal_shares rebalances the remaining zones' "
            "shares equally; keep_shares leaves the remaining shares as they "
            "are, which means they no longer sum to 100% — and a checklist "
            "whose zone shares do not add up is refused, so no version is "
            "stored in that case. The zone is also dropped from every "
            "checklist item's zone list. As with every checklist-editing "
            "tool, the change is stored as a NEW checklist version and is "
            "not published automatically (publish_checklist_version does "
            "that)."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "code": _code_property(meaning="Code of the zone to remove."),
                "keep_shares": {
                    "type": "boolean",
                    "description": (
                        "Leave the remaining zones' shares unchanged after "
                        "removal. The shares will then no longer sum to "
                        "100%, and the engine refuses such a checklist — use "
                        "this only together with a follow-up hand edit of "
                        "zones.csv, or use equal_shares instead."
                    ),
                },
                "equal_shares": {
                    "type": "boolean",
                    "description": (
                        "Rebalance the remaining zones to an equal share of 100% after removal."
                    ),
                },
                "version_name": _VERSION_NAME_PROPERTY,
                "note": _NOTE_PROPERTY,
            },
            "required": ["code"],
            "additionalProperties": False,
        },
        handler=checklist_tools.remove_zone,
        kind=KIND_CHECKLIST,
        confirm_effect=(
            "Уберёт зону и вычеркнет её из списка зон всех пунктов; доля зоны "
            "перераспределится: сохранится как новая версия."
        ),
    ),
    ToolSpec(
        name="set_zone_shares",
        description=(
            "Set the share (weight in the score) of zones that already "
            "exist. Zones named here get the share given; every other zone "
            "is left untouched. Shares are given as a SET in one call, not "
            "one at a time: they must add up to 100%, and a checklist whose "
            "zone shares do not add up is one the engine refuses — a single "
            "share changed on its own is therefore rejected and no version "
            "is stored. This is how the managing company says where a "
            "failure costs more (a hot kitchen weighing more than a "
            "facade). It neither adds nor removes zones (add_zone and "
            "remove_zone do that) and does not rename them (rename_zone "
            "does). As with every checklist-editing tool, the change is "
            "stored as a NEW checklist version and is not published "
            "automatically (publish_checklist_version does that)."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "shares": {
                    "type": "object",
                    "description": (
                        "Zone code to its share as a percentage, e.g. "
                        '{"hot_kitchen": 20, "facade": 5}. Name every zone '
                        "whose share changes; the shares of all zones "
                        "together must come to 100%, so read the current "
                        "ones first (checklist_items returns them) and send "
                        "a set that adds up."
                    ),
                    "additionalProperties": {"type": "number"},
                },
                "version_name": _VERSION_NAME_PROPERTY,
                "note": _NOTE_PROPERTY,
            },
            "required": ["shares"],
            "additionalProperties": False,
        },
        handler=checklist_tools.set_zone_shares,
        kind=KIND_CHECKLIST,
        confirm_effect="Изменит доли зон в итоговой оценке: сохранится как новая версия чек-листа.",
    ),
    ToolSpec(
        name="scoring",
        description=(
            "Read the deduction rates of a checklist edition: the starting "
            "percentage, the price of each violation class and the repeat "
            "multiplier. These are read from the edition's file, never "
            "recalculated — a score always comes from the engine. Grade "
            "thresholds, D3 policy and process weights are returned as well; "
            "configure_checklist edits the complete configuration."
        ),
        input_schema={
            "type": "object",
            "properties": {"version": _CHECKLIST_VERSION_PROPERTY},
            "required": [],
            "additionalProperties": False,
        },
        handler=checklist_tools.scoring,
        kind=KIND_CHECKLIST,
        writes=False,
    ),
    ToolSpec(
        name="set_scoring",
        description=(
            "Set the deduction rates of the checklist: starting percentage, "
            "the price of a D1 and of a D2 violation, and how much more a "
            "repeated violation costs. What is not named is left untouched, "
            "and naming nothing at all is refused rather than stored as an "
            "edition identical to the previous one. A rate is the price of a "
            "violation — the same nature as a zone share, counted by class "
            "instead of by zone. Grade thresholds and the D3 mode are NOT "
            "changed by this tool: use configure_checklist for complete rules. "
            "As with every checklist-editing tool, the "
            "change is stored as a NEW checklist version and is not published "
            "automatically (publish_checklist_version does that)."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "start_pct": {
                    "type": "number",
                    "description": (
                        "Percentage an inspection starts from before any deduction, normally 100."
                    ),
                },
                "d1": {
                    "type": "number",
                    "description": "Percentage points deducted for a D1 violation.",
                },
                "d2": {
                    "type": "number",
                    "description": "Percentage points deducted for a D2 violation.",
                },
                "repeat_multiplier": {
                    "type": "number",
                    "description": (
                        "How much more a violation repeated from the point's "
                        "previous inspection costs; 2 means twice. Never below "
                        "1 — that would make a repeat cheaper than the first "
                        "time, the opposite of what the rule is for."
                    ),
                },
                "version_name": _VERSION_NAME_PROPERTY,
                "note": _NOTE_PROPERTY,
            },
            "required": [],
            "additionalProperties": False,
        },
        handler=checklist_tools.set_scoring,
        kind=KIND_CHECKLIST,
        confirm_effect=(
            "Изменит ставки вычетов в чек-листе (стартовый процент, цена нарушений D1/D2, "
            "повтор): сохранится как новая версия."
        ),
    ),
    ToolSpec(
        name="rename_zone",
        description=(
            "Rename a zone: change the Russian and/or English name the "
            "auditor sees on site and the partner reads in the report. The "
            "zone CODE never changes — checklist items, recorded "
            "inspections and the synonym dictionary all refer to a zone by its "
            "code, and a rename that touched the code would break those "
            "references silently. Give one name to leave the other as it "
            "is. Zone shares are not touched (set_zone_shares does that). "
            "As with every checklist-editing tool, the change is stored as "
            "a NEW checklist version and is not published automatically "
            "(publish_checklist_version does that)."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "code": _code_property(meaning="Code of the zone to rename. It stays as it is."),
                "name_ru": {
                    "type": "string",
                    "description": "New zone name in Russian. Omit to keep the current one.",
                },
                **text_properties("name", "New zone name", "Omit to keep the current one."),
                "version_name": _VERSION_NAME_PROPERTY,
                "note": _NOTE_PROPERTY,
            },
            "required": ["code"],
            "additionalProperties": False,
        },
        handler=checklist_tools.rename_zone,
        kind=KIND_CHECKLIST,
    ),
    # --- порядок обхода точки (T317) -----------------------------------------
    ToolSpec(
        name="route",
        description=(
            "Read the walking route of one methodology version: the order in "
            "which the auditor physically walks the pizzeria — street first, "
            "then the dining room, and so on — and, if the managing company "
            "set one, the order of checklist items inside it. Zones are "
            "returned in the order the auditor will actually get them: the "
            "ones the route names first, in its order, then everything the "
            "route does not name, in checklist order. The route changes no "
            "score and no wording whatsoever; it changes the order of the "
            "walk. Omit 'version' for the version in force."
        ),
        input_schema={
            "type": "object",
            "properties": {"version": _CHECKLIST_VERSION_PROPERTY},
            "required": [],
            "additionalProperties": False,
        },
        handler=checklist_tools.route,
        kind=KIND_CHECKLIST,
        writes=False,
    ),
    ToolSpec(
        name="set_route",
        description=(
            "Set the walking route: the order in which the auditor goes "
            "through the pizzeria. Give 'zones' as the list of zone codes in "
            "walking order, and/or 'items' as the list of checklist item "
            "codes. The list named is the order in full — a route is a "
            "sequence, and one zone on its own says nothing; the list not "
            "named is left untouched. Codes are checked against this "
            "version's zones and checklist here: the audit engine never reads "
            "the route file, so a code that does not exist would be stored "
            "happily and then stop the walk on site. Comment lines the "
            "managing company keeps in the route file are preserved. As with "
            "every checklist-editing tool, the change is stored as a NEW "
            "checklist version and is not published automatically "
            "(publish_checklist_version does that)."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "zones": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "Zone codes in walking order, e.g. "
                        '["facade", "dining", "hot_kitchen"]. Name every zone '
                        "that is to be ordered — read the current route first "
                        "(the route tool returns it). An empty list drops the "
                        "zone order; omit the argument to leave it as it is."
                    ),
                },
                "items": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "Checklist item codes in walking order, e.g. "
                        '["CLN05", "CLN01"]. Items the list does not name '
                        "follow the ones it does, in checklist order. An "
                        "empty list drops the item order; omit the argument "
                        "to leave it as it is."
                    ),
                },
                "version_name": _VERSION_NAME_PROPERTY,
                "note": _NOTE_PROPERTY,
            },
            "required": [],
            "additionalProperties": False,
        },
        handler=checklist_tools.set_route,
        kind=KIND_CHECKLIST,
        confirm_effect=(
            "Изменит маршрут обхода пиццерии (порядок зон и/или пунктов): сохранится как "
            "новая версия."
        ),
    ),
    # --- методика: публикация ------------------------------------------------
    # --- карта слов: чтение и правка (T144) --------------------------------
    ToolSpec(
        name="photo_cues",
        description=(
            "Read the synonym dictionary of one methodology version: the sections and "
            "the cue rows inside them, each a phrase an auditor might say or "
            "a photo might show, mapped to the checklist codes it raises. "
            "This map is what lets a finding be recorded WITHOUT the auditor "
            "confirming it, so what it says ends up in the partner's report. "
            "It only adds candidates and reorders them; it never trims the "
            "list. The thresholds section is not part of it and is not "
            "returned. Omit 'version' for the version in force."
        ),
        input_schema={
            "type": "object",
            "properties": {"version": _CHECKLIST_VERSION_PROPERTY},
            "required": [],
            "additionalProperties": False,
        },
        handler=checklist_tools.photo_cues,
        kind=KIND_CHECKLIST,
        writes=False,
    ),
    ToolSpec(
        name="add_photo_cue",
        description=(
            "Add one cue row to the synonym dictionary, storing a new methodology "
            "version beside the one in force — the version in force does not "
            "change and publishing stays a separate call. Every code is "
            "checked against the checklist of that same version: a cue "
            "pointing at an item that does not exist would offer the model a "
            "code the methodology does not carry. 'codes' is one entry per "
            "cell the map names — every column of that section's table except "
            "the phrase and the zone column; a row of the wrong width is "
            "rejected, because the columns mean different things (dirt and "
            "breakage are two questions about one object). A new row gets an "
            "empty zone: an empty zone means 'ask', and filling it in the map "
            "is the management company's call."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "section": {
                    "type": "string",
                    "description": (
                        "Heading of the map section to add the row to, "
                        "exactly as photo_cues returns it. An unknown section "
                        "is rejected rather than created, so a typo cannot "
                        "split the map across a twin section."
                    ),
                },
                "phrase": _CUE_PHRASE_PROPERTY,
                "codes": _CUE_CODES_PROPERTY,
                "version_name": _VERSION_NAME_PROPERTY,
                "note": _NOTE_PROPERTY,
            },
            "required": ["section", "phrase", "codes"],
            "additionalProperties": False,
        },
        handler=checklist_tools.add_photo_cue,
        kind=KIND_CHECKLIST,
    ),
    ToolSpec(
        name="edit_photo_cue",
        description=(
            "Change one cue row of the synonym dictionary — its codes, its phrase, or "
            "both — storing a new methodology version beside the one in "
            "force. The row is named by its phrase in full and word for word: "
            "no nearest match is substituted, because editing the wrong row "
            "changes what gets recorded without the auditor confirming it. "
            "The zone column is not named and is kept exactly as recorded, so "
            "correcting codes never drops the object's zone. Name at least "
            "one of 'codes' and 'new_phrase'."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "phrase": _CUE_PHRASE_PROPERTY,
                "codes": _CUE_CODES_PROPERTY,
                "new_phrase": {
                    "type": "string",
                    "description": "New wording for the row. Omit to keep the phrase as it is.",
                },
                "version_name": _VERSION_NAME_PROPERTY,
                "note": _NOTE_PROPERTY,
            },
            "required": ["phrase"],
            "additionalProperties": False,
        },
        handler=checklist_tools.edit_photo_cue,
        kind=KIND_CHECKLIST,
    ),
    ToolSpec(
        name="set_photo_cue_zone",
        description=(
            "Set the object's zone on one cue row of the synonym dictionary, storing a "
            "new methodology version beside the one in force. Separate from "
            "editing codes on purpose: filling zones is bulk work by the "
            "management company, and mixing it into a code edit would blur "
            "the line between correcting a code and reassigning a zone. The "
            "zone must be a zone code of that same methodology version — the "
            "bot matches it against the edition's zones code for code and "
            "drops an unknown one into the log, silently as far as the "
            "auditor is concerned. Pass the dash sign to clear the zone: an "
            "empty zone is a legal value and means 'ask'. A table with no "
            "zone column is refused rather than given one."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "phrase": _CUE_PHRASE_PROPERTY,
                "zone": {
                    "type": "string",
                    "description": (
                        "Zone code of this methodology version, as checklist_items "
                        "reports it. The dash sign clears the zone back to 'ask'."
                    ),
                },
                "version_name": _VERSION_NAME_PROPERTY,
                "note": _NOTE_PROPERTY,
            },
            "required": ["phrase", "zone"],
            "additionalProperties": False,
        },
        handler=checklist_tools.set_photo_cue_zone,
        kind=KIND_CHECKLIST,
    ),
    ToolSpec(
        name="remove_photo_cue",
        description=(
            "Remove one cue row from the synonym dictionary, storing a new methodology "
            "version beside the one in force. Older versions are never "
            "deleted, so bringing the row back is a matter of publishing the "
            "earlier version rather than of finding a copy of the file."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "phrase": _CUE_PHRASE_PROPERTY,
                "version_name": _VERSION_NAME_PROPERTY,
                "note": _NOTE_PROPERTY,
            },
            "required": ["phrase"],
            "additionalProperties": False,
        },
        handler=checklist_tools.remove_photo_cue,
        kind=KIND_CHECKLIST,
        confirm_effect=(
            "Уберёт строку фото-подсказки из словаря синонимов: сохранится как новая версия "
            "методики."
        ),
    ),
    ToolSpec(
        name="photo_cue_suggestions",
        description=(
            "Report where the model has been systematically wrong, and propose "
            "what to add to the synonym dictionary because of it. Every finding stores "
            "what the model proposed before the auditor fixed the record; the "
            "difference between the two is a miss, and identical misses are "
            "grouped and counted here. For each one the answer names the cue "
            "rows that lead to the wrong item code and gives a ready "
            "edit_photo_cue call. "
            "Nothing is applied: the synonym dictionary is a management-company document, "
            "and a wrong word added automatically would reach a partner's "
            "report through the fast path without anyone confirming it "
            "(decision D077). Applying a proposal is a separate call, and even "
            "that only stores a new methodology version beside the one in "
            "force — publishing it is a third call. "
            "Every miss also quotes what the auditor actually said, whole and "
            "verbatim, with how often each phrase came up: the cue row says "
            "what to correct, the phrase says what was heard, and neither "
            "replaces the other. Words are stored beside a finding only since "
            "task T183, and a record made with no words at all — a photo read "
            "on its own, an item picked by button — has none; those records "
            "are counted as without_words and never shown as an empty phrase."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "date_from": _date_property(
                    meaning="Only look at findings from inspections on or after this date."
                ),
                "date_to": _date_property(
                    meaning="Only look at findings from inspections on or before this date."
                ),
                "min_confidence": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": 1,
                    "description": (
                        "Only count a miss when the model's confidence was at "
                        "least this high. A fraction between 0 and 1, not a "
                        "percentage. Records made by matching the synonym dictionary "
                        "carry no confidence at all — that path never measures "
                        "one — and they are never filtered out by this "
                        "threshold: they are the records made without the "
                        "auditor confirming the item, and so the most valuable "
                        "misses of all."
                    ),
                },
                # Not _LIMIT_PROPERTY: that one caps rows of a flat
                # inspection list and rejects a value above the server's own
                # ceiling (`src.db.queries.MAX_LIMIT`) outright. This limit
                # caps miss patterns *per group* of a grouped answer, and a
                # cut-off here is signalled through the 'truncated' field,
                # not a rejection — reusing the same property would have
                # attached the wrong behaviour's wording to this one.
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "description": (
                        "Maximum number of miss patterns to return in each "
                        "group. A cut-off answer says so in its 'truncated' "
                        "field rather than passing for a complete one."
                    ),
                },
                "version": _code_property(
                    meaning=(
                        "Checklist version whose synonym dictionary the proposals refer "
                        "to. Defaults to the version in force. A proposal must "
                        "point at a row that exists in that version: a row "
                        "from another version is edited by another phrase."
                    )
                ),
            },
            "required": [],
            "additionalProperties": False,
        },
        handler=checklist_tools.photo_cue_suggestions,
        kind=KIND_CHECKLIST,
        writes=False,
        history=True,
    ),
    ToolSpec(
        name="uncovered_phrases",
        description=(
            "List the words auditors say on site that still produce no record, "
            "most frequent first, with the zone each was said in and how often. "
            "This is the other side of photo_cue_suggestions: that one is built "
            "from records that were made, so it is silent exactly where the "
            "signal matters most — where nothing was recorded at all. The bot "
            "collects those cases while the inspection runs: nothing matched, "
            "the proposal was wrong, the engine refused the item-and-zone pair, "
            "the auditor gave up. "
            "Forms of one word are folded together by the same stemmer the "
            "product searches with, and the word is shown as that stemmer sees "
            "it; what was actually said stands verbatim beside it. "
            "Nothing is applied and no ready call is built: the synonym dictionary is a "
            "management-company document, and the fast path records a finding by "
            "it without the auditor confirming the item (decision D077), so a "
            "word added automatically would reach a partner's report with nobody "
            "having seen it. Which section a row belongs in, and how the row "
            "should be worded, are a human's decision — a spoken sentence is not "
            "yet a cue term. "
            "An empty answer says whether the accumulator is empty or whether it "
            "held formulations that yielded no candidate: those are different "
            "answers and must not be retold as one."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "description": (
                        "Maximum number of candidate words to return. A cut-off "
                        "answer says so in its 'truncated' field rather than "
                        "passing for a complete one."
                    ),
                },
            },
            "required": [],
            "additionalProperties": False,
        },
        handler=checklist_tools.uncovered_phrases,
        kind=KIND_CHECKLIST,
        writes=False,
    ),
    ToolSpec(
        name="learned_phrases",
        description=(
            "Show the synonym map: the wordings auditors actually used on site "
            "that the product has learned, and the checklist item each of them "
            "leads to. The map fills itself — when a spoken finding does not "
            "match a checklist item directly, the parsed wording is stored as a "
            "synonym and is used from the next search on. That is why it has to "
            "be readable: a wrongly attached wording keeps leading to the wrong "
            "item on every inspection after it, quietly. "
            "Retracted rows are hidden by default, exactly as the search does "
            "not see them; ask with include_retracted to review them or to find "
            "one that was retracted by mistake. "
            "Nothing here is computed: rows come out as recorded, with where "
            "each came from (learned by the machine or entered by a person) and "
            "where it led before it was corrected. "
            "An empty answer says which of the two it is: nothing matches this "
            "filter, or nothing has been learned at all."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "lang": {
                    "type": "string",
                    "description": (
                        "Language of the wording, as the auditor spoke it. The "
                        "map is kept per language: the same sentence in another "
                        "language is another row."
                    ),
                },
                "item_code": _code_property(meaning="checklist item the wordings lead to"),
                "include_retracted": {
                    "type": "boolean",
                    "description": (
                        "Show rows retracted by the management company as well. "
                        "Off by default: those rows no longer take part in any "
                        "search, and shown among the working ones they would "
                        "read as working."
                    ),
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "description": (
                        "Maximum number of rows to show. A cut-off answer says "
                        "so and still names the full count, rather than passing "
                        "for the whole map."
                    ),
                },
            },
            "required": [],
            "additionalProperties": False,
        },
        handler=phrases.learned_phrases,
        kind=KIND_CHECKLIST,
        writes=False,
    ),
    ToolSpec(
        name="retract_learned_phrase",
        description=(
            "Retract a learned wording from the synonym map, so that it stops "
            "matching and stops proposing a record. Use this when the product "
            "learned a wording wrong: it leads to an item the auditor did not "
            "mean.\n\n"
            "This does not delete the row and does not change any inspection "
            "already recorded. The row stays and keeps its place in the map on "
            "purpose: were it deleted, the machine would learn the very same "
            "wording again, with the very same wrong item, on the next near "
            "match. Bringing it back into work is a person's call and is done "
            "with repoint_learned_phrase — nothing else does it.\n\n"
            "A reason is mandatory and is recorded once: retracting an already "
            "retracted wording does not replace the reason it was retracted "
            "for, and comes back as a refusal rather than pretending to record "
            "a new one. "
            "A wording entered by a person and one learned by the machine are "
            "retracted the same way: a wrong synonym is wrong whoever put it "
            "there."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "phrase": {
                    "type": "string",
                    "description": (
                        "The wording to retract, as it stands in the map. Read "
                        "it off learned_phrases first: spacing, case and edge "
                        "punctuation do not matter, but it must be that row."
                    ),
                },
                "lang": {
                    "type": "string",
                    "description": (
                        "Language of that row. The same wording in another "
                        "language is another row and is not touched."
                    ),
                },
                "reason": {
                    "type": "string",
                    "description": (
                        "Why this wording must stop working, in the words of "
                        "the person who decided it — recorded next to the row. "
                        "Without a reason a retracted row cannot be told apart "
                        "from a quietly erased one, so this is refused when "
                        "empty."
                    ),
                },
            },
            "required": ["phrase", "lang", "reason"],
            "additionalProperties": False,
        },
        handler=phrases.retract_learned_phrase,
        kind=KIND_CHECKLIST,
        confirm_effect="Снимет выученную фразу: она перестанет срабатывать и предлагать запись.",
    ),
    ToolSpec(
        name="repoint_learned_phrase",
        description=(
            "Point a learned wording at a different checklist item — and bring "
            "a retracted one back into work. One call, because the question is "
            "one: which item this wording leads to and whether it works at all. "
            "Which of the two happened is named in the answer.\n\n"
            "The item is checked against the checklist in force before anything "
            "is written: a mistyped code would be stored silently, and the row "
            "would look corrected while it no longer matched anything.\n\n"
            "Where the wording led before stays recorded, so a corrected row "
            "can still be told apart from one that was right from the start — "
            "without that, the misses of the model cannot be reviewed at all. "
            "A reason is mandatory and is recorded next to the row. Repointing "
            "a wording at the item it already leads to changes nothing and is "
            "refused, rather than reported as done."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "phrase": {
                    "type": "string",
                    "description": (
                        "The wording to repoint, as it stands in the map. Read "
                        "it off learned_phrases first."
                    ),
                },
                "lang": {
                    "type": "string",
                    "description": (
                        "Language of that row. The same wording in another "
                        "language is another row and is not touched."
                    ),
                },
                "item_code": _code_property(meaning="checklist item this wording must lead to"),
                "reason": {
                    "type": "string",
                    "description": (
                        "Why the wording is being repointed or brought back, in "
                        "the words of the person who decided it — recorded next "
                        "to the row. Refused when empty."
                    ),
                },
            },
            "required": ["phrase", "lang", "item_code", "reason"],
            "additionalProperties": False,
        },
        handler=phrases.repoint_learned_phrase,
        kind=KIND_CHECKLIST,
        confirm_effect=(
            "Перенацелит выученную фразу на другой пункт (или вернёт снятую в работу): "
            "изменит, к какому пункту она ведёт."
        ),
    ),
    ToolSpec(
        name="publish_checklist_version",
        description=(
            "Make a stored checklist version the one the audit engine "
            "scores inspections by. Inspections already scored stay on "
            "their own version and are not recalculated — a report already "
            "sent to a partner does not change retroactively. Rolling back "
            "is publishing an earlier version again; versions themselves "
            "are never deleted."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "version": _code_property(
                    meaning=(
                        "Checklist version to publish, as returned by "
                        "checklist_versions (e.g. "
                        "'imf-2026-09-03-3f5a91b2c7d0')."
                    )
                ),
            },
            "required": ["version"],
            "additionalProperties": False,
        },
        handler=checklist_tools.publish_checklist_version,
        kind=KIND_CHECKLIST,
        confirm_effect=(
            "Сделает выбранную версию чек-листа действующей: по ней будут оцениваться "
            "следующие проверки."
        ),
    ),
    ToolSpec(
        name="retract_inspection",
        description=(
            "Retract a finalized inspection from the history. Use this when a "
            "report turned out to be wrong: the wrong one is retracted and a "
            "corrected inspection is recorded separately by an auditor — an "
            "inspection is never edited in place, and this tool cannot change "
            "anything inside one.\n\n"
            "THIS IS NOT REVERSIBLE FOR THE PARTNER. The report and the letter "
            "for this inspection are already in the partner's hands, and the "
            "photo evidence is deleted from storage for good. The row itself "
            "stays in the history, marked as retracted and carrying the "
            "reason, so it remains visible that the inspection happened — but "
            "from every ordinary read it disappears.\n\n"
            "A reason is mandatory and is recorded permanently. It is written "
            "once: retracting an already retracted inspection does not replace "
            "the reason it was retracted for.\n\n"
            "To make sure the right document is being withdrawn, the call must "
            "also name the unit and the inspection date as they are recorded — "
            "read them off the inspection first (get_inspection) and confirm "
            "with the person asking for this. If they do not match, nothing is "
            "retracted and the answer says what that inspection actually is."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "id": _INSPECTION_ID_PROPERTY,
                "reason": {
                    "type": "string",
                    "description": (
                        "Why this inspection is being withdrawn, in the words "
                        "of the person who decided it — recorded permanently "
                        "next to the inspection. Without a reason a withdrawn "
                        "document cannot be told apart from a quietly erased "
                        "one, so this is refused when empty."
                    ),
                },
                "confirm_unit": {
                    "type": "string",
                    "description": (
                        "Name of the unit (pizzeria) this inspection was made "
                        "at, as recorded. Confirmation, not a filter: it must "
                        "match, or nothing is retracted."
                    ),
                },
                "confirm_date": {
                    "type": "string",
                    "description": (
                        "Date the unit was visited, as recorded. Format: "
                        "YYYY-MM-DD. Confirmation, not a filter: it must "
                        "match, or nothing is retracted. This is the "
                        "inspection date, not the date the record was pushed "
                        "into the database."
                    ),
                },
            },
            "required": ["id", "reason", "confirm_unit", "confirm_date"],
            "additionalProperties": False,
        },
        handler=retraction.retract_inspection,
        kind=KIND_RETRACTION,
        confirm_effect=(
            "Снимет проверку из истории партнёра: она пропадёт из отчётов и оценок, "
            "вернуть её нельзя."
        ),
        history=True,
    ),
    ToolSpec(
        name="checklists",
        description=(
            "List the checklists visible to this tenant: code, names, state "
            "(draft / active / retired) and which one is applied to "
            "production. HQ sees every checklist in the store; a partner "
            "sees its own plus HQ's. State and production are different "
            "things: 'active' means a checklist is fit for use and several "
            "may be, while 'applied to production' is a pointer and there is "
            "exactly one. Checklists are never deleted — a retired one stays "
            "listed, because inspections were scored by it. No 'checklist' "
            "argument is needed to call this — it lists checklists, it does "
            "not name one."
        ),
        input_schema={
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        handler=checklists_tools.checklists,
        kind=KIND_CHECKLIST,
        needs_checklist=False,
        writes=False,
    ),
    ToolSpec(
        name="checklist_meta",
        description=(
            "Read one checklist's card: code, both names, state, whether it "
            "is applied to production and which edition it publishes. Name "
            "the checklist with 'checklist' — any code a call to checklists "
            "just listed for this tenant works here, including HQ's own "
            "(a partner may read HQ's card, only not edit it). For the HQ "
            "tenant, omitting it reads the one applied to production; a "
            "partner has no production pointer of its own, so omitting it "
            "there looks for the default code in the partner's own space "
            "and answers 'not found' if there is none — name the checklist "
            "explicitly."
        ),
        input_schema={
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        handler=checklists_tools.checklist_meta,
        kind=KIND_CHECKLIST,
        needs_checklist=False,
        writes=False,
    ),
    ToolSpec(
        name="create_checklist",
        description=(
            "Create a new checklist from the blank: an empty item list, one "
            "zone at 100 per cent and blank scoring rates. Not a copy of an "
            "existing checklist — a copy drifts from its original on the "
            "first edit while still looking like it. The new checklist is "
            "born a draft and scores nothing until items are added; a "
            "checklist without items cannot be applied to production, because "
            "it would hand a partner 100 per cent without asking a single "
            "question. The code is given in 'checklist' and never changes."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "name_ru": {
                    "type": "string",
                    "description": "Name shown to Russian-speaking people.",
                },
                "name_en": {
                    "type": "string",
                    "description": "Name shown to English-speaking people.",
                },
            },
            "required": ["checklist", "name_ru", "name_en"],
            "additionalProperties": False,
        },
        handler=checklists_tools.create_checklist,
        kind=KIND_CHECKLIST,
    ),
    ToolSpec(
        name="rename_checklist",
        description=(
            "Change a checklist's names. Names are wording and are translated "
            "and edited freely; the code is the link to inspections already "
            "scored and to stored editions, and it changes by nothing."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "name_ru": {"type": "string", "description": "New Russian name."},
                "name_en": {"type": "string", "description": "New English name."},
            },
            "required": [],
            "additionalProperties": False,
        },
        handler=checklists_tools.rename_checklist,
        kind=KIND_CHECKLIST,
    ),
    ToolSpec(
        name="set_checklist_state",
        description=(
            "Set a checklist's state: draft, active or retired. Retiring is "
            "how a checklist is taken out of use — there is no deletion, "
            "because deleting would take the history of everything scored by "
            "it. A checklist applied to production cannot be retired: apply "
            "another one first."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "state": {
                    "type": "string",
                    "enum": ["draft", "active", "retired"],
                    "description": "The state to set.",
                },
            },
            "required": ["state"],
            "additionalProperties": False,
        },
        handler=checklists_tools.set_checklist_state,
        kind=KIND_CHECKLIST,
        confirm_effect="Изменит состояние чек-листа (черновик, действует, снят с использования).",
    ),
    ToolSpec(
        name="set_checklist_bot_access",
        description=(
            "Open a checklist to auditors in the Telegram bot, or close it. "
            "Several checklists can be open at once: with one open the bot "
            "starts an inspection without asking, with several it offers "
            "buttons, with none it says there is nothing to start with. "
            "Opening is refused for a draft, a retired checklist, one with no "
            "published edition and one with no items that can hold a violation. "
            "Inspections in progress are not affected."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "in_bot": {
                    "type": "boolean",
                    "description": "true — open in the bot, false — close.",
                },
            },
            "required": ["in_bot"],
            "additionalProperties": False,
        },
        handler=checklists_tools.set_checklist_bot_access,
        kind=KIND_CHECKLIST,
    ),
    ToolSpec(
        name="apply_checklist",
        description=(
            "Apply a checklist to production: inspections are scored against "
            "it from now on. One movement — the store pointer is moved — and "
            "the rollback is applying the previous one. Inspections already "
            "scored stay on their own checklist and edition and are never "
            "recalculated. Refused for a retired checklist, for one with no "
            "published edition, and for one with no items that can hold a "
            "violation."
        ),
        input_schema={
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        handler=checklists_tools.apply_checklist,
        kind=KIND_CHECKLIST,
        confirm_effect=(
            "Применит чек-лист к проду: новые проверки будут оцениваться по нему (откат — "
            "применить прежний)."
        ),
    ),
    ToolSpec(
        name="import_ratings",
        description=(
            "Upload a ratings file into Decimus (standards and customer-experience "
            "ratings, IMF only). kind: rko-violations | rko-evaluations | rs-checkups "
            "(Dodo IS CSV exports), sheet-scores (the 'quality by pizzeria' sheet as "
            "CSV), snapshot (rating snapshot JSON, see docs/15-ratings.md). "
            "content: the file text as is. A snapshot goes in self-contained chunks of up to "
            f"{MCP_CHUNK_BYTES} bytes; send each chunk with its own call (the answer carries "
            "chunk_index and chunk_of). Re-sending the same content is safe: the answer says "
            "'duplicate' with loaded_at and nothing changes. HQ token only."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "kind": {
                    "type": "string",
                    "enum": [
                        "rko-violations",
                        "rko-evaluations",
                        "rs-checkups",
                        "sheet-scores",
                        "snapshot",
                    ],
                },
                "content": {"type": "string", "description": "File content (UTF-8 text)."},
                "file_name": {
                    "type": "string",
                    "description": "Original file name, for the upload log.",
                },
            },
            "required": ["kind", "content"],
            "additionalProperties": False,
        },
        handler=ratings_tools.import_ratings,
        kind=KIND_RATINGS,
    ),
    ToolSpec(
        name="request_aggregators_update",
        description=(
            "Запросить внеочередное обновление оценок пиццерий в агрегаторах доставки "
            "(Wolt, Glovo, Bolt Food, Yemeksepeti, Trendyol Go, Pyszne.pl, Chowdeck). "
            "Звать, когда нужны свежие оценки сейчас, а не завтрашний суточный сбор, или "
            "когда aggregators_status показал сбой и нужна повторная попытка. Сам инструмент "
            "ничего не опрашивает: он ставит заявку, а собирает бот — подхватит в течение "
            "минуты, сбор займёт до ~10 минут; итог смотреть в aggregators_status. "
            "aggregators — какие собрать (ключи как в aggregators_status); не задано — все. "
            "Пока предыдущая заявка не выполнена, вторая не заводится: ответ "
            "'already_queued'. Только токен пространства УК."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "aggregators": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "Ключи агрегаторов: wolt, glovo, bolt_food, yemeksepeti, trendyol_go, "
                        "pyszne_pl, chowdeck. Не задано — все."
                    ),
                },
            },
            "required": [],
            "additionalProperties": False,
        },
        handler=ratings_tools.request_aggregators_update,
        kind=KIND_RATINGS,
    ),
    ToolSpec(
        name="sales_summary",
        description=(
            "Read monthly Dodo IS sales by country and pizzeria: revenue with currency, orders, "
            "average check, dine-in/takeaway/delivery breakdown and order-source shares. "
            "Includes previous month and the same month last year; countries' currencies are "
            "never added together. Uses the same sales calculation as the Quality page. "
            "month is YYYY-MM (defaults to current), country is ISO code, unit is an id or name "
            "substring. Missing data is null, not zero. Current-month changes are suppressed "
            "because comparison months are complete. limit/offset paginate units; next_offset "
            "is null on the final page. Read-only; partner sees only its assigned countries. "
            "For customer ratings, Google/Yandex maps and quality scores use quality_summary; "
            "for inspections use list_inspections/get_inspection."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "month": {"type": "string", "pattern": "^[0-9]{4}-[0-9]{2}$"},
                "country": {"type": "string", "minLength": 2, "maxLength": 2},
                "unit": {"type": "string", "minLength": 1, "maxLength": 200},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
                "offset": {"type": "integer", "minimum": 0, "maximum": 100000, "default": 0},
            },
            "required": [],
            "additionalProperties": False,
        },
        handler=ratings_read.sales_summary,
        kind=KIND_RATINGS_READ,
        writes=False,
    ),
    ToolSpec(
        name="quality_summary",
        description=(
            "Read the full monthly Quality page data by country and pizzeria: RS/RKO, "
            "customer ratings (overall and dine-in/delivery counts), all Pointer maps, "
            "aggregators with native and normalized scales, order-source shares, weights and "
            "customer-experience score (lko). Audit is excluded, so the new overall total is null. "
            "Missing LKO and RS carry forward. Includes previous month and "
            "the same month last year. "
            "month is YYYY-MM (defaults to current); country is ISO code, unit is an id or "
            "name substring. limit/offset paginate units; next_offset is null at the end. "
            "Read-only, same calculations as the website and same country scope as ratings. "
            "For sales and average check use sales_summary; for inspection findings use "
            "list_inspections/get_inspection; for RS/RKO periods use ratings_unit_periods."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "month": {"type": "string", "pattern": "^[0-9]{4}-[0-9]{2}$"},
                "country": {"type": "string", "minLength": 2, "maxLength": 2},
                "unit": {"type": "string", "minLength": 1, "maxLength": 200},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
                "offset": {"type": "integer", "minimum": 0, "maximum": 100000, "default": 0},
            },
            "required": [],
            "additionalProperties": False,
        },
        handler=ratings_read.quality_summary,
        kind=KIND_RATINGS_READ,
        writes=False,
    ),
    ToolSpec(
        name="ratings_summary",
        description=(
            "РС и РКО — рейтинги Dodo из таблицы контроля «база рейтингов» и выгрузок Dodo IS, "
            "а не наши выездные проверки по чек-листу (те — list_inspections, unit_history, "
            "findings_by_unit). "
            "Сводка рейтингов РС (рейтинг стандартов) и РКО (рейтинг клиентского опыта) по "
            "группам стран за период: средняя оценка группы и изменение к прошлому такому же "
            "периоду — те же числа, что на экране «Рейтинги». Звать на вопросы «как дела с "
            "рейтингами», «где просело», «как сравниваются кластеры или страны». group_by: "
            "imf — строка на кластер: MENA, Турция, Беларусь, Европа, новые страны, Кавказ и ЦА, "
            "«Остальные страны»; cluster (value MENA, TR, BY, CEE, NEW, CAUCASUS или OTHER); "
            "developer (value — имя бизнес-девелопера) — общая строка и строка на каждую "
            "страну; country (value — код страны, например RS). Период: period — месяц "
            "2026-09, квартал 2026-Q3, период РС rs:<номер> или отрезок "
            "2026-09-01..2026-09-30; либо пара date_from и date_to (ГГГГ-ММ-ДД); не задано — "
            "квартал последнего загруженного периода РС. В ответе всегда стоит фактически "
            "выбранный период. "
            "Баллы — 0–100, среднее группы считается по пиццериям. Партнёру показываются "
            "только страны его пространства, УК — все страны IMF."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "group_by": {
                    "type": "string",
                    "enum": ["imf", "cluster", "developer", "country"],
                    "description": "Срез. По умолчанию imf.",
                },
                "value": {
                    "type": "string",
                    "description": (
                        "Значение среза: MENA, TR, BY, CEE, NEW, CAUCASUS или OTHER для cluster, "
                        "имя девелопера для developer, код страны для country. "
                        "Для imf не нужно."
                    ),
                },
                "period": {
                    "type": "string",
                    "description": (
                        "Период: 2026-09, 2026-Q3, rs:<номер> или 2026-09-01..2026-09-30."
                    ),
                },
                "date_from": {"type": "string", "description": "Начало отрезка, ГГГГ-ММ-ДД."},
                "date_to": {"type": "string", "description": "Конец отрезка, ГГГГ-ММ-ДД."},
            },
            "required": [],
            "additionalProperties": False,
        },
        handler=ratings_read.ratings_summary,
        kind=KIND_RATINGS_READ,
    ),
    ToolSpec(
        name="ratings_units",
        description=(
            "РС и РКО — рейтинги Dodo из таблицы контроля «база рейтингов» и выгрузок Dodo IS, "
            "а не наши выездные проверки по чек-листу (те — list_inspections, unit_history, "
            "findings_by_unit). "
            "Оценки отдельных пиццерий за период: РС и РКО (среднее по периодам рейтинга), "
            "оценка на картах Google (из 5, число отзывов) и оценки в агрегаторах доставки "
            "(в родной шкале: Wolt из 10, Glovo — % довольных, остальные из 5), если "
            "пиццерия там найдена. Звать, когда нужны конкретные пиццерии: «кто в Сербии "
            "ниже всех», «что с Beograd-1». Отбор: country — код страны, city — часть "
            "названия пиццерии (города отдельным полем в рейтингах нет, Dodo называет "
            "пиццерию по городу), unit — часть названия или id пиццерии. Период — как в "
            "ratings_summary. Список по стране и имени, не больше limit (по умолчанию 50); "
            "'truncated' говорит, что есть ещё — сузить отбор. Партнёру показываются только "
            "страны его пространства. У оценки на карте и у каждого агрегатора есть as_of (дата "
            "оценки) и stale — true, если оценке больше недели и новые не приходят. Почему у "
            "пиццерии такой РС — ratings_unit_periods."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "country": {"type": "string", "description": "Код страны, например RS."},
                "city": {"type": "string", "description": "Часть названия пиццерии (город)."},
                "unit": {"type": "string", "description": "Часть названия или id пиццерии."},
                "period": {
                    "type": "string",
                    "description": (
                        "Период: 2026-09, 2026-Q3, rs:<номер> или 2026-09-01..2026-09-30."
                    ),
                },
                "date_from": {"type": "string", "description": "Начало отрезка, ГГГГ-ММ-ДД."},
                "date_to": {"type": "string", "description": "Конец отрезка, ГГГГ-ММ-ДД."},
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "description": "Сколько пиццерий вернуть, от 1 до 200; по умолчанию 50.",
                },
            },
            "required": [],
            "additionalProperties": False,
        },
        handler=ratings_read.ratings_units,
        kind=KIND_RATINGS_READ,
    ),
    ToolSpec(
        name="ratings_unit_periods",
        description=(
            "Разбивка одной пиццерии по периодам рейтинга РС и РКО — рейтингов Dodo из "
            "таблицы контроля «база рейтингов» и выгрузок Dodo IS, а не наших выездных "
            "проверок по чек-листу (те — list_inspections, unit_history, findings_by_unit). "
            "Звать на вопросы «почему у Beograd-1 РС 24», «что просело и в каком периоде». "
            "По каждому периоду, новые первыми: тип, границы и название, балл, флаги Д3, "
            "критичное и обнуление с названиями, checkups_count (проверок в оценке по "
            "данным Dodo), сколько проверок и нарушений загружено к нам и сколько проверок "
            "принято, какой загрузкой и когда записан балл (формат, время, канал), и "
            "period_open — период ещё не закончился. unit — часть названия или id; должна "
            "подойти ровно одной пиццерии, иначе отказ со списком кандидатов. Период — как "
            "в ratings_summary; не задан — последние полгода. Партнёру видны только "
            "пиццерии стран его пространства."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "unit": {"type": "string", "description": "Часть названия или id пиццерии."},
                "rating_type": {
                    "type": "string",
                    "enum": ["rs", "rko"],
                    "description": "Только РС или только РКО; не задано — оба.",
                },
                "period": {
                    "type": "string",
                    "description": (
                        "Период: 2026-09, 2026-Q3, rs:<номер> или 2026-09-01..2026-09-30."
                    ),
                },
                "date_from": {"type": "string", "description": "Начало отрезка, ГГГГ-ММ-ДД."},
                "date_to": {"type": "string", "description": "Конец отрезка, ГГГГ-ММ-ДД."},
            },
            "required": ["unit"],
            "additionalProperties": False,
        },
        handler=ratings_read.ratings_unit_periods,
        kind=KIND_RATINGS_READ,
    ),
    ToolSpec(
        name="aggregators_status",
        description=(
            "Состояние сбора оценок в агрегаторах доставки: по каждому — когда был последний "
            "сбор, чем кончился (ok, failed или never_run; complete=false у ok — часть точек "
            "не собралась, сбор не полный), сколько точек принёс, когда "
            "последний раз удался, текст ошибки (виден токену УК) — и стоит ли в очереди "
            "заявка на обновление. Звать перед request_aggregators_update, после него — "
            "узнать итог, и на вопрос «почему нет оценок Wolt или Glovo». Шкалы: Wolt из 10, "
            "Glovo — % довольных, остальные из 5. Бот собирает всё раз в сутки."
        ),
        input_schema={
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        handler=ratings_read.aggregators_status,
        kind=KIND_RATINGS_READ,
    ),
    ToolSpec(
        name="dodois_status",
        description=(
            "Состояние подключений Dodo IS по странам: подключена ли страна, когда привязана, "
            "через кого, состояние и причина, когда проверена и продлена, сколько пиццерий "
            "всего и открыто, учётка Dodo IS (без почты); ссылки-приглашения за 7 дней "
            "(выдана, истекает, погашена или отозвана, кем выдана — без токена); загрузка "
            "данных по видам (последняя удачная, последняя попытка и её ошибка) и сколько "
            "пиццерий страны имеют данные за текущий месяц; failing — виды, которые не "
            "грузятся при живом входе. Звать на вопрос «подключилась ли "
            "страна» и «поступают ли данные». country — код страны; не задан — все. "
            "Доступно главному админу УК."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "country": {
                    "type": "string",
                    "description": "Код страны из двух букв, например RS; не задан — все страны.",
                },
            },
            "required": [],
            "additionalProperties": False,
        },
        handler=dodois_read.dodois_status,
        kind=KIND_RATINGS_READ,
    ),
)

#: Инструменты загрузки (D305) — своим видом и одним местом: вид ставится здесь,
#: а не в файле описаний, чтобы инструмент оттуда не мог попасть в каталог мимо
#: права `MCP_IMPORT_TENANTS`.
TOOLS = TOOLS + tuple(
    ToolSpec(
        name=t.name,
        description=t.description,
        input_schema=t.input_schema,
        handler=t.handler,
        kind=KIND_IMPORT,
    )
    for t in IMPORT_TOOLS
)

TOOLS = (
    *TOOLS,
    ToolSpec(
        name="move_inspection",
        description=(
            "Correct the date and/or the unit (pizzeria) of an inspection that is already "
            "accepted (or waiting for acceptance) — the same 'Fix' action as in the web. "
            "Records, score and grade stay as they are. A reason is mandatory and is kept "
            "in the history of fixes. For an imported DRAFT before acceptance prefer "
            "import_edit_inspection. The date must not be in the future; the unit is "
            "resolved by the directory. Cannot move to a unit of another country when an "
            "action plan exists."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "inspection_id": _INSPECTION_ID_PROPERTY,
                "date": {"type": "string", "description": "New inspection date, YYYY-MM-DD."},
                "unit": {"type": "string", "description": "New unit (pizzeria) name."},
                "reason": {
                    "type": "string",
                    "description": "Why it is fixed, in the words of the person. Required.",
                },
            },
            "required": ["inspection_id", "reason"],
            "additionalProperties": False,
        },
        handler=move.move_inspection,
        kind=KIND_MOVE,
    ),
)

_PLAN_ID_PROPERTY: dict[str, object] = {
    "type": "string",
    "description": "Id of the action plan (request), from list_action_plans.",
}
_PLAN_ROW_ID_PROPERTY: dict[str, object] = {
    "type": "string",
    "description": "Id of the plan row, from get_action_plan.",
}


def _plan_tool(
    name: str,
    description: str,
    properties: dict[str, object],
    required: list[str],
    handler: Callable[..., dict[str, object]],
) -> ToolSpec:
    """Инструмент плана: схема без `tenant` — пространство называет токен."""
    return ToolSpec(
        name=name,
        description=description,
        input_schema={
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
        handler=handler,
        kind=KIND_PLAN,
    )


TOOLS = (
    *TOOLS,
    _plan_tool(
        "list_action_plans",
        "List correction (action) plans in your scope: a partner sees plans of its countries, "
        "the management company sees all. One short row per plan: unit, country, status, due "
        "date, overdue flag (computed today; the clock runs until the management company accepts "
        "the plan, a return does not extend the due date), number of returns and counts of "
        "rows by status. Without status only "
        "OPEN plans are listed (waiting for rows, for review, in work); status=accepted or "
        "closed lists finished ones. Statuses: requested (partner fills rows), on_review "
        "(waits for the management company), in_work, accepted (file plans), closed.",
        {
            "status": {"type": "string", "enum": list(plans.PLAN_STATUSES)},
            "country": {"type": "string", "description": "Country code, e.g. RS."},
            "limit": {
                "type": "integer",
                "minimum": 1,
                "maximum": plans.MAX_LIMIT,
                "description": f"Plans to return, default {plans.DEFAULT_LIMIT}.",
            },
        },
        [],
        plans.list_action_plans,
    ),
    _plan_tool(
        "get_action_plan",
        "One action plan: header, the comment of the last return, and its rows — each with "
        "item code, class (D1-D3), zone, the violation, measure, responsible, reason, the "
        "partner's own due date, the effective due date, status and overdue flag (computed "
        "today). Empty fields are omitted, long texts are cut. A file plan has no rows.",
        {
            "request_id": _PLAN_ID_PROPERTY,
            "lang": {
                "type": "string",
                "enum": list(plans.PLAN_LANGS),
                "description": "Language of the item wordings (ru or en). Default en; falls "
                "back to the other language when a wording is missing.",
            },
        },
        ["request_id"],
        plans.get_action_plan,
    ),
    _plan_tool(
        "accept_action_plan",
        "Accept an action plan that waits for review: it goes to work and the partner is "
        "notified. Management company only; same as the web button.",
        {"request_id": _PLAN_ID_PROPERTY},
        ["request_id"],
        plans.accept_action_plan,
    ),
    _plan_tool(
        "return_action_plan",
        "Return an action plan that waits for review to the partner for rework, with a "
        "mandatory comment (what to fix) the partner sees. Management company only.",
        {
            "request_id": _PLAN_ID_PROPERTY,
            "comment": {"type": "string", "description": "What to fix. Required."},
        },
        ["request_id", "comment"],
        plans.return_action_plan,
    ),
    _plan_tool(
        "confirm_plan_row",
        "Confirm a plan row the partner marked done; when the last row is confirmed the plan "
        "closes. Management company only.",
        {"request_id": _PLAN_ID_PROPERTY, "row_id": _PLAN_ROW_ID_PROPERTY},
        ["request_id", "row_id"],
        plans.confirm_plan_row,
    ),
    _plan_tool(
        "return_plan_row",
        "Return a plan row the partner marked done, with a mandatory reason (what is wrong) "
        "the partner sees. Management company only.",
        {
            "request_id": _PLAN_ID_PROPERTY,
            "row_id": _PLAN_ROW_ID_PROPERTY,
            "reason": {"type": "string", "description": "What is wrong. Required."},
        },
        ["request_id", "row_id", "reason"],
        plans.return_plan_row,
    ),
    _plan_tool(
        "set_plan_count_from",
        "Move the start of the countdown of an action plan (D613): the plan due date and the "
        "due dates of all rows except extended ones are recalculated from it. Not possible "
        "for an accepted or closed plan. Management company only.",
        {
            "request_id": _PLAN_ID_PROPERTY,
            "count_from": {"type": "string", "description": "New start date, YYYY-MM-DD."},
        },
        ["request_id", "count_from"],
        plans.set_plan_count_from,
    ),
    _plan_tool(
        "fill_plan_row",
        "Fill a plan row while the plan waits for rows: measure (what we do), "
        "responsible, reason and the own due date (YYYY-MM-DD, not later than the due date "
        "the methodology gives and not in the past). Fields you do not name stay as they "
        "are; an empty string clears a field. Fill every row, then submit_action_plan. "
        "Partner only.",
        {
            "request_id": _PLAN_ID_PROPERTY,
            "row_id": _PLAN_ROW_ID_PROPERTY,
            "measure": {"type": "string", "description": "What will be done."},
            "responsible": {"type": "string", "description": "Who is responsible."},
            "reason": {"type": "string", "description": "Why it happened."},
            "own_due": {"type": "string", "description": "Own due date, YYYY-MM-DD."},
        },
        ["request_id", "row_id"],
        plans.fill_plan_row,
    ),
    _plan_tool(
        "submit_action_plan",
        "Send the filled action plan to the management company for review. Every row needs a "
        "measure and a responsible. Partner only.",
        {"request_id": _PLAN_ID_PROPERTY},
        ["request_id"],
        plans.submit_action_plan,
    ),
    _plan_tool(
        "start_plan_row",
        "Mark a row of an accepted plan 'taken into work'. Partner only.",
        {"request_id": _PLAN_ID_PROPERTY, "row_id": _PLAN_ROW_ID_PROPERTY},
        ["request_id", "row_id"],
        plans.start_plan_row,
    ),
    _plan_tool(
        "finish_plan_row",
        "Mark a plan row 'done': it goes to the management company for confirmation. The row "
        "must be in work (or returned). Partner only.",
        {"request_id": _PLAN_ID_PROPERTY, "row_id": _PLAN_ROW_ID_PROPERTY},
        ["request_id", "row_id"],
        plans.finish_plan_row,
    ),
)

#: Каждому инструменту методики дописывается свойство «какой чек-лист» — одним
#: местом, а не двадцатью четырьмя объявлениями. Перечислять его в каждой схеме
#: значило бы, что следующий инструмент забудет его молча, и агент получит
#: отказ разбора аргументов вместо работы (#271: инструмент уже надо вносить в
#: три места).
for _спец in TOOLS:
    if _спец.kind in (KIND_CHECKLIST, KIND_CHECKLIST_SOURCE):
        _свойства = _спец.input_schema.setdefault("properties", {})
        if isinstance(_свойства, dict):
            _свойства.setdefault("checklist", _CHECKLIST_CODE_PROPERTY)

for _спец in TOOLS:
    if requires_confirmation(_спец.name):
        _свойства = _спец.input_schema.setdefault("properties", {})
        if isinstance(_свойства, dict):
            _свойства.setdefault(TOKEN_ARGUMENT, _CONFIRMATION_PROPERTY)

#: Индекс по имени — `find()` вызывается на каждый запрос `tools/call`,
#: а линейный проход по всем записям каталога пересчитывать незачем.
_BY_NAME: dict[str, ToolSpec] = {spec.name: spec for spec in TOOLS}


def find(name: str) -> ToolSpec | None:
    """Спецификация инструмента по имени или `None`, если имя незнакомо."""
    return _BY_NAME.get(name)


def as_list(open_tool: Callable[[ToolSpec], bool] | None = None) -> list[dict[str, object]]:
    """Каталог в форме ответа MCP `tools/list`: `name`/`description`/`inputSchema`/`annotations`.

    `open_tool` — фильтр по инструменту (права роли, `policy.permits_tool`, D417);
    без него — каталог целиком, как у служебного токена `.env`.
    """
    return [
        {
            "name": spec.name,
            "description": spec.description,
            "inputSchema": spec.input_schema,
            # Класса нет только у забытого инструмента: тест его не пропустит.
            **({"annotations": ann} if (ann := annotations_for(spec.name)) else {}),
        }
        for spec in TOOLS
        if open_tool is None or open_tool(spec)
    ]
