"""Раздел «Методика»: правка состава чек-листа той же дверью, что MCP и CLI.

**Своих правил версионирования здесь нет ни одного.** Снимок версии, правка
копии, сверка движком, отпечаток, запрет пустой правки, журнал и публикация
отдельным шагом живут в хранилище методики (`src/mcp/checklist.py`) и вызываются
отсюда как есть (D049, D050). Вторая копия этого хода разошлась бы с первой на
первой же правке — и разошлась бы молча: экран показывал бы версию, которой
движок не видел.

**Почему дверь лежит в пакете `src.mcp`.** Хранилище версий появилось вместе с
первым потребителем — разговором с агентом — и осталось там же, хотя склад
версий методики не принадлежит ни одной поверхности. Этот модуль — ЕДИНСТВЕННОЕ
место блока `web`, которому разрешено знать про `src.mcp`; всё остальное ходит
сюда, и держит это `tests/test_web_bounds.py`, а не договорённость. Честная
починка — переселить хранилище ярусом ниже обоих потребителей; она не в объёме
этой задачи и названа в отчёте блока.

**Хранилище одно на продукт.** Каталог версий и боевой каталог методики берутся
из тех же переменных, что у MCP (`MCP_CHECKLIST_STORE`, `AUDIT_DATA_DIR`).
Своя переменная веба завела бы второе хранилище, и правка из админки уехала бы
мимо той методики, по которой считает движок.

**Кто правит — записывается в журнал.** Журнал хранилища ведёт поле `note`, и
админка кладёт туда поверхность и логин вошедшего: через год по журналу должно
быть видно, пришла правка из разговора с агентом или человеком с экрана.
"""

from __future__ import annotations

import json
import logging
import os
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.domain.permissions import role_may
from src.domain.technical import FILE_NAME, TechnicalRefused, manifest
from src.mcp import checklist_tools as door
from src.mcp import checklists as lists_door
from src.mcp.checklist import (
    Store,
    apply_edit,
    current_version,
    technical_checks,
    technical_options,
    tip_version,
)
from src.mcp.checklist_layout import (
    ACTIVE,
    DEFAULT_SPACE,
    DRAFT,
    RETIRED,
    locate,
    may_write,
    read_spaces,
    space_of,
)
from src.mcp.config import DATA_DIR_VAR, MCP_CHECKLIST_STORE_VAR
from src.mcp.errors import ChecklistError, McpError

from .errors import MethodologyRefused
from .texts import t

logger = logging.getLogger(__name__)

#: Имена переменных окружения — для текста на странице. Пересказывать их
#: строкой в шаблоне нельзя: переименуют в `mcp`, а здесь останется старое имя,
#: и человек пойдёт заводить несуществующую переменную.
STORE_VAR = MCP_CHECKLIST_STORE_VAR
DATA_VAR = DATA_DIR_VAR

#: Виды пунктов, которые можно завести. Список берётся у двери, а не заводится
#: здесь: свой разошёлся бы с тем, что примет движок.
ITEM_KINDS = door.ITEM_KINDS

#: Предел пояснения к правке — тоже у двери: журнал один, и правило длины у
#: него одно.
MAX_NOTE = door.MAX_NOTE


@dataclass(frozen=True)
class StoreState:
    """Хранилище версий методики — или внятная причина, почему его нет."""

    store: Store | None
    #: Имена незаданных переменных. Пусто и `store is None` не бывает вместе:
    #: либо хранилище есть, либо сказано, чего не хватает.
    missing: tuple[str, ...] = ()

    @property
    def ready(self) -> bool:
        return self.store is not None


@dataclass(frozen=True)
class Composition:
    """Состав одной версии методики — как он лежит в файлах, без арифметики."""

    version: str
    #: Версия, по которой движок считает проверки сегодня.
    current: str
    #: Самая свежая записанная версия. Правка отсчитывается от неё.
    latest: str
    items: tuple[Mapping[str, str], ...]
    zones: tuple[Mapping[str, str], ...]
    versions: tuple[Mapping[str, Any], ...]
    #: Ставки вычетов этой версии: начальный процент, цена классов, множитель
    #: повтора. Читаются из файла версии — своей арифметики у экрана нет.
    rates: Mapping[str, Any]

    @property
    def is_latest(self) -> bool:
        return self.version == self.latest

    @property
    def unpublished(self) -> bool:
        """Есть ли записанная, но не опубликованная версия."""
        return self.latest != self.current

    @property
    def pending_changes(self) -> bool:
        """Отличается ли записанная версия от действующей ПО СОДЕРЖАНИЮ.

        Версия названа отпечатком содержимого, поэтому равные отпечатки — те же
        файлы методики под другим именем или датой: публиковать там нечего, и
        показывать «есть неопубликованные правки» значило бы тревожить зря.
        Отпечаток не нашёлся — считаем, что отличается: лишняя метка лучше
        спрятанной правки.
        """
        if not self.unpublished:
            return False
        отпечатки = {str(v.get("version")): v.get("fingerprint") for v in self.versions}
        было, стало = отпечатки.get(self.current), отпечатки.get(self.latest)
        return not (было and стало and было == стало)


@dataclass(frozen=True)
class Edit:
    """Чем кончилась принятая правка. Отклонённая приходит отказом, а не полем."""

    base_version: str
    version: str
    status: str


def _abs(raw: str) -> Path:
    return Path(os.path.abspath(os.path.expanduser(raw)))


