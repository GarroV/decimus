"""T120: в ответе инструмента нет абсолютных путей с диска.

Ответ инструмента уходит в модель, то есть за пределы машины. В абсолютном
пути видно устройство каталогов деплоя и имя пользователя, под которым поднят
сервер, — и видно оно любому арендатору, которому открыта методика. Причина
отказа при этом обязана в ответе остаться: без неё человек не поймёт, почему
публикация не сработала. Значит путь не вырезается, а уезжает в лог сервера —
он остаётся на машине.

**Утверждение здесь общее, и в этом весь смысл файла.** Батарея — это все
инструменты каталога на шести стендах, каждый двумя наборами аргументов:
годными и негодными. Годные доводят до успеха и до отказов окружения,
негодные — до отказов разбора, хранилища и движка; вместе они накрывают все
тексты отказов блока, а не четыре, названные разбором безопасности. Проверять
именно те четыре бессмысленно: пятый, написанный завтра, проехал бы мимо.

Среди стендов есть тот промежуточный, который описан в самом `.env.example`
(шаги 1→2→3): `AUDIT_DATA_DIR` первое время смотрит в обычный каталог, а не
на указатель хранилища, и любая публикация в этом состоянии — отказ.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from mcp_checklist_harness import build_methodology
from mcp_checklist_harness import handle_confirmed as handle
from mcp_places import сверить
from ratings_samples import rko_violations

from src.mcp.catalogue import KIND_PLAN, TOOLS
from src.mcp.checklist import Store, current_version
from src.mcp.checklist_tools import MAX_NOTE
from src.mcp.errors import McpError

# "HQ", а не прежняя "укашка" (волна 1, #340): вызовы идут через `handle` →
# `rpc._aimed`, а та наводит правящий инструмент в `space_of(tenant)`, который
# требует годный слаг пространства. `space_of("HQ")` приводится к "hq"
# (`DEFAULT_SPACE`), и вся батарея продолжает работать слово в слово.
АРЕНДАТОР = "HQ"

#: Версия, которой в хранилище заведомо нет: и там, где спросить действующую
#: не у кого, и как негодный аргумент публикации.
ЗАГЛУШКА_ВЕРСИИ = "imf-2026-09-03-000000000000"

#: Абсолютный путь в тексте: косая черта не после слова (чтобы «D1/D2» и
#: «и/или» не считались путём) и хотя бы два уровня — то есть ровно то, по чему
#: читается устройство каталогов на машине.
АБСОЛЮТНЫЙ_ПУТЬ = re.compile(r"(?<![\w~/])/(?:[^\s/\"'<>,;)»]+/)+[^\s/\"'<>,;)»]*")

#: Годные аргументы каждого инструмента: доводят до успеха там, где стенд
#: собран, и до отказа окружения там, где он сломан.
ГОДНЫЕ: dict[str, dict[str, Any]] = {
    "sales_summary": {},
    "quality_summary": {},
    # Страна не из словаря: отказ правила имени до записи — стенд не пополняется.
    "create_unit": {"country": "XX", "name": "Белград-1"},
    "import_create_inspection": {
        "unit": "Белград-1",
        "date": "2024-03-15",
        "checklist_code": "bizdev",
        "auditor": "Ivan",
    },
    "import_add_finding": {
        "inspection_id": "00000000-0000-0000-0000-000000000001",
        "code": "CLN01",
        "level": "D1",
        "zone": "fridge",
        "text": "пол в пятнах",
    },
    "import_add_findings": {
        "inspection_id": "00000000-0000-0000-0000-000000000001",
        "findings": [{"text": "пол в пятнах", "code": "CLN01", "level": "D1", "zone": "fridge"}],
    },
    "import_suggest_items": {
        "inspection_id": "00000000-0000-0000-0000-000000000001",
        "text": "пол в пятнах",
    },
    "import_match_findings": {
        "inspection_id": "00000000-0000-0000-0000-000000000001",
        "findings": [{"text": "пол в пятнах"}],
    },
    "import_edit_inspection": {
        "inspection_id": "00000000-0000-0000-0000-000000000001",
        "date": "2020-01-01",
    },
    "list_action_plans": {"status": "on_review"},
    "get_action_plan": {"request_id": "00000000-0000-0000-0000-000000000001"},
    "accept_action_plan": {"request_id": "00000000-0000-0000-0000-000000000001"},
    "return_action_plan": {
        "request_id": "00000000-0000-0000-0000-000000000001",
        "comment": "уточнить меры",
    },
    "confirm_plan_row": {
        "request_id": "00000000-0000-0000-0000-000000000001",
        "row_id": "00000000-0000-0000-0000-000000000001",
    },
    "return_plan_row": {
        "request_id": "00000000-0000-0000-0000-000000000001",
        "row_id": "00000000-0000-0000-0000-000000000001",
        "reason": "нет фото",
    },
    "set_plan_count_from": {
        "request_id": "00000000-0000-0000-0000-000000000001",
        "count_from": "2026-10-01",
    },
    "fill_plan_row": {
        "request_id": "00000000-0000-0000-0000-000000000001",
        "row_id": "00000000-0000-0000-0000-000000000001",
        "measure": "помыть",
    },
    "submit_action_plan": {"request_id": "00000000-0000-0000-0000-000000000001"},
    "start_plan_row": {
        "request_id": "00000000-0000-0000-0000-000000000001",
        "row_id": "00000000-0000-0000-0000-000000000001",
    },
    "finish_plan_row": {
        "request_id": "00000000-0000-0000-0000-000000000001",
        "row_id": "00000000-0000-0000-0000-000000000001",
    },
    "save_inspection_letter": {
        "id": "00000000-0000-0000-0000-000000000001",
        "text": "письмо",
    },
    "save_batch_letter": {
        "ids": [
            "00000000-0000-0000-0000-000000000001",
            "00000000-0000-0000-0000-000000000002",
        ],
        "text": "письмо",
    },
    "batch_letter": {
        "ids": [
            "00000000-0000-0000-0000-000000000001",
            "00000000-0000-0000-0000-000000000002",
        ]
    },
    "move_inspection": {
        "inspection_id": "00000000-0000-0000-0000-000000000001",
        "date": "2020-01-01",
        "reason": "опечатка",
    },
    "import_edit_finding": {
        "inspection_id": "00000000-0000-0000-0000-000000000001",
        "n": 1,
        "level": "D2",
    },
    "import_remove_finding": {"inspection_id": "00000000-0000-0000-0000-000000000001", "n": 1},
    "import_get_inspection": {"inspection_id": "00000000-0000-0000-0000-000000000001"},
    "import_list_drafts": {},
    "import_add_photo": {
        "inspection_id": "00000000-0000-0000-0000-000000000001",
        "n": 1,
        "image_base64": "aGVsbG8=",
        "mime": "image/jpeg",
    },
    "import_upload_photos": {"inspection_id": "00000000-0000-0000-0000-000000000001"},
    "import_remove_photo": {
        "inspection_id": "00000000-0000-0000-0000-000000000001",
        "n": 1,
        "photo": "00000000-0000-0000-0000-000000000002",
    },
    "import_clear_photos": {"inspection_id": "00000000-0000-0000-0000-000000000001", "n": 1},
    "import_info_fields": {"inspection_id": "00000000-0000-0000-0000-000000000001"},
    "import_set_info": {
        "inspection_id": "00000000-0000-0000-0000-000000000001",
        "values": {"INF03": "yes"},
    },
    "import_accept_inspection": {
        "inspection_id": "00000000-0000-0000-0000-000000000001",
        "confirm_unit": "Белград-1",
        "confirm_date": "2024-03-15",
    },
    "import_discard_draft": {
        "inspection_id": "00000000-0000-0000-0000-000000000001",
        "confirm_unit": "Белград-1",
        "confirm_date": "2024-03-15",
    },
    # Загрузка рейтингов (D320): разобранный файл доходит до базы, а её здесь нет —
    # отказ базы тоже обязан прийти без путей.
    "import_ratings": {
        "kind": "rko-violations",
        "content": rko_violations().decode("utf-8"),
        "file_name": "rko.csv",
    },
    # Рейтинги и агрегаторы (D420): базы здесь нет — отказ окружения тоже без путей.
    "request_aggregators_update": {},
    "ratings_summary": {},
    "ratings_units": {},
    "ratings_unit_periods": {"unit": "Белград-1"},
    "aggregators_status": {},
    "dodois_status": {},
    "list_inspections": {},
    "unit_history": {"unit": "Белград-1"},
    "network_summary": {},
    "get_inspection": {"id": "00000000-0000-0000-0000-000000000001"},
    "findings_by_unit": {"unit": "Белград-1"},
    "inspection_letter": {"id": "00000000-0000-0000-0000-000000000001"},
    "checklist_source": {},
    "checklist_source_item": {"code": "CLN01"},
    "checklist_versions": {},
    "checklist_items": {},
    "checklist_item": {"code": "CLN01"},
    "add_checklist_item": {
        "code": "PRB01",
        "process": "Проба",
        "question_ru": "Пол сухой",
        "levels": "D1",
        "criteria": "D1: лужа",
        "version_name": "imf",
    },
    "edit_checklist_item": {
        "code": "CLN01",
        "question_ru": "Пол чистый и сухой",
        "version_name": "imf",
    },
    "remove_checklist_item": {"code": "CLN02", "version_name": "imf"},
    "restore_checklist_item": {"code": "CLN02", "version_name": "imf"},
    "add_zone": {
        "code": "terrace",
        "name_ru": "Терраса",
        "equal_shares": True,
        "version_name": "imf",
    },
    "remove_zone": {"code": "dough", "equal_shares": True, "version_name": "imf"},
    # Доли — набором и сходящиеся: иначе движок откажет, и успешного ответа
    # у этого инструмента батарея не увидит (T313).
    "set_zone_shares": {"shares": {"fridge": 70, "dough": 30}, "version_name": "imf"},
    "rename_zone": {"code": "fridge", "name_ru": "Шкаф", "version_name": "imf"},
    # Маршрут: годные коды — из справочника оснастки, иначе успешного ответа
    # у правки не увидеть (T317).
    "route": {},
    "set_route": {"zones": ["dough", "fridge"], "version_name": "imf"},
    # Ставки: годная правка — одна названная цифра; пустой вызов дверь отвергает
    # сама, и успешного ответа у неё батарея не увидела бы (T348).
    "scoring": {},
    "set_scoring": {"d1": 0.75, "version_name": "imf"},
    "configure_checklist": {"patch": {"scoring": {"plan_due_days": 8}}, "version_name": "imf"},
    "publish_checklist_version": {"version": None},
    "photo_cues": {},
    "add_photo_cue": {
        "section": "Чистота",
        "phrase": "Нагар на печи",
        "codes": ["CLN02"],
        "version_name": "imf",
    },
    "edit_photo_cue": {
        "phrase": "Стена в подтёках",
        "codes": ["CLN01"],
        "version_name": "imf",
    },
    "remove_photo_cue": {"phrase": "Стена в подтёках", "version_name": "imf"},
    "set_photo_cue_zone": {
        "phrase": "Стена в подтёках",
        "zone": "—",
        "version_name": "imf",
    },
    "photo_cue_suggestions": {},
    # Чек-лист как сущность (T344). Годные аргументы доводят и до успеха
    # (перечень читается всегда), и до отказов заведения и применения — все
    # они обязаны быть без путей: отказ называет переменную окружения, а
    # каталоги уходят в лог процесса.
    "checklists": {},
    "checklist_meta": {},
    "create_checklist": {
        "checklist": "rnd",
        "name_ru": "Аудит РНД",
        "name_en": "RnD audit",
    },
    "rename_checklist": {"name_ru": "Проверка бизнес-девелопера", "name_en": "BizDev audit"},
    "set_checklist_state": {"state": "draft"},
    "set_checklist_bot_access": {"in_bot": True},
    "apply_checklist": {},
    # Накопитель непокрытых формулировок (T270). Годные аргументы доводят и до
    # успеха (накопителя нет — законная пустота), и до отказа окружения на
    # стендах без каталога состояния; и то и другое обязано быть без путей.
    "uncovered_phrases": {},
    # Карта синонимов формулировок (T294). Годные аргументы доводят до слоя
    # базы — на этих стендах её нет, — и оба отказа обязаны быть без путей:
    # чтение карты и её правка приходят разными подключениями.
    "learned_phrases": {},
    "retract_learned_phrase": {
        "phrase": "лужа у мойки",
        "lang": "ru",
        "reason": "ведёт не к тому пункту",
    },
    "repoint_learned_phrase": {
        "phrase": "лужа у мойки",
        "lang": "ru",
        "item_code": "CLN01",
        "reason": "это про пол",
    },
    # Снятие (T211). Подтверждение названо годным: до сверки с записанным дело
    # на этих стендах не доходит — базы нет, — но негодное подтверждение
    # проверяется соседней таблицей, и оба текста обязаны быть без путей.
    "retract_inspection": {
        "id": "00000000-0000-0000-0000-000000000001",
        "reason": "правил ошибку в шапке",
        "confirm_unit": "Белград-1",
        "confirm_date": "2026-08-19",
    },
}

#: Негодные аргументы: каждый доводит до СВОЕГО отказа, и вместе они проходят
#: по текстам, до которых годные аргументы не добираются, — неизвестная
#: версия, неизвестный пункт, негодный код, слишком длинное пояснение.
#: Инструменты методики здесь отказывают ДО движка намеренно: отказ движка
#: стоит трёх подпроцессов, а годные аргументы через него и так проходят.
НЕГОДНЫЕ: dict[str, dict[str, Any]] = {
    "sales_summary": {"month": "invalid"},
    "quality_summary": {"month": "invalid"},
    "create_unit": {"country": "XX", "name": "Белград-1"},
    "import_create_inspection": {
        "unit": "Белград-1",
        "date": "2024-03-15",
        "checklist_code": "bizdev",
        "checklist_version": ЗАГЛУШКА_ВЕРСИИ,
        "auditor": "Ivan",
    },
    "import_add_finding": {
        "inspection_id": "не-uuid",
        "code": "CLN01",
        "level": "D1",
        "zone": "fridge",
        "text": "x",
    },
    "import_add_findings": {"inspection_id": "не-uuid", "findings": [{"text": "x"}]},
    "import_suggest_items": {"inspection_id": "не-uuid", "text": "x"},
    "import_match_findings": {"inspection_id": "не-uuid", "findings": [{"text": "x"}]},
    "import_edit_finding": {"inspection_id": "00000000-0000-0000-0000-000000000001", "n": 0},
    "import_edit_inspection": {"inspection_id": "не-uuid"},
    "move_inspection": {"inspection_id": "не-uuid", "reason": "x"},
    "save_inspection_letter": {"id": "не-uuid", "text": "x"},
    "save_batch_letter": {"ids": ["не-uuid", "не-uuid-2"], "text": "x"},
    "batch_letter": {"ids": ["не-uuid", "не-uuid-2"]},
    "list_action_plans": {"status": "не-статус"},
    "get_action_plan": {"request_id": "не-uuid"},
    "accept_action_plan": {"request_id": "не-uuid"},
    "return_action_plan": {"request_id": "не-uuid", "comment": ""},
    "confirm_plan_row": {"request_id": "не-uuid", "row_id": "не-uuid"},
    "return_plan_row": {"request_id": "не-uuid", "row_id": "не-uuid", "reason": ""},
    "set_plan_count_from": {"request_id": "не-uuid", "count_from": "не-дата"},
    "fill_plan_row": {"request_id": "не-uuid", "row_id": "не-uuid", "measure": "x"},
    "submit_action_plan": {"request_id": "не-uuid"},
    "start_plan_row": {"request_id": "не-uuid", "row_id": "не-uuid"},
    "finish_plan_row": {"request_id": "не-uuid", "row_id": "не-uuid"},
    "import_remove_finding": {"inspection_id": "00000000-0000-0000-0000-000000000001", "n": -1},
    "import_get_inspection": {"inspection_id": "не-uuid"},
    "import_list_drafts": {},
    "import_add_photo": {
        "inspection_id": "00000000-0000-0000-0000-000000000001",
        "n": 1,
        "image_base64": "@@@",
        "mime": "image/gif",
    },
    "import_upload_photos": {"inspection_id": "не-uuid"},
    "import_remove_photo": {"inspection_id": "не-uuid", "n": 1, "photo": "не-uuid"},
    "import_clear_photos": {"inspection_id": "не-uuid", "n": 1},
    "import_info_fields": {"inspection_id": "не-uuid"},
    "import_set_info": {"inspection_id": "не-uuid", "values": {"INF03": "yes"}},
    "import_accept_inspection": {
        "inspection_id": "00000000-0000-0000-0000-000000000001",
        "confirm_unit": "Белград-1",
        "confirm_date": "15.03.2024",
    },
    "import_discard_draft": {
        "inspection_id": "00000000-0000-0000-0000-000000000001",
        "confirm_unit": "",
        "confirm_date": "2024-03-15",
    },
    "import_ratings": {"kind": "rko-violations", "content": "не,таблица\n1,2\n"},
    "request_aggregators_update": {"aggregators": ["foody"]},
    "ratings_summary": {"period": "сентябрь"},
    "ratings_units": {"limit": 0},
    "ratings_unit_periods": {"unit": "Белград-1", "rating_type": "xx"},
    "aggregators_status": {},
    "dodois_status": {"country": "не страна"},
    "list_inspections": {"limit": 0},
    "unit_history": {"unit": "   "},
    "network_summary": {"date_from": "2026-09-02", "date_to": "2026-09-01"},
    "get_inspection": {"id": "не-uuid"},
    "findings_by_unit": {"unit": "Белград-1", "limit": -1},
    "inspection_letter": {"id": "00000000-0000-0000-0000-000000000001", "lang": "de"},
    "checklist_source": {"version": ЗАГЛУШКА_ВЕРСИИ},
    "checklist_source_item": {"code": "ZZZ99"},
    "checklist_versions": {},
    "checklist_items": {"version": ЗАГЛУШКА_ВЕРСИИ},
    "checklist_item": {"code": "ZZZ99"},
    "add_checklist_item": {
        "process": "Проба",
        "question_ru": "Пол сухой",
        "levels": "D1",
        "kind": "off",
    },
    "edit_checklist_item": {"code": "CLN01", "levels": "D1", "version_name": "imf-2026-09-03"},
    "remove_checklist_item": {"code": "--hard"},
    "restore_checklist_item": {"code": "CLN 02"},
    "add_zone": {"code": "тесто", "name_ru": "Тесто"},
    "remove_zone": {"code": "dough", "note": "я" * (MAX_NOTE + 1)},
    "set_zone_shares": {"shares": {"fridge": 70}},
    "rename_zone": {"code": "терраса", "name_ru": "Терраса"},
    "route": {"version": ЗАГЛУШКА_ВЕРСИИ},
    "set_route": {"zones": ["terrace"]},
    "scoring": {"version": ЗАГЛУШКА_ВЕРСИИ},
    # Ни одной названной ставки — отказ двери, а не версия, ничем не
    # отличающаяся от предыдущей.
    "set_scoring": {},
    "configure_checklist": {"patch": {}},
    "photo_cues": {"version": ЗАГЛУШКА_ВЕРСИИ},
    "add_photo_cue": {"section": "Чистата", "phrase": "Пятно", "codes": ["CLN01"]},
    "edit_photo_cue": {"phrase": "Стена в потёках", "codes": ["ZZZ99"]},
    "remove_photo_cue": {"phrase": "Потолок"},
    "set_photo_cue_zone": {"phrase": "Стена в потёках", "zone": "hall"},
    "publish_checklist_version": {"version": ЗАГЛУШКА_ВЕРСИИ},
    # Код чек-листа становится куском пути внутри хранилища: побег по нему
    # обязан приходить отказом, и отказ обязан быть без путей.
    "checklists": {"checklist": "../побег"},
    "checklist_meta": {"checklist": "нет-такого"},
    "create_checklist": {"checklist": "ПРОПИСНЫМИ", "name_ru": "Х", "name_en": "X"},
    "rename_checklist": {"checklist": "нет-такого", "name_ru": "Х", "name_en": "X"},
    "set_checklist_state": {"state": "неизвестное"},
    "set_checklist_bot_access": {"checklist": "нет-такого", "in_bot": True},
    "apply_checklist": {"checklist": "нет-такого"},
    # Порог назван процентами вместо доли: отказ приходит до базы и до
    # движка, и по тексту видно, что шкала не та, — а не пустая выдача
    # «промахов не найдено», которая читается как измеренное качество.
    "photo_cue_suggestions": {"min_confidence": 70},
    # Предел нулём: отказ приходит до чтения накопителя и называет умолчание,
    # а не отдаёт пустую выдачу, которую спросивший прочтёт как «непокрытых
    # формулировок нет».
    "uncovered_phrases": {"limit": 0},
    # Предел нулём: выдача из нуля строк читается как пустая карта, поэтому
    # отказ приходит до базы и называет умолчание.
    "learned_phrases": {"limit": 0},
    # Причина одними пробелами: отказ приходит до базы и говорит, чего не
    # хватает, — снятая без основания строка неотличима от подчистки карты.
    "retract_learned_phrase": {"phrase": "лужа у мойки", "lang": "ru", "reason": " "},
    # Пункт, которого в методике нет: отказ приходит до базы и называет код.
    # Записанный молча, он оставил бы строку карты исправленной и неработающей.
    "repoint_learned_phrase": {
        "phrase": "лужа у мойки",
        "lang": "ru",
        "item_code": "ZZZ99",
        "reason": "это про пол",
    },
    # Дата подтверждения записана не по ISO: отказ приходит до базы и называет
    # ожидаемый вид, а не «проверка не найдена».
    "retract_inspection": {
        "id": "00000000-0000-0000-0000-000000000001",
        "reason": "правил ошибку в шапке",
        "confirm_unit": "Белград-1",
        "confirm_date": "19.08.2026",
    },
}

НАБОРЫ = {"годные": ГОДНЫЕ, "негодные": НЕГОДНЫЕ}


@dataclass(frozen=True)
class Ответ:
    """Один текст, который увидел бы агент."""

    стенд: str
    инструмент: str
    набор: str
    текст: str


@dataclass(frozen=True)
class Батарея:
    """Прогон целиком: где он жил и что ответил."""

    корень: Path
    ответы: tuple[Ответ, ...]


def _версия(store: Store | None) -> str:
    """Действующая версия хранилища либо заглушка, если хранилище не отвечает."""
    if store is None:
        return ЗАГЛУШКА_ВЕРСИИ
    try:
        return current_version(store)
    except McpError:
        return ЗАГЛУШКА_ВЕРСИИ


def _ломающая(корень: Path) -> Path:
    """Методика, на которой движок падает без общего перехвата.

    Файлы на месте, поэтому хранилище её принимает и доходит до движка, а
    движок спотыкается о ставки вычетов и печатает трейсбек. В трейсбеке —
    путь к его собственным файлам, то есть каталог, куда развёрнут продукт,
    вместе с именем пользователя: это тот же показ диска, что и в отказе,
    только приехавший из подпроцесса.
    """
    сломанная = build_methodology(корень / "ломающая-методика")
    (сломанная / "scoring.json").write_text(json.dumps({"start_pct": "сто"}), encoding="utf-8")
    return сломанная


def _стенды(корень: Path) -> list[tuple[str, Store | None]]:
    """Шесть состояний сервера: закрытое, собранное, промежуточное и три сломанных.

    Сломанные взяты не с потолка — это ровно те, в которых блок называл агенту
    путь: методики нет, методика неполная, на месте указателя лежит не ссылка,
    движок читает не хранилище.
    """
    методика = build_methodology(корень / "методика")

    связанное = корень / "связанное-хранилище"
    current_version(Store(root=связанное, live=методика))  # заводим нулевую версию

    неполная = корень / "неполная-методика"
    неполная.mkdir(parents=True, exist_ok=True)
    (неполная / "checklist.csv").write_text("id,kind\n", encoding="utf-8")

    сбитый = корень / "сбитый-указатель"
    сбитый.mkdir(parents=True, exist_ok=True)
    (сбитый / "current").write_text("не ссылка\n", encoding="utf-8")

    return [
        ("методика закрыта этому доступу", None),
        ("связанное хранилище", Store(root=связанное, live=связанное / "current")),
        ("бот читает другое хранилище", Store(root=корень / "х2", live=методика)),
        ("каталога методики нет", Store(root=корень / "х3", live=корень / "нет-такого")),
        ("методика неполная", Store(root=корень / "х4", live=неполная)),
        ("на месте указателя не ссылка", Store(root=сбитый, live=методика)),
        ("движок падает на этой методике", Store(root=корень / "х5", live=_ломающая(корень))),
    ]


def _тексты(ответ: dict[str, Any] | None) -> list[str]:
    """Всё, что из ответа увидит агент: и текст вызова, и текст отказа протокола."""
    if ответ is None:
        return []
    собранное: list[str] = []
    ошибка = ответ.get("error")
    if isinstance(ошибка, dict):
        собранное.append(str(ошибка.get("message", "")))
    итог = ответ.get("result")
    if isinstance(итог, dict):
        for блок in итог.get("content", []):
            if isinstance(блок, dict):
                собранное.append(str(блок.get("text", "")))
    return собранное


def _вызвать(
    имя: str,
    аргументы: dict[str, Any],
    *,
    store: Store | None,
    publication_mismatch: bool = False,
) -> dict[str, Any] | None:
    сообщение = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": имя, "arguments": аргументы},
    }
    # Право на снятие выдано намеренно: без него инструмент отвечал бы одним
    # отказом доступа, и его собственные тексты в эту батарею не попали бы
    # вовсе — а проверяются здесь именно они.
    # Хранилище подставляется обоими способами — как право на правку и как
    # исходник эталона (T315): иначе тексты инструментов чтения эталона в эту
    # батарею не попали бы, а проверяются здесь именно они.
    # Загрузка (D305) открыта тем же хранилищем и подписью — по той же причине:
    # её собственные отказы обязаны попасть в батарею.
    with pytest.MonkeyPatch.context() as env:
        if publication_mismatch and имя == "publish_checklist_version" and store is not None:
            # Обычный live-каталог допустим. Отказ вызывает публикация мимо
            # хранилища, которое читает бот; проверяем именно эту конфигурацию.
            env.setenv("MCP_CHECKLIST_STORE", str(store.root / "bot-store"))
        return handle(
            сообщение,
            tenant=АРЕНДАТОР,
            checklist=store,
            source=store,
            may_retract=True,
            imports=store,
            actor="mcp:HQ",
            role="admin",
        )


def _собрать(корень: Path) -> Батарея:
    """Прогнать батарею целиком и собрать всё, что она сказала."""
    собранное: list[Ответ] = []
    for имя_стенда, store in _стенды(корень):
        версия = _версия(store)
        for имя_набора, набор in НАБОРЫ.items():
            for spec in TOOLS:
                аргументы = {
                    ключ: (версия if ключ == "version" and значение is None else значение)
                    for ключ, значение in набор[spec.name].items()
                }
                ответ = _вызвать(
                    spec.name,
                    аргументы,
                    store=store,
                    publication_mismatch=имя_стенда == "бот читает другое хранилище",
                )
                for текст in _тексты(ответ):
                    собранное.append(Ответ(имя_стенда, spec.name, имя_набора, текст))
    return Батарея(корень=корень, ответы=tuple(собранное))


@pytest.fixture(scope="module")
def батарея(tmp_path_factory: pytest.TempPathFactory) -> Батарея:
    """Прогон один на модуль: каждая принятая правка гоняет движок подпроцессами."""
    return _собрать(tmp_path_factory.mktemp("t120"))


def test_обе_таблицы_аргументов_накрывают_весь_каталог() -> None:
    """Инструмент, забытый в таблице, выпал бы из перебора молча — и общее
    утверждение про пути перестало бы быть общим, оставшись зелёным."""
    имена = {spec.name for spec in TOOLS}

    сверить("tests/test_mcp_no_paths.py: ГОДНЫЕ", ГОДНЫЕ, имена)
    сверить("tests/test_mcp_no_paths.py: НЕГОДНЫЕ", НЕГОДНЫЕ, имена)


def test_ни_один_ответ_инструмента_не_называет_абсолютного_пути(батарея: Батарея) -> None:
    """Общее утверждение: ни успешный ответ, ни отказ не показывают агенту путь.

    Путь на диске — это устройство каталогов деплоя и имя пользователя, под
    которым поднят сервер. Ответ инструмента уходит в модель, то есть за
    пределы машины.
    """
    найдено = [
        (о.стенд, о.инструмент, о.набор, найденное.group(0))
        for о in батарея.ответы
        if (найденное := АБСОЛЮТНЫЙ_ПУТЬ.search(о.текст))
    ]

    assert найдено == []


def test_ни_один_ответ_не_называет_каталогов_самого_стенда(батарея: Батарея) -> None:
    """Второй заслон, к регулярному выражению не сводящийся: путей стенда в
    ответе нет ни в каком виде — ни целиком, ни куском."""
    корни = {str(батарея.корень), str(батарея.корень.resolve())}
    найдено = [
        (о.стенд, о.инструмент, о.набор)
        for о in батарея.ответы
        if any(корень in о.текст for корень in корни)
    ]

    assert найдено == []


def test_батарея_и_правда_доводит_инструменты_до_отказов(батарея: Батарея) -> None:
    """Утверждение про пути ничего не стоит, если батарея отвечает одними успехами.

    Здесь проверяется, что она доходит до тех отказов, ради которых заведена
    задача, — и до отказа хранилища на неизвестную версию, до которого годные
    аргументы не добираются.
    """
    склейка = "\n".join(о.текст for о in батарея.ответы)

    assert "на сервере не найден" in склейка, "отказ про ненайденную методику не случился"
    assert "не хватает" in склейка, "отказ про неполную методику не случился"
    assert "лежит не ссылка" in склейка, "отказ про сбитый указатель не случился"
    assert "Бот не увидит эту публикацию" in склейка, "отказ публикации не случился"
    assert "в хранилище нет" in склейка, "отказ на неизвестную версию не случился"
    assert "нет в методике версии" in склейка, "отказ на неизвестный пункт не случился"
    assert "Traceback" in склейка, "движок ни разу не упал — трейсбек не проверен"


def test_батарея_доходит_и_до_успешных_ответов(батарея: Батарея) -> None:
    """Ответы без пометки отказа тоже проверены: путь уезжает и в них.

    Успешная правка возвращает вывод движка полем `engine`, а он приходит из
    подпроцесса, работавшего во временном каталоге.
    """
    успешные = [о for о in батарея.ответы if о.текст.startswith("{")]
    версии = [json.loads(о.текст).get("version") for о in успешные]

    # Инструменты плана без живой базы отвечают отказом окружения, а не JSON: их не считаем.
    # Так же — снятие кадров черновика загрузки (D627): без базы оно упирается в чтение черновика.
    # И сохранение письма (D665) и общее письмо (D739): батарея зовёт их с несуществующими
    # проверками — отказ, не JSON.
    # Бизнес-сводки тоже требуют живую базу: без неё успешного ответа здесь нет.
    без_базы = sum(
        1
        for spec in TOOLS
        if spec.kind == KIND_PLAN
        or spec.name
        in {
            "import_remove_photo",
            "import_clear_photos",
            "save_inspection_letter",
            "save_batch_letter",
            "batch_letter",
            "dodois_status",
            "sales_summary",
            "quality_summary",
        }
    )
    assert len(успешные) >= len(TOOLS) - без_базы, "успешных ответов слишком мало для утверждения"
    assert any(версия for версия in версии), "ни одна правка не дошла до новой версии"


def test_отказ_публикации_объясняет_причину_без_путей(tmp_path: Path) -> None:
    """Публикация в другое хранилище, чем читает бот, объясняется словами без путей.

    Вырезать объяснение нельзя: без него человек видит отказ и не знает, что
    именно поправить в настройках.
    """
    методика = build_methodology(tmp_path / "методика")
    store = Store(root=tmp_path / "хранилище", live=методика)
    версия = current_version(store)

    ответ = _вызвать(
        "publish_checklist_version", {"version": версия}, store=store, publication_mismatch=True
    )
    текст = _тексты(ответ)[0]

    assert ответ is not None and ответ["result"]["isError"] is True
    assert not АБСОЛЮТНЫЙ_ПУТЬ.search(текст)
    assert "другое хранилище" in текст
    assert "MCP_CHECKLIST_STORE" in текст
    assert "current" in текст


def test_путь_ушёл_в_лог_сервера_а_не_пропал(tmp_path: Path, capsys: Any) -> None:
    """Путь нужен тому, кто держит сервер, — иначе отказ нечем чинить. Он
    печатается в лог процесса: лог остаётся на машине, ответ уходит в модель."""
    методика = build_methodology(tmp_path / "методика")
    store = Store(root=tmp_path / "хранилище", live=методика)
    версия = current_version(store)
    capsys.readouterr()

    _вызвать(
        "publish_checklist_version", {"version": версия}, store=store, publication_mismatch=True
    )

    лог = capsys.readouterr().err
    assert str(store.root / "bot-store") in лог
    assert str(store.root) in лог


@pytest.mark.parametrize(
    ("стенд", "живая", "ожидание"),
    [
        ("нет каталога", "нет-такого", "на сервере не найден"),
        ("неполный каталог", "половина", "не хватает"),
    ],
)
def test_отказ_на_заведении_хранилища_объясняет_причину_без_путей(
    tmp_path: Path, стенд: str, живая: str, ожидание: str
) -> None:
    """Хранилище заводится снимком боевой методики. Не нашлось её или нашлась
    половина — сказать об этом надо, назвав переменную, а не путь."""
    половина = tmp_path / "половина"
    половина.mkdir()
    (половина / "checklist.csv").write_text("id,kind\n", encoding="utf-8")

    store = Store(root=tmp_path / "хранилище", live=tmp_path / живая)
    ответ = _вызвать("checklist_versions", {}, store=store)
    текст = _тексты(ответ)[0]

    assert ответ is not None and ответ["result"]["isError"] is True
    assert not АБСОЛЮТНЫЙ_ПУТЬ.search(текст), стенд
    assert ожидание in текст
    assert "AUDIT_DATA_DIR" in текст


def test_отказ_на_сбитом_указателе_объясняет_причину_без_путей(tmp_path: Path) -> None:
    """На месте указателя действующей версии лежит не ссылка. Назвать надо
    файл внутри хранилища и переменную, а не путь на диске."""
    методика = build_methodology(tmp_path / "методика")
    корень = tmp_path / "хранилище"
    корень.mkdir()
    (корень / "current").write_text("не ссылка\n", encoding="utf-8")

    ответ = _вызвать("checklist_versions", {}, store=Store(root=корень, live=методика))
    текст = _тексты(ответ)[0]

    assert ответ is not None and ответ["result"]["isError"] is True
    assert not АБСОЛЮТНЫЙ_ПУТЬ.search(текст)
    assert "MCP_CHECKLIST_STORE" in текст


def test_отказ_движка_по_прежнему_приходит_словами_движка(tmp_path: Path) -> None:
    """Пути вычищены, а объяснение движка — нет: правку отклонил он, и почему
    именно, знает только он (`_clean` вычищает пути, а не текст)."""
    методика = build_methodology(tmp_path / "методика")
    store = Store(root=tmp_path / "хранилище", live=методика)

    ответ = _вызвать(
        "add_checklist_item",
        {"process": "Проба", "question_ru": "Пол сухой", "levels": "D1", "version_name": "imf"},
        store=store,
    )
    текст = _тексты(ответ)[0]

    assert ответ is not None and ответ["result"]["isError"] is True
    assert "нет критериев" in текст
    assert not АБСОЛЮТНЫЙ_ПУТЬ.search(текст)
