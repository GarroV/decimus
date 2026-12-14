"""Хранилище версий методики: правка через агента идёт в новую версию, а не поверх боевой.

До этой задачи весь MCP был только чтением, и это было его гарантией. Здесь
появляется запись — в методику управляющей компании, ту самую, по которой
считаются отчёты партнёрам. Поэтому свойств у хранилища ровно четыре, и все
четыре проверяются запуском, а не обещанием.

**Боевой набор не переписывается.** Правка берёт снимок нужной версии, правит
копию и кладёт РЯДОМ новую версию. Каталог, из которого читает движок, при
этом не меняется ни одним байтом (D049). Опубликовать новую версию — отдельное
действие, и это перестановка указателя, а не перезапись файлов.

**Версия называется по D050.** Идентификатор составной: имя набора, дата
издания и отпечаток данных (`imf-2026-09-03-3f5a91b2c7d0`). Считает его тот же
код, что штампует версию в каждую проверку (`src.domain.version.compose`), —
второй экземпляр этой формулы разошёлся бы с первым, и проверка ссылалась бы
на версию, которой в хранилище нет.

**Правит методику движок, а не этот модуль.** `engine/manage.py` вызывается
подпроцессом: в нём живут правила, которых здесь повторять нельзя — сохранение
колонок управляющей компании (T109), запрет молча раздать доли зон (T112),
отказ на неизвестную зону. Контракт `lint-imports` запрещает `src.mcp`
импортировать движок; подпроцесс — тот же приём, которым его зовёт `domain`.

**Проверка идёт до записи.** Кандидат принимается, только если движок сначала
согласился с методикой (`manage.py validate`), а затем посчитал по ней оценку
(`audit.py init` + `score`). Методику, которую движок считать откажется,
хранилище не примет: иначе агент положил бы набор, ломающий продукт.

Устройство каталога:

```
<хранилище>/versions/<версия>/   полный снимок методики
<хранилище>/current              указатель на действующую версию
<хранилище>/journal.jsonl        журнал: кто, что, когда и чем кончилось
```

Правки и публикация сериализуются блокировкой хранилища. Проверка ожидаемой
версии формы выполняется под той же блокировкой, до копирования основы.
"""

from __future__ import annotations

import csv
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from ..domain.config import CHECKLIST_STORE_VAR, DATA_FILES, REQUIRED_DATA_FILES
from ..domain.criteria import criteria_section
from ..domain.engine import ENGINE_ATTEMPTS, pause_before_retry
from ..domain.technical import TechnicalRefused, manifest
from ..domain.version import (
    VERSION_FILE,
    compose,
    fingerprint,
    published,
)
from ..recognize.cues import CUES_FILE as RECOGNIZE_CUES_FILE
from ..report.engine_call import (
    AUDIT_SCRIPT,
    ENGINE_TIMEOUT_SEC,
    REPO_ROOT,
    RUNTIME_BEFORE_SCRIPT,
    RUNTIME_FATAL,
    VERSIONS_DIR,
    EngineCallError,
)
from ..report.engine_call import check_version as _check_version_common
from ..report.engine_call import clean as _clean_common
from ..report.engine_call import to_log as _to_log_common
from .checklist_layout import (
    ACTIVE,
    CURRENT_LINK,
    DEFAULT_CODE,
    DEFAULT_NAMES,
    DEFAULT_SPACE,
    DRAFT,
    IN_LOG,
    JOURNAL_FILE,
    TMP_DIR,
    Meta,
    applied,
    guard_link,
    guard_prod_link,
    known,
    migrate,
    point_prod_at,
    read_meta,
    settle_inherited_access,
    swap_link,
    write_meta,
)
from .checklist_layout import Store as Store  # раскладка знает, ГДЕ лежит чек-лист
from .errors import ChecklistError, EngineNoVerdictError

#: Подкаталог со снимками версий. Отдельный уровень, чтобы указатель и журнал
#: не лежали среди версий и не притворялись одной из них.


#: Указатель на действующее издание и журнал правок переехали в раскладку
#: (`checklist_layout`): ссылка, а не копия, и строка на событие — свойства
#: хранилища, а не этого модуля.

#: Карта слов внутри версии методики. Имя берётся у того, кто её читает
#: (`src.recognize.cues.CUES_FILE`), а не пишется здесь второй раз: разошлись
#: бы, и правка легла бы в файл, которого продукт не открывает.
CUES_FILE = RECOGNIZE_CUES_FILE


#: Имя набора, которое НАЗЫВАЕТ АГЕНТ, заводя новый набор: строчные латинские
#: буквы, цифры, дефис и подчёркивание. Имя попадает в идентификатор версии, а
#: он уезжает в базу к каждой посчитанной проверке.
#:
#: Белый список здесь законен, а у имени ВЕРСИИ — нет, и разница не в
#: строгости. Это единственное место, где имя набора придумывают ЗДЕСЬ И
#: СЕЙЧАС, — значит выбор ещё есть, и отказ с примером стоит человеку одного
#: слова. Имя уже изданного набора приходит от управляющей компании файлом
#: `checklist_version.txt` (`_resolve_name` наследует его как есть), бывает не
#: латиницей и выбором не является вовсе: отвергнутое, оно означало бы, что
#: продукт не читает методику своего заказчика (T243).
NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")

#: Код пункта или зоны. Проверяется, потому что уходит в командную строку
#: движка позиционным аргументом: значение, начинающееся с дефиса, разбор
#: аргументов прочитал бы как флаг.
CODE_PATTERN = re.compile(r"^[A-Za-z0-9_]{1,32}$")

#: Дата в конце имени набора — отказ: дату ставит хранилище, и вторая рядом с
#: ней сделала бы идентификатор нечитаемым.
DATE_TAIL = re.compile(r"\d{4}-\d{2}-\d{2}$")


# Сколько раз пробуем запустить движок и сколько ждём между попытками —
# `ENGINE_ATTEMPTS` и `pause_before_retry` из `src/domain/engine.py`. Своей
# копии этих чисел здесь нет намеренно (T190): разойдясь, три места вызова
# движка повели бы себя по-разному в одинаковой беде.
#
# Настоящая причина T187: на занятой машине системный вызов на старте
# интерпретатора прерывается сигналом, `getpath` получает `InterruptedError:
# [Errno 4] Interrupted system call`, и процесс умирает, не выполнив ни строки.
# Поймано полным прогоном при load average 609 на 10 ядрах — восемь падений из
# девяти были этим.
#
# Повтор безопасен ровно потому, что старт не состоялся: ни `manage.py`, ни
# `audit.py` не начинали работать, кандидат остался как был. Умерший ПОЗЖЕ
# интерпретатор не повторяется — он мог успеть переписать половину.

