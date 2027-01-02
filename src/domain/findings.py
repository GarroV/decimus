"""Операции над записями проверки: фиксация, правка, удаление, фотографии.

Инварианты методики — уникальность пары «пункт + зона», допустимые классы,
существование зоны — проверяет движок, и здесь они не повторяются: две копии
одного правила расходятся, и расхождение видно только в отчёте у партнёра. Дело
блока — не дать отказу потеряться и убедиться, что после успешного кода работа
действительно сделана.
"""

from __future__ import annotations

import re
import tempfile
from collections.abc import Sequence
from contextlib import nullcontext
from dataclasses import asdict, replace
from enum import Enum
from pathlib import Path
from typing import Any

from .clarifications import MAX_LEVEL_WORDS, bound_class_context
from .config import Settings
from .engine import DOMAIN_KEY, option, run_audit, state_file
from .errors import EngineError, ValidationError
from .handover import guard_writable, while_open
from .measurement_sets import bound_scope
from .models import READING_MAX_C, READING_MIN_C, SOURCES, Finding, Suggestion
from .revisions import digest, finding_revision
from .state import (
    READINGS_KEY,
    _inspection,
    _read_raw,
    _write_atomic,
    check_confidence,
    forget_source,
    forget_suggestion,
    forget_words,
    read_state,
    remember_reading,
    remember_source,
    remember_suggestion,
    remember_words,
    settings_for,
    state_lock,
)
from .timing import utc_now

#: Номер записи в ответе движка: «#3 CLN05 D1 / hot_kitchen: …».
NUMBER = re.compile(r"#(\d+)")

#: Имена полей контракта → ключи движка. Формулировка у движка называется
#: `evidence`, код пункта — `qid`; наружу блок отдаёт имена контракта.
FIELD_OPTIONS = {
    "code": "qid",
    "level": "level",
    "zone": "zone",
    "text": "evidence",
    "comment": "comment",
}


def _number(out: str, command: str) -> int:
    hit = NUMBER.search(out)
    if hit is None:
        raise EngineError(
            f"Движок не назвал номер записи. Ответ: {out.strip()!r}",
            code=0,
            command=command,
        )
    return int(hit.group(1))


def _finding_after(chat_id: int, settings: Settings, n: int, what: str) -> Finding:
    """Прочитать запись после операции. Нет её — успех был ненастоящим."""
    state = read_state(chat_id, settings)
    found = state.finding(n) if state is not None else None
    if found is None:
        raise EngineError(
            f"Движок отчитался об успехе, но записи #{n} в состоянии нет ({what})",
            code=0,
            command=what,
        )
    return found


def check_reading(reading_c: float | None) -> None:
    """Показание термометра: число в пределах термометра либо ничего (#836)."""
    if reading_c is None:
        return
    if (
        isinstance(reading_c, bool)
        or not isinstance(reading_c, int | float)
        or not READING_MIN_C <= reading_c <= READING_MAX_C
    ):
        raise ValidationError(
            f"Показание «{reading_c!r}» не похоже на температуру: нужно число от "
            f"{READING_MIN_C:g} до {READING_MAX_C:g} °C"
        )


def _clean_photo(ref: str, whose: str) -> str:
    """Ссылка на кадр, пригодная движку. Пусто или запятая — отказ.

    Запятая запрещена не из вредности: движок режет по ней список, и один кадр
    молча превратился бы в два несуществующих.
    """
    photo = ref.strip()
    if not photo:
        raise ValidationError(f"Пустой идентификатор кадра для {whose}")
    if "," in photo:
        raise ValidationError(
            f"В идентификаторе кадра запятая: «{photo}». Движок разрежет его по ней на два кадра"
        )
    return photo