def load_store(env: Mapping[str, str] | None = None) -> StoreState:
    """Хранилище версий методики из окружения. Не настроено — сказать, чего нет.

    Отказа на сборке приложения здесь нет намеренно: админка поднимается и
    показывает историю проверок и без правки методики. А вот молча показать
    пустой состав нельзя — это выглядело бы как «чек-лист пуст», поэтому
    незаданная настройка называется на экране поимённо.
    """
    src = os.environ if env is None else env
    root = (src.get(STORE_VAR) or "").strip()
    live = (src.get(DATA_VAR) or "").strip()
    missing = tuple(name for name, value in ((STORE_VAR, root), (DATA_VAR, live)) if not value)
    if missing:
        return StoreState(store=None, missing=missing)
    return StoreState(store=Store(root=_abs(root), live=_abs(live)))


#: Ключи текстов отказов двери: `refusal.<код отказа>` (`src/mcp/errors.py`).
REFUSAL_PREFIX = "refusal."


def _refusal(exc: McpError) -> MethodologyRefused:
    """Отказ двери — отказом блока, с кодом и параметрами двери.

    Пересказ потерял бы то единственное, ради чего отказ и печатается: движок
    называет, ЧТО именно он не принял, и человеку с экрана нужно это, а не
    «правка отклонена». Поэтому параметры отказа (код пункта, слова движка)
    едут на экран как есть, а фраза вокруг них берётся по коду на языке
    интерфейса (#475). Отказ без кода остаётся русской строкой двери.
    """
    key = None if exc.refusal is None else REFUSAL_PREFIX + exc.refusal
    return MethodologyRefused(str(exc), key=key, params=exc.params)


def refusal_text(exc: MethodologyRefused, lang: str) -> str:
    """Отказ словами на языке интерфейса — то, что видит человек на экране.

    Отказ с ключом берёт текст из каталога; без ключа — как есть (отказ,
    которому код ещё не заведён, по-русски, но не потерян).
    """
    if exc.key is None:
        return str(exc)
    return t(exc.key, lang, **exc.params)


def load_composition(store: Store, *, tenant: str, version: str | None = None) -> Composition:
    """Состав версии: пункты, зоны и список версий. Ни одной своей цифры.

    **Без явной версии показывается самая свежая записанная, а не действующая.**
    Экран правки обязан показывать то, от чего отсчитывается следующая правка:
    дверь стакает правки на последнюю записанную версию, и человек, правящий
    опубликованную, получал бы не тот состав, который увидит после сохранения.
    Чем действующая отличается от последней — говорит шапка страницы.
    """
    try:
        versions = door.checklist_versions(tenant=tenant, store=store)
        показанная = version or str(versions["latest"])
        listing = door.checklist_items(tenant=tenant, store=store, version=показанная)
        ставки = door.scoring(tenant=tenant, store=store, version=показанная)
    except McpError as отказ:
        raise _refusal(отказ) from None
    return Composition(
        version=str(listing["version"]),
        current=str(versions["current"]),
        latest=str(versions["latest"]),
        items=tuple(listing["items"]),
        zones=tuple(listing["zones"]),
        versions=tuple(versions["versions"]),
        rates=ставки,
    )


def full_items(store: Store, *, tenant: str, version: str) -> tuple[dict[str, str], ...]:
    """Пункты версии ВМЕСТЕ с критериями — для разницы перед публикацией.

    Состав (`load_composition`) критериев не несёт: они лежат отдельным файлом.
    Разница без них назвала бы правку критериев «изменений нет» — поэтому
    здесь каждый пункт читается целиком. Дорого на каждом открытии экрана,
    поэтому зовётся только по запросу разницы.
    """
    try:
        listing = door.checklist_items(tenant=tenant, store=store, version=version)
        return tuple(
            dict(
                door.checklist_item(
                    tenant=tenant, store=store, code=str(item.get("id", "")), version=version
                )["item"]
            )
            for item in listing["items"]
        )
    except McpError as отказ:
        raise _refusal(отказ) from None


def zones_of_version(store: Store, *, tenant: str, version: str) -> tuple[Mapping[str, str], ...]:
    """Зоны и доли версии — как лежат в файле."""
    try:
        return tuple(door.checklist_items(tenant=tenant, store=store, version=version)["zones"])
    except McpError as отказ:
        raise _refusal(отказ) from None


def needs_set_name(composition: Composition) -> bool:
    """Нужно ли спросить у человека имя набора перед правкой.

    Идентификатор версии составной: имя набора, дата издания и отпечаток данных
    (D050). У методики, которую никто не издавал, имени нет — она живёт под
    одним отпечатком, — и хранилище отказывает первой же правке: дата без имени
    не идентификатор. Имя спрашивается ровно один раз, дальше оно подхватывается
    из предыдущей версии.

    Найдено живым смоуком: без этого поля конструктор отказывал на первой же
    правке боевой методики, а человеку с экрана предлагалось назвать аргумент
    инструмента MCP, которого у него нет.
    """
    for версия in composition.versions:
        if версия.get("version") == composition.latest:
            return not версия.get("name")
    return False


def latest_version(store: Store) -> str:
    """Самая свежая ЗАПИСАННАЯ версия — та, от которой отсчитывается правка."""
    try:
        return tip_version(store)
    except McpError as отказ:
        raise _refusal(отказ) from None


def published_version(store: Store) -> str:
    """Версия, по которой движок считает проверки сегодня."""
    try:
        return current_version(store)
    except McpError as отказ:
        raise _refusal(отказ) from None