MANAGE_SCRIPT = REPO_ROOT / "engine" / "manage.py"

#: Общее с другими зовущими движок живёт ярусом ниже (`src/report/engine_call.py`):
#: `src.mcp` и `src.web` — пиры, и копия этих правил у каждого разошлась бы.


# --- лог процесса -------------------------------------------------------------


def _to_log(повод: str, **пути: Path) -> None:
    """Напечатать пути в лог процесса — общим способом, под меткой этого блока."""
    _to_log_common(повод, метка="mcp", **пути)


#: `Store` живёт в раскладке (`checklist_layout`) и приходит сюда импортом:
#: она описывает, ГДЕ лежит чек-лист, а этот модуль — что с ним делать.


@dataclass(frozen=True)
class VersionInfo:
    """Одна версия в хранилище — как она называется и когда издана."""

    version: str
    name: str | None
    day: str | None
    fingerprint: str
    current: bool


@dataclass(frozen=True)
class Outcome:
    """Чем кончилась правка.

    Отказ приходит именно так, а не пустотой: вызывающий обязан различать
    «версия записана» и «движок эту методику не принял».
    """

    accepted: bool
    status: str
    base_version: str
    version: str | None = None
    refusal: str | None = None
    engine: str | None = None


# --- проверки имён ------------------------------------------------------------


def _check_name(name: str) -> str:
    """Имя набора — или отказ с примером годного."""
    value = (name or "").strip()
    if DATE_TAIL.search(value):
        raise ChecklistError(
            f"Имя набора «{value}» кончается датой. Дату издания ставит хранилище само, "
            f"и вторая рядом с ней сделала бы идентификатор версии нечитаемым: "
            f"назовите набор без даты, например «imf»",
            refusal="set_name_has_date",
            params={"name": value},
        )
    if not NAME_PATTERN.match(value):
        raise ChecklistError(
            f"Имя набора «{value}» не годится: ожидаются строчные латинские буквы, цифры, "
            f"дефис и подчёркивание, до 32 знаков (например «imf»). Имя попадает в "
            f"идентификатор версии, а он уезжает в базу к каждой посчитанной проверке",
            refusal="set_name_invalid",
            params={"name": value},
        )
    return value


def _check_version(version: str) -> str:
    """Имя версии как кусок пути внутри хранилища — или отказ этого блока.

    Само правило общее (`src/report/engine_call.py`): им пользуются и MCP, и
    админка, а два правила на одно имя расходятся молча. Здесь только перевод
    отказа в словарь блока — точка входа ловит `ChecklistError` одним `except`.
    """
    try:
        return _check_version_common(version)
    except EngineCallError as отказ:
        raise ChecklistError(
            str(отказ), refusal="bad_version", params={"version": version}
        ) from None


def check_code(code: str) -> str:
    """Код пункта или зоны — или отказ.

    Проверяется до вызова движка: код уходит туда позиционным аргументом, и
    значение, начинающееся с дефиса, разбор аргументов прочитал бы как флаг —
    а отказ разбора аргументов ничего не объясняет тому, кто ошибся в коде.
    """
    value = (code or "").strip()
    if not CODE_PATTERN.match(value):
        raise ChecklistError(
            f"«{code}» не похоже на код: ожидаются латинские буквы, цифры и подчёркивание "
            f"(например «CLN05» или «fridge»). Сущности связываются кодами, а не "
            f"формулировками",
            refusal="bad_code",
            params={"code": code},
        )
    return value


# --- вызов движка -------------------------------------------------------------


def _run(
    script: Path, args: list[str], *, data_dir: Path, cwd: Path, state: Path | None
) -> tuple[int, str]:
    """Вердикт движка — или отказ окружения, если вердикта не будет.

    Ненулевой код возврата вердиктом считается НЕ всегда: движок объясняет
    словами каждый свой отказ, а умерший процесс, вышедший срок и не
    стартовавший интерпретатор ненулевым кодом тоже кончаются. Выданные за
    вердикт, они говорят вызывающему «движок вашу методику не принял» — и
    человек чинит методику, в которой чинить нечего (T187).

    Несостоявшийся старт при этом повторяется: до первой строки движка дело не
    дошло, кандидат не тронут. Об этом говорит сам интерпретатор своим
    `Python runtime state`, а не догадка по коду возврата.
    """
    for попытка in range(1, ENGINE_ATTEMPTS + 1):
        код, вывод = _launch(script, args, data_dir=data_dir, cwd=cwd, state=state)
        if код == 0:
            return код, вывод
        if RUNTIME_FATAL in вывод:
            повторим = RUNTIME_BEFORE_SCRIPT in вывод and попытка < ENGINE_ATTEMPTS
            _to_log(
                f"интерпретатор движка умер (попытка {попытка}"
                f"{', повторяем' if повторим else ', больше не повторяем'})",
                скрипт=script,
                каталог=data_dir,
            )
            if повторим:
                pause_before_retry(попытка)
                continue
            раз = "" if попытка == 1 else f" {попытка} раза подряд"
            raise EngineNoVerdictError(
                _нет_ответа(script, f"умер до ответа{раз}"),
                refusal="engine_died",
                params={"script": script.name, "attempts": попытка},
            )
        if not вывод.strip():
            _to_log("движок вышел молча", скрипт=script, каталог=data_dir)
            raise EngineNoVerdictError(
                _нет_ответа(script, f"вышел с кодом {код} и не сказал ни слова"),
                refusal="engine_silent",
                params={"script": script.name, "exit_code": код},
            )
        return код, вывод
    raise AssertionError("недостижимо: цикл попыток всегда выходит возвратом или отказом")


