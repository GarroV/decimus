"""Инструменты методики: что агент может прочитать и изменить в чек-листе.

Это вторая, пишущая половина блока (T098, решение D049). Первая — чтение
проверок (`src/mcp/tools.py`) — отвечает на вопросы о том, что уже случилось;
эта отвечает за то, по чему будущие проверки будут считаться.

Три правила, которые здесь важнее удобства.

**Правка не переписывает действующий набор.** Каждый вызов даёт НОВУЮ версию
рядом со старой, и делает это хранилище (`src/mcp/checklist.py`), а саму
правку выполняет движок. Версия не становится боевой сама: опубликовать её —
отдельный, названный своим именем вызов.

**Отказ приходит отказом.** Методику, которую движок считать откажется,
хранилище не примет, и вызывающий получает не «готово, но», а отказ словами
движка. Пересказывать эти слова здесь нельзя: правила живут в движке (T103,
T106, T109, T112), и пересказ разошёлся бы с ними при первой же правке.

**Арендатор приходит сверху, из токена.** Как и у инструментов чтения,
аргумента `tenant` здесь нет ни у одного. Право на методику — отдельная
настройка (`MCP_CHECKLIST_TENANTS`), и проверяется оно на входе, до вызова
обработчика: методика одна на всю сеть, и токен партнёра её не открывает.

Оценка здесь не считается ни в каком виде: проверка методики — это запуск
движка подпроцессом, и решает он.
"""

from __future__ import annotations

from typing import Any

from src.domain.models import REPORT_LANGS
from src.domain.permissions import SIDE_HQ, side_of

from . import checklist as store_api
from . import photo_cues as cues_api
from . import route as route_api
from . import scoring as scoring_api
from . import suggestions as proposals_api
from . import tools as reads
from . import uncovered as uncovered_api
from .checklist import Outcome, Store
from .errors import ChecklistError, ToolError
from .lang_fields import cli_options, publishes_texts

#: Виды пунктов, которые можно завести. `off` сюда не входит намеренно: это не
#: вид пункта, а выключенное состояние, и включают-выключают его
#: `remove_checklist_item` и `restore_checklist_item`. Отданный сюда, он дал бы
#: второй способ выключить пункт — тот, которого никто не ищет в журнале.
ITEM_KINDS = ("violation", "info", "aggregate")

#: Поля пункта и зоны, у которых есть перевод на каждый язык отчёта сверх базового
#: (`process_en`, `question_en`, `name_en` …): набор языков — `REPORT_LANGS`.
ITEM_TEXTS = ("process", "question")
ZONE_TEXTS = ("name",)

#: Сколько знаков пояснения к правке кладём в журнал. Пояснение — строка для
#: человека, читающего журнал через год, а не место для выгрузки данных.
MAX_NOTE = 500


def _note(note: str | None) -> str | None:
    if note is None:
        return None
    text = note.strip()
    if not text:
        return None
    if len(text) > MAX_NOTE:
        raise ChecklistError(
            f"Пояснение к правке длиннее {MAX_NOTE} знаков. Журнал читает человек: в нём нужна "
            f"причина правки одной фразой, а не выгрузка",
            refusal="note_too_long",
            params={"max": MAX_NOTE},
        )
    return text


def _kind(kind: str | None) -> str | None:
    if kind is None:
        return None
    value = kind.strip()
    if value not in ITEM_KINDS:
        raise ChecklistError(
            f"Вид пункта «{kind}» неизвестен, ожидается один из: {', '.join(ITEM_KINDS)}. "
            f"Выключить пункт — это remove_checklist_item, а не вид «off»: так выключение "
            f"видно в журнале одной записью, а не двумя разными способами",
            refusal="unknown_item_kind",
            params={"kind": kind, "kinds": ", ".join(ITEM_KINDS)},
        )
    return value