def add_finding(
    chat_id: int,
    code: str,
    level: str,
    zone: str,
    text: str,
    *,
    comment: str = "",
    source: str = "",
    words: str = "",
    suggested: Suggestion | None = None,
    zone_by_person: bool = False,
    repeat: bool = False,
    photos: Sequence[str] = (),
    reading_c: float | None = None,
    class_context: dict[str, Any] | None = None,
    expected_run_id: str | None = None,
    request_id: str | None = None,
    expected_checklist_version: str | None = None,
) -> Finding:
    """Зафиксировать запись.

    `photos` — кадры, с которыми запись рождается (мини-апп обхода, D312). Одним
    вызовом движка, а не записью и следом `attach_photo`: оборванный второй шаг
    оставил бы в проверке запись без фотофиксации, которой по D078 быть не может.

    `zone_by_person` — зону назвал человек (словами или кнопкой). Тогда зона вне
    списка пункта принимается с пометкой `zone_unusual` (D206): зона — там, где
    продукт. Зона, выведенная машиной, по-прежнему ограничена списком (T271).

    Отказ движка — пара «пункт + зона» уже занята, класс не разрешён для пункта,
    зоны нет в справочнике — уходит наружу `EngineError` с его же текстом:
    аудитору в чате показывают именно его.

    `source` — откуда взялась запись (решение D044): со слов аудитора
    (`SOURCE_COMMENT`) или распознано по кадру (`SOURCE_PHOTO`). Ставится при
    фиксации, а не отдельным вызовом следом: запись без источника, которую
    забыли пометить вторым шагом, выглядит потом как слова аудитора.

    `suggested` — что предложила система ДО того, как аудитор нажал кнопку
    (решение D077, задача T181). Ставится здесь по той же причине, что и
    источник, и по ещё одной: момент фиксации — единственный, когда предложение
    и запись существуют одновременно. Дальше запись правится (`edit_finding`), а
    предложение остаётся прежним — их РАЗНИЦА и есть то, ради чего сигнал
    сохраняется. Отдельной копии «что аудитор поправил» не заводится: она
    разъехалась бы с парой, из которой считается, молча.

    Пусто — система не предлагала ничего (запись заведена вручную). Это не то же
    самое, что «предложила ровно это»: там тройка заполнена и совпадает.

    `words` — сырые слова аудитора, из которых эта запись выросла (задача T183).
    Ставятся здесь и только здесь: слова живут у бота один момент — пока идёт
    разбор материала, — а в текст записи они не попадают намеренно. Правка
    записи их не трогает (`edit_finding`), и это то же правило, что у
    предложения: разница между сказанным и записанным и есть весь сигнал.
    """
    guard_writable(chat_id)
    settings = settings_for(chat_id)
    # До вызова движка: иначе запись есть, а источник у неё неизвестно какой.
    if source and source not in SOURCES:
        raise ValidationError(
            f"Источник записи «{source}» не из {SOURCES}: запись появляется либо со слов "
            f"аудитора, либо распознаванием по кадру"
        )
    # По тому же правилу и в том же месте: разобранное после движка оставило бы
    # запись без предложения, а вызывающий об этом не узнал бы — сигнал о промахе
    # потерялся бы ровно там, где его собирались собирать.
    if suggested is not None:
        if not suggested.code:
            raise ValidationError(
                "В предложении системы не назван пункт методики. Предложение без пункта "
                "сравнивать с записью не с чем, а в базе оно неотличимо от «не предлагала»"
            )
        check_confidence(suggested.confidence, "в предложении к новой записи")
    check_reading(reading_c)
    frames = [_clean_photo(photo, "новой записи") for photo in photos]

    def perform(target: Settings) -> Finding:
        out = run_audit(
            [
                "add",
                option("qid", code),
                option("level", level),
                option("zone", zone),
                option("evidence", text),
                option("comment", comment),
                *(["--zone-by-person"] if zone_by_person else []),
                # Повтор — решение аудитора о цене записи, а не наблюдение системы
                # (D191). Флаг передаётся движку, потому что удваивает он.
                *(["--repeat"] if repeat else []),
                *([option("photo", ",".join(frames))] if frames else []),
            ],
            chat_id=chat_id,
            settings=target,
        )
        n = _number(out, "add")
        path = state_file(chat_id, target)
        remember_source(path, n, source)
        remember_words(path, n, words)
        remember_reading(path, n, reading_c)
        remember_suggestion(path, n, suggested)
        after = _finding_after(chat_id, target, n, "add")
        if any(frame not in after.photos for frame in frames):
            raise EngineError(
                f"Движок завёл запись #{n}, но кадры в неё не легли", code=0, command="add"
            )
        from .technical import invalidate_new

        invalidate_new(path, after.code, after.zone)
        return after

    if request_id is not None and (
        not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", request_id) or expected_run_id is None
    ):
        raise ValidationError("Invalid finding request identity")
    fingerprint = digest(
        {
            "code": code,
            "level": level,
            "zone": zone,
            "text": text,
            "comment": comment,
            "source": source,
            "words": words,
            "photos": frames,
            "repeat": repeat,
            "reading_c": reading_c,
            "class_context": class_context,
            "suggested": asdict(suggested) if suggested is not None else None,
            "zone_by_person": zone_by_person,
            "version": expected_checklist_version,
        }
    )
    if class_context is None and expected_run_id is None and request_id is None:
        return perform(settings)
    path = state_file(chat_id, settings)
    with while_open(chat_id) if expected_run_id is not None else nullcontext(), state_lock(path):
        raw = _read_raw(path)
        inspection = _inspection(chat_id, raw, path)
        if expected_run_id is not None and inspection.run_id != expected_run_id:
            raise EditConflict("Сменился запуск проверки; старый результат не принят")
        if expected_checklist_version is not None and (
            inspection.checklist_version != expected_checklist_version
        ):
            raise EditConflict("Pinned methodology version changed")
        receipts = dict((raw.get(DOMAIN_KEY) or {}).get("finding_requests") or {})
        if request_id in receipts:
            previous = receipts[request_id]
            if previous["fingerprint"] != fingerprint:
                raise EditConflict("Finding request ID reused with different facts")
            finding = inspection.finding(previous["n"])
            if finding is None:
                raise EditConflict("Acknowledged finding has since been removed")
            return finding
        chain = (
            None
            if class_context is None
            else bound_class_context(
                class_context,
                run_id=inspection.run_id,
                checklist_version=inspection.checklist_version,
                code=code,
                zone=zone,
                photos=frames,
                words=words,
            )
        )
        measurement = (
            bound_scope(inspection, class_context["measurement_context"], code=code, zone=zone)
            if class_context is not None and "measurement_context" in class_context
            else None
        )
        with tempfile.TemporaryDirectory(prefix=".clarification-", dir=path.parent) as temp:
            staged = replace(settings, state_dir=Path(temp))
            staged_path = state_file(chat_id, staged)
            staged_path.parent.mkdir(parents=True)
            _write_atomic(staged_path, raw)
            after = perform(staged)
            result = _read_raw(staged_path)
            block = dict(result.get(DOMAIN_KEY) or {})
            event = {
                "kind": "clarification",
                "n": after.n,
                "run_id": inspection.run_id,
                "at": utc_now().isoformat(),
                "clarifications": chain,
                "after": [asdict(after)],
            }
            if measurement is not None:
                event["measurement_context"] = measurement.data
                event["measurement_scope_hash"] = measurement.context["scope_hash"]
            if class_context is not None:
                block["finding_history"] = [*inspection.finding_history, event]
            if request_id is not None:
                block["finding_requests"] = {
                    **receipts,
                    request_id: {"fingerprint": fingerprint, "n": after.n},
                }
            result[DOMAIN_KEY] = block
            _write_atomic(path, result)
            return after