def _launch(
    script: Path, args: list[str], *, data_dir: Path, cwd: Path, state: Path | None
) -> tuple[int, str]:
    """Один запуск скрипта движка над указанным каталогом методики.

    `CHECKLIST_DIR` — тот же рычаг, которым методику подкладывают движку в
    бою: `active_dir()` смотрит на него первым. Рабочий каталог нейтральный —
    иначе движок подобрал бы форк `checklist_data/`, случайно оказавшийся
    рядом с процессом сервера.
    """
    env = dict(os.environ)
    env["CHECKLIST_DIR"] = str(data_dir)
    # Кэш байткода в чужом каталоге движку не нужен, а рядом с методикой он
    # выглядел бы файлом методики.
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if state is not None:
        env["INSPECTION_FILE"] = str(state)
    try:
        завершение = subprocess.run(  # noqa: S603 — список аргументов собран здесь, оболочки нет
            [sys.executable, str(script), *args],
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            timeout=ENGINE_TIMEOUT_SEC,
        )
    except subprocess.TimeoutExpired as срок:
        # Текст исключения наружу не уезжает: `TimeoutExpired` печатает всю
        # командную строку, а в ней путь к интерпретатору и к скрипту движка
        # (T120). В лог процесса он уходит целиком — лог остаётся на машине.
        _to_log("движок не уложился в срок", скрипт=script, каталог=data_dir)
        raise EngineNoVerdictError(
            _нет_ответа(script, f"не уложился в {срок.timeout:g} с"),
            refusal="engine_timeout",
            params={"script": script.name, "seconds": f"{срок.timeout:g}"},
        ) from None
    if завершение.returncode < 0:
        # Снятый сигналом проверяется здесь и ПЕРВЫМ. Убитый на полуслове
        # движок успевает напечатать начало вывода, и по одному коду возврата
        # он неотличим от разбора, кончившегося отказом: обрывок уехал бы
        # вызывающему как «движок сказал вот что».
        _to_log("движок снят сигналом", скрипт=script, каталог=data_dir)
        raise EngineNoVerdictError(
            _нет_ответа(script, f"снят сигналом {-завершение.returncode}"),
            refusal="engine_killed",
            params={"script": script.name, "signal": -завершение.returncode},
        )
    return завершение.returncode, завершение.stdout + завершение.stderr


def _нет_ответа(script: Path, что_случилось: str) -> str:
    """Отказ окружения словами: движок до разбора методики не дошёл.

    Формулировка одна на три случая (снят сигналом, вышел срок, вышел молча)
    намеренно: различаются они причиной, а следствие у них одно — вердикта
    нет, и выдавать за вердикт нечего. Три разных текста разошлись бы в
    главном утверждении при первой же правке одного из них.

    Имя скрипта в отказе есть, пути к нему — нет: по «manage.py» чинить можно,
    а устройство машины по нему не читается (T120).
    """
    return (
        f"Движок не дал ответа: {script.name} {что_случилось}. Это отказ окружения, а не "
        f"отклонение методики: методику никто не рассматривал, и чинить в ней нечего. "
        f"Так выглядит снятый или не успевший процесс на занятой машине — повторите правку. "
        f"{IN_LOG}"
    )


def _argv(command: str, positional: str | None, options: Mapping[str, object]) -> list[str]:
    """Аргументы командной строки движка из имени команды и словаря опций.

    Значения передаются формой `--флаг=значение`, а не двумя элементами:
    формулировка пункта вполне может начинаться с дефиса, и разбор аргументов
    прочитал бы её как имя следующего флага.
    """
    argv = [command]
    if positional is not None:
        argv.append(check_code(positional))
    for flag, value in options.items():
        if value is None or value is False:
            continue
        if value is True:
            argv.append(f"--{flag}")
            continue
        argv.append(f"--{flag}={value}")
    return argv


def _clean(text: str, *paths: Path) -> str:
    """Убрать из текста движка пути с диска — общим способом (T120)."""
    return _clean_common(text, *paths)


def _engine_accepts(candidate: Path, day: date) -> str | None:
    """`None`, если движок принимает эту методику; иначе его собственный отказ.

    Шагов три, и каждый ловит своё. `manage.py validate` показывает ВСЕ
    проблемы разом — дубли кодов, неизвестные зоны, пункт без критериев,
    несходящиеся доли; он для этого и сделан и на первой же не падает.
    `audit.py init` и `score` — это уже настоящий расчёт по методике: он
    спотыкается о то, чего `validate` не читает вовсе (ставки вычетов, матрица
    букв), и именно он решает, посчитается ли по такой методике проверка.

    Отказ возвращается словами движка. Пересказывать их здесь нельзя: правила
    живут в движке, и пересказ разошёлся бы с ними при первой же правке.
    """
    with tempfile.TemporaryDirectory(prefix="mcp-checklist-") as neutral:
        рядом = Path(neutral)
        состояние = рядом / "inspection.json"
        шаги = (
            (MANAGE_SCRIPT, ["validate"], None),
            (
                AUDIT_SCRIPT,
                ["init", "--unit", "проверка методики", "--date", day.isoformat()],
                состояние,
            ),
            (AUDIT_SCRIPT, ["score"], состояние),
        )
        for скрипт, аргументы, state in шаги:
            код, вывод = _run(скрипт, аргументы, data_dir=candidate, cwd=рядом, state=state)
            if код != 0:
                return _clean(вывод, candidate, рядом)
    return None


# --- журнал -------------------------------------------------------------------


def _journal(store: Store, record: dict[str, object]) -> None:
    """Дописать событие в журнал.

    Строка на событие и только дописывание: журнал переживёт и правку, и того,
    кто её сделал. Токена в нём нет — только код арендатора, которым тот
    представлен на сервере.
    """
    store.home.mkdir(parents=True, exist_ok=True)
    строка = json.dumps({"at": datetime.now(UTC).isoformat(), **record}, ensure_ascii=False)
    with (store.home / JOURNAL_FILE).open("a", encoding="utf-8") as f:
        f.write(строка + "\n")


def read_journal(store: Store) -> list[dict[str, object]]:
    """Журнал ЭТОГО чек-листа, событиями по порядку. Нет журнала — пусто, а не отказ."""
    path = store.home / JOURNAL_FILE
    if not path.is_file():
        return []
    события: list[dict[str, object]] = []
    for строка in path.read_text(encoding="utf-8").splitlines():
        text = строка.strip()
        if text:
            события.append(json.loads(text))
    return события


# --- устройство хранилища -----------------------------------------------------


def _versions_root(store: Store) -> Path:
    return store.home / VERSIONS_DIR