def _accepted(outcome: Outcome) -> dict[str, Any]:
    """Итог правки для агента. Отклонённая правка возвращается отказом, а не полем.

    Поле `accepted: false` в обычном ответе агент однажды перескажет человеку
    как «сделано»: помеченный отказ он так пересказать не может.
    """
    if not outcome.accepted:
        raise ChecklistError(
            f"Правка отклонена, новой версии не появилось. Движок сказал: {outcome.refusal}",
            refusal="edit_refused",
            params={"engine": outcome.refusal},
        )
    return {
        "base_version": outcome.base_version,
        "version": outcome.version,
        "published": False,
        "status": outcome.status,
        "engine": outcome.engine,
    }


def _change(
    store: Store,
    *,
    tenant: str,
    tool: str,
    command: str,
    options: dict[str, Any],
    positional: str | None = None,
    version_name: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    return _accepted(
        store_api.apply_change(
            store,
            tenant=tenant,
            tool=tool,
            command=command,
            options=options,
            positional=positional,
            version_name=version_name,
            note=_note(note),
        )
    )


# --- чтение методики ----------------------------------------------------------


def checklist_versions(*, tenant: str, store: Store) -> dict[str, Any]:
    """Версии методики в хранилище, свежие издания впереди.

    Старые версии не удаляются никогда (D050): по ним посчитаны отчёты, и
    отчёт годичной давности обязан оставаться объяснимым. `current` — та
    версия, по которой движок считает проверки сегодня; правка по умолчанию
    отсчитывается не от неё, а от последней записанной, иначе две правки
    подряд теряли бы друг друга.
    """
    действующая = store_api.current_version(store)
    последняя = store_api.tip_version(store)
    найденные = store_api.versions(store)
    return {
        "tenant": tenant,
        "current": действующая,
        "latest": последняя,
        "count": len(найденные),
        "status": (
            f"{len(найденные)} checklist versions stored; the engine currently scores by "
            f"{действующая}"
            + ("" if последняя == действующая else f", while the newest stored one is {последняя}")
        ),
        "versions": [
            {
                "version": версия.version,
                "name": версия.name,
                "published_on": версия.day,
                "fingerprint": версия.fingerprint,
                "current": версия.current,
            }
            for версия in найденные
        ],
    }


def checklist_items(
    *, tenant: str, store: Store, version: str | None = None, process: str | None = None
) -> dict[str, Any]:
    """Пункты чек-листа одной версии — без критериев, они бывают на страницу.

    Критерии одного пункта отдаёт `checklist_item`. Строки идут как лежат в
    методике, вместе с колонками управляющей компании: движок их не читает, но
    и распоряжаться ими не вправе (T109).
    """
    выбранная = version or store_api.current_version(store)
    строки = store_api.read_items(store, version=выбранная)
    отбор = (process or "").strip().lower()
    if отбор:
        строки = [
            r
            for r in строки
            if отбор in "".join(r.get(f"process_{код}", "") for код in REPORT_LANGS).lower()
        ]
    зоны = store_api.read_items(store, version=выбранная, what="zones")
    return {
        "tenant": tenant,
        "version": выбранная,
        "filters": {"process": process},
        "count": len(строки),
        "status": (
            f"{len(строки)} checklist items in version {выбранная}"
            if строки
            else f"no checklist items match in version {выбранная}"
        ),
        "items": строки,
        "zones": зоны,
    }


def checklist_item(
    *, tenant: str, store: Store, code: str, version: str | None = None
) -> dict[str, Any]:
    """Один пункт вместе с его критериями D1/D2/D3.

    Критерии — единственный источник того, при каких условиях пункт D1, а при
    каких D2 или D3 (`docs/02-domain.md`): выводить класс «на глаз» нельзя ни
    модели, ни человеку.
    """
    выбранная = version or store_api.current_version(store)
    пункт = store_api.read_item(store, code=code, version=выбранная)
    return {
        "tenant": tenant,
        "version": выбранная,
        "status": f"checklist item {пункт['id']} found in version {выбранная}",
        "item": пункт,
    }


# --- правка пунктов -----------------------------------------------------------


@publishes_texts(*ITEM_TEXTS)
def add_checklist_item(
    *,
    tenant: str,
    store: Store,
    process: str,
    question_ru: str,
    levels: str,
    code: str | None = None,
    zones: str | None = None,
    days: int | None = None,
    criteria: str | None = None,
    kind: str | None = None,
    letter_role: str | None = None,
    version_name: str | None = None,
    note: str | None = None,
    **texts: str | None,
) -> dict[str, Any]:
    """Завести пункт чек-листа в новой версии методики.

    Критерии стоит передавать сразу: без них движок методику не примет вовсе —
    пункт без критериев означает, что класс нарушения по фотографии будет
    угадан, а не выведен из правил управляющей компании.
    """
    if code is not None:
        store_api.check_code(code)
    return _change(
        store,
        tenant=tenant,
        tool="add_checklist_item",
        command="add",
        options={
            "id": code,
            "process": process,
            "question-ru": question_ru,
            **cli_options(texts, *ITEM_TEXTS),
            "levels": levels,
            "zones": zones,
            "days": days,
            "criteria": criteria,
            "kind": _kind(kind),
            "letter-role": letter_role,
        },
        version_name=version_name,
        note=note,
    )


@publishes_texts(*ITEM_TEXTS)
def edit_checklist_item(
    *,
    tenant: str,
    store: Store,
    code: str,
    process: str | None = None,
    question_ru: str | None = None,
    levels: str | None = None,
    zones: str | None = None,
    days: int | None = None,
    criteria: str | None = None,
    letter_role: str | None = None,
    version_name: str | None = None,
    note: str | None = None,
    **texts: str | None,
) -> dict[str, Any]:
    """Поправить пункт в новой версии методики. Меняются только названные поля.

    Вида пункта здесь нет намеренно: включение и выключение — это
    `restore_checklist_item` и `remove_checklist_item`, и в журнале они видны
    своим именем, а не как правка поля.
    """
    return _change(
        store,
        tenant=tenant,
        tool="edit_checklist_item",
        command="edit",
        positional=code,
        options={
            "process": process,
            "question-ru": question_ru,
            **cli_options(texts, *ITEM_TEXTS),
            "levels": levels,
            "zones": zones,
            "days": days,
            "criteria": criteria,
            "letter-role": letter_role,
        },
        version_name=version_name,
        note=note,
    )


def remove_checklist_item(
    *,
    tenant: str,
    store: Store,
    code: str,
    hard: bool | None = None,
    version_name: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Выключить пункт в новой версии методики.

    Выключенный пункт остаётся в файле и не предлагается при проверке — так
    видно, что его убрали, и вернуть его можно одной командой. `hard` удаляет
    строку совсем: следа правки при этом не остаётся, и восстанавливать пункт
    придётся из прежней версии.
    """
    return _change(
        store,
        tenant=tenant,
        tool="remove_checklist_item",
        command="remove",
        positional=code,
        options={"hard": hard},
        version_name=version_name,
        note=note,
    )


def restore_checklist_item(
    *,
    tenant: str,
    store: Store,
    code: str,
    version_name: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Включить обратно выключенный пункт — в новой версии методики."""
    return _change(
        store,
        tenant=tenant,
        tool="restore_checklist_item",
        command="restore",
        positional=code,
        options={},
        version_name=version_name,
        note=note,
    )


# --- правка зон ---------------------------------------------------------------


@publishes_texts(*ZONE_TEXTS)
def add_zone(
    *,
    tenant: str,
    store: Store,
    code: str,
    name_ru: str,
    share: float | None = None,
    equal_shares: bool | None = None,
    version_name: str | None = None,
    note: str | None = None,
    **texts: str | None,
) -> dict[str, Any]:
    """Завести физическую зону в новой версии методики.

    Что делать с долями, придётся сказать явно: доли задают вес зоны в оценке,
    складываются в 100% и остаются решением управляющей компании (T112).
    `equal_shares` уравнивает доли всех зон; `share` задаёт вес новой и
    остальных не трогает — после него сумма перестаёт сходиться, и такую
    методику движок считать откажется, то есть версия принята не будет.
    Неравные доли заводятся правкой `zones.csv` рядом с человеком.
    """
    store_api.check_code(code)
    return _change(
        store,
        tenant=tenant,
        tool="add_zone",
        command="zone-add",
        options={
            "code": code,
            "name-ru": name_ru,
            **cli_options(texts, *ZONE_TEXTS),
            "share": share,
            "equal-shares": equal_shares,
        },
        version_name=version_name,
        note=note,
    )


def remove_zone(
    *,
    tenant: str,
    store: Store,
    code: str,
    keep_shares: bool | None = None,
    equal_shares: bool | None = None,
    version_name: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Убрать физическую зону в новой версии методики.

    Убранная зона освобождает свою долю, и раздать её за управляющую компанию
    движок не вправе: `equal_shares` уравнивает доли оставшихся, `keep_shares`
    оставляет их как есть — после чего сумма не сходится и версия принята не
    будет. Зона убирается и из списков зон у пунктов чек-листа.
    """
    return _change(
        store,
        tenant=tenant,
        tool="remove_zone",
        command="zone-remove",
        positional=code,
        options={"keep-shares": keep_shares, "equal-shares": equal_shares},
        version_name=version_name,
        note=note,
    )


def _shares(shares: object) -> str:
    """Набор долей → строка «код=доля,код=доля» для движка. Негодное — отказ здесь.

    Коды проверяются до движка по той же причине, что и у остальных правок:
    код с запятой или равенством внутри разобрался бы движком как ВТОРАЯ пара
    «код=доля», то есть опечатка в одном коде молча задала бы долю другой зоне.
    Сама арифметика долей не проверяется ни здесь, ни где-либо ещё в продукте:
    сумма, допуск и отказ живут в движке (T103, T112), и вторая их копия
    разошлась бы с первой при первой же правке.
    """
    if not isinstance(shares, dict) or not shares:
        raise ChecklistError(
            "Не названо ни одной доли: ожидается набор «код зоны → доля в процентах», "
            'например {"hot_kitchen": 20, "facade": 5}. Доли задаются набором, а не по '
            "одной: они складываются в 100%, и одна доля в отрыве от остальных даёт "
            "методику, которую движок считать откажется",
            refusal="no_shares",
        )
    пары = []
    for код, значение in shares.items():
        проверенный = store_api.check_code(str(код))
        try:
            доля = float(значение)
        except (TypeError, ValueError):
            raise ChecklistError(
                f"Доля зоны {проверенный} должна быть числом процентов, а пришло «{значение}»",
                refusal="share_not_number",
                params={"zone": проверенный, "value": значение},
            ) from None
        пары.append(f"{проверенный}={доля:g}")
    return ",".join(пары)


def set_zone_shares(
    *,
    tenant: str,
    store: Store,
    shares: dict[str, float],
    version_name: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Задать доли существующих зон. Названные меняются, остальные не трогаются.

    Доля — вес зоны в оценке, то есть цена ответа, а не оформление. Поэтому
    набором за один вызов: доли складываются в 100%, версию с несошедшейся
    суммой хранилище не примет (T103), и правка по одной доле до расчёта не
    дошла бы вовсе. Раздать освободившееся за управляющую компанию движок не
    вправе (T112) — расклад называет она сама.
    """
    return _change(
        store,
        tenant=tenant,
        tool="set_zone_shares",
        command="zone-share",
        options={"shares": _shares(shares)},
        version_name=version_name,
        note=note,
    )


@publishes_texts(*ZONE_TEXTS)
def rename_zone(
    *,
    tenant: str,
    store: Store,
    code: str,
    name_ru: str | None = None,
    version_name: str | None = None,
    note: str | None = None,
    **texts: str | None,
) -> dict[str, Any]:
    """Переименовать зону. Меняются имена, код зоны не меняется никогда.

    Кодом зона связана с колонкой `zones` у пунктов чек-листа, с записанными
    проверками и с картой слов; формулировки переводятся и правятся, коды нет.
    Названо одно имя — второе остаётся прежним; не названо ни одного — отказ,
    а не молчаливое «готово».
    """
    return _change(
        store,
        tenant=tenant,
        tool="rename_zone",
        command="zone-rename",
        positional=code,
        options={"name-ru": name_ru, **cli_options(texts, *ZONE_TEXTS)},
        version_name=version_name,
        note=note,
    )


# --- ставки вычетов и начальный процент (T348) --------------------------------


def scoring(*, tenant: str, store: Store, version: str | None = None) -> dict[str, Any]:
    """Ставки этой версии — как они лежат в файле, без единого пересчёта."""
    del tenant  # право на методику проверено на входе, по коду арендатора
    return scoring_api.read(store, version=version)


def set_scoring(
    *,
    tenant: str,
    store: Store,
    start_pct: float | None = None,
    d1: float | None = None,
    d2: float | None = None,
    repeat_multiplier: float | None = None,
    version_name: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Задать ставки вычетов и начальный процент новой версией методики.

    Ставка — цена нарушения: та же природа, что у доли зоны, только считается
    не по зонам, а по классам. Не названное не трогается, и это здесь важнее
    обычного — в `scoring.json` рядом живут пороги букв и режим D3, которых
    эта дверь не касается вовсе.

    Пороги букв правятся пока только файлом: они заданы списком правил с
    порядком проверки, и форма «поле на порог» соврала бы про их устройство.
    """
    if all(значение is None for значение in (start_pct, d1, d2, repeat_multiplier)):
        raise ChecklistError(
            "Не названо ни одной ставки: скажите начальный процент, D1, D2 или "
            "множитель повтора. Пустая правка завела бы версию, ничем не "
            "отличающуюся от предыдущей",
            refusal="no_rates",
        )
    return _change(
        store,
        tenant=tenant,
        tool="set_scoring",
        command="scoring-set",
        options={
            "start": start_pct,
            "d1": d1,
            "d2": d2,
            "repeat": repeat_multiplier,
        },
        version_name=version_name,
        note=note,
    )


# --- порядок обхода точки (T317) ----------------------------------------------


def route(*, tenant: str, store: Store, version: str | None = None) -> dict[str, Any]:
    """Порядок, в котором аудитор идёт по пиццерии, — как его получит он сам.

    Зоны, которых маршрут не называет, идут следом за названными: показать
    вместо этого содержимое файла значило бы пересказать человеку порядок,
    которого на точке не будет.
    """
    del tenant  # право на методику проверено на входе, по коду арендатора
    return route_api.read(store, version=version)


def set_route(
    *,
    tenant: str,
    store: Store,
    zones: list[str] | None = None,
    items: list[str] | None = None,
    version_name: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Задать порядок обхода точки в новой версии методики.

    Коды сверяются со справочниками той же версии здесь, а не движком: движок
    `route.csv` не читает вовсе, и версия с опечаткой в коде была бы принята, —
    а встал бы на ней обход уже на точке, в руках у аудитора.
    """
    return _accepted(
        route_api.set_route(
            store,
            tenant=tenant,
            zones=zones,
            items=items,
            version_name=version_name,
            note=_note(note),
        )
    )


# --- публикация ---------------------------------------------------------------


def publish_checklist_version(*, tenant: str, store: Store, version: str) -> dict[str, Any]:
    """Сделать версию той, по которой движок считает проверки.

    Уже посчитанные проверки не пересчитываются и остаются на своей версии
    (D033): отчёт, отправленный партнёру, задним числом не меняется. Откат —
    это публикация прежней версии; удалять версии нельзя вовсе (D050).
    """
    итог = store_api.publish(store, tenant=tenant, version=version)
    return {"tenant": tenant, **итог}


# --- карта слов (T144) --------------------------------------------------------


def photo_cues(*, tenant: str, store: Store, version: str | None = None) -> dict[str, Any]:
    """Карта слов версии методики: разделы и строки «фраза → коды пунктов».

    Читается как её видит продукт: раздел порогов классов подсказками не
    считается, потому что разборщик быстрого пути его пропускает.
    """
    del tenant  # право на методику проверено на входе, по коду арендатора
    return cues_api.read(store, version=version)


def photo_cue_suggestions(
    *,
    tenant: str,
    store: Store,
    date_from: str | None = None,
    date_to: str | None = None,
    min_confidence: float | None = None,
    limit: int | None = None,
    version: str | None = None,
) -> dict[str, Any]:
    """Где модель систематически промахивается и что предложить дописать в карту слов.

    Собирается из уже записанного: рядом с каждой находкой лежит то, что
    модель предлагала до неё (T164, T181), и разница между двумя тройками —
    это и есть промах. Боевой список слов при этом НЕ пополняется: правит его
    управляющая компания, и решение D077 запрещает автоматическое пополнение
    именно потому, что по этому списку быстрый путь записывает пункт без
    подтверждения аудитора (D064).

    Карта слов читается из версии методики — той, что действует, либо
    названной, — потому что предложение обязано ссылаться на строку, которая в
    этой версии есть: строка из другой версии правится не той фразой.
    """
    since, until = reads.parse_window(date_from, date_to)
    имя_версии, разобранные = cues_api.rows_of(store, version=version)
    строки = tuple(
        proposals_api.CueRow(
            section=row.section,
            phrase=row.cells[0],
            cells=cues_api.editable_cells(row),
        )
        for row in разобранные
    )
    найденное = reads.read_findings_over_period(tenant=tenant, date_from=since, date_to=until)
    return {
        "period": {"from": date_from, "to": date_to},
        **proposals_api.build(
            найденное.rows,
            cues=строки,
            version=имя_версии,
            inspections=найденное.inspections,
            units=найденное.units,
            min_confidence=min_confidence,
            limit=proposals_api.DEFAULT_MISSES if limit is None else limit,
            truncated=найденное.truncated,
        ),
    }


def uncovered_phrases(
    *,
    tenant: str,
    store: Store,
    limit: int | None = None,
) -> dict[str, Any]:
    """Слова, которые звучат на точке и до сих пор не дают записи, — по частоте.

    Обратная сторона `photo_cue_suggestions`. Тот собран из УЖЕ СДЕЛАННЫХ
    записей и потому молчит там, где сигнал нужнее всего: где записи не
    случилось вовсе. Накопитель копит ровно эти случаи (T268), и здесь они
    складываются в список кандидатов «слово → зона, встретилось N раз».

    Карта кадров этим вызовом НЕ правится: пополнение остаётся ручным
    (решение D077), потому что по этой карте быстрый путь записывает находку
    без подтверждения аудитора. Готового вызова `add_photo_cue` в ответе тоже
    нет — раздел карты и формулировка строки из сказанного не выводятся.

    Ни арендатор, ни хранилище версий сюда не нужны, и это не упущение.
    Накопитель — состояние проверки на машине бота, а не история проверок в
    базе и не файл методики: разделения по арендаторам в нём нет вовсе.
    Поэтому вызов объявлен инструментом МЕТОДИКИ (`KIND_CHECKLIST`): право на
    него — отдельная настройка `MCP_CHECKLIST_TENANTS`, то есть сырые слова
    аудиторов не открываются партнёрскому токену заодно с историей его
    пиццерий.
    """
    del store  # накопитель лежит в состоянии проверки, а не в хранилище версий
    # Накопитель общий на все пространства: партнёру его отдавать нельзя, чьим бы
    # токеном ни открыли методику (список `.env` или роль, D460). Это второй
    # замок поверх матрицы (`phrases.raw`): токен без роли матрицу не проходит.
    if side_of(tenant) != SIDE_HQ:
        raise ToolError(
            "Слова аудиторов из накопителя общие для всех пространств и доступны только УК. "
            "Слова вашего пространства показывает learned_phrases"
        )
    return uncovered_api.read_all(
        limit=uncovered_api.DEFAULT_CANDIDATES if limit is None else limit
    )


def add_photo_cue(
    *,
    tenant: str,
    store: Store,
    section: str,
    phrase: str,
    codes: list[str],
    version_name: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Завести строку карты слов в новой версии методики.

    По этой карте быстрый путь записывает находку БЕЗ подтверждения аудитора
    (T113), поэтому коды сверяются с чек-листом той же версии: подсказка на
    несуществующий пункт вывела бы модели код, которого в методике нет.
    """
    return _accepted(
        cues_api.add(
            store,
            tenant=tenant,
            section=section,
            phrase=phrase,
            codes=codes,
            version_name=version_name,
            note=_note(note),
        )
    )


def edit_photo_cue(
    *,
    tenant: str,
    store: Store,
    phrase: str,
    codes: list[str] | None = None,
    new_phrase: str | None = None,
    version_name: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Поправить строку карты слов: её коды, её фразу или и то и другое.

    Строка называется своей фразой целиком и дословно. Похожая не подставляется:
    правка не той строки меняет то, что записывается без подтверждения аудитора.
    """
    return _accepted(
        cues_api.edit(
            store,
            tenant=tenant,
            phrase=phrase,
            codes=codes,
            new_phrase=new_phrase,
            version_name=version_name,
            note=_note(note),
        )
    )


def set_photo_cue_zone(
    *,
    tenant: str,
    store: Store,
    phrase: str,
    zone: str,
    version_name: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Поставить строке карты слов зону объекта — своим вызовом, а не правкой кодов.

    Форму выбрало решение D125: заполнение зон предстоит массовое, и смешанное
    с правкой кодов оно стирает границу между «поправил код» и «переназначил
    зону» — в журнале хранилища эти два действия перестали бы различаться.
    `edit_photo_cue` колонку зоны по-прежнему бережёт и показывает отдельным
    полем ответа.

    Зона сверяется со справочником зон ТОЙ ЖЕ версии: незнакомый код бот
    отбрасывает записью в лог, то есть молча для аудитора.
    """
    return _accepted(
        cues_api.set_zone(
            store,
            tenant=tenant,
            phrase=phrase,
            zone=zone,
            version_name=version_name,
            note=_note(note),
        )
    )


def remove_photo_cue(
    *,
    tenant: str,
    store: Store,
    phrase: str,
    version_name: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Снять строку карты слов в новой версии методики.

    Прежние версии не удаляются никогда (D050), поэтому вернуть строку — это
    публикация прежней версии, а не поиск копии файла.
    """
    return _accepted(
        cues_api.remove(
            store,
            tenant=tenant,
            phrase=phrase,
            version_name=version_name,
            note=_note(note),
        )
    )


def configure_checklist(
    *,
    tenant: str,
    store: Store,
    patch: dict[str, Any],
    expected_version: str | None = None,
    version_name: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Edit item fields, complete scoring rules and technical checkpoints in one edition."""
    from .checklist_config import configure

    return _accepted(
        configure(
            store,
            tenant=tenant,
            patch=patch,
            expected_version=expected_version,
            version_name=version_name,
            note=_note(note),
        )
    )