class EditConflict(ValidationError):
    """The authoritative record changed, or an operation ID was reused."""


class _Unset(Enum):
    VALUE = "unchanged"


_UNSET = _Unset.VALUE


def edit_finding(
    chat_id: int,
    n: int,
    *,
    zone_by_person: bool = False,
    repeat: bool | None = None,
    reading_c: float | _Unset | None = _UNSET,
    photos: Sequence[str] | None = None,
    source_revision: str | None = None,
    expected_run_id: str | None = None,
    source_settings: Settings | None = None,
    request_id: str | None = None,
    class_context: dict[str, Any] | None = None,
    context_words: str | None = None,
    resolution_context: dict[str, Any] | None = None,
    state_lock_held: bool = False,
    **fields: str,
) -> Finding:
    """Поправить запись: `code`, `level`, `zone`, `text`, `comment`, `repeat`.

    Меняются только переданные поля. Пустой вызов и незнакомое имя поля — отказ:
    молча ничего не сделать здесь хуже всего, аудитор уйдёт с ошибкой в отчёте.

    `repeat` стоит отдельным параметром, а не среди `fields`, по двум причинам.
    Он не строка, а решение о цене записи (D191): остальные поля описывают
    нарушение, это — сколько за него вычесть. И у него три состояния, а не два:
    `None` значит «не трогать», и без этого снять пометку было бы нечем.
    """
    if source_settings is None:
        guard_writable(chat_id)
    settings = source_settings or settings_for(chat_id)
    unknown = sorted(set(fields) - set(FIELD_OPTIONS))
    if unknown:
        raise ValidationError(
            f"Неизвестные поля записи: {', '.join(unknown)}. "
            f"Менять можно: {', '.join(sorted(FIELD_OPTIONS))}"
        )
    if not fields and repeat is None and reading_c is _UNSET and photos is None:
        raise ValidationError(
            f"Нечего менять в записи #{n}: укажите хотя бы одно из "
            f"{', '.join(sorted(FIELD_OPTIONS))} или пометку повтора"
        )
    if request_id is not None and not re.fullmatch(r"[a-f0-9]{32}", request_id):
        raise ValidationError("Некорректный идентификатор правки")
    if not isinstance(reading_c, _Unset):
        check_reading(reading_c)
    final_photos = None if photos is None else [_clean_photo(ref, f"записи #{n}") for ref in photos]
    if final_photos is not None and len(set(final_photos)) != len(final_photos):
        raise ValidationError("Кадр повторён в записи")
    signature = digest(
        {
            "n": n,
            "fields": fields,
            "repeat": repeat,
            "reading": "unchanged" if reading_c is _UNSET else reading_c,
            "photos": final_photos,
            "source_revision": source_revision,
            "zone_by_person": zone_by_person,
        }
    )
    if context_words is not None and (
        class_context is None
        or not isinstance(context_words, str)
        or len(context_words) > MAX_LEVEL_WORDS
        or any(
            (ord(char) < 32 and char not in "\n\t") or ord(char) == 127 for char in context_words
        )
    ):
        raise ValidationError("Слова для оценки отсутствуют, некорректны или превышают предел")
    if class_context is not None:
        signature = digest(
            {"base": signature, "class_context": class_context, "context_words": context_words}
        )
    if resolution_context is not None:
        if (
            set(resolution_context) != {"client_id", "checklist_version", "words"}
            or request_id is None
            or source_revision is None
            or not all(isinstance(value, str) for value in resolution_context.values())
            or not 1 <= len(resolution_context["client_id"]) <= 100
            or len(resolution_context["words"]) > MAX_LEVEL_WORDS
        ):
            raise ValidationError("Invalid human conflict resolution context")
        signature = digest({"base": signature, "resolution_context": resolution_context})
    path = state_file(chat_id, settings)
    with (
        (
            while_open(chat_id)
            if expected_run_id is not None and source_settings is None
            else nullcontext()
        ),
        nullcontext() if state_lock_held else state_lock(path),
    ):
        raw = _read_raw(path)
        inspection = _inspection(chat_id, raw, path)
        if expected_run_id is not None and inspection.run_id != expected_run_id:
            raise EditConflict("Сменился запуск проверки; старый результат не принят")
        if resolution_context is not None and (
            resolution_context["checklist_version"] != inspection.checklist_version
        ):
            raise EditConflict("Pinned conflict methodology version changed")
        source = inspection.finding(n)
        if request_id is not None:
            for event in inspection.finding_history:
                if event.get("request_id") == request_id:
                    if event.get("signature") != signature or event.get("kind") != "edit":
                        raise EditConflict("Идентификатор правки уже использован иначе")
                    if source is None:
                        raise EditConflict("Запись больше не существует")
                    return source
        if source is None:
            if fields or repeat is not None:
                numbers = ", ".join(f"#{item.n}" for item in inspection.findings)
                raise EngineError(
                    f"Записи #{n} нет. Записи проверки: {numbers}", code=1, command="edit"
                )
            raise ValidationError(f"Записи #{n} в проверке нет")
        if source_revision is not None and finding_revision(source) != source_revision:
            raise EditConflict("Исходная запись изменилась; перечитайте её")
        chain = None
        measurement = None
        if class_context is not None:
            code = fields.get("code", source.code)
            zone = fields.get("zone", source.zone)
            chain = bound_class_context(
                class_context,
                run_id=inspection.run_id,
                checklist_version=inspection.checklist_version,
                code=code,
                zone=zone,
                photos=final_photos if final_photos is not None else source.photos,
                words=source.words if context_words is None else context_words,
            )
            if "measurement_context" in class_context:
                measurement = bound_scope(
                    inspection, class_context["measurement_context"], code=code, zone=zone
                )
                if any(
                    ref["n"] == n
                    for line in measurement.data["lines"]
                    for product in line["products"]
                    for ref in product["sources"]
                ):
                    raise ValidationError("Целевая запись не может быть источником совокупности")
        with tempfile.TemporaryDirectory(prefix=".edit-", dir=path.parent) as temp:
            staged = replace(settings, state_dir=Path(temp))
            staged_path = state_file(chat_id, staged)
            staged_path.parent.mkdir(parents=True)
            _write_atomic(staged_path, raw)
            if fields or repeat is not None:
                args = ["edit", option("n", str(n))]
                args += [
                    option(FIELD_OPTIONS[name], value) for name, value in sorted(fields.items())
                ]
                if zone_by_person:
                    args.append("--zone-by-person")
                if repeat is not None:
                    args.append("--repeat" if repeat else "--no-repeat")
                run_audit(args, chat_id=chat_id, settings=staged)
            if final_photos is not None:
                # Add first: preserve the engine's existing last-photo protection.
                for ref in final_photos:
                    if ref not in source.photos:
                        run_audit(
                            ["photo", str(n), option("add", ref)], chat_id=chat_id, settings=staged
                        )
                for ref in source.photos:
                    if ref not in final_photos:
                        run_audit(
                            ["photo", str(n), option("remove", ref)],
                            chat_id=chat_id,
                            settings=staged,
                        )
            result = _read_raw(staged_path)
            block = dict(result.get(DOMAIN_KEY) or {})
            if not isinstance(reading_c, _Unset):
                readings = dict(block.get(READINGS_KEY) or {})
                if reading_c is None:
                    readings.pop(str(n), None)
                else:
                    readings[str(n)] = reading_c
                block[READINGS_KEY] = readings
            result[DOMAIN_KEY] = block
            after = _inspection(chat_id, result, staged_path).finding(n)
            if after is None or (final_photos is not None and after.photos != final_photos):
                raise ValidationError("Движок не подтвердил правку записи")
            event = {
                "kind": "edit",
                "run_id": inspection.run_id,
                "at": utc_now().isoformat(),
                "before": asdict(source),
                "after": [asdict(after)],
            }
            if chain is not None:
                event["clarifications"] = chain
                if context_words is not None:
                    event["classification_words"] = context_words
            if measurement is not None:
                event["measurement_context"] = measurement.data
                event["measurement_scope_hash"] = measurement.context["scope_hash"]
            if request_id is not None:
                event.update(request_id=request_id, signature=signature)
            if resolution_context is not None:
                event["human_resolution"] = resolution_context
            block["finding_history"] = [*inspection.finding_history, event]
            _write_atomic(path, result)
            return after