def _link(store: Store) -> Path:
    """Указатель ЭТОГО чек-листа на опубликованное издание.

    Не тот же, что `<store>/current`: верхний говорит, по какому чек-листу идут
    проверки, этот — какое издание чек-листа опубликовано. Разведены они
    намеренно: издание черновика публикуется, не трогая прод.
    """
    return store.home / CURRENT_LINK


def _current_id(store: Store) -> str:
    """Куда смотрит указатель. Зовётся только когда указатель — ссылка."""
    return Path(os.readlink(_link(store))).name


def _bootstrap(store: Store) -> str:
    """Завести хранилище нулевой версией — снимком боевой методики.

    Хранилище начинается не с пустоты: первая запись в нём — та методика, по
    которой продукт считает сегодня. Иначе у первой же правки не было бы
    предшественника, и сравнивать её было бы не с чем.
    """
    live = store.live
    if not live.is_dir():
        _to_log("каталога методики нет", AUDIT_DATA_DIR=live)
        raise ChecklistError(
            f"Каталог методики, названный в AUDIT_DATA_DIR, на сервере не найден. Хранилище "
            f"версий начинается с той методики, по которой продукт считает сегодня, — без неё "
            f"начинать не с чего. {IN_LOG}",
            refusal="live_missing",
        )
    нет = [name for name in REQUIRED_DATA_FILES if not (live / name).is_file()]
    if нет:
        _to_log("методика неполная", AUDIT_DATA_DIR=live)
        raise ChecklistError(
            f"Каталог методики, названный в AUDIT_DATA_DIR, неполный: не хватает "
            f"{', '.join(нет)}. Снимать версию с половины методики нельзя — движок добрал бы "
            f"остальное из своей копии данных. {IN_LOG}",
            refusal="live_incomplete",
            params={"missing": ", ".join(нет)},
        )
    version = compose(live, DATA_FILES)
    _versions_root(store).mkdir(parents=True, exist_ok=True)
    цель = _versions_root(store) / version
    if not цель.is_dir():
        with _holder(store) as holder:
            снимок = holder / "data"
            shutil.copytree(live, снимок)
            os.replace(снимок, цель)
    _point_at(store, version)
    if read_meta(store) is None:
        write_meta(
            store,
            Meta(
                code=store.code,
                name_ru=DEFAULT_NAMES[0],
                name_en=DEFAULT_NAMES[1],
                state=ACTIVE,
            ),
        )
    # Первый чек-лист хранилища становится применённым к проду: до него по нему
    # и так шли все проверки, и оставить верхний указатель пустым значило бы
    # сломать `AUDIT_DATA_DIR`, который на него смотрит.
    if applied(store.root) is None:
        point_prod_at(store)
    _journal(
        store,
        {
            "tenant": None,
            "tool": "bootstrap",
            "outcome": "accepted",
            "base_version": None,
            "version": version,
            "refusal": None,
            "note": f"снимок боевой методики {live}",
        },
    )
    return version


def _point_at(store: Store, version: str) -> None:
    """Перевести указатель на версию одним неделимым действием.

    Ссылка создаётся под временным именем и переименовывается на место:
    удалить и создать заново означало бы окно, в котором движок читает
    методику по несуществующему пути.
    """
    try:
        guard_link(
            _link(store),
            что=f"действующего издания чек-листа «{store.code}» в хранилище MCP_CHECKLIST_STORE",
            подсказка=(
                "Хранилище версий методики собрано не этим механизмом: уберите этот файл или "
                f"укажите под хранилище другой каталог. {IN_LOG}"
            ),
            refusal="version_link_not_link",
        )
    except ChecklistError:
        _to_log("на месте указателя не ссылка", MCP_CHECKLIST_STORE=store.root)
        raise
    swap_link(_link(store), os.path.join(VERSIONS_DIR, version))


class _holder:
    """Временный каталог внутри хранилища — чтобы принятая версия въезжала переименованием."""

    def __init__(self, store: Store) -> None:
        self._tmp = store.home / TMP_DIR
        self._tmp.mkdir(parents=True, exist_ok=True)
        self._path: Path | None = None

    def __enter__(self) -> Path:
        self._path = Path(tempfile.mkdtemp(dir=str(self._tmp)))
        return self._path

    def __exit__(self, *_: object) -> None:
        if self._path is not None:
            shutil.rmtree(self._path, ignore_errors=True)


def _ensure(store: Store) -> str:
    """Опубликованное издание этого чек-листа. Хранилища ещё нет — оно заводится здесь.

    Здесь же стоит миграция однослойного хранилища: она идемпотентна и дешева
    (одна проверка каталога), а место у неё единственное — иначе половина
    дверей ходила бы в перенесённое хранилище, а половина в прежнее.
    """
    try:
        guard_prod_link(store.root)
    except ChecklistError:
        _to_log("на месте указателя не ссылка", MCP_CHECKLIST_STORE=store.root)
        raise
    migrate(replace(store, space=DEFAULT_SPACE, code=DEFAULT_CODE))
    if _link(store).is_symlink():
        return _current_id(store)
    # Снимком боевой методики заводится только ПЕРВЫЙ чек-лист: для второго
    # брать эту методику неоткуда и незачем — он рождается с нуля из бланка
    # (`create_checklist`), а молчаливая копия чужого эталона под своим кодом
    # была бы худшим из ответов.
    if known(store.root):
        raise ChecklistError(
            f"Чек-листа «{store.code}» в пространстве «{store.space}» нет. Перечень отдаёт "
            f"checklists, завести новый — create_checklist",
            refusal="checklist_missing",
            params={"code": store.code, "space": store.space},
        )
    # Снимком боевой методики заводится только пространство УК (D226: копии без
    # правки нет): нетронутое пространство партнёра не получает молчаливую
    # копию эталона только потому, что кто-то заглянул в него первым.
    if store.space != DEFAULT_SPACE:
        raise ChecklistError(
            f"Чек-листа «{store.code}» в пространстве «{store.space}» нет. Перечень отдаёт "
            f"checklists, завести новый — create_checklist",
            refusal="checklist_missing",
            params={"code": store.code, "space": store.space},
        )
    return _bootstrap(store)


