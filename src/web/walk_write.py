"""Запись из мини-аппа обхода (D312): кадр, нарушение, замер, рекомендация, сведения о визите.

Мини-апп пишет в ту же проверку, что и бот, и теми же функциями домена:
второй дороги в `inspection.json` нет, а правила методики — допустимый класс,
пара «пункт + зона», зона из списка пункта — проверяет движок один раз для
обеих поверхностей. Отсюда же ответы: отказ движка показывается аудитору его
словами (как и в чате), а успех возвращает свежие данные экрана целиком —
экран не собирает состояние по кусочкам и не расходится с проверкой.

Что здесь решено:

* **Кадр сначала, запись потом.** Кадр уходит на сервер сразу после снимка
  (`/tg/walk/photo`) и возвращается ссылкой, а запись ссылается на уже
  лежащие кадры. Так «Сохранить» не ждёт загрузки на плохой связи, а запись
  рождается сразу с кадрами одним вызовом движка (D078: без кадра записи нет).
* **Зону называет человек** — он выбрал её на экране, поэтому зона вне списка
  пункта принимается с пометкой (`zone_by_person`, D206), как в чате.
* **Источник — слова аудитора** (`SOURCE_COMMENT`, D044): формулировку он
  написал сам, модель в мини-аппе не участвует.
* **Повтор ставит человек** (D191): флаг приходит только с его нажатия.
* **Сданная проверка не правится** (D080): тот же признак, что у бота
  (`domain.handed_over`). Ранняя проверка отвечает быстро и до чтения тела,
  а решающая — под замком заметок вместе с самой записью (`domain.while_open`):
  сдача, пришедшая между ними, получает отказ, а не запись после себя.
* **Кадр показывается только хозяину**: ссылка должна висеть на записи или
  сведении его проверки. Кадр из чата бота веб берёт у Telegram (`walk_chat_photo`, #1933).
* **Приложить можно только свой кадр** (F-034): присланный этим чатом
  (`own_upload`) или уже висящий в его проверке. Чужой отвечает так же, как
  пропавший, — ответ не выдаёт, присылал ли кто-то такой снимок.
* **Квота кадров на чат за сутки** (F-033, `uploads.QUOTA_*`): отказ словами
  экрана, а не «нет связи» — повтор через минуту не поможет.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from datetime import datetime
from typing import Any

from flask import Flask, Response, jsonify, request

from src.bot import journal
from src.bot.phrases import learn
from src.domain import (
    SOURCE_COMMENT,
    HandedOverError,
    SplitConflict,
    SplitPart,
    add_finding,
    attach_photo,
    check_environment,
    detach_photo,
    drop_finding,
    edit_finding,
    get_item,
    get_state,
    handed_over,
    is_upload_ref,
    save_upload,
    set_info,
    split_finding,
    upload_file,
    while_open,
)
from src.domain.errors import DomainError, EngineError, ValidationError
from src.domain.findings import EditConflict
from src.domain.info_fields import FIELDS, KIND_DATE, KIND_TEXT, KIND_YES_NO
from src.domain.log_ids import log_id
from src.domain.measurement_sets import MeasurementSetConflict
from src.domain.models import READING_MAX_C, READING_MIN_C, Inspection, Suggestion
from src.domain.offline import OfflineConflict, OfflinePending
from src.domain.uploads import MAX_UPLOAD_BYTES, UploadQuotaError, own_upload
from src.recognize.models import UNKNOWN_ZONE
from src.recognize.provenance import frame_indices
from src.recognize.timing import measure

from . import walk_rate, walk_steps
from .texts_walk import WALK_TEXTS
from .walk_auth import (
    FINDING_ENDPOINT,
    FINDING_PATH,
    INFO_ENDPOINT,
    INFO_PATH,
    PHOTO_ENDPOINT,
    PHOTO_PATH,
    PHOTO_VIEW_ENDPOINT,
    PHOTO_VIEW_PATH,
    WalkSettings,
)
from .walk_chat_photo import fetch_chat_photo, is_chat_file_id
from .walk_write_timing import FINDING, INFO, PHOTO, timed_write

logger = logging.getLogger(__name__)

#: Предел формулировки и рекомендации. Абзац, а не страница: длиннее аудитор
#: на ходу не пишет, а отчёт партнёру читается построчно.
MAX_TEXT = 1000

#: Классы, у которых повтор удваивает вычет: D0 — замер, D3 сжигает зону целиком.
REPEAT_LEVELS = ("D1", "D2")

#: Номер записи, код пункта, класс, зона — короткие слова, не тексты.
_CODE = re.compile(r"^[A-Za-z0-9_]{1,32}$")
_LEVEL = re.compile(r"^(?:D[0-3]|R)$")

#: Рекомендация без нарушения (D201) и общая заметка (D314): кадр по желанию,
#: текст обязателен — подставлять формулировку пункта на месте совета нельзя.
ADVICE_LEVEL = "R"

#: Классы в начале формулировки пункта — «(D1, D2) …» (см. `walk._LEVEL_PREFIX`).
_LEVEL_PREFIX = re.compile(r"^\(\s*D\d(?:\s*,\s*D\d)*\s*\)\s*")

#: Значения дат из полей телефона: дата и дата со временем.
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATETIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")

#: Управляющие символы в тексте: NUL роняет запуск движка, остальные партнёру
#: в отчёте не нужны. Перевод строки и табуляция — законные.
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]|[\ud800-\udfff]")

Identify = Callable[..., "int | tuple[Response, int]"]
Respond = Callable[[int, str], "tuple[Response, int]"]


class WalkRefused(Exception):
    """Запись не принята. Аргумент — ключ текста для аудитора в `WALK_TEXTS`."""


def _text(body: dict[str, Any], name: str, *, required: bool = False) -> str:
    value = body.get(name, "")
    if not isinstance(value, str):
        raise WalkRefused("walk.err.bad_request")
    clean = value.strip()
    if _CONTROL.search(clean):
        raise WalkRefused("walk.err.bad_request")
    if len(clean) > MAX_TEXT:
        raise WalkRefused("walk.err.too_long")
    if required and not clean:
        raise WalkRefused("walk.err.empty_text")
    return clean


def _code(body: dict[str, Any], name: str, pattern: re.Pattern[str] = _CODE) -> str:
    value = body.get(name)
    if not isinstance(value, str) or not pattern.match(value):
        raise WalkRefused("walk.err.bad_request")
    return value


def _number(body: dict[str, Any]) -> int:
    value = body.get("n")
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise WalkRefused("walk.err.bad_request")
    return value


def _refs(value: Any, chat_id: int, inspection: Inspection) -> list[str]:
    """Кадры, к которым ссылается запрос: снятые в мини-аппе, на месте и свои.

    Свой — присланный этим чатом или уже висящий в его проверке (ракурс с
    одной записи прикладывают к другой). Чужой — «кадр пропал», как и
    пропавший: отпечаток чужого снимка не пропуск к его байтам (F-034).
    """
    if not isinstance(value, list) or not value:
        raise WalkRefused("walk.err.photo_required")
    settings = check_environment()
    refs: list[str] = []
    for ref in value:
        if not isinstance(ref, str) or not is_upload_ref(ref):
            raise WalkRefused("walk.err.bad_request")
        if own_upload(ref, chat_id, settings) is None and not (
            _owns(inspection, ref) and upload_file(ref, settings) is not None
        ):
            raise WalkRefused("walk.err.photo_lost")
        if ref not in refs:
            refs.append(ref)
    return refs


def _ref(body: dict[str, Any], chat_id: int, inspection: Inspection) -> str:
    return _refs([body.get("ref")], chat_id, inspection)[0]


def _default_text(chat_id: int, code: str, lang: str) -> str:
    """Формулировка, если аудитор не написал своей: вопрос пункта без классов (Q045)."""
    return _LEVEL_PREFIX.sub("", get_item(code, chat_id=chat_id).question(lang)).strip()


def _suggested(value: Any) -> tuple[Suggestion | None, bool]:
    """Что предложила система до решения аудитора (T164, D330) и учиться ли на нём.

    Так же, как у бота: предложение модели пишется с уверенностью, быстрого
    пути — без неё (её никто не считал), выученной фразы — не пишется вовсе.
    Учится карта синонимов (D119) только на предложении модели: быстрый путь и
    выученная фраза и так находят пункт без неё. Предварительная карточка
    (`hint`, #1267) пишется как быстрый путь — без уверенности — и не учит: она
    собрана картой слов без модели, и выученной фразой стала бы её же догадка.

    Кривая тройка — не отказ записи, а «предложения не было»: запись аудитора
    важнее статистики модели.
    """
    if not isinstance(value, dict) or value.get("via") not in ("fast", "model", "hint"):
        return None, False
    confidence = value.get("confidence")
    model = value.get("via") == "model"
    try:
        return Suggestion(
            code=_code(value, "code"),
            level=_code(value, "level", _LEVEL),
            zone=_code(value, "zone") if value.get("zone") else UNKNOWN_ZONE,
            confidence=float(confidence)
            if model and isinstance(confidence, (int, float)) and 0 <= confidence <= 1
            else None,
        ), model
    except WalkRefused:
        return None, model


#: Сколько кодов подсказки принимает запись: столько, сколько подсказка показывает.
_HINT_SHOWN_MAX = 3


def _hint_shown(value: Any) -> list[str]:
    """Коды показанной подсказки из тела записи. Не список и мусор — пусто, не отказ."""
    if not isinstance(value, list):
        return []
    return [c for c in value[:_HINT_SHOWN_MAX] if isinstance(c, str) and _CODE.match(c)]


def _note_hint_choice(chat_id: int, body: dict[str, Any], code: str) -> None:
    """Метрика подсказки (#1267): что показали, чей ответ выбрал аудитор, совпало ли.

    Пишется только когда подсказка была показана. `picked` — чьё предложение стояло
    первой карточкой при записи: подсказки (`hint`), модели (`model`) или иное
    (быстрый путь, ручной выбор). `match_first` — выбранный пункт равен первому из
    показанных: так видно, угадывает ли подсказка.
    """
    shown = _hint_shown(body.get("hint_codes"))
    if not shown:
        return
    given = body.get("suggested")
    via = given.get("via") if isinstance(given, dict) else None
    journal.note(
        chat_id,
        "walk_hint_choice",
        shown=shown,
        picked=via if via in ("hint", "model") else "other",
        code=code,
        match_first=code == shown[0],
        match_any=code in shown,
    )


def reading_of(body: dict[str, Any]) -> float | None:
    """Показание термометра из тела запроса, °C: число в пределах термометра либо `null`.

    Отсутствующий ключ и `null` здесь одно («замера нет»); различает их тот, кто
    зовёт: правка снимает показание только по явному `null`. Булево, строка и
    число вне пределов — отказ словами экрана, а не молчаливое «нет замера»:
    аудитор ввёл число и должен узнать, что оно не принято (#836).
    """
    value = body.get("reading_c")
    if value is None:
        return None
    if (
        isinstance(value, bool)
        or not isinstance(value, int | float)
        or not READING_MIN_C <= value <= READING_MAX_C
    ):
        raise WalkRefused("walk.err.reading")
    return float(value)


def _photo_assignment(
    chat_id: int, inspection: Inspection, body: dict[str, Any], photos: list[str]
) -> dict[str, Any] | None:
    value = body.get("photo_assignment")
    if value is None and body.get("also") is not True:
        return None  # Compatible single manual finding: its photos were chosen directly.
    if not isinstance(value, dict) or value.get("confirmed") is not True:
        raise WalkRefused("walk.err.photo_assignment")
    raw_source = value.get("source_photos")
    if not isinstance(raw_source, list):
        raise WalkRefused("walk.err.photo_assignment")
    source = _refs(raw_source, chat_id, inspection)
    if len(source) != len(raw_source):
        raise WalkRefused("walk.err.photo_assignment")
    raw_model_source = value.get("model_source_photos")
    if not isinstance(raw_model_source, list):
        raise WalkRefused("walk.err.photo_assignment")
    model_source = _refs(raw_model_source, chat_id, inspection) if raw_model_source else []
    if len(model_source) != len(raw_model_source):
        raise WalkRefused("walk.err.photo_assignment")
    raw_model = value.get("model_frame_indices")
    model = frame_indices(raw_model, len(model_source))
    assigned = frame_indices(value.get("assigned_frame_indices"), len(source))
    if (raw_model is not None and model is None) or not assigned:
        raise WalkRefused("walk.err.photo_assignment")
    if photos != [source[i] for i in assigned]:
        raise WalkRefused("walk.err.photo_assignment")
    return {
        "model_source_photos": model_source,
        "model_frame_indices": list(model) if model is not None else None,
        "source_photos": source,
        "assigned_frame_indices": list(assigned),
        "confirmed": True,
    }


def _note_photo_assignment(
    chat_id: int, n: int, code: str, zone: str, assignment: dict[str, Any], *, also: bool = False
) -> None:
    # Audit failure never changes the outcome of an already committed operation.
    try:
        journal.note(
            chat_id, "walk_photo_assignment", n=n, code=code, zone=zone, also=also, **assignment
        )
    except Exception:
        logger.exception("Обход: журнал привязки фото не записан для %s", log_id(chat_id))


def _attach_assigned(chat_id: int, inspection: Inspection, body: dict[str, Any]) -> None:
    n = _number(body)
    current = inspection.finding(n)
    if current is None:
        raise WalkRefused("walk.err.bad_request")
    ref = _ref(body, chat_id, inspection)
    assignment = _photo_assignment(chat_id, inspection, body, [ref])
    attach_photo(chat_id, n, ref)
    if assignment is not None:
        _note_photo_assignment(chat_id, n, current.code, current.zone, assignment)


def _add(chat_id: int, inspection: Inspection, body: dict[str, Any]) -> None:
    code = _code(body, "code")
    level = _code(body, "level", _LEVEL)
    zone = _code(body, "zone")
    advice = level == ADVICE_LEVEL
    photos = (
        [] if advice and not body.get("photos") else _refs(body.get("photos"), chat_id, inspection)
    )
    if advice or level in {"D1", "D2", "D3"}:
        text = _text(body, "text", required=True)
    else:
        text = _text(body, "text") or _default_text(chat_id, code, inspection.report_lang)
    assignment = _photo_assignment(chat_id, inspection, body, photos)
    words = _text(body, "words")
    suggested, learns = _suggested(body.get("suggested"))
    if "class_context" in body and not isinstance(body["class_context"], dict):
        raise WalkRefused("walk.err.bad_request")
    added = add_finding(
        chat_id,
        code=code,
        level=level,
        zone=zone,
        text=text,
        comment=_text(body, "comment"),
        source=SOURCE_COMMENT,
        zone_by_person=True,
        # Замер (D0) и D3 повтором не удваиваются (docs/02-domain.md).
        repeat=body.get("repeat") is True and level in REPEAT_LEVELS,
        photos=photos,
        words=words,
        suggested=suggested,
        reading_c=reading_of(body),
        expected_run_id=body.get("run_id") if "request_id" in body else None,
        request_id=(
            _code(body, "request_id", re.compile(r"^[A-Za-z0-9_-]{1,100}$"))
            if "request_id" in body
            else None
        ),
        expected_checklist_version=(
            _text(body, "checklist_version", required=True) if "request_id" in body else None
        ),
        **({"class_context": body["class_context"]} if "class_context" in body else {}),
    )
    if assignment is not None:
        _note_photo_assignment(
            chat_id, added.n, code, zone, assignment, also=body.get("also") is True
        )
    if body.get("also") is not True:
        _note_hint_choice(chat_id, body, code)
    # «Тоже»-запись по тем же кадрам (D593): слова сказаны про основной пункт,
    # синонимом второго они не становятся.
    if words and learns and body.get("also") is not True and "request_id" not in body:
        # Запомнить сказанное синонимом выбранного пункта (D119) — как бот после
        # записи по предложению: в следующий раз эти слова найдут его без модели.
        learn(words, item_code=code, lang=inspection.speech_lang, chat_id=chat_id)


def _edit(chat_id: int, inspection: Inspection, body: dict[str, Any]) -> None:
    n = _number(body)
    current = inspection.finding(n)
    if current is None:
        raise WalkRefused("walk.err.bad_request")
    fields: dict[str, str] = {}
    if "text" in body:
        fields["text"] = _text(body, "text", required=True)
    if "comment" in body:
        fields["comment"] = _text(body, "comment")
    if "code" in body:
        fields["code"] = _code(body, "code")
    if "level" in body:
        fields["level"] = _code(body, "level", _LEVEL)
    if "zone" in body:
        fields["zone"] = _code(body, "zone")
    repeat = body.get("repeat")
    level = fields.get("level", current.level)
    # Повтор удваивает только D1 и D2: у замера и D3 он выглядел бы в отчёте
    # пометкой о цене, которой нет. Поставить такой — отказ; смена класса на
    # такой снимает прежний явно.
    if repeat is True and level not in REPEAT_LEVELS:
        raise WalkRefused("walk.err.repeat_level")
    if repeat is None and (current.repeat or "level" in fields) and level not in REPEAT_LEVELS:
        repeat = False
    kwargs: dict[str, Any] = {}
    if body.get("op") == "resolve":
        context = body.get("resolution_context")
        if body.get("confirmed") is not True or not isinstance(context, dict):
            raise WalkRefused("walk.err.bad_request")
        kwargs["resolution_context"] = context
    if "reading_c" in body:
        kwargs["reading_c"] = reading_of(body)
    for key in ("source_revision", "request_id"):
        if key in body:
            kwargs[key] = _text(body, key, required=True)
    if "new_refs" in body or "remove_photos" in body:
        new_refs = body.get("new_refs", [])
        removed = body.get("remove_photos", [])
        if (
            not isinstance(new_refs, list)
            or not isinstance(removed, list)
            or not all(isinstance(ref, str) for ref in removed)
        ):
            raise WalkRefused("walk.err.bad_request")
        added = _refs(new_refs, chat_id, inspection) if new_refs else []
        kwargs["photos"] = list(
            dict.fromkeys([ref for ref in current.photos if ref not in removed] + added)
        )
    if "class_context" in body:
        if not isinstance(body["class_context"], dict):
            raise WalkRefused("walk.err.bad_request")
        kwargs["class_context"] = body["class_context"]
        kwargs["context_words"] = _text(body, "words") if "words" in body else current.words
    edit_finding(
        chat_id,
        n,
        zone_by_person="zone" in fields,
        repeat=repeat if isinstance(repeat, bool) else None,
        **(kwargs | fields),
    )


def _split_op(chat_id: int, inspection: Inspection, body: dict[str, Any]) -> None:
    raw_parts = body.get("parts")
    shared = body.get("shared_photos", [])
    if (
        not isinstance(body.get("run_id"), str)
        or not isinstance(raw_parts, list)
        or not 2 <= len(raw_parts) <= 5
        or not isinstance(shared, list)
        or not all(isinstance(ref, str) for ref in shared)
    ):
        raise WalkRefused("walk.err.bad_request")
    parts = []
    for raw in raw_parts:
        if not isinstance(raw, dict):
            raise WalkRefused("walk.err.bad_request")
        photos = raw.get("photos")
        if not isinstance(photos, list) or not all(isinstance(ref, str) for ref in photos):
            raise WalkRefused("walk.err.bad_request")
        if not isinstance(raw.get("repeat"), bool):
            raise WalkRefused("walk.err.bad_request")
        parts.append(
            SplitPart(
                code=_code(raw, "code"),
                level=_code(raw, "level", _LEVEL),
                zone=_code(raw, "zone"),
                text=_text(raw, "text", required=True),
                comment=_text(raw, "comment"),
                repeat=raw["repeat"],
                reading_c=reading_of(raw),
                photos=tuple(photos),
            )
        )
    split_finding(
        chat_id,
        _number(body),
        parts,
        expected_run_id=body["run_id"],
        source_revision=_text(body, "source_revision", required=True),
        request_id=_text(body, "request_id", required=True),
        shared_photos=shared,
        confirmed=body.get("confirmed") is True,
    )


def _finding_op(chat_id: int, inspection: Inspection, body: dict[str, Any]) -> None:
    op = body.get("op")
    if op in ("offline_prepare", "offline_complete", "offline_abandon"):
        from src.domain.offline import apply

        apply(chat_id, body)
    elif op == "measurement_set":
        from src.domain.measurement_sets import delete_set, save_set

        value = body.get("measurement_set")
        if not isinstance(value, dict) or not isinstance(body.get("run_id"), str):
            raise WalkRefused("walk.err.bad_request")
        if body.get("delete") is True:
            delete_set(
                chat_id, value.get("id"), revision=value.get("revision"), run_id=body["run_id"]
            )
        else:
            save_set(chat_id, value, run_id=body["run_id"])
    elif op == "split":
        _split_op(chat_id, inspection, body)
    elif op == "add":
        _add(chat_id, inspection, body)
    elif op in ("edit", "resolve"):
        _edit(chat_id, inspection, body)
    elif op == "drop":
        drop_finding(chat_id, _number(body))
    elif op == "attach":
        _attach_assigned(chat_id, inspection, body)
    elif op == "detach":
        ref = body.get("ref")
        if not isinstance(ref, str):
            raise WalkRefused("walk.err.bad_request")
        detach_photo(chat_id, _number(body), ref)
    else:
        raise WalkRefused("walk.err.bad_request")


def _info_value(kind: str, raw: Any, report_lang: str) -> str:
    """Ответ поля словами отчёта: «Да» на языке партнёра, дата — как печатает движок."""
    if not isinstance(raw, str) or not raw.strip():
        raise WalkRefused("walk.err.empty_answer")
    value = raw.strip()
    if kind == KIND_YES_NO:
        if value not in ("yes", "no"):
            raise WalkRefused("walk.err.bad_request")
        entry = WALK_TEXTS[f"walk.info.{value}"]
        return entry.get(report_lang, entry["en"])
    if kind == KIND_DATE:
        if _DATETIME.match(value):
            return datetime.strptime(value, "%Y-%m-%dT%H:%M").strftime("%d.%m.%Y %H:%M")
        if _DATE.match(value):
            return datetime.strptime(value, "%Y-%m-%d").strftime("%d.%m.%Y")
        raise WalkRefused("walk.err.bad_date")
    if kind == KIND_TEXT:
        if len(value) > MAX_TEXT:
            raise WalkRefused("walk.err.too_long")
        return value
    raise WalkRefused("walk.err.bad_request")


def _info_op(chat_id: int, inspection: Inspection, body: dict[str, Any]) -> None:
    code = _code(body, "code")
    field = next((f for f in FIELDS if f.code == code), None)
    if field is None:
        raise WalkRefused("walk.err.bad_request")
    raw_photos = body.get("photos", [])
    if not isinstance(raw_photos, list):
        raise WalkRefused("walk.err.bad_request")
    added = _refs(raw_photos, chat_id, inspection) if raw_photos else []
    previous = inspection.info.get(code)
    photos = list(dict.fromkeys([*(previous.photos if previous else []), *added]))
    raw_value = body.get("value")
    if field.kind == KIND_TEXT and photos and isinstance(raw_value, str) and not raw_value.strip():
        value = ""
    else:
        value = _info_value(field.kind, raw_value, inspection.report_lang)
    set_info(chat_id, code, value, photos=photos)


def _image(data: bytes) -> Response:
    ответ = Response(data, mimetype="image/jpeg")
    ответ.headers["Cache-Control"] = "no-store"
    return ответ


def _owns(inspection: Inspection, ref: str) -> bool:
    if any(ref in f.photos for f in inspection.findings):
        return True
    return any(ref in answer.photos for answer in inspection.info.values()) or any(
        ref in answer.get("photos", []) for answer in inspection.technical_checks.values()
    )


#: Строка журнала процесса, по которой решают, можно ли снять совместимость без run_id.
LEGACY_RUN_LOG = "Обход: запись без run_id (экран старше 31.10.2026, #1407)"


def run_matches(inspection: Inspection, body: dict[str, Any]) -> bool:
    """Old clients omit identity; new clients must match the current server run.

    Запись без `run_id` принимается (#1407): экран с кодом до 31.10.2026 (#17), открытый в
    Telegram с тех пор, её так и шлёт, а отказ потерял бы его запись. Каждый такой случай
    пишется в журнал процесса строкой `LEGACY_RUN_LOG`: когда за 14 дней её нет в журнале
    прода, совместимость снимается (`docs/27-web-administration.md`, «Обход: run_id»)."""
    if "run_id" not in body:
        logger.warning(LEGACY_RUN_LOG)
        return True
    return bool(body["run_id"] == inspection.run_id)


def install(
    app: Flask, *, conf: WalkSettings, ui_lang: str, identify: Identify, respond: Respond
) -> None:
    """Повесить адреса записи. Опознание и ответ данными — те же, что у чтения."""

    def refused(text: str, status: int = 422) -> tuple[Response, int]:
        return jsonify({"error": "refused", "message": text}), status

    def changed(lang: str) -> tuple[Response, int]:
        return jsonify({"error": "run_changed", "message": said("walk.err.run_changed", lang)}), 409

    def said(key: str, lang: str) -> str:
        entry = WALK_TEXTS[key]
        return entry.get(lang) or entry[ui_lang]

    def writable(chat_id: int, identity: dict[str, Any]) -> Inspection | tuple[Response, int]:
        with measure("lookup"):
            inspection = get_state(chat_id)
        if inspection is None:
            return refused(said("walk.none.title", ui_lang), 409)
        walk_steps.note_run(chat_id, inspection)
        if not run_matches(inspection, identity):
            walk_steps.note_reason("walk.err.run_changed")
            return changed(inspection.ui_lang)
        if handed_over(chat_id):
            walk_steps.note_reason("walk.sealed")
            return refused(said("walk.sealed", inspection.ui_lang), 409)
        return inspection

    def write(op: Callable[[int, Inspection, dict[str, Any]], None]) -> tuple[Response, int]:
        who = identify(conf, ui_lang, header_only=True)
        if not isinstance(who, int):
            return who
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return refused(said("walk.err.bad_request", ui_lang), 400)
        lang = ui_lang
        try:
            inspection = writable(who, body)
            if not isinstance(inspection, Inspection):
                return inspection
            lang = inspection.ui_lang
            # Решающая проверка сдачи — под замком заметок вместе с записью:
            # ранняя выше могла пройти за миг до того, как бот отдал отчёт.
            if op is _finding_op and (
                body.get("op")
                in (
                    "split",
                    "measurement_set",
                    "offline_prepare",
                    "offline_complete",
                    "offline_abandon",
                )
                or (body.get("op") == "add" and "request_id" in body)
            ):
                # These domain operations own notes + state locks and the run check.
                # Taking notes twice would deadlock their independent domain API.
                with measure("mutation"):
                    op(who, inspection, body)
            else:
                with while_open(who):
                    with measure("lookup"):
                        current = get_state(who)
                    if current is None:
                        return refused(said("walk.none.title", lang), 409)
                    inspection = current
                    if not run_matches(inspection, body):
                        return changed(inspection.ui_lang)
                    with measure("mutation"):
                        op(who, inspection, body)
        except HandedOverError:
            logger.info("Обход: чат %s сдал проверку во время записи — отказ", log_id(who))
            walk_steps.note_reason("walk.sealed")
            return refused(said("walk.sealed", lang), 409)
        except MeasurementSetConflict:
            walk_steps.note_reason("walk.level.changed")
            return jsonify(
                {"error": "measurement_set_changed", "message": said("walk.level.changed", lang)}
            ), 409
        except EditConflict:
            walk_steps.note_reason("walk.edit.conflict")
            return jsonify(
                {"error": "edit_conflict", "message": said("walk.edit.conflict", lang)}
            ), 409
        except OfflineConflict:
            return jsonify(error="offline_conflict", message=said("walk.edit.conflict", lang)), 409
        except OfflinePending:
            return jsonify(
                error="offline_pending", message=said("walk.finish.err.offline", lang)
            ), 409
        except SplitConflict:
            walk_steps.note_reason("walk.split.conflict")
            return jsonify(
                {"error": "split_conflict", "message": said("walk.split.conflict", lang)}
            ), 409
        except WalkRefused as exc:
            walk_steps.note_reason(str(exc))
            return refused(said(str(exc), lang))
        except (ValidationError, EngineError) as exc:
            walk_steps.note_error(type(exc).__name__)
            # Текст отказа движка или домена аудитору не уходит (F-114): он
            # пишется оператору и может нести пути и подробности. Аудитор
            # получает общий текст, подробности — в журнал сервера.
            logger.warning(
                "Обход: запись чата %s отклонена — %s: %s",
                log_id(who),
                type(exc).__name__,
                exc,
            )
            return refused(said("walk.err.rejected", lang))
        except DomainError as exc:
            walk_steps.note_error(type(exc).__name__)
            # Прочее (битые заметки, занятый замок) — внутренности сервера:
            # пути и подробности в журнал, аудитору — общее «не вышло».
            logger.exception("Обход: запись чата %s не удалась", log_id(who))
            return refused(said("walk.err.server", lang), 500)
        service = app.extensions.get("walk_oversight")
        if service is not None and op is _finding_op:
            from .walk_oversight_host import after_core_save

            try:
                after_core_save(service, who, body)
            except Exception:
                logger.warning("Optional oversight scheduling unavailable")
        with measure("render"):
            return respond(who, ui_lang)

    @app.post(PHOTO_PATH, endpoint=PHOTO_ENDPOINT)
    @timed_write(PHOTO)
    def walk_photo() -> tuple[Response, int]:
        request.max_content_length = MAX_UPLOAD_BYTES
        who = identify(conf, ui_lang, header_only=True, kind=walk_rate.PHOTO)
        if not isinstance(who, int):
            return who
        identity = (
            {"run_id": request.headers["X-Walk-Run-Id"]}
            if "X-Walk-Run-Id" in request.headers
            else {}
        )
        try:
            inspection = writable(who, identity)
            if not isinstance(inspection, Inspection):
                return inspection
            with while_open(who):
                with measure("lookup"):
                    current = get_state(who)
                if current is None:
                    return refused(said("walk.none.title", ui_lang), 409)
                inspection = current
                if not run_matches(inspection, identity):
                    return changed(inspection.ui_lang)
                with measure("mutation"):
                    ref = save_upload(request.get_data(cache=False), check_environment(), owner=who)
                    from src.domain.technical import register_photo

                    register_photo(who, inspection.run_id, ref)
        except HandedOverError:
            return refused(said("walk.sealed", ui_lang), 409)
        except UploadQuotaError as exc:
            logger.warning("Обход: кадр чата %s не принят — %s", log_id(who), exc)
            return refused(said("walk.err.photo_quota", ui_lang))
        except DomainError as exc:
            logger.info("Обход: кадр чата %s не принят — %s", log_id(who), exc)
            return refused(said("walk.err.photo_bad", ui_lang))
        logger.info("Обход: чат %s прислал кадр %s", log_id(who), ref)
        with measure("render"):
            return jsonify({"ref": ref}), 201

    @app.post(PHOTO_VIEW_PATH, endpoint=PHOTO_VIEW_ENDPOINT)
    def walk_photo_view() -> Response | tuple[Response, int]:
        who = identify(conf, ui_lang, header_only=True)
        if not isinstance(who, int):
            return who
        body = request.get_json(silent=True)
        ref = body.get("ref") if isinstance(body, dict) else None
        chat_photo = isinstance(ref, str) and is_chat_file_id(ref) and not is_upload_ref(ref)
        if not isinstance(ref, str) or not (is_upload_ref(ref) or chat_photo):
            return refused(said("walk.err.bad_request", ui_lang), 400)
        inspection = get_state(who)
        if inspection is None or not _owns(inspection, ref):
            return jsonify({"error": "not_found"}), 404
        if chat_photo:
            # Кадр чата лежит у Telegram: берём его Bot API тем же токеном, что и подпись.
            data = None if conf.bot_token is None else fetch_chat_photo(conf.bot_token, ref)
            if data is None:
                return jsonify({"error": "not_found"}), 404
            return _image(data)
        path = upload_file(ref, check_environment())
        if path is None:
            return jsonify({"error": "not_found"}), 404
        return _image(path.read_bytes())

    @app.post(FINDING_PATH, endpoint=FINDING_ENDPOINT)
    @timed_write(FINDING)
    @walk_steps.logged(walk_steps.KIND_FINDING)
    def walk_finding() -> tuple[Response, int]:
        return write(_finding_op)

    @app.post(INFO_PATH, endpoint=INFO_ENDPOINT)
    @timed_write(INFO)
    def walk_info() -> tuple[Response, int]:
        return write(_info_op)