def load_item(
    store: Store, *, tenant: str, code: str, version: str | None = None
) -> dict[str, Any]:
    """Пункт вместе с критериями. Неизвестный код — отказ двери, слово в слово.

    Пустой выдачи и 404 здесь нет намеренно: дверь различает «такого пункта
    нет» и «код написан не по правилам», и человеку с экрана нужна именно эта
    разница, а не одинаковая пустая страница.

    Версия по умолчанию — свежая записанная, а не действующая, по той же
    причине, что и у состава: правка стакается на свежую.
    """
    try:
        return door.checklist_item(
            tenant=tenant, store=store, code=code, version=version or tip_version(store)
        )
    except McpError as отказ:
        raise _refusal(отказ) from None


def _maybe(value: str | None) -> str | None:
    """Пустое поле формы — «не трогать», а не «стереть».

    Форма присылает все поля, включая нетронутые, пустой строкой. Отданная
    двери как есть, она означала бы «поставить пусто» — то есть правка одной
    формулировки стирала бы остальные.
    """
    if value is None:
        return None
    text = value.strip()
    return text or None


def _days(value: str | None) -> int | None:
    """Срок устранения числом. Не число — отказ, а не тихий ноль.

    Нулевой срок печатается партнёру как «устранить немедленно»
    (`docs/10-checklist-configuration.md`), поэтому подставить его вместо
    непонятного ввода значило бы решить за управляющую компанию, каким будет
    предписание.
    """
    text = _maybe(value)
    if text is None:
        return None
    try:
        return int(text)
    except ValueError:
        raise MethodologyRefused(
            f"Срок устранения «{text}» не число. Пустой срок и срок 0 — разные вещи: "
            f"нулевой печатается партнёру как «устранить немедленно»",
            key="refusal.web.term_not_number",
            params={"value": text},
        ) from None


def _signed(author: str, note: str | None) -> str:
    """Пояснение к правке с подписью поверхности и вошедшего.

    Журнал один на все двери, и через год по нему обязано быть видно, пришла
    правка из разговора с агентом или с экрана админки — и от кого именно.
    """
    сказанное = _maybe(note)
    подпись = f"web:{author}"
    return f"{подпись} — {сказанное}" if сказанное else подпись


def _edit(outcome: Mapping[str, Any]) -> Edit:
    return Edit(
        base_version=str(outcome["base_version"]),
        version=str(outcome["version"]),
        status=str(outcome["status"]),
    )


def add_item(
    store: Store,
    *,
    tenant: str,
    author: str,
    process: str,
    question_ru: str,
    levels: str,
    code: str | None = None,
    process_en: str | None = None,
    question_en: str | None = None,
    zones: str | None = None,
    days: str | None = None,
    criteria: str | None = None,
    kind: str | None = None,
    note: str | None = None,
    version_name: str | None = None,
    localized: Mapping[str, str] | None = None,
) -> Edit:
    """Завести пункт — новой версией методики, а не правкой действующей."""
    try:
        return _edit(
            door.add_checklist_item(
                tenant=tenant,
                store=store,
                process=process,
                question_ru=question_ru,
                levels=levels,
                code=_maybe(code),
                process_en=_maybe(process_en),
                question_en=_maybe(question_en),
                zones=_maybe(zones),
                days=_days(days),
                criteria=_maybe(criteria),
                kind=_maybe(kind),
                note=_signed(author, note),
                version_name=_maybe(version_name),
                **dict(localized or {}),
            )
        )
    except McpError as отказ:
        raise _refusal(отказ) from None


def edit_item(
    store: Store,
    *,
    tenant: str,
    author: str,
    code: str,
    process: str | None = None,
    process_en: str | None = None,
    question_ru: str | None = None,
    question_en: str | None = None,
    levels: str | None = None,
    zones: str | None = None,
    days: str | None = None,
    criteria: str | None = None,
    note: str | None = None,
    version_name: str | None = None,
    localized: Mapping[str, str] | None = None,
) -> Edit:
    """Поправить пункт — новой версией. Меняются только заполненные поля."""
    try:
        return _edit(
            door.edit_checklist_item(
                tenant=tenant,
                store=store,
                code=code,
                process=_maybe(process),
                process_en=_maybe(process_en),
                question_ru=_maybe(question_ru),
                question_en=_maybe(question_en),
                levels=_maybe(levels),
                zones=_maybe(zones),
                days=_days(days),
                criteria=_maybe(criteria),
                note=_signed(author, note),
                version_name=_maybe(version_name),
                **dict(localized or {}),
            )
        )
    except McpError as отказ:
        raise _refusal(отказ) from None


def disable_item(
    store: Store,
    *,
    tenant: str,
    author: str,
    code: str,
    note: str | None = None,
    version_name: str | None = None,
) -> Edit:
    """Выключить пункт. Строка остаётся в методике — так видно, что его убрали.

    Удаления строки совсем (`hard`) на экране нет намеренно: следа правки при
    нём не остаётся, а обратимость — единственное, чем правка состава дешевле
    правки движка.
    """
    try:
        return _edit(
            door.remove_checklist_item(
                tenant=tenant,
                store=store,
                code=code,
                note=_signed(author, note),
                version_name=_maybe(version_name),
            )
        )
    except McpError as отказ:
        raise _refusal(отказ) from None


def restore_item(
    store: Store,
    *,
    tenant: str,
    author: str,
    code: str,
    note: str | None = None,
    version_name: str | None = None,
) -> Edit:
    """Включить выключенный пункт обратно — тоже новой версией."""
    try:
        return _edit(
            door.restore_checklist_item(
                tenant=tenant,
                store=store,
                code=code,
                note=_signed(author, note),
                version_name=_maybe(version_name),
            )
        )
    except McpError as отказ:
        raise _refusal(отказ) from None