def tip_version(store: Store) -> str:
    """Версия, от которой правка отсчитывается по умолчанию, — последняя в журнале.

    Не действующая, а **последняя случившаяся**, и это важно. Правка не
    публикуется сама (D049), поэтому действующая версия остаётся прежней; взяв
    её за основу, вторая правка подряд потеряла бы первую молча — и опубликован
    оказался бы набор без неё. Журнал помнит порядок событий, поэтому основой
    служит последнее принятое: заведение хранилища, предыдущая правка или
    публикация, если ею только что откатились назад.
    """
    действующая = _ensure(store)
    for событие in reversed(read_journal(store)):
        if событие.get("outcome") == "accepted" and событие.get("version"):
            версия = str(событие["version"])
            if (_versions_root(store) / версия).is_dir():
                return версия
    return действующая


def _version_dir(store: Store, version: str) -> Path:
    каталог = _versions_root(store) / _check_version(version)
    if not каталог.is_dir():
        raise ChecklistError(
            f"Версии методики «{version}» в хранилище нет. Перечень версий отдаёт "
            f"checklist_versions",
            refusal="version_missing",
            params={"version": version},
        )
    return каталог


def current_version(store: Store) -> str:
    """Версия, на которую смотрит указатель хранилища."""
    return _ensure(store)


def versions(store: Store) -> list[VersionInfo]:
    """Все версии хранилища, свежие издания впереди. Старые не удаляются никогда (D050)."""
    действующая = _ensure(store)
    найденные: list[VersionInfo] = []
    for каталог in sorted(_versions_root(store).iterdir()):
        if not каталог.is_dir():
            continue
        издание = published(каталог)
        найденные.append(
            VersionInfo(
                version=каталог.name,
                name=издание[0] if издание else None,
                day=издание[1] if издание else None,
                fingerprint=каталог.name.rsplit("-", 1)[-1],
                current=каталог.name == действующая,
            )
        )
    return sorted(найденные, key=lambda v: (v.day or "", v.version), reverse=True)


# --- чтение методики ----------------------------------------------------------

#: Что читаем из версии: пункты чек-листа или зоны.
_FILES = {"items": "checklist.csv", "zones": "zones.csv"}


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [
            {k: (v or "") for k, v in row.items() if k is not None}
            for row in csv.DictReader(f)
            if (row.get("id") or row.get("code") or "").strip()
        ]


def read_items(
    store: Store, *, version: str | None = None, what: str = "items"
) -> list[dict[str, str]]:
    """Строки методики как они лежат в файле, вместе с колонками управляющей компании.

    Ничего не выводится и не пересчитывается: это данные УК, и блок отдаёт их
    в том виде, в каком движок их читает.
    """
    каталог = _version_dir(store, _ensure(store) if version is None else version)
    return _rows(каталог / _FILES[what])


def cues_file(store: Store, *, version: str | None = None) -> Path:
    """Файл карты слов этой версии методики — для подбора пункта по словам (#1015).

    Файла может не быть: карта необязательна, читатель (`recognize.cues`) на
    отсутствующий файл отвечает пустой картой.
    """
    return _version_dir(store, _ensure(store) if version is None else version) / CUES_FILE


def technical_checks(store: Store, *, version: str) -> list[dict[str, Any]]:
    """Read all checkpoint definitions, including retired ones, for the editor."""
    try:
        return manifest(_version_dir(store, version), include_disabled=True)
    except TechnicalRefused:
        raise ChecklistError(
            "Некорректные параметры контрольных точек", refusal="technical_invalid"
        ) from None


def technical_options(store: Store, *, version: str) -> dict[str, Any]:
    """Versioned important-check settings, alongside the validated definitions."""
    checks = technical_checks(store, version=version)
    path = _version_dir(store, version) / "technical_checks.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return {"checks": checks, "completion_required": data.get("completion_required", True)}


def read_item(store: Store, *, code: str, version: str | None = None) -> dict[str, str]:
    """Один пункт вместе с его критериями D1/D2/D3.

    Неизвестный код — отказ, а не пустая выдача: пустая читалась бы как «такого
    пункта в методике нет», хотя это может быть и опечатка в коде.
    """
    каталог = _version_dir(store, _ensure(store) if version is None else version)
    wanted = check_code(code).upper()
    for строка in _rows(каталог / "checklist.csv"):
        if строка.get("id", "").strip().upper() == wanted:
            return {**строка, "criteria": _criteria(каталог, wanted)}
    raise ChecklistError(
        f"Пункта «{code}» нет в методике версии {каталог.name}. Пункты связываются кодами, "
        f"а не формулировками: перечень отдаёт checklist_items",
        refusal="item_missing",
        params={"code": code, "version": каталог.name},
    )


def _criteria(каталог: Path, code: str) -> str:
    """Критерии пункта из `criteria.md`. Нет раздела — пустая строка, а не отказ."""
    return criteria_section(каталог, code)


# --- правка -------------------------------------------------------------------


def _resolve_name(version_name: str | None, base_dir: Path) -> str:
    """Имя набора для новой версии: названное вызывающим либо унаследованное.

    Набор, который никто не издавал, — это `local-<отпечаток>` без даты.
    Выдумывать за управляющую компанию имя здесь нельзя (это делало бы в
    отчёте издание, которого не было), а версия без даты противоречит D050, —
    поэтому первая правка обязана имя назвать.
    """
    if version_name is not None:
        return _check_name(version_name)
    издание = published(base_dir)
    if издание is not None:
        return издание[0]
    raise ChecklistError(
        "У методики нет имени набора: она никем не издана и живёт под одним отпечатком "
        "данных. Правка обязана дать версию с датой (решение D050), а дата без имени "
        "набора не идентификатор — назовите набор аргументом version_name, например «imf». "
        "Дальше имя подхватится само",
        refusal="set_name_missing",
    )


def apply_change(
    store: Store,
    *,
    tenant: str,
    tool: str,
    command: str,
    options: Mapping[str, object],
    positional: str | None = None,
    base: str | None = None,
    version_name: str | None = None,
    note: str | None = None,
    today: date | None = None,
) -> Outcome:
    """Правка методики: снимок версии → правка копии → проверка движком → новая версия.

    Боевой каталог не открывается на запись ни на одном шаге. Кандидат живёт
    во временном каталоге хранилища и въезжает на место переименованием — то
    есть версия в хранилище либо есть целиком, либо её нет вовсе.
    """

    def правит_движок(кандидат: Path, holder: Path) -> tuple[str | None, str]:
        код, вывод = _run(
            MANAGE_SCRIPT,
            _argv(command, positional, options),
            data_dir=кандидат,
            cwd=holder,
            state=None,
        )
        return (_clean(вывод, кандидат, holder) if код != 0 else None), вывод

    return apply_edit(
        store,
        tenant=tenant,
        tool=tool,
        mutate=правит_движок,
        base=base,
        version_name=version_name,
        note=note,
        today=today,
    )