def set_reading(chat_id: int, n: int, reading_c: float | None) -> Finding:
    """Поставить или снять показание термометра у записи (#836).

    Движок о показании не знает: оно лежит в блоке `domain` рядом со словами, и
    правка идёт мимо `edit`. Записи нет — отказ, а не тихий успех: показание
    чужой или удалённой записи осталось бы мусором внутри проверки.
    """
    return edit_finding(chat_id, n, reading_c=reading_c)


def drop_finding(chat_id: int, n: int) -> None:
    """Удалить запись. Удалять нечего — отказ, а не тихий успех."""
    guard_writable(chat_id)
    settings = settings_for(chat_id)
    run_audit(["drop", str(n)], chat_id=chat_id, settings=settings)
    path = state_file(chat_id, settings)
    # Все три снимаются по одной причине, и причина не та, что стояла здесь до
    # T221. Чужой записи оставленное достаться не может: движок номера не
    # переиспользует, счётчик `seq` в состоянии только растёт. Но сведения о
    # записи, которой в проверке больше нет, — мусор внутри самой проверки, а
    # она едет дальше одним объектом.
    forget_source(path, n)
    forget_suggestion(path, n)
    forget_words(path, n)  # слова аудитора (T183)
    remember_reading(path, n, None)  # показание термометра (#836)
    state = read_state(chat_id, settings)
    if state is not None and state.finding(n) is not None:
        raise EngineError(
            f"Движок отчитался об удалении, но запись #{n} на месте", code=0, command="drop"
        )


