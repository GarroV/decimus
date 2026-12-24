"""Состояние проверки: чтение, старт и собственные поля блока.

Состояние — файл `inspection.json` в папке на чат (решение D007). Открывает его
только этот блок; остальные ходят через функции отсюда, чтобы переезд на базу
был заменой одного слоя, а не переписыванием бота.

Часть полей ведёт движок (шапка и записи), часть — блок: языки интерфейса и
речи, версия методики, арендатор. Свои поля лежат в том же файле под ключом
`domain`: проверка должна быть одним объектом, иначе половина её сведений
потеряется при первом же переносе. Движок чужие ключи не трогает — он читает
файл целиком и целиком же пишет обратно.
"""

from __future__ import annotations

# fcntl есть только в POSIX. Продукт работает в linux-контейнере (решение D003),
# разработка — на macOS; отдельной ветки под Windows у блока нет намеренно.
import fcntl
import json
import logging
import os
import re
import tempfile
import time
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from src.domain.log_ids import log_id

from . import edition
from .checklist import checklist_version
from .config import DEFAULT_LANG, Settings, check_environment
from .engine import DOMAIN_KEY, option, run_audit, state_file
from .errors import (
    ChecklistVersionMismatch,
    DomainError,
    InspectionNotStarted,
    ValidationError,
)
from .kinds import kind_title
from .measurement_sets import read_sets
from .models import REPORT_LANGS, SOURCES, Finding, InfoAnswer, Inspection, Suggestion
from .technical import manifest as technical_manifest
from .technical import read_answers
from .tenants import HQ_TENANT, canonical_tenant
from .timing import duration_seconds, parse_timestamp, utc_now

logger = logging.getLogger(__name__)

#: `schema` — чтобы будущий переезд состояния (в том числе в базу) видел, какой
#: формы данные ему достались. Сам ключ со сведениями, которых у движка нет
#: (`DOMAIN_KEY`), живёт в `engine` рядом с именем файла проверки: оттуда его
#: читает и `edition`, которому разбор всей проверки не нужен.
SCHEMA = 1

#: Источники записей внутри блока `domain`: номер записи → значение из `SOURCES`
#: (решение D044). Отдельным словарём, а не полем внутри записи движка: записи
#: ведёт движок, и дописывать в его структуры свои ключи — способ однажды их
#: потерять. Здесь же они переживают слив в базу вместе со всей проверкой, тогда
#: как заметки бота обнуляются на старте следующей проверки того же чата.
SOURCES_KEY = "sources"

#: Сырые слова аудитора к записям (задача T183): номер записи → строка ровно
#: такая, какой она пришла в разбор. Лежит рядом с источниками и предложениями,
#: по той же причине: это свойство самой записи, а не переписки, и оно обязано
#: пережить слив в базу вместе со всей проверкой. Заметки бота для этого не
#: годятся — они обнуляются на старте следующей проверки того же чата.
WORDS_KEY = "words"

#: Показание термометра к записям (#836): номер записи → °C, число, которое
#: аудитор подтвердил или исправил. Лежит рядом с источниками и словами по той
#: же причине: свойство самой записи, переживает слив в базу вместе с проверкой.
#: Нет ключа — замера у записи нет.
READINGS_KEY = "readings"

#: Предложения системы к записям (решение D077, задача T181): номер записи →
#: `{code, level, zone, confidence?}`. Лежит рядом с источниками и по той же
#: причине: это свойство самой записи, а не переписки, и оно обязано пережить
#: слив в базу вместе со всей проверкой. Второго способа хранить его не
#: заводится намеренно — два способа расходятся, и расхождение видно не будет.
SUGGESTIONS_KEY = "suggestions"

#: След перестановок отметки версии: список записей `{from, to, at}`. Лежит в
#: самой проверке, а не в журнале процесса, потому что отвечать «по какой
#: методике это считали» придётся через месяцы — и отвечать по файлу проверки,
#: который к тому времени уже уехал в базу, а не по логам стенда.
HISTORY_KEY = "version_history"

#: Арендатор по умолчанию. Функций мультиарендности в MVP нет (решение D005),
#: но поле есть с первого дня: задним числом его в готовые проверки не вписать.
DEFAULT_TENANT = HQ_TENANT

LANG_CODE = re.compile(r"^[a-z]{2}$")

#: Ожидание блокировки состояния. Столько же ждёт движок — разные значения
#: означали бы, что при заторе первым сдаётся тот, кто просто медленнее.
LOCK_TIMEOUT_SEC = 30.0


def _clean_lang(value: str, field: str) -> str:
    """Язык — параметр, но не любая строка: в состояние идёт код вида `ru`."""
    lang = (value or "").strip().lower()
    if not LANG_CODE.match(lang):
        raise ValidationError(
            f"Язык «{value}» для поля «{field}» не похож на код языка: нужен код из двух букв, "
            f"например ru или en"
        )
    return lang