@contextmanager
def _edit_lock(store: Store) -> Iterator[None]:
    # The root exists before bootstrap; keeping the lock outside the checklist
    # home also covers its first snapshot and legacy layout migration.
    store.root.mkdir(parents=True, exist_ok=True)
    with (store.root / ".edit.lock").open("a+") as lock:
        deadline = time.monotonic() + 30
        while True:
            try:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise ChecklistError("Хранилище занято", refusal="edit_busy") from None
                time.sleep(0.01)
        try:
            yield
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def apply_edit(
    store: Store,
    *,
    tenant: str,
    tool: str,
    mutate: Callable[[Path, Path], tuple[str | None, str]],
    base: str | None = None,
    version_name: str | None = None,
    note: str | None = None,
    today: date | None = None,
    expected_version: str | None = None,
) -> Outcome:
    """Serialize edits and reject stale forms before deriving a new edition."""
    with _edit_lock(store):
        if expected_version is not None and expected_version != tip_version(store):
            raise ChecklistError("Версия формы устарела", refusal="edit_stale")
        return _apply_edit(
            store,
            tenant=tenant,
            tool=tool,
            mutate=mutate,
            base=base,
            version_name=version_name,
            note=note,
            today=today,
        )


def _apply_edit(
    store: Store,
    *,
    tenant: str,
    tool: str,
    mutate: Callable[[Path, Path], tuple[str | None, str]],
    base: str | None = None,
    version_name: str | None = None,
    note: str | None = None,
    today: date | None = None,
) -> Outcome:
    """Общий ход любой правки методики: снимок → правка копии → проверка → версия.

    `mutate` правит КОПИЮ и возвращает пару «отказ или `None`, что сказал
    правивший». Правит копию либо движок (`apply_change` — чек-лист и зоны,
    правила там), либо этот блок (`photo_cues` — карта слов, которую движок не
    читает вовсе и правил для неё не держит). Всё остальное — снимок, отпечаток,
    проверка движком, запрет пустой правки, въезд переименованием и журнал —
    одно на обе правки, потому что это свойства ХРАНИЛИЩА, а не того, кто
    правит. Второй экземпляр этого хода разошёлся бы с первым.
    """
    day = today or date.today()
    base_version = tip_version(store) if base is None else base
    base_dir = _version_dir(store, base_version)
    name = _resolve_name(version_name, base_dir)
    прежний_отпечаток = fingerprint(base_dir, DATA_FILES)

    with _holder(store) as holder:
        кандидат = holder / "data"
        shutil.copytree(base_dir, кандидат)
        # Отказ окружения записывается в журнал СВОИМ исходом и уходит наверх
        # отказом, а не превращается в «правка отклонена»: `refused` в журнале
        # означает «движок методику не принял», и машинная беда, записанная тем
        # же словом, через год читалась бы как история отклонённых правок (T187).
        try:
            отказ_правки, вывод = mutate(кандидат, holder)
        except EngineNoVerdictError as беда:
            _failed(store, tenant=tenant, tool=tool, base_version=base_version, note=note)
            raise беда from None
        if отказ_правки is not None:
            return _refused(
                store,
                tenant=tenant,
                tool=tool,
                base_version=base_version,
                note=note,
                refusal=отказ_правки,
            )
        try:
            manifest(кандидат, include_disabled=True)
        except TechnicalRefused:
            raise ChecklistError(
                "Некорректные параметры контрольных точек", refusal="technical_invalid"
            ) from None
        (кандидат / VERSION_FILE).write_text(f"{name} {day.isoformat()}\n", encoding="utf-8")
        try:
            отказ = _engine_accepts(кандидат, day)
        except EngineNoVerdictError as беда:
            _failed(store, tenant=tenant, tool=tool, base_version=base_version, note=note)
            raise беда from None
        if отказ is not None:
            return _refused(
                store,
                tenant=tenant,
                tool=tool,
                base_version=base_version,
                note=note,
                refusal=отказ,
                engine=_clean(вывод, кандидат, holder),
            )
        # Оба отказа ниже — отказы САМОГО ХРАНИЛИЩА, а не движка, и в журнал
        # они идут тем же событием `refused` (T238): по журналу обязано быть
        # видно, что агент управляющей компании приходил и получил отказ.
        # Почему наверх это по-прежнему отказ, а не `Outcome` — в
        # `_store_refuses`.
        if fingerprint(кандидат, DATA_FILES) == прежний_отпечаток:
            raise _store_refuses(
                store,
                tenant=tenant,
                tool=tool,
                base_version=base_version,
                note=note,
                refusal=ChecklistError(
                    f"Правка ничего не изменила в методике: отпечаток данных остался прежним "
                    f"({прежний_отпечаток}). Новая версия с тем же содержимым записала бы в "
                    f"журнал правку, которой не было",
                    refusal="edit_changed_nothing",
                    params={"fingerprint": прежний_отпечаток},
                ),
            )
        version = compose(кандидат, DATA_FILES)
        цель = _versions_root(store) / _check_version(version)
        if цель.exists():
            raise _store_refuses(
                store,
                tenant=tenant,
                tool=tool,
                base_version=base_version,
                note=note,
                refusal=_occupied(store, base_version=base_version, version=version),
            )
        цель.parent.mkdir(parents=True, exist_ok=True)
        os.replace(кандидат, цель)

    сказано = _clean(вывод, кандидат, holder)
    _journal(
        store,
        {
            "tenant": tenant,
            "tool": tool,
            "outcome": "accepted",
            "base_version": base_version,
            "version": version,
            "refusal": None,
            "note": note,
        },
    )
    return Outcome(
        accepted=True,
        status=(
            f"new checklist version {version} stored, validated by the audit engine; "
            f"it is not published yet — the engine still reads {base_version}"
        ),
        base_version=base_version,
        version=version,
        engine=сказано,
    )