# --- зоны: состав и доли (T348) ------------------------------------------------
#
# Своих правил здесь нет: всё идёт дверями MCP (T313), теми же, что у пунктов.
# Экран добавляет ровно одно — разбор того, что человек напечатал в форме.


def _share(value: str | None, *, zone: str) -> float:
    """Доля зоны числом. Не число — отказ, а не подставленный ноль.

    Доля — вес зоны в оценке, то есть цена ответа. Ноль вместо непонятного
    ввода сделал бы зону бесплатной, и проверка посчиталась бы по не той цене
    молча. Запятая принимается наравне с точкой: человек печатает «33,3».
    """
    text = _maybe(value)
    if text is None:
        raise MethodologyRefused(
            f"Доля зоны «{zone}» не заполнена. Доли задаются набором сразу "
            f"и обязаны сойтись к 100%",
            key="refusal.web.share_empty",
            params={"zone": zone},
        )
    try:
        return float(text.replace(",", "."))
    except ValueError:
        raise MethodologyRefused(
            f"Доля зоны «{zone}» — «{text}», а это не число. Доля задаёт вес зоны "
            f"в оценке, поэтому подставить вместо непонятного ввода ноль нельзя",
            key="refusal.web.share_not_number",
            params={"zone": zone, "value": text},
        ) from None


def add_zone(
    store: Store,
    *,
    tenant: str,
    author: str,
    code: str,
    name_ru: str,
    name_en: str | None = None,
    share: str | None = None,
    equal_shares: bool = False,
    note: str | None = None,
    version_name: str | None = None,
    localized: Mapping[str, str] | None = None,
) -> Edit:
    """Завести зону — новой версией методики.

    Что делать с долями, форма обязана сказать явно: либо уравнять доли всех
    зон, либо назвать долю новой. Иначе сумма перестанет сходиться к 100%, и
    версию не примет уже движок — на экран это вернётся отказом, а не тишиной.
    """
    try:
        return _edit(
            door.add_zone(
                tenant=tenant,
                store=store,
                code=code,
                name_ru=name_ru,
                name_en=_maybe(name_en),
                share=_share(share, zone=code) if _maybe(share) is not None else None,
                equal_shares=equal_shares or None,
                note=_signed(author, note),
                version_name=_maybe(version_name),
                **dict(localized or {}),
            )
        )
    except McpError as отказ:
        raise _refusal(отказ) from None


def rename_zone(
    store: Store,
    *,
    tenant: str,
    author: str,
    code: str,
    name_ru: str | None = None,
    name_en: str | None = None,
    note: str | None = None,
    version_name: str | None = None,
    localized: Mapping[str, str] | None = None,
) -> Edit:
    """Переименовать зону. Код зоны не меняется никогда — им она связана с пунктами."""
    try:
        return _edit(
            door.rename_zone(
                tenant=tenant,
                store=store,
                code=code,
                name_ru=_maybe(name_ru),
                name_en=_maybe(name_en),
                note=_signed(author, note),
                version_name=_maybe(version_name),
                **dict(localized or {}),
            )
        )
    except McpError as отказ:
        raise _refusal(отказ) from None


def set_zone_shares(
    store: Store,
    *,
    tenant: str,
    author: str,
    shares: Mapping[str, str | None],
    note: str | None = None,
    version_name: str | None = None,
) -> Edit:
    """Задать доли зон набором сразу.

    Набором, а не по одной: доли складываются в 100%, и правка одной доли до
    расчёта не дошла бы вовсе — версию с несошедшейся суммой хранилище не
    примет. Поэтому форма отдаёт все доли разом, а отказ приходит один.
    """
    разобранные = {код: _share(значение, zone=код) for код, значение in shares.items()}
    try:
        return _edit(
            door.set_zone_shares(
                tenant=tenant,
                store=store,
                shares=разобранные,
                note=_signed(author, note),
                version_name=_maybe(version_name),
            )
        )
    except McpError as отказ:
        raise _refusal(отказ) from None


def remove_zone(
    store: Store,
    *,
    tenant: str,
    author: str,
    code: str,
    equal_shares: bool = False,
    note: str | None = None,
    version_name: str | None = None,
) -> Edit:
    """Убрать зону. Её доля освобождается, и раздать её за человека нельзя.

    `equal_shares` уравнивает доли оставшихся; без него доли остаются как были,
    сумма не сходится и версия не принимается. Это не придирка формы, а то же
    правило двери: расклад весов называет управляющая компания.
    """
    try:
        return _edit(
            door.remove_zone(
                tenant=tenant,
                store=store,
                code=code,
                equal_shares=equal_shares or None,
                keep_shares=None if equal_shares else True,
                note=_signed(author, note),
                version_name=_maybe(version_name),
            )
        )
    except McpError as отказ:
        raise _refusal(отказ) from None


