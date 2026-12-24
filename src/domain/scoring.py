"""Оценка проверки. Считает её движок, блок только разбирает ответ.

Здесь нет и не может быть ни одной цифры методики: ни ставок вычетов, ни
порогов букв, ни долей зон. Один отчёт уже ушёл партнёру с буквой, поставленной
«на глаз», — поэтому расчёт живёт в одном месте, а его дублирование в коде
продукта запрещено технически (контракт `engine-not-imported` в `lint-imports`).
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from .config import check_environment
from .edition import pin
from .engine import run_audit
from .errors import EngineError
from .models import REPORT_LANGS, LangTexts, ProcessScore, Score, ZoneScore
from .state import assert_checklist_version

#: Ключи разбивки по зоне, которые не являются счётчиками записей. Всё
#: остальное движок называет по классу (`D1`, `D2`, `D3`, а при информационных
#: записях ещё и `D0`) — перечислять классы здесь нельзя, это методика.
ZONE_FIELDS = (
    *(f"name_{lang}" for lang in REPORT_LANGS),
    "share",
    "loss",
    "score",
    "zeroed",
    "scored",
)


def _texts(raw: Mapping[str, Any], field: str, *, default: str = "") -> LangTexts:
    """Тексты на каждый язык отчёта из ответа движка; пусто — `default` (код, если названия нет)."""
    return LangTexts((lang, str(raw.get(f"{field}_{lang}") or default)) for lang in REPORT_LANGS)


def _counts(raw: Mapping[str, Any]) -> dict[str, int]:
    return {k: int(v) for k, v in raw.items() if k not in ZONE_FIELDS}


def _zone(code: str, raw: Mapping[str, Any]) -> ZoneScore:
    return ZoneScore(
        code=code,
        name_texts=_texts(raw, "name", default=code),
        share=float(raw.get("share") or 0.0),
        counts=_counts(raw),
        loss=float(raw.get("loss") or 0.0),
        # У движка это поле называется `score` — «сколько от доли зоны осталось».
        left=None if raw.get("scored") is False else float(raw.get("score") or 0.0),
        zeroed=bool(raw.get("zeroed")),
        scored=raw.get("scored") is not False,
    )


def _process(raw: Mapping[str, Any]) -> ProcessScore:
    return ProcessScore(
        code=str(raw.get("code") or ""),
        name_texts=_texts(raw, "name"),
        scored=bool(raw.get("scored")),
        d1=int(raw.get("D1") or 0),
        d2=int(raw.get("D2") or 0),
        d3=int(raw.get("D3") or 0),
        loss=float(raw.get("loss") or 0.0),
        weight=float(raw.get("weight") or 0.0),
        score=None if raw.get("score") is None else float(raw["score"]),
        zeroed=bool(raw.get("zeroed")),
    )


def score(chat_id: int) -> Score:
    """Оценка проверки этого чата — разбор ответа `audit.py score --json`.

    Считать можно только по той методике, которой проверка помечена: иначе
    оценка выходит по новой методике под старой отметкой (T148). Издание
    берётся из снимка, снятого на старте проверки (T169), — переиздание
    методики посреди выезда цифру не двигает. Снимка нет и издание другое —
    `ChecklistVersionMismatch`, а не тихий пересчёт.
    """
    settings = check_environment()
    # Сверка ДО вызова движка: движок посчитает по тому, что ему передали, и
    # отличить ответ по чужой методике от честного по одной цифре уже нельзя.
    assert_checklist_version(chat_id, settings)
    # Методика — ТОЙ проверки, а не действующая: `pin` подставляет снимок
    # издания, при котором проверку начали.
    out = run_audit(["score", "--json"], chat_id=chat_id, settings=pin(chat_id, settings))
    try:
        raw: Any = json.loads(out)
    except json.JSONDecodeError as exc:
        raise EngineError(
            f"Движок ответил на score не разбираемым JSON: {out.strip()[:200]!r}",
            code=0,
            command="score",
        ) from exc
    return parse_score(raw)


def parse_score(raw: Mapping[str, Any]) -> Score:
    """Ответ `audit.py score --json` → `Score`. Ни одной своей операции над числами.

    Отдельно от `score`, потому что тот же ответ движка читают и те, кто
    считает не проверку чата, а записанную (пересчёт на приёмке, D200): разбор
    в двух местах разошёлся бы молча.
    """
    counts: Mapping[str, Any] = raw.get("counts") or {}
    zones: Mapping[str, Any] = raw.get("zones") or {}
    processes: Mapping[str, Any] = raw.get("by_process") or {}
    # Счётчики берутся как есть: у движка в них попадает и `D0` —
    # информационные записи, которые на процент не влияют, но в отчёте нужны.
    return Score(
        pct=float(raw["pct"]),
        grade=str(raw["grade"]),
        label_texts=_texts(raw, "grade_label"),
        counts={level: int(number) for level, number in counts.items()},
        deductions=float(raw.get("deductions") or 0.0),
        by_zone={code: _zone(code, value) for code, value in zones.items()},
        by_process={key: _process(value) for key, value in processes.items()},
        scoring_model=str(raw.get("scoring_model") or ""),
    )