def _made_from(store: Store, *, base_version: str, version: str) -> bool:
    """Записано ли в журнале, что ЭТА версия получилась из ЭТОЙ основы.

    Единственное, чем повтор отличается от возврата: имя каталога одинаково у
    обоих (оно считается по содержимому), а событие «из основы X получилась
    версия Y» есть только у настоящего повтора. Журнала может не быть вовсе
    (его стирали руками) — тогда ответ «нет», и вызывающий говорит то, что
    верно в обоих случаях, вместо того чтобы утверждать лишнее.
    """
    return any(
        событие.get("outcome") == "accepted"
        and событие.get("base_version") == base_version
        and событие.get("version") == version
        for событие in read_journal(store)
    )


def _occupied(store: Store, *, base_version: str, version: str) -> ChecklistError:
    """Отказ на занятое имя версии — свой для повтора и свой для возврата (T218).

    Совпадает здесь не запрос, а ПОЛУЧИВШЕЕСЯ состояние: идентификатор версии
    считается по содержимому (D050), поэтому одинаковое содержимое от одного
    набора и одной даты — одно имя каталога. Случая за этим два:

    * **повтор** — ту же правку от той же основы уже применяли, и результат
      лежит под этим именем; делать нечего, и так и сказано;
    * **возврат** — правка приводит методику к состоянию ДРУГОЙ версии, обычно
      предшественника основы: строку карты завели и тут же сняли, пункт
      выключили и включили обратно. Правка при этом НЕ применена, и одно слово
      на оба случая говорило агенту управляющей компании, что работа сделана,
      — хотя строка на месте (T218, issue #166).

    Возврат отказом остаётся: двух каталогов с одним содержимым, набором и
    датой в хранилище быть не может, а состояние, которого просят, в нём уже
    лежит готовой версией. Поэтому отказ называет оба выхода — опубликовать
    эту версию (это и есть откат, D049) или записать состояние под другим
    именем набора.
    """
    if _made_from(store, base_version=base_version, version=version):
        return ChecklistError(
            f"Версия {version} в хранилище уже есть, и получилась она ровно этой правкой от "
            f"версии {base_version}: то же самое уже сделано, повторять нечего. Отпечаток "
            f"считается по данным, поэтому две одинаковые правки — это одна версия, а не две",
            refusal="version_repeated",
            params={"version": version, "base_version": base_version},
        )
    return ChecklistError(
        f"Новой версии не будет, и правка не записана: методика после неё совпадает с версией "
        f"{version}, которая в хранилище уже есть. Это ВОЗВРАТ к её состоянию, а не повтор "
        f"правки — от основы {base_version} правка отличается, но имя версии считается по "
        f"содержимому (D050), и второго каталога с тем же содержимым, набором и датой быть не "
        f"может. Что дальше: чтобы движок считал по этому состоянию, опубликуйте {version} "
        f"инструментом publish_checklist_version — откат делается так; чтобы записать это "
        f"состояние отдельной версией, назовите другой набор аргументом version_name",
        refusal="version_reverted",
        params={"version": version, "base_version": base_version},
    )


def _failed(store: Store, *, tenant: str, tool: str, base_version: str, note: str | None) -> None:
    """Правка, до которой движок не дошёл: версии нет, но событие записано.

    Исход назван `failed`, а не `refused`, потому что это разные события:
    первое чинится на машине, второе — в методике. Слитые в одно слово, они
    отправили бы читающего журнал чинить не то.
    """
    _journal(
        store,
        {
            "tenant": tenant,
            "tool": tool,
            "outcome": "failed",
            "base_version": base_version,
            "version": None,
            "refusal": None,
            "note": note,
        },
    )


def _refused(
    store: Store,
    *,
    tenant: str,
    tool: str,
    base_version: str,
    note: str | None,
    refusal: str,
    engine: str | None = None,
) -> Outcome:
    """Отклонённая правка ДВИЖКОМ: версии нет, но событие записано.

    Отклонённая правка — тоже событие: без неё непонятно, почему методика не
    менялась, хотя её пытались менять.

    Отказы самого хранилища идут не сюда, а в `_store_refuses`: в журнал они
    пишутся тем же событием, а наверх уходят отказом, а не `Outcome`.
    """
    _write_refusal(
        store, tenant=tenant, tool=tool, base_version=base_version, note=note, why=refusal
    )
    return Outcome(
        accepted=False,
        status="the change was refused, no new version was stored",
        base_version=base_version,
        refusal=refusal,
        engine=engine,
    )


def _write_refusal(
    store: Store, *, tenant: str, tool: str, base_version: str, note: str | None, why: str
) -> None:
    """Одна запись `refused` в журнал — общая на оба вида отказа.

    Отдельно от `_refused` потому, что `_refused` делает ДВА дела: пишет
    событие и собирает ответ вызывающему. Событие — свойство хранилища и одно
    на всех; форма ответа — свойство того, кто отказал, и она разная.

    `version` здесь всегда пусто, даже когда имя занятой версии известно
    (`_occupied`): поле означает «версия, которая появилась», а не появилось
    ничего. Имя, поставленное в него, читалось бы через год как запись о
    созданной версии.
    """
    _journal(
        store,
        {
            "tenant": tenant,
            "tool": tool,
            "outcome": "refused",
            "base_version": base_version,
            "version": None,
            "refusal": why,
            "note": note,
        },
    )


def _store_refuses(
    store: Store,
    *,
    tenant: str,
    tool: str,
    base_version: str,
    note: str | None,
    refusal: ChecklistError,
) -> ChecklistError:
    """Отказ САМОГО ХРАНИЛИЩА: записать в журнал и вернуть отказ для `raise` (T238).

    Два отказа хранилища — пустая правка и занятое имя версии — уходили наверх
    мимо журнала, хотя рядом стояло объяснение, почему отклонённую правку
    записывать надо. По журналу не было видно, что агент управляющей компании
    приходил и получил отказ; у возврата (T218) это особенно дорого — методика
    осталась в состоянии, из которого её пытались вывести, и следа попытки не
    оставалось вовсе.

    **Наверх это по-прежнему отказ, а не `Outcome(accepted=False)`**, и это
    решение, а не экономия правки. Три причины:

    * `Outcome` объявлен как ВЕРДИКТ ДВИЖКА («версия записана» либо «движок эту
      методику не принял»). Здесь движок не сказал ничего — отказало хранилище,
      и по одному полю `accepted` эти два случая не различить;
    * ответ агенту от превращения стал бы ХУЖЕ, а не лучше: `checklist_tools`
      пересказывает отклонённую правку словами «Движок сказал: …», и отказ
      хранилища получил бы неверного автора — на блоке, где отказ обязан
      называть причину правдиво;
    * для вызывающего снаружи ничего не меняется: `_accepted` и так превращает
      отклонённый `Outcome` в `ChecklistError`. То есть менять контракт
      пришлось бы ради одинакового наблюдаемого поведения.

    Возвращается отказ, а не поднимается здесь: `raise _store_refuses(...)` на
    месте вызова оставляет ход управления видимым глазом.
    """
    _write_refusal(
        store, tenant=tenant, tool=tool, base_version=base_version, note=note, why=str(refusal)
    )
    return refusal