@contextmanager
def state_lock(path: Path) -> Iterator[None]:
    """Та же блокировка, что берёт движок: файл `<состояние>.lock`, `flock`.

    Протокол приходится повторять, а не переиспользовать: движок вызывается
    подпроцессом и своих функций наружу не отдаёт. Разойтись эти две реализации
    не могут — блокировка опознаётся по имени файла, а не по коду.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.parent / (path.name + ".lock")
    with lock_path.open("a+") as fh:
        deadline = time.time() + LOCK_TIMEOUT_SEC
        while True:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.time() > deadline:
                    raise DomainError(
                        f"Состояние {path} занято другим процессом дольше "
                        f"{LOCK_TIMEOUT_SEC:g} с — запись отменена"
                    ) from None
                time.sleep(0.01)
        try:
            yield
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def _write_atomic(path: Path, raw: Mapping[str, Any]) -> None:
    """Временный файл рядом, fsync, `os.replace` — как пишет движок.

    Запись поверх файла оставляла обрезанный JSON, когда альбом приходил
    несколькими кадрами разом.
    """
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".inspection-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(raw, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _read_raw(path: Path) -> dict[str, Any]:
    try:
        data: Any = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise DomainError(
            f"Состояние проверки испорчено и прочитать его нельзя: {path} ({exc}). "
            f"Файл не тронут — разбирать руками"
        ) from exc
    if not isinstance(data, dict):
        raise DomainError(f"Состояние проверки не похоже на проверку: {path}")
    return data


def patch_domain_block(path: Path, values: Mapping[str, Any]) -> None:
    """Дописать поля блока в состояние, не трогая того, что ведёт движок."""
    with state_lock(path):
        raw = _read_raw(path)
        block = dict(raw.get(DOMAIN_KEY) or {})
        block.update(values)
        raw[DOMAIN_KEY] = block
        _write_atomic(path, raw)


def read_sources(raw: Mapping[str, Any], path: Path) -> dict[int, str]:
    """Источники записей из блока `domain`. Непонятное значение — отказ.

    Прочитанное «неизвестно что» уехало бы в базу как источник записи и стало бы
    там неотличимо от настоящего: раз значение нельзя объяснить, лучше отказать.
    """
    block: Mapping[str, Any] = raw.get(DOMAIN_KEY) or {}
    result: dict[int, str] = {}
    for key, value in dict(block.get(SOURCES_KEY) or {}).items():
        try:
            n = int(key)
        except (TypeError, ValueError):
            raise DomainError(
                f"Номер записи «{key}» в источниках {path} не похож на число"
            ) from None
        if value not in SOURCES:
            raise DomainError(f"Источник «{value}» записи #{n} в {path} не из {SOURCES}")
        result[n] = str(value)
    return result


def remember_source(path: Path, n: int, source: str) -> None:
    """Записать источник записи №`n`. Пустой источник не пишется: он и так пуст."""
    if not source:
        return
    with state_lock(path):
        raw = _read_raw(path)
        block = dict(raw.get(DOMAIN_KEY) or {})
        sources = dict(block.get(SOURCES_KEY) or {})
        sources[str(n)] = source
        block[SOURCES_KEY] = sources
        raw[DOMAIN_KEY] = block
        _write_atomic(path, raw)


def forget_source(path: Path, n: int) -> None:
    """Запись удалена — источник больше не о чём. Неизвестный номер не отказ."""
    with state_lock(path):
        raw = _read_raw(path)
        block = dict(raw.get(DOMAIN_KEY) or {})
        sources = dict(block.get(SOURCES_KEY) or {})
        if sources.pop(str(n), None) is None:
            return
        block[SOURCES_KEY] = sources
        raw[DOMAIN_KEY] = block
        _write_atomic(path, raw)


def read_words(raw: Mapping[str, Any], path: Path) -> dict[int, str]:
    """Сырые слова аудитора из блока `domain`. Непонятное значение — отказ.

    Тот же довод, что у `read_sources` и `read_suggestions`: прочитанное
    «неизвестно что» уехало бы в выборку, по которой управляющая компания правит
    боевой список слов, и стало бы там неотличимо от настоящей речи человека.
    Отсутствие ключа отказом не является — так выглядят проверки, начатые до
    T183.
    """
    block: Mapping[str, Any] = raw.get(DOMAIN_KEY) or {}
    result: dict[int, str] = {}
    for key, value in dict(block.get(WORDS_KEY) or {}).items():
        try:
            n = int(key)
        except (TypeError, ValueError):
            raise DomainError(f"Номер записи «{key}» в словах {path} не похож на число") from None
        if not isinstance(value, str):
            raise DomainError(
                f"Слова аудитора к записи #{n} в {path} не похожи на речь: ожидается строка, "
                f"а лежит «{value!r}»"
            )
        result[n] = value
    return result


def remember_words(path: Path, n: int, words: str) -> None:
    """Записать слова аудитора к записи №`n`. Пустых слов не бывает: молчание не речь.

    Записывается ПОСЛЕ движка, вторым обращением к файлу, как источник и
    предложение: собственный вызов до движка приписал бы слова записи, которой
    движок ещё не сделал.
    """
    if not words:
        return
    with state_lock(path):
        raw = _read_raw(path)
        block = dict(raw.get(DOMAIN_KEY) or {})
        stored = dict(block.get(WORDS_KEY) or {})
        stored[str(n)] = words
        block[WORDS_KEY] = stored
        raw[DOMAIN_KEY] = block
        _write_atomic(path, raw)


def forget_words(path: Path, n: int) -> None:
    """Запись удалена — её слова тоже. Неизвестный номер не отказ.

    Чужой записи оставленные слова достаться не могут — движок номера не
    переиспользует, в состоянии живёт счётчик `seq`, — но в выборке, по которой
    управляющая компания правит список слов (D077), они стали бы мусором: речью
    о нарушении, которого в проверке уже нет.

    Соседние `forget_source` и `forget_suggestion` объясняли себя тем, что номер
    после удаления освобождается. Это было неверно, и с T221 довод у всех трёх
    один и тот же — тот, что выше.
    """
    with state_lock(path):
        raw = _read_raw(path)
        block = dict(raw.get(DOMAIN_KEY) or {})
        stored = dict(block.get(WORDS_KEY) or {})
        if stored.pop(str(n), None) is None:
            return
        block[WORDS_KEY] = stored
        raw[DOMAIN_KEY] = block
        _write_atomic(path, raw)


def read_readings(raw: Mapping[str, Any], path: Path) -> dict[int, float]:
    """Показания термометра из блока `domain`. Непонятное значение — отказ.

    Тот же довод, что у `read_words`: прочитанное «неизвестно что» показалось бы
    аудитору температурой на фото. Отсутствие ключа отказом не является.
    """
    block: Mapping[str, Any] = raw.get(DOMAIN_KEY) or {}
    result: dict[int, float] = {}
    for key, value in dict(block.get(READINGS_KEY) or {}).items():
        try:
            n = int(key)
        except (TypeError, ValueError):
            raise DomainError(
                f"Номер записи «{key}» в показаниях {path} не похож на число"
            ) from None
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise DomainError(
                f"Показание к записи #{n} в {path} не похоже на температуру: "
                f"ожидается число, а лежит «{value!r}»"
            )
        result[n] = float(value)
    return result


def remember_reading(path: Path, n: int, reading_c: float | None) -> None:
    """Записать показание записи №`n`; `None` снимает его (замера у записи нет)."""
    with state_lock(path):
        raw = _read_raw(path)
        block = dict(raw.get(DOMAIN_KEY) or {})
        stored = dict(block.get(READINGS_KEY) or {})
        if reading_c is None:
            if stored.pop(str(n), None) is None:
                return
        else:
            stored[str(n)] = reading_c
        block[READINGS_KEY] = stored
        raw[DOMAIN_KEY] = block
        _write_atomic(path, raw)


def check_confidence(value: Any, where: str) -> float | None:
    """Уверенность системы: доля от нуля до единицы либо ничего.

    Одна проверка на запись и на чтение намеренно: разойдись они, файл принял бы
    то, чего потом не прочитать, — и заметить это было бы негде.

    Чужая шкала (проценты вместо доли) отказывается по существу, а не из
    придирчивости: по этой величине управляющая компания ставит порог отбора
    предложений, и одна строка в процентах обесценивает выборку целиком.
    """
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValidationError(
            f"Уверенность системы {where} — «{value!r}», а ожидается доля от 0 до 1"
        )
    share = float(value)
    if not 0.0 <= share <= 1.0:
        raise ValidationError(
            f"Уверенность системы {where} равна {share} — это не доля от 0 до 1. "
            f"Чужая шкала (проценты вместо доли) обесценила бы порог отбора предложений "
            f"для управляющей компании на всей выборке разом"
        )
    return share


def read_suggestions(raw: Mapping[str, Any], path: Path) -> dict[int, Suggestion]:
    """Предложения системы из блока `domain`. Непонятное значение — отказ.

    Тот же довод, что у `read_sources`: прочитанное «неизвестно что» уехало бы в
    базу и стало бы там неотличимо от настоящего предложения, а по этой выборке
    управляющая компания правит боевой список слов (D077). Отсутствие ключа
    отказом не является — так выглядят проверки, начатые до T181.
    """
    block: Mapping[str, Any] = raw.get(DOMAIN_KEY) or {}
    result: dict[int, Suggestion] = {}
    for key, value in dict(block.get(SUGGESTIONS_KEY) or {}).items():
        try:
            n = int(key)
        except (TypeError, ValueError):
            raise DomainError(
                f"Номер записи «{key}» в предложениях {path} не похож на число"
            ) from None
        if not isinstance(value, Mapping):
            raise DomainError(
                f"Предложение к записи #{n} в {path} не похоже на предложение: "
                f"ожидается пункт, класс и зона, а лежит «{value!r}»"
            )
        code = str(value.get("code") or "")
        if not code:
            raise DomainError(f"В предложении к записи #{n} в {path} не назван пункт методики")
        try:
            confidence = check_confidence(value.get("confidence"), f"в записи #{n} в {path}")
        except ValidationError as exc:
            raise DomainError(str(exc)) from exc
        result[n] = Suggestion(
            code=code,
            level=str(value.get("level") or ""),
            zone=str(value.get("zone") or ""),
            confidence=confidence,
        )
    return result


def remember_suggestion(path: Path, n: int, suggested: Suggestion | None) -> None:
    """Записать предложение системы к записи №`n` (D077, T181).

    Предложения нет — не пишется ничего: `None` и есть «система не предлагала»,
    и пустая тройка в файле выглядела бы её ответом.

    Записывается ПОСЛЕ движка, вторым обращением к файлу, как и источник записи.
    Дороже одного обращения, но честнее: складывать своё в структуры движка —
    способ однажды их потерять, а собственный вызов до движка записал бы
    предложение к записи, которой движок ещё не сделал.
    """
    if suggested is None:
        return
    with state_lock(path):
        raw = _read_raw(path)
        block = dict(raw.get(DOMAIN_KEY) or {})
        suggestions = dict(block.get(SUGGESTIONS_KEY) or {})
        stored: dict[str, Any] = {
            "code": suggested.code,
            "level": suggested.level,
            "zone": suggested.zone,
        }
        # Ключ не пишется вовсе, когда уверенности нет: `null` в файле и
        # отсутствие ключа означали бы одно и то же, а два способа сказать одно
        # и то же — два способа его прочитать по-разному.
        if suggested.confidence is not None:
            stored["confidence"] = suggested.confidence
        suggestions[str(n)] = stored
        block[SUGGESTIONS_KEY] = suggestions
        raw[DOMAIN_KEY] = block
        _write_atomic(path, raw)


def forget_suggestion(path: Path, n: int) -> None:
    """Запись удалена — предложение к ней тоже. Неизвестный номер не отказ.

    Довод здесь до T221 стоял неверный: будто номер после удаления
    освобождается и предложение досталось бы следующей записи. Движок номера
    не переиспользует — счётчик `seq` живёт в состоянии и только растёт,
    удаление его не опускает (`engine/audit.py`, `cmd_drop` счётчика не
    трогает). Проверено запуском: записи 1-3, снятие 3 и 2 — счётчик остался
    на 3, следующая запись получила 4, а после снятия всех — 5.

    Оговорка про состояние СТАРОГО поколения, где ключа `seq` нет вовсе, с T295
    снята: `load_state` выводит счётчик при чтении из уже выданных номеров
    (`engine/audit.py`, `raise_seq`), и первая же меняющая команда уносит его в
    файл. Проверено запуском на таком состоянии: записи 1-3 без ключа `seq`,
    снятие 3 и 2 — после первого же снятия в файле стоит `seq` 3, следующая
    запись получила 4. То есть номер не переиспользуется и там.

    Чистка от этого не лишняя, но нужна по другой причине, той же, что у
    соседних `forget_source` и `forget_words`: предложение к записи, которой в
    проверке больше нет, — мусор внутри самой проверки. Проверка едет дальше
    одним объектом, и хранить в ней сведения о снятом нарушении значит
    рассказывать о ней неправду.
    """
    with state_lock(path):
        raw = _read_raw(path)
        block = dict(raw.get(DOMAIN_KEY) or {})
        suggestions = dict(block.get(SUGGESTIONS_KEY) or {})
        if suggestions.pop(str(n), None) is None:
            return
        block[SUGGESTIONS_KEY] = suggestions
        raw[DOMAIN_KEY] = block
        _write_atomic(path, raw)


def _finding(
    raw: Mapping[str, Any],
    sources: Mapping[int, str],
    suggestions: Mapping[int, Suggestion],
    words: Mapping[int, str],
    readings: Mapping[int, float] | None = None,
) -> Finding:
    photos = [p for p in (raw.get("photos") or []) if p]
    if not photos and raw.get("photo"):
        photos = [str(raw["photo"])]  # старая форма записи: одно фото строкой
    return Finding(
        n=int(raw["n"]),
        code=str(raw.get("qid") or ""),
        level=str(raw.get("level") or ""),
        zone=str(raw.get("zone") or ""),
        text=str(raw.get("evidence") or ""),
        comment=str(raw.get("comment") or ""),
        photos=[str(p) for p in photos],
        zone_unusual=bool(raw.get("zone_unusual")),
        # Пометка повтора лежит в самой записи движка: цену за неё назначает
        # он же (D191). Её отсутствие — «не отмечено»: у проверок, записанных
        # до правила, отметить повтор было нечем (#359).
        repeat=bool(raw.get("repeat")),
        source=sources.get(int(raw["n"]), ""),
        words=words.get(int(raw["n"]), ""),
        reading_c=(readings or {}).get(int(raw["n"])),
        # Предложение разворачивается в четыре поля здесь, а не на границе с
        # базой: слив берёт их с записи по имени, и вложенный объект пришлось бы
        # разбирать в чужом блоке.
        suggested_code=suggested.code if (suggested := suggestions.get(int(raw["n"]))) else "",
        suggested_level=suggested.level if suggested else "",
        suggested_zone=suggested.zone if suggested else "",
        suggested_confidence=suggested.confidence if suggested else None,
    )


def read_info(raw: Mapping[str, Any]) -> dict[str, InfoAnswer]:
    """Информационная часть проверки: код пункта → ответ с кадрами (T179).

    Поле бывает двух форм, и обе законные. С T172 это пара «текст + кадры», до
    неё — просто строка: состояние это обычный JSON на диске, и проверки,
    начатые раньше, приходят какими есть. Отказаться читать строку значило бы
    объявить такую проверку битой и лишить аудитора способа её завершить.

    Форму приводит к одной и движок (`engine/report.py: info_field`) — иначе
    поле старой проверки читалось бы в одном месте и терялось в другом. Второй
    копии правила тут не избежать: движок читает тот же файл сам, а импортировать
    его продукту запрещено контрактом границ.

    Непонятная форма отказом не становится: печатать нечего, а уронить из-за неё
    подсчёт оценки — цена, несопоставимая с потерей одного текстового поля.
    """
    result: dict[str, InfoAnswer] = {}
    for code, value in dict(raw.get("info") or {}).items():
        if isinstance(value, Mapping):
            text = str(value.get("text") or "")
            photos = [str(p) for p in (value.get("photos") or []) if p]
        else:
            text, photos = str(value or ""), []
        result[str(code)] = InfoAnswer(code=str(code), text=text, photos=photos)
    return result


def _inspection(chat_id: int, raw: Mapping[str, Any], path: Path) -> Inspection:
    meta: Mapping[str, Any] = raw.get("meta") or {}
    block: Mapping[str, Any] = raw.get(DOMAIN_KEY) or {}
    sources = read_sources(raw, path)
    suggestions = read_suggestions(raw, path)
    words = read_words(raw, path)
    readings = read_readings(raw, path)
    return Inspection(
        chat_id=chat_id,
        unit=str(meta.get("unit") or ""),
        # Вид проверки — КОД, и лежит он в блоке, а не в шапке движка (T152).
        # В шапке (`meta.type`) стоит перевод этого кода на язык отчёта: её
        # печатает движок партнёру, и читать оттуда обратно нельзя — там уже
        # формулировка, а формулировки переводятся и правятся, коды нет.
        kind=str(block.get("kind") or ""),
        date=str(meta.get("date") or ""),
        # Язык отчёта хранится там, откуда его берёт сборка отчёта, — в шапке
        # движка. Второй копии у блока нет намеренно: разошлись бы.
        report_lang=str(meta.get("lang") or DEFAULT_LANG),
        ui_lang=str(block.get("ui_lang") or DEFAULT_LANG),
        speech_lang=str(block.get("speech_lang") or DEFAULT_LANG),
        checklist_version=str(block.get("checklist_version") or ""),
        checklist_code=str(block.get("checklist_code") or edition.DEFAULT_CODE),
        tenant=canonical_tenant(str(block.get("tenant") or DEFAULT_TENANT)),
        city=str(meta.get("city") or ""),
        partner=str(meta.get("partner") or ""),
        contact=str(meta.get("contact") or ""),
        auditor=str(meta.get("auditor") or ""),
        findings=[
            _finding(f, sources, suggestions, words, readings) for f in (raw.get("findings") or [])
        ],
        info=read_info(raw),
        run_id=str(block.get("run_id") or ""),
        started_at=parse_timestamp(block.get("started_at")),
        finished_at=parse_timestamp(block.get("finished_at")),
        finding_history=list(block.get("finding_history") or []),
        measurement_sets=read_sets(block.get("measurement_sets")),
        technical_enabled=block.get("technical_enabled") is True,
        technical_checks=read_answers(block.get("technical_checks")),
        technical_snapshot=block.get("technical_snapshot"),
    )


def read_state(chat_id: int, settings: Settings) -> Inspection | None:
    path = state_file(chat_id, settings)
    if not path.is_file():
        return None
    return _inspection(chat_id, _read_raw(path), path)


def get_state(chat_id: int) -> Inspection | None:
    """Проверка этого чата или `None`, если она не начата."""
    return read_state(chat_id, check_environment())


def start_inspection(
    chat_id: int,
    unit: str,
    kind: str,
    report_lang: str,
    *,
    ui_lang: str = DEFAULT_LANG,
    speech_lang: str = DEFAULT_LANG,
    date: str | None = None,
    city: str = "",
    partner: str = "",
    contact: str = "",
    auditor: str = "",
    tenant: str = DEFAULT_TENANT,
    checklist_code: str | None = None,
) -> Inspection:
    """Начать проверку в чате.

    `checklist_code` — чек-лист из открытых в боте (волна 3). Не назван —
    годится, только если открыт ровно один; назван закрытый — отказ.

    Существующее состояние движок затирает целиком и молча — спрашивать
    аудитора «продолжить или начать заново» обязан бот (задача T052), поэтому
    здесь такой защиты нет. Дату по умолчанию (сегодня) ставит движок.
    """
    settings = check_environment()
    # Вид проверки приходит КОДОМ и кодом же остаётся в проверке (T152). В
    # шапку движка уходит перевод: её он печатает партнёру, и подставить слово
    # больше негде — состояние он читает сам. Перевод берётся по языку ОТЧЁТА,
    # то есть по тому же `meta.lang`, с которым движок эту шапку и напечатает,
    # поэтому сопоставлять там строки не с чем и незачем.
    #
    # Отказ на неизвестном коде идёт ДО движка: иначе проверка окажется
    # начатой, а связать её вид будет не с чем.
    #
    # Язык отчёта проверяется здесь же и первым, хотя его проверяет и движок:
    # без слова на этом языке шапку не заполнить, а отказ «вид проверки не
    # заведён на языке sr» объясняет человеку не то, что он сделал не так.
    lang = report_lang.strip().lower()
    if lang not in REPORT_LANGS:
        raise ValidationError(
            f"Язык отчёта «{report_lang}» в методике не заведён. "
            f"Доступны: {', '.join(REPORT_LANGS)}"
        )
    # Вид проверки уезжает движку КОДОМ, а не словом (T177): слово, записанное
    # в шапку при заведении, невозможно перевести при печати на другом языке —
    # именно так партнёр получал в русском письме английское слово. Перевод
    # делает движок, по тому языку, на котором печатает.
    #
    # Язык всё равно проверяется здесь и первым: без заведённого языка отказ
    # придёт от движка и объяснит человеку не то, что он сделал не так.
    kind_title(kind, lang)
    args = [
        "init",
        option("unit", unit),
        option("kind", kind),
        option("lang", lang),
        option("city", city),
        option("partner", partner),
        option("contact", contact),
        option("auditor", auditor),
    ]
    if date is not None:
        args.append(option("date", date))
    # Снимок методики снимается ДО отметки и отметкой становится то издание,
    # которым опознан сам снимок (T169). Иначе между «посчитать издание» и
    # «скопировать каталог» помещается публикация, и проверка оказалась бы
    # помечена одним изданием, а её снимок был бы другим.
    #
    # Снимок не сняли — проверка всё равно начинается: она вернётся к поведению
    # T148 (сверка на подсчёте), а не пустить аудитора на точку из-за неполадки
    # с диском дороже. Отметка при этом честная — издание действующей методики.
    from .bot_checklists import pick

    выбран = pick(settings, checklist_code, tenant=tenant)
    # Каталог издания разворачивается ОДИН раз: публикация переставляет
    # указатель, и снимок со стартом движка иначе могли бы взять разные издания.
    # Без хранилища это `AUDIT_DATA_DIR` — поведение до волны 3 не меняется.
    источник = Path(os.path.realpath(выбран.source))
    version = edition.keep(settings, выбран.code, источник)
    init_settings = replace(settings, data_dir=источник)
    technical_checks = technical_manifest(источник)
    # Свои языки проверяем до вызова: иначе проверка окажется начатой, а поля
    # блока — нет, и состояние останется наполовину заполненным.
    block = {
        "schema": SCHEMA,
        "chat_id": chat_id,
        "tenant": tenant,
        "kind": kind,
        "checklist_version": version,
        "checklist_code": выбран.code,
        "ui_lang": _clean_lang(ui_lang, "язык интерфейса"),
        "speech_lang": _clean_lang(speech_lang, "язык речи аудитора"),
        # Личность проверки (D392): по ней память бота узнаёт, что проверку
        # начали заново, и не отдаёт новой предложения и слова старой.
        "run_id": uuid.uuid4().hex,
        "technical_enabled": bool(technical_checks),
    }
    run_audit(args, chat_id=chat_id, settings=init_settings, create=True)
    block["started_at"] = utc_now().isoformat()
    patch_domain_block(state_file(chat_id, settings), block)
    started = read_state(chat_id, settings)
    if started is None:
        raise DomainError(
            f"Движок отчитался об успехе, но состояния нет: {state_file(chat_id, settings)}"
        )
    return started


def finish_inspection(chat_id: int, run_id: str, finished_at: datetime) -> Inspection:
    """Commit the first successful finish, rejecting a replaced inspection.

    The caller captures its candidate before report construction, but commits
    only after delivery succeeds. Historical states keep both timestamps unknown.
    """
    path = state_file(chat_id, check_environment())
    with state_lock(path):
        raw = _read_raw(path)
        block = dict(raw.get(DOMAIN_KEY) or {})
        if block.get("run_id", "") != run_id:
            raise DomainError("Сменился запуск проверки во время завершения")
        from .technical import completion_required, snapshot

        technical = snapshot(chat_id)
        if completion_required() and technical["required_pending"]:
            from .technical import TechnicalRefused

            raise TechnicalRefused("pending")
        if technical["enabled"]:
            block["technical_snapshot"] = technical
        started_at = parse_timestamp(block.get("started_at"))
        if started_at is not None and block.get("finished_at") is None:
            end = parse_timestamp(finished_at)
            if end is None:
                raise ValidationError("Не задано время завершения")
            try:
                duration_seconds(started_at, end)
            except ValueError as exc:
                raise DomainError(str(exc)) from exc
            block["finished_at"] = end.isoformat()
            raw[DOMAIN_KEY] = block
            _write_atomic(path, raw)
        return _inspection(chat_id, raw, path)


def set_report_lang(chat_id: int, lang: str) -> Inspection:
    """Назначить язык отчёта начатой проверки (D415). Единственный способ его сменить.

    Новый интерфейс выбирает язык отчёта отдельно на старте; при завершении
    его можно изменить. Бот спрашивает язык при готовности проверки. Хранится он
    по-прежнему в шапке движка (`meta.lang`) — оттуда его берёт сборка отчёта, —
    а правит его сам движок (`meta --lang`), блок второй копии не заводит.

    Свободный текст проверки при этом не переводится (D416): формулировки
    остаются на языке чек-листа, а на это в отчёте есть пометка.

    Язык вне `REPORT_LANGS` — отказ ДО движка, по той же причине, что и на старте:
    без слова на этом языке шапку не заполнить.
    """
    from .handover import guard_writable  # handover сам читает `state_lock` отсюда

    guard_writable(chat_id)
    code = lang.strip().lower()
    if code not in REPORT_LANGS:
        raise ValidationError(
            f"Язык отчёта «{lang}» в методике не заведён. Доступны: {', '.join(REPORT_LANGS)}"
        )
    settings = check_environment()
    current = read_state(chat_id, settings)
    if current is None:
        raise InspectionNotStarted(
            f"В этом чате проверка не начата — нет {state_file(chat_id, settings)}. "
            f"Язык отчёта назначать некому"
        )
    # Вид проверки печатается на языке отчёта по коду: без перевода на новый
    # язык отказ придёт при сборке, а не здесь, где человек ещё выбирает.
    if current.kind:
        kind_title(current.kind, code)
    run_audit(["meta", option("lang", code)], chat_id=chat_id, settings=settings_for(chat_id))
    updated = read_state(chat_id, settings)
    if updated is None:
        raise DomainError(
            f"Движок отчитался об успехе, но состояния нет: {state_file(chat_id, settings)}"
        )
    return updated


def run_id(chat_id: int) -> str:
    """Личность проверки чата (`Inspection.run_id`) без разбора всего состояния.

    Пусто — проверки нет, она начата до D392 или файл не читается: для сверки
    памяти бота это одно и то же «своей метки нет». Отказом не становится: её
    зовут на каждом обращении к памяти бота, и падать там нельзя.
    """
    path = state_file(chat_id, check_environment())
    if not path.is_file():
        return ""
    try:
        raw = _read_raw(path)
    except (DomainError, OSError):
        return ""
    return str((raw.get(DOMAIN_KEY) or {}).get("run_id") or "")


def settings_for(chat_id: int) -> Settings:
    """Окружение с методикой ТОЙ проверки, а не действующей (T169).

    Через него ходит всё, что зовёт движок по конкретной проверке: запись,
    правка, подсчёт, сборка отчёта. Проверка идёт по тому изданию методики, при
    котором её начали, — снимок издания лежит рядом с состоянием и переиздание
    методики посреди выезда его не трогает.

    Снимка нет (проверка заведена до T169, полку состояния потеряли) — вернётся
    действующая методика, а расхождение поймает сверка на подсчёте
    (`assert_checklist_version`) и отдаст решение человеку.
    """
    settings = check_environment()
    return edition.pin(chat_id, settings)


def assert_checklist_version(chat_id: int, settings: Settings) -> None:
    """Отказать, если проверку НЕЧЕМ посчитать по той методике, которой она помечена.

    Отметка ставится на старте, а считают потом. Между этими моментами методику
    успевают издать заново: публикация версии (D049) переставляет указатель в
    каталоге, откуда движок читает данные, и делает это под живой проверкой.

    С T169 обычный выход из этого положения — не отказ, а снимок: издание, при
    котором проверку начали, лежит рядом с состоянием, и считается проверка по
    нему. Есть снимок — считать есть по чему, и сверке возражать не на что.

    Отказ остаётся ровно для того случая, ради которого он и заводился: издание
    другое, а взять его негде. Так выглядят проверки, заведённые до T169, и те,
    у кого полка снимков не пережила переезд. Посчитать их по действующей
    методике под старой отметкой нельзя (D033): в базе такая запись выглядит
    сравнимой с соседними, не будучи ею.

    Пустая отметка — не расхождение: так помечены проверки, заведённые до
    версионирования, и отказать по ним значило бы сломать их задним числом.

    Проверки нет — молчим: об этом отказывает движок (`InspectionNotStarted`),
    и подменять его отказ своим здесь нечем.
    """
    state = read_state(chat_id, settings)
    if state is None or not state.checklist_version:
        return
    code = state.checklist_code
    if edition.snapshot(settings, state.checklist_version, code) is not None:
        return
    if code != edition.DEFAULT_CODE:
        # Действующая методика — `bizdev`; сверять с ней проверку другого
        # чек-листа бессмысленно. Снимка нет — `edition.data_dir` уже отказал
        # бы понятным текстом, здесь тот же смысл.
        raise ChecklistVersionMismatch(
            f"Проверка идёт по чек-листу «{code}», издание {state.checklist_version}, а снимка "
            f"этого издания рядом с проверкой нет — посчитать её не по чему. Решает человек: "
            f"перевести проверку на действующее издание чек-листа (sync_checklist_version)",
            recorded=state.checklist_version,
            current="",
        )
    current = checklist_version()
    if state.checklist_version == current:
        return
    raise ChecklistVersionMismatch(
        f"Проверка начата по методике {state.checklist_version}, а движок сейчас читает "
        f"{current}: методику переиздали, пока проверка шла. Считать в таком виде нельзя — "
        f"оценка вышла бы по новой методике под старой отметкой, и в базе такая запись "
        f"выглядела бы сравнимой с остальными. Пересчитать по прежней методике здесь нечем: "
        f"снимка её издания рядом с проверкой нет (так заведены проверки до T169). Решает "
        f"человек: перевести проверку на действующую методику (sync_checklist_version) — "
        f"перевод останется в проверке следом — или вернуть прежнюю версию в AUDIT_DATA_DIR "
        f"и досчитать по ней",
        recorded=state.checklist_version,
        current=current,
    )


def sync_checklist_version(chat_id: int) -> Inspection:
    """Перевести проверку на действующую методику, оставив след в ней самой.

    Это второй выход из расхождения версий, и он намеренно отдельный вызов, а не
    молчаливое поведение подсчёта: перевод меняет то, чем проверка станет
    измеряться, и такое решение принимает человек. След (`domain.version_history`)
    хранится в проверке, а не в логах стенда: отвечать «по какой методике это
    посчитали» придётся тогда, когда логов уже не будет, а проверка будет.

    Версия та же — переставлять нечего, и следа не появляется: пустая запись в
    истории означала бы перевод, которого не было.

    С T169 перевод остаётся нужным и с той же ролью, но теперь он не выход из
    тупика, а решение по существу: проверка идёт по своему изданию сама, и
    переводят её тогда, когда хотят измерять действующим. Снимок нового издания
    снимается тем же движением — иначе следующее переиздание оставило бы
    переведённую проверку без опоры.
    """
    from .handover import guard_writable  # handover сам читает `state_lock` отсюда

    guard_writable(chat_id)
    settings = check_environment()
    path = state_file(chat_id, settings)
    if not path.is_file():
        raise InspectionNotStarted(
            f"В этом чате проверка не начата — нет {path}. Переводить нечего"
        )
    from .bot_checklists import source_for, space_for

    code = edition.recorded_code(chat_id, settings)
    # Пространство ищем по тенанту ЭТОЙ проверки, не по умолчанию: код партнёра
    # лежит в его собственном пространстве, а не в `hq`, и `source_for` без
    # пространства искал бы там, где чек-листа партнёра нет (Review Н4). Само
    # правило «где искать» — в `bot_checklists.space_for`, тем же порядком, что
    # у `available`, а не повторено здесь второй раз (Review Minor №1).
    состояние = read_state(chat_id, settings)
    тенант = состояние.tenant if состояние is not None else HQ_TENANT
    пространство = space_for(settings, тенант, code)
    current = edition.keep(settings, code, source_for(settings, code, space=пространство))
    with state_lock(path):
        raw = _read_raw(path)
        block = dict(raw.get(DOMAIN_KEY) or {})
        recorded = str(block.get("checklist_version") or "")
        if recorded != current:
            history = [dict(item) for item in (block.get(HISTORY_KEY) or [])]
            history.append(
                {
                    "from": recorded,
                    "to": current,
                    "at": datetime.now(UTC).isoformat(timespec="seconds"),
                }
            )
            block["checklist_version"] = current
            block[HISTORY_KEY] = history
            raw[DOMAIN_KEY] = block
            _write_atomic(path, raw)
            logger.warning(
                "проверка чата %s переведена с методики %s на %s",
                log_id(chat_id),
                recorded or "—",
                current,
            )
    state = read_state(chat_id, settings)
    if state is None:
        raise DomainError(f"Отметка версии переставлена, но состояния нет: {path}")
    return state


def drop_inspection(chat_id: int) -> bool:
    """Убрать проверку этого чата из состояния (задача T201, решение D080).

    Возвращает, было ли что убирать: файла нет — законный исход, а не отказ.
    Аудитор нажимает «Убрать из чата» на проверке, которой в чате уже может не
    быть (второе нажатие той же кнопки, другая сессия), и отказ на это выглядел
    бы поломкой там, где всё в порядке.

    Убирается ТОЛЬКО копия в чате. Отданный отчёт и строка проверки в истории
    точки остаются: запечатанное не правится и не удаляется, в этом и есть
    смысл завершённости, а бот и не имеет к ним доступа. Функцию зовут ровно
    затем, чтобы сданная проверка не мешала начать следующую.

    Под тем же замком, что и запись: снятие файла в обход позволило бы
    писателю, уже прочитавшему состояние, положить его обратно — и удалённая
    проверка воскресла бы записью, сделанной параллельно.
    """
    settings = check_environment()
    path = state_file(chat_id, settings)
    with state_lock(path):
        if not path.is_file():
            return False
        path.unlink()
    logger.info("проверка чата %s убрана из состояния", log_id(chat_id))
    return True