def set_scoring(
    store: Store,
    *,
    tenant: str,
    author: str,
    start_pct: str | None = None,
    d1: str | None = None,
    d2: str | None = None,
    repeat_multiplier: str | None = None,
    note: str | None = None,
    version_name: str | None = None,
) -> Edit:
    """Задать ставки вычетов новой версией методики.

    Пустое поле означает «не трогать», а не ноль: ноль — настоящая ставка,
    и спутать их значило бы обнулить цену класса молча.
    """

    def цифра(значение: str | None, *, что: str, поле: str) -> float | None:
        текст = _maybe(значение)
        if текст is None:
            return None
        try:
            return float(текст.replace(",", "."))
        except ValueError:
            # Поле — частью ключа, а не подставленным словом: подпись поля
            # переводится, и русская подпись внутри английской фразы — тот же
            # дефект, ради которого ключ и заведён (#475).
            raise MethodologyRefused(
                f"{что} — «{текст}», а это не число. Ставка задаёт цену нарушения, "
                f"поэтому подставить вместо непонятного ввода ноль нельзя",
                key=f"refusal.web.rate_not_number.{поле}",
                params={"value": текст},
            ) from None

    try:
        return _edit(
            door.set_scoring(
                tenant=tenant,
                store=store,
                start_pct=цифра(start_pct, что="Начальный процент", поле="start_pct"),
                d1=цифра(d1, что="Ставка D1", поле="d1"),
                d2=цифра(d2, что="Ставка D2", поле="d2"),
                repeat_multiplier=цифра(
                    repeat_multiplier, что="Множитель повтора", поле="repeat_multiplier"
                ),
                note=_signed(author, note),
                version_name=_maybe(version_name),
            )
        )
    except McpError as отказ:
        raise _refusal(отказ) from None


def configure(
    store: Store,
    *,
    tenant: str,
    author: str,
    patch: dict[str, Any],
    expected_version: str,
    note: str | None = None,
) -> Edit:
    """Настройки конструктора через общий вход в хранилище изданий."""
    try:
        return _edit(
            door.configure_checklist(
                tenant=tenant,
                store=store,
                patch=patch,
                expected_version=expected_version,
                note="web:" + author + (": " + note if note else ""),
            )
        )
    except McpError as отказ:
        raise _refusal(отказ) from None


def load_route(store: Store, *, tenant: str, version: str | None = None) -> dict[str, Any]:
    """Порядок обхода версии — как его получит аудитор на точке (#384)."""
    try:
        return door.route(tenant=tenant, store=store, version=version or tip_version(store))
    except McpError as отказ:
        raise _refusal(отказ) from None


def set_route_zones(
    store: Store,
    *,
    tenant: str,
    author: str,
    zones: list[str],
    note: str | None = None,
    version_name: str | None = None,
) -> Edit:
    """Порядок зон в обходе. Коды сверяет дверь: движок маршрут не читает."""
    try:
        return _edit(
            door.set_route(
                tenant=tenant,
                store=store,
                zones=zones,
                note=_signed(author, note),
                version_name=_maybe(version_name),
            )
        )
    except McpError as отказ:
        raise _refusal(отказ) from None


def set_route_items(store: Store, *, tenant: str, author: str, items: list[str]) -> Edit:
    """Порядок требований через тот же вход, что порядок физических зон."""
    try:
        return _edit(
            door.set_route(tenant=tenant, store=store, items=items, note=_signed(author, None))
        )
    except McpError as отказ:
        raise _refusal(отказ) from None


def publish_version(store: Store, *, tenant: str, version: str) -> str:
    """Сделать версию действующей — отдельным шагом, а не вместе с правкой (D049).

    Уже посчитанные проверки не пересчитываются и остаются на своей версии:
    отчёт, отправленный партнёру, задним числом не меняется.
    """
    try:
        итог = door.publish_checklist_version(tenant=tenant, store=store, version=version)
    except McpError as отказ:
        raise _refusal(отказ) from None
    return str(итог["published"])


# --- чек-листы как сущности (T347) --------------------------------------------
#
# Здесь же, а не своим модулем: дверь веба в хранилище методики ровно одна, и
# это проверяется сборкой (`tests/test_web_bounds.py`). Вторая дверь означала бы
# два разных представления об одном хранилище — ровно то, чего вся конструкция
# избегает.

#: Состояния чек-листа, в порядке жизни: черновик → в работе → снят.
CHECKLIST_STATES = (DRAFT, ACTIVE, RETIRED)


@dataclass(frozen=True)
class Difference:
    """«Сейчас в проде вот этот, будет вот этот» — то, что человек видит до кнопки."""

    current: lists_door.Summary | None
    candidate: lists_door.Summary | None


def store_for(
    store: Store,
    code: str | None,
    *,
    tenant: str,
    space: str | None,
    write: bool,
    lang: str,
    role: str | None,
) -> Store:
    """Хранилище чек-листа с экрана — видимого этому пространству, иначе отказ (#340).

    Код не назван — применённый к проду, тот же ход, что у точки входа MCP:
    экран, знающий про чек-листы своё, однажды показал бы не то, что правит
    агент. Чужой и несуществующий — одним текстом: иначе ответ подтверждал бы,
    что чужое есть. Правка чужого — отказ ДО двери: дверь на чтении заводит
    нетронутое хранилище, а на правке пишет журнал (D283).

    **Главный чек-лист правят только админы (D440).** Правка — это `write=True`,
    и это единственная дверь веба на запись в чек-лист, поэтому проверка роли
    стоит здесь, а не в каждом маршруте: новый правящий маршрут закрыт от
    бизнес-девелопера с момента появления. Отказ — словами, а не пустой 403:
    человек видит, что чек-лист главный и почему он не правится.
    """
    try:
        найдено = locate(store, tenant=tenant, code=code, space=space)
    except McpError as отказ:
        raise _refusal(отказ) from None
    if найдено is None:
        raise MethodologyRefused(t("methodology.not_found", lang, code=code or ""))
    if write and not may_write(найдено, tenant=tenant):
        ключ = f"methodology.{foreign_kind(найдено)}_readonly"
        raise MethodologyRefused(t(ключ, lang))
    if write and not role_may(role, tenant, "checklist.master"):
        причина = lists_door.protection_of(найдено)
        if причина is not None:
            raise MethodologyRefused(t(f"methodology.{причина}_readonly", lang))
    return найдено