def attach_photo(chat_id: int, n: int, file_id: str, *, expected_run_id: str | None = None) -> None:
    """Прикрепить кадр к записи.

    В боте кадр хранится идентификатором телеграма и скачивается только на
    сборке отчёта. Запятая в идентификаторе запрещена не из вредности: движок
    режет по ней список, и один кадр молча превратился бы в два несуществующих.
    """
    guard_writable(chat_id)
    settings = settings_for(chat_id)
    photo = _clean_photo(file_id, f"записи #{n}")
    if expected_run_id is not None:
        current = _finding_after(chat_id, settings, n, "photo")
        edit_finding(
            chat_id,
            n,
            expected_run_id=expected_run_id,
            source_revision=finding_revision(current),
            photos=current.photos if photo in current.photos else [*current.photos, photo],
        )
        return
    run_audit(["photo", str(n), option("add", photo)], chat_id=chat_id, settings=settings)
    after = _finding_after(chat_id, settings, n, "photo")
    if photo not in after.photos:
        raise EngineError(
            f"Движок отчитался об успехе, но кадра нет в записи #{n}", code=0, command="photo"
        )


def detach_photo(chat_id: int, n: int, ref: str) -> Finding:
    """Снять один кадр с записи (мини-апп обхода, D312): лишний или не тот ракурс.

    Последний кадр не снимается: запись без фотофиксации не заводится (D078), и
    снять последний кадр значило бы завести её задним числом. Сначала новый
    кадр, потом удаление старого — так запись ни на миг не остаётся без
    доказательства.

    Снимает движок одной командой под своим замком (`photo N --remove=…`), а не
    здесь «прочитать список — собрать остаток — записать»: два одновременных
    снятия вернули бы уже снятый кадр, а снятие рядом с доснятым ботом кадром
    стёрло бы его (ревью 07.10.2026).
    """
    guard_writable(chat_id)
    settings = settings_for(chat_id)
    photo = _clean_photo(ref, f"записи #{n}")
    run_audit(["photo", str(n), option("remove", photo)], chat_id=chat_id, settings=settings)
    after = _finding_after(chat_id, settings, n, "photo")
    if photo in after.photos:
        raise EngineError(
            f"Движок отчитался об успехе, но кадр остался в записи #{n}", code=0, command="photo"
        )
    return after