def _bot_blind_spot(store: Store) -> str | None:
    """Почему бот НЕ увидит публикацию в этом хранилище, — или `None`, если увидит.

    С волны 3 (#423) бот берёт издание новой проверки из указателя `current` самого
    чек-листа в хранилище (`bot_checklists.available` / `source_for`), а не из
    `AUDIT_DATA_DIR`: переставленный указатель доходит до новых проверок, где бы ни
    лежал `AUDIT_DATA_DIR`. Поэтому «`AUDIT_DATA_DIR` не равен указателю» — больше не беда.
    Беда в двух случаях, и только они здесь отказ:

    * хранилище, в которое пишет эта правка, — не то, что названо в `MCP_CHECKLIST_STORE`
      окружения процесса: бот читает названное там, и публикация лежала бы в стороне;
    * чек-лист хранилище не знает (`known`) или у него нет указателя-каталога: бот при
      таком хранилище откатывается на «один `bizdev` из `AUDIT_DATA_DIR`» и издания не
      увидит.

    Переменная не задана вовсе — говорить за бота нечем, и это не отказ: сам сервер без неё
    правку методики не принимает, а в тестах её нет.
    """
    named = (os.environ.get(CHECKLIST_STORE_VAR) or "").strip()
    if named and os.path.realpath(os.path.expanduser(named)) != os.path.realpath(store.root):
        _to_log(
            "бот читает другое хранилище",
            MCP_CHECKLIST_STORE=Path(named),
            this_store=store.root,
        )
        return "store_differs"
    if (store.space, store.code) not in known(store.root) or not _link(store).is_dir():
        _to_log("бот не найдёт чек-лист в хранилище", store=store.root, checklist=store.home)
        return "checklist_unknown"
    return None


def publish(
    store: Store, *, tenant: str, version: str, expected_current: str | None = None
) -> dict[str, object]:
    """Publish under the same lock as edits so the next base is unambiguous."""
    with _edit_lock(store):
        if expected_current is not None and expected_current != current_version(store):
            raise ChecklistError("Published edition changed", refusal="edit_stale")
        return _publish(store, tenant=tenant, version=version)


def _publish(store: Store, *, tenant: str, version: str) -> dict[str, object]:
    """Сделать версию действующей: перестановка указателя, а не перезапись методики.

    Отказ, если бот публикации НЕ увидит: хранилище, куда пишет правка, — не то, что
    названо в `MCP_CHECKLIST_STORE`, или чек-листа в нём бот не найдёт (`_bot_blind_spot`).
    Публикация, которой никто не увидит, — молчаливый сбой худшего вида: агент говорит
    «опубликовано», а проверки продолжают считаться по прежней методике.

    `AUDIT_DATA_DIR` отказом больше не служит. С волны 3 новая проверка берёт издание из
    указателя хранилища, а не из этого каталога; ручная правка файлов в `AUDIT_DATA_DIR`,
    наоборот, в новые проверки уже не попадает (docs/10-checklist-configuration.md).
    """
    прежняя = _ensure(store)
    цель = _version_dir(store, version)
    # Сторож стоит над КАЖДЫМ чек-листом: бот читает из хранилища не только применённый к
    # проду, но и всё, что открыто галочкой «в боте».
    в_проде = applied(store.root) == (store.space, store.code)
    причина = _bot_blind_spot(store)
    if причина is not None:
        raise ChecklistError(
            f"Бот не увидит эту публикацию: он читает издания из указателя «{CURRENT_LINK}» "
            f"чек-листа в хранилище, названном в MCP_CHECKLIST_STORE, а здесь "
            + (
                "правка пишет в другое хранилище, чем названо в окружении процесса. "
                if причина == "store_differs"
                else "хранилище этот чек-лист не знает или указателя у него нет. "
            )
            + f"Публикация переставила бы указатель, а проверки продолжили бы считаться по "
            f"прежней методике. {IN_LOG}",
            refusal="bot_cannot_see_store",
            params={"link": CURRENT_LINK},
        )
    card = read_meta(store)
    if card is not None and card.state == DRAFT:
        from src.domain.checklist_store import count_violations

        if count_violations(цель) == 0:
            raise ChecklistError(
                "An empty checklist cannot be opened for inspections",
                refusal="no_violation_items",
                params={"code": store.code},
            )
    _point_at(store, цель.name)
    if card is not None and card.state == DRAFT:
        from dataclasses import replace

        settle_inherited_access(store)
        write_meta(store, replace(card, state=ACTIVE, in_bot=True))
    _journal(
        store,
        {
            "tenant": tenant,
            "tool": "publish_checklist_version",
            "outcome": "accepted",
            "base_version": прежняя,
            "version": цель.name,
            "refusal": None,
            "note": None,
        },
    )
    # Что именно случилось, зависит от того, применён ли чек-лист к проду, и
    # ответ обязан это различать: «движок теперь читает это» и «издание
    # опубликовано внутри чек-листа, которым сейчас не считают» — разные
    # новости, и вторая, сказанная первыми словами, была бы неправдой.
    стало = (
        f"checklist version {цель.name} is now the one the audit engine reads"
        if в_проде
        else (
            f"checklist version {цель.name} is now the published edition of checklist "
            f"{store.code}, which is not the one applied to production"
        )
    )
    return {
        "published": цель.name,
        "previous": прежняя,
        "checklist": store.code,
        "applied_to_production": в_проде,
        "status": (
            f"{стало}; inspections already scored stay on their own version and are not "
            f"recalculated"
        ),
    }