def is_own(store: Store, *, tenant: str) -> bool:
    """Чек-лист из пространства вошедшего: только такой он вправе менять (D761 п.4).

    Эталон у партнёра и чек-лист партнёра у УК — чтение. Тот же признак, что решает
    отказ на записи (`store_for`), поэтому кнопки экрана не расходятся с отказом.
    """
    return may_write(store, tenant=tenant)


def foreign_kind(store: Store) -> str:
    """Чей чужой чек-лист: `etalon` — эталон УК, `foreign` — другого пространства."""
    return "etalon" if store.space == DEFAULT_SPACE else "foreign"


def foreign_refusal_key(
    state_store: Store, code: str | None, *, tenant: str, space: str | None
) -> str | None:
    """Ключ отказа, если запрос целит в чек-лист чужого пространства, иначе `None` (D761 п.4).

    Нужен заслону записи: такой запрос отвечает 403 до обработчика, а не словами
    на странице с кодом 200. Не найден — не «чужой»: об этом скажет обычный путь.
    """
    try:
        найдено = locate(state_store, tenant=tenant, code=code, space=space)
    except McpError:
        return None
    if найдено is None or may_write(найдено, tenant=tenant):
        return None
    return f"methodology.{foreign_kind(найдено)}_readonly"


def own_space(tenant: str) -> str:
    """Каталог своего пространства в хранилище: `HQ` → `hq` (D183).

    Экрану это нужно, чтобы отличать своё от чужого в колонке; сам он
    `src.mcp` не импортирует (`tests/test_web_bounds.py`).
    """
    return space_of(tenant)


def checklists_overview(store: Store, *, tenant: str) -> list[lists_door.Overview]:
    """Чек-листы, видимые пространству: у УК — все, у партнёра — свои и эталон.

    Пусто — пустой список, а не отказ. Нетронутое хранилище дверь заводит сама
    (`checklists.overview`): иначе первый заход на экран показал бы «чек-листов
    нет» на площадке, где методика есть и по ней считают.
    """
    try:
        return lists_door.overview(store, spaces=read_spaces(tenant, store.root))
    except McpError as отказ:
        raise _refusal(отказ) from None


#: Порядок групп в колонке чек-листов: годное к работе — сверху, снятое — внизу.
RAIL_ORDER = {ACTIVE: 0, DRAFT: 1, RETIRED: 2}


@dataclass(frozen=True)
class RailRow:
    """Строка колонки чек-листов слева на «Методике» (D222)."""

    code: str
    name_ru: str
    name_en: str
    state: str
    #: Бот действительно даёт начать по нему проверку (волна 3): флаг поднят и
    #: заслонов нет. Этим числом говорит блок «Доступ в боте».
    in_bot: bool
    #: Опубликованное издание: имя и день из его метки; `None` — издания нет (D764).
    edition_name: str | None
    edition_day: str | None
    #: Почему в бот открыть нельзя — код (`checklists.BOT_BLOCK_*`), `None` — можно.
    bot_block: str | None = None
    #: Флаг методиста «открыть в боте». Бывает поднят у негодного чек-листа —
    #: если после открытия опубликовали пустое издание; такой флаг переключатель
    #: обязан уметь снять.
    wants_bot: bool = False
    #: Пространство чек-листа в хранилище (волна 1, #340): ссылка на чек-лист
    #: другого пространства несёт его в адресе (`?space=`), а переключатель
    #: бота есть только у своего (эталон у партнёра — чтение, D283).
    space: str = DEFAULT_SPACE
    #: Метка «главный» (D440): правят только админы.
    master: bool = False


def edition_label(row: RailRow, lang: str) -> str:
    """Версия, по которой идут проверки, словами: «версия от 10.11.2026» (D764).

    Дня нет — имя издания; издания нет — «—». Число пунктов здесь не показывается:
    оно считалось по виду строк и расходилось с шапкой экрана.
    """
    день = (row.edition_day or "").strip()
    if len(день) == 10 and день[4] == "-" and день[7] == "-":
        return t("methodology.rail.edition", lang, day=f"{день[8:]}.{день[5:7]}.{день[:4]}")
    return row.edition_name or "—"


def _rail_key(row: RailRow) -> tuple[int, str]:
    return (RAIL_ORDER.get(row.state, len(RAIL_ORDER)), row.name_ru.casefold())


def checklist_rail(
    store: Store, перечень: list[lists_door.Overview] | None = None, *, tenant: str
) -> tuple[RailRow, ...]:
    """Чек-листы для колонки: в работе → черновики → снятые, внутри — по названию.

    Сводка чек-листа без опубликованного издания — не отказ экрана, а «—»:
    чек-лист в колонке обязан быть виден, иначе его не найти.

    Перечень, уже собранный страницей, передаётся сюда же: второй обход
    хранилища за один рендер ничего нового не скажет. Хранилище наводится на
    пространство строки, а не только на код: с пространствами (волна 1) одни
    и те же коды живут в разных.
    """
    строки = []
    for c in перечень if перечень is not None else checklists_overview(store, tenant=tenant):
        свой = replace(store, space=c.space, code=c.code)
        try:
            сводка = lists_door.summary(свой)
        except (McpError, OSError, ValueError, AttributeError) as сбой:
            # Сводка читает файлы издания; испорченный файл одного чек-листа —
            # «—» в его строке и запись в журнал, а не 500 всего экрана.
            logger.warning("сводка чек-листа %s для колонки не собралась: %s", c.code, сбой)
            сводка = None
        try:
            нельзя = lists_door.bot_block(свой)
        except (McpError, OSError, ValueError) as сбой:
            logger.warning("годность чек-листа %s к боту не прочиталась: %s", c.code, сбой)
            нельзя = lists_door.BOT_BLOCK_EMPTY
        строки.append(
            RailRow(
                code=c.code,
                name_ru=c.name_ru,
                name_en=c.name_en,
                state=c.state,
                in_bot=c.in_bot and нельзя is None,
                edition_name=сводка.edition_name if сводка else None,
                edition_day=сводка.day if сводка else None,
                bot_block=нельзя,
                wants_bot=c.in_bot,
                space=c.space,
                master=c.master,
            )
        )
    return tuple(sorted(строки, key=_rail_key))


def checklist_difference(store: Store) -> Difference:
    """Что стоит в проде сейчас и что встанет, если применить этот чек-лист."""
    try:
        сейчас, кандидат = lists_door.difference(store)
    except McpError as отказ:
        raise _refusal(отказ) from None
    return Difference(current=сейчас, candidate=кандидат)


def create_checklist(
    store: Store, *, tenant: str, author: str, code: str, name_ru: str, name_en: str
) -> Any:
    """Завести чек-лист с нуля — в СВОЁМ пространстве. Рождается черновиком.

    Пространство берётся у вошедшего, а не у хранилища или адреса: заведение
    чужого — не правка, которую можно отклонить, а новый каталог в чужом месте.
    """
    try:
        целевое = replace(store, space=space_of(tenant), code=code)
    except McpError as отказ:
        raise _refusal(отказ) from None
    try:
        return lists_door.create(
            целевое, tenant=tenant, name_ru=name_ru, name_en=name_en, by=author
        )
    except McpError as отказ:
        raise _refusal(отказ) from None


def rename_checklist(
    store: Store,
    *,
    tenant: str,
    author: str,
    code: str,
    space: str | None,
    lang: str,
    name_ru: str,
    name_en: str,
    role: str | None,
) -> Any:
    """Поменять названия. Код не меняется ничем и никогда."""
    целевое = store_for(store, code, tenant=tenant, space=space, write=True, lang=lang, role=role)
    try:
        return lists_door.rename(
            целевое, tenant=tenant, name_ru=name_ru, name_en=name_en, by=author
        )
    except McpError as отказ:
        raise _refusal(отказ) from None


def set_checklist_state(
    store: Store,
    *,
    tenant: str,
    author: str,
    code: str,
    space: str | None,
    lang: str,
    state: str,
    role: str | None,
) -> Any:
    """Черновик / в работе / снят."""
    целевое = store_for(store, code, tenant=tenant, space=space, write=True, lang=lang, role=role)
    try:
        return lists_door.set_state(целевое, tenant=tenant, state=state, by=author)
    except McpError as отказ:
        raise _refusal(отказ) from None


def apply_checklist(
    store: Store,
    *,
    tenant: str,
    author: str,
    code: str,
    space: str | None,
    lang: str,
    role: str | None,
) -> dict[str, object]:
    """Применить чек-лист к проду: по нему пойдут проверки.

    Заслоны — в двери: пустой, снятый и без опубликованного издания к проду не
    идут. Экран их не повторяет, он их показывает. Указатель прода один на всю
    сеть, поэтому применять к проду могут только админы, чей бы чек-лист ни
    применялся (D440): бизнес-девелопер, применив свой, сдвинул бы с прода
    главный для всех — обход защиты главного.
    """
    if not role_may(role, tenant, "checklist.apply"):
        raise MethodologyRefused(t("methodology.apply_admins_only", lang))
    try:
        return lists_door.apply_to_production(
            store_for(store, code, tenant=tenant, space=space, write=True, lang=lang, role=role),
            tenant=tenant,
            by=author,
        )
    except McpError as отказ:
        raise _refusal(отказ) from None


def protection_of(store: Store) -> str | None:
    """Почему чек-лист закрыт от правки не-админам: `master`, `applied` или `None` (D440)."""
    return lists_door.protection_of(store)


def is_master(store: Store) -> bool:
    """Главный ли чек-лист (D440): его правят только админы."""
    return lists_door.is_master(store)


def set_checklist_master(
    store: Store,
    *,
    tenant: str,
    author: str,
    code: str,
    space: str | None,
    lang: str,
    on: bool,
    role: str | None,
) -> Any:
    """Поставить или снять метку «главный». Только админы (D440): метка и решает,
    кто правит чек-лист, поэтому ставить её себе бизнес-девелопер не вправе."""
    if not role_may(role, tenant, "checklist.master"):
        raise MethodologyRefused(t("methodology.master_toggle_admins_only", lang))
    # Чек-лист ищется, а не правится: метка снимается и с главного, а `write=True`
    # без роли админа главному отказал бы, но здесь админ уже проверен.
    целевое = store_for(store, code, tenant=tenant, space=space, write=True, lang=lang, role=role)
    try:
        return lists_door.set_master(целевое, tenant=tenant, on=on, by=author)
    except McpError as отказ:
        raise _refusal(отказ) from None


def set_bot_access(
    store: Store,
    *,
    tenant: str,
    author: str,
    code: str,
    space: str | None,
    lang: str,
    on: bool,
    role: str | None,
) -> object:
    """Открыть чек-лист аудиторам в боте или закрыть (волна 3).

    Заслоны — в двери (#339): черновик, снятый, неопубликованный и пустой в бот
    не открываются. Экран их не повторяет, он показывает причину заранее.
    """
    try:
        return lists_door.set_bot_access(
            store_for(store, code, tenant=tenant, space=space, write=True, lang=lang, role=role),
            tenant=tenant,
            on=on,
            by=author,
        )
    except McpError as отказ:
        raise _refusal(отказ) from None


def load_technical(store: Store, *, version: str, code: str) -> list[dict[str, Any]]:
    """Definitions for an item, retaining disabled checkpoints for reactivation."""
    try:
        return [c for c in technical_checks(store, version=version) if code in c["item_codes"]]
    except McpError as exc:
        raise _refusal(exc) from None


def edit_technical(
    store: Store,
    *,
    tenant: str,
    author: str,
    code: str,
    check_id: str,
    expected_version: str,
    fields: Mapping[str, Any],
    version_name: str | None = None,
    note: str | None = None,
) -> Edit:
    """Save one checkpoint through the common version store, without publishing."""

    def mutate(candidate: Path, holder: Path) -> tuple[str | None, str]:
        checks = manifest(candidate, include_disabled=True)
        existing = next((c for c in checks if c["id"] == check_id), None)
        if check_id and (existing is None or code not in existing["item_codes"]):
            raise ChecklistError("Контрольная точка не найдена", refusal="technical_invalid")
        check = (
            dict(existing)
            if existing is not None
            else {
                "id": "TC_" + uuid.uuid4().hex,
                "item_codes": [code],
                "scope": "inspection",
            }
        )
        for field in (
            "title_ru",
            "title_en",
            "guidance_ru",
            "guidance_en",
            "applicability_ru",
            "applicability_en",
            "zones",
            "countries",
            "required",
            "requires_photo",
            "enabled",
            "kind",
        ):
            if field in fields:
                check[field] = fields[field]
        from src.domain.models import REPORT_LANGS

        for language in REPORT_LANGS:
            for field in ("title", "guidance", "applicability"):
                key = field + "_" + language
                if key in fields:
                    check[key] = fields[key]
        if "item_codes" in fields:
            check["item_codes"] = fields["item_codes"]
        if "scope" in fields:
            check["scope"] = fields["scope"]
        if code not in check["item_codes"]:
            raise ChecklistError("Current item must remain linked", refusal="technical_invalid")
        if check != existing:
            check["updated_at"] = datetime.now(UTC).isoformat()
        if existing is None:
            checks.append(check)
        else:
            checks[checks.index(existing)] = check
        path = candidate / FILE_NAME
        options = (
            json.loads(path.read_text(encoding="utf-8"))
            if path.exists()
            else {"version": 1, "policy": "important-v1", "completion_required": True}
        )
        options["checks"] = checks
        path.write_text(
            json.dumps(options, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return None, ""

    try:
        outcome = apply_edit(
            store,
            tenant=tenant,
            tool="edit_technical_checkpoint",
            mutate=mutate,
            expected_version=expected_version,
            note=_signed(author, note),
            version_name=_maybe(version_name),
        )
    except TechnicalRefused:
        raise MethodologyRefused(
            "Некорректные параметры", key="refusal.technical_invalid"
        ) from None
    except McpError as exc:
        raise _refusal(exc) from None
    if not outcome.accepted:
        raise MethodologyRefused(outcome.refusal or outcome.status)
    return Edit(
        base_version=outcome.base_version, version=str(outcome.version), status=outcome.status
    )


def load_important(store: Store, *, version: str) -> dict[str, Any]:
    """All important checkpoints and the finish policy for the selected edition."""
    try:
        return technical_options(store, version=version)
    except McpError as exc:
        raise _refusal(exc) from None


def edit_important(
    store: Store,
    *,
    tenant: str,
    author: str,
    expected_version: str,
    enabled_ids: list[str],
    required_ids: list[str],
    require_completion: bool,
) -> Edit:
    """Save the checklist's finish policy and point selection as a new edition."""

    def mutate(candidate: Path, holder: Path) -> tuple[str | None, str]:
        checks = manifest(candidate, include_disabled=True)
        known = {row["id"] for row in checks}
        if not set(enabled_ids) <= known or not set(required_ids) <= known:
            raise ChecklistError("Некорректные контрольные точки", refusal="technical_invalid")
        for check in checks:
            check["scope"] = "inspection"
            check["enabled"] = check["id"] in enabled_ids
            check["required"] = check["id"] in required_ids
        path = candidate / FILE_NAME
        data = (
            json.loads(path.read_text(encoding="utf-8"))
            if path.exists()
            else {"version": 1, "policy": "important-v1", "completion_required": True}
        )
        data.update(checks=checks, completion_required=require_completion)
        data.setdefault("policy", "important-v1")
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return None, ""

    try:
        outcome = apply_edit(
            store,
            tenant=tenant,
            tool="edit_important_checks",
            mutate=mutate,
            expected_version=expected_version,
            note=_signed(author, None),
        )
    except (TechnicalRefused, McpError) as exc:
        if isinstance(exc, McpError):
            raise _refusal(exc) from None
        raise MethodologyRefused(
            "Некорректные параметры", key="refusal.technical_invalid"
        ) from None
    if not outcome.accepted:
        raise MethodologyRefused(outcome.refusal or outcome.status)
    return Edit(
        base_version=outcome.base_version, version=str(outcome.version), status=outcome.status
    )
