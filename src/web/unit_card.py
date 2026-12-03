"""Карточка точки: где пиццерия сейчас, куда движется и что у неё не чинится.

Ни одна цифра здесь не считается заново. Проценты, буквы, доли зон и потери
приходят такими, какими их записал движок при завершении проверки, — экран
только раскладывает записанное (CLAUDE.md, «Оценку не считать заново»).
Единственное, что этот модуль вычисляет сам, — высота столбика на полосе
движения, и это свойство картинки, а не оценка.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date

from src.domain.models import NON_DEDUCTING, localized

from ..db import queries
from ..db.models import LEGACY_CODE, NO_CLASS, FindingRow, InspectionRow
from ..db.reach import Reach

#: Сколько последних проверок показывает полоса движения и по скольким
#: считается повтор. Цифра из прототипа владельца: шесть обходов — это около
#: полутора лет плановых проверок, на таком окне повтор уже видно, а случайное
#: совпадение ещё не выглядит системой.
ОКНО = 6

#: Столбик ниже этого не рисуется: проверка с худшим процентом ряда обязана
#: остаться видимой полоской, иначе она читается как «проверки не было».
МИНИМУМ_СТОЛБИКА = 6.0


@dataclass(frozen=True)
class Bar:
    """Один столбик полосы движения оценки."""

    inspection_id: str
    on: date
    pct: float
    grade: str
    #: Высота в процентах поля. Считается от обрезанной шкалы (см. `_floor`),
    #: поэтому сама по себе цифрой оценки не является и на экран не выводится.
    height: float


@dataclass(frozen=True)
class WeakProcess:
    """Слабое направление (процесс методики) последней проверки."""

    code: str
    name: str
    loss: float


#: Клетка полосы повторов. Три состояния, а не два, и разница существенная:
#: `seen` — нарушение в той проверке записано (НАБЛЮДЕНИЕ, «такое уже было»),
#: `doubled` — аудитор отметил его повтором и вычет удвоен (ФАКТ РАСЧЁТА).
#: Показывать их одинаково значит выдавать наблюдение за решение о цене.
НЕТ, ВИДЕЛИ, ВДВОЕ = "none", "seen", "doubled"


@dataclass(frozen=True)
class Repeat:
    """Нарушение, встретившееся в окне больше одного раза."""

    code: str
    text: str
    zone: str
    #: По отметке на каждую проверку окна, слева старая: `none`/`seen`/`doubled`.
    marks: tuple[str, ...]
    #: Сколько раз встречалось — наблюдение по записям окна.
    times: int
    #: Сколько раз засчитано вдвое — решений аудитора, а не совпадений кода.
    doubled: int = 0


@dataclass(frozen=True)
class UnitCard:
    """Всё, что показывает экран точки, одним снимком."""

    name: str
    city: str
    country: str
    partner: str
    audits_count: int
    #: Последняя проверка С ОЦЕНКОЙ: по ней плитка оценки и «последняя проверка».
    #: Визит без балла (D794) сюда не попадает — иначе плитка показала бы пустоту.
    last: InspectionRow | None
    bars: tuple[Bar, ...]
    #: Нижняя граница шкалы столбиков. Обрезанная ось без подписи — вранье
    #: картинкой, поэтому граница уезжает на экран и подписывается там.
    floor: float
    weak: tuple[WeakProcess, ...] = ()
    last_findings: tuple[FindingRow, ...] = ()
    repeats: tuple[Repeat, ...] = ()
    #: Имена зон последней проверки по коду: записи и повторы несут код зоны,
    #: а человеку показывается имя.
    zone_names: Mapping[str, str] = field(default_factory=dict)
    #: Самый свежий визит без балла, если он новее `last` (D794): «были, а балла нет».
    #: `None` — последний визит точки с оценкой, сказать нечего.
    newer_no_score: InspectionRow | None = None


def _floor(rows: tuple[InspectionRow, ...]) -> float:
    """Нижняя граница шкалы движения.

    Полный диапазон 0–100 для оценок 89–99 показывает шесть одинаковых
    столбиков и прячет ровно то, ради чего блок нужен. Ось обрезается, но
    граница возвращается наружу и подписывается на экране: обрезанная ось,
    о которой не сказано, преувеличивает разницу и читается как обвал.
    """
    оценки = [row.pct for row in rows if row.pct is not None]
    if not оценки:
        return 0.0
    низ = min(оценки)
    return max(0.0, math.floor((низ - 2) / 5) * 5)


def _bars(rows: tuple[InspectionRow, ...], *, floor: float) -> tuple[Bar, ...]:
    """Столбики от старой проверки к свежей.

    Все столбики одного вида, какой бы методикой ни была оценена проверка:
    оценка каждой верна по своей методике и стоит в ряду наравне (D365).
    """
    высота_поля = 100.0 - floor
    столбики = []
    for row in rows:
        if row.pct is None or row.grade is None:
            continue  # визит без балла (D794) в столбики оценок не идёт
        доля = 100.0 if высота_поля <= 0 else (row.pct - floor) / высота_поля * 100.0
        столбики.append(
            Bar(
                inspection_id=row.id,
                on=row.inspection_date,
                pct=row.pct,
                grade=row.grade,
                height=round(max(МИНИМУМ_СТОЛБИКА, min(100.0, доля)), 1),
            )
        )
    return tuple(столбики)


def _zone_names(by_zone: Mapping[str, object], *, lang: str) -> dict[str, str]:
    """Имя каждой зоны снимка по коду; нет имени — код."""
    имена: dict[str, str] = {}
    for код, снимок in by_zone.items():
        if isinstance(снимок, dict):
            имена[код] = localized(снимок, "name", lang) or код
    return имена


def _weak(
    by_process: Mapping[str, object] | None, *, lang: str, limit: int = 5
) -> tuple[WeakProcess, ...]:
    """Направления (процессы методики) последней проверки с потерей — тяжёлые первыми.

    Читается разбивка `by_process`, записанная движком (D511): ключ потерь —
    `loss`. Имя поля здесь не угадывается, его сторожит
    `tests/test_db_process_screens.py`. Процесс без возможных вычетов
    (`scored: false`) и с нулевой потерей не показывается; проверка без
    разбивки (историческая) даёт пустой ответ — «не записано», не «нет потерь».
    """
    процессы = []
    for код, снимок in (by_process or {}).items():
        if not isinstance(снимок, dict) or not снимок.get("scored", True):
            continue
        потеря = снимок.get("loss")
        if потеря is None:
            continue
        имя = localized(снимок, "name", lang) or код
        процессы.append(WeakProcess(code=код, name=str(имя), loss=float(потеря)))
    процессы.sort(key=lambda p: (-p.loss, p.code))
    return tuple(p for p in процессы if p.loss > 0)[:limit]


def _repeats(
    findings: tuple[FindingRow, ...], *, окно: tuple[str, ...], limit: int = 8
) -> tuple[Repeat, ...]:
    """Что не чинится: коды, записанные больше чем в одной проверке окна.

    Повтор считается здесь, а не в базе, намеренно: выборка находок отдаёт
    записанное, а обобщение — ответственность спрашивающего (см. docstring
    `queries.findings_by_unit`). Считается он по КОДУ пункта, не по
    формулировке: формулировки переводятся и правятся, коды нет.
    """
    место = {ид: n for n, ид in enumerate(окно)}
    отметки: dict[str, list[str]] = {}
    образец: dict[str, FindingRow] = {}
    for f in findings:
        n = место.get(f.inspection_id)
        # Замер и рекомендация — не нарушение: «не чинится» про них не скажешь.
        # Маркеры исторической записи (D332) — «пункт не назван» и «без класса»:
        # повтором «пункта LEGACY» они не являются.
        if n is None or f.level in NON_DEDUCTING or f.level == NO_CLASS or f.code == LEGACY_CODE:
            continue
        ряд = отметки.setdefault(f.code, [НЕТ] * len(окно))
        # Засчитанный повтор перекрывает наблюдение, но не наоборот: вторая
        # запись того же кода в одной проверке не должна гасить пометку.
        ряд[n] = ВДВОЕ if (f.repeat or ряд[n] == ВДВОЕ) else ВИДЕЛИ
        образец.setdefault(f.code, f)
    повторы = [
        Repeat(
            code=код,
            text=(образец[код].text or "").strip(),
            zone=образец[код].zone,
            marks=tuple(ряд),
            times=sum(1 for m in ряд if m != НЕТ),
            doubled=sum(1 for m in ряд if m == ВДВОЕ),
        )
        for код, ряд in отметки.items()
        if sum(1 for m in ряд if m != НЕТ) > 1
    ]
    повторы.sort(key=lambda r: (-r.doubled, -r.times, r.code))
    return tuple(повторы)[:limit]


def load(*, reach: Reach, unit: str, lang: str = "ru", окно: int = ОКНО) -> UnitCard:
    """Снимок одной точки. Пусто — значит проверок не было, и так и сказано."""
    ряд = tuple(queries.list_inspections(reach=reach, unit=unit, limit=max(окно, 1)))
    if not ряд:
        return UnitCard(
            name=unit,
            city="",
            country="",
            partner="",
            audits_count=0,
            last=None,
            bars=(),
            floor=0.0,
        )
    # Выборка отдаёт свежие первыми; полоса движения читается слева направо от
    # старой к новой, как в любом графике времени.
    по_времени = tuple(reversed(ряд))
    визит = ряд[0]
    с_баллом = next((row for row in ряд if not row.no_score), None)
    последняя = с_баллом or визит
    floor = _floor(по_времени)
    столбики = _bars(по_времени, floor=floor)
    detail = queries.get_inspection(с_баллом.id, reach=reach) if с_баллом else None
    находки = tuple(queries.findings_by_unit(reach=reach, unit=unit, limit=окно * 60))
    # География — у точки, а не у шапки проверки: город в шапке аудитор пишет
    # строкой, и «Belgrade» с «Белградом» разъезжаются (docstring
    # `queries.unit_geography`). Пусто в справочнике — показываем шапку, это
    # лучше пустого места, но источником считается справочник.
    страна, город = queries.unit_geography(reach=reach).get(последняя.unit_name, ("", ""))
    return UnitCard(
        name=последняя.unit_name,
        city=город or последняя.city,
        country=страна,
        partner=последняя.partner,
        audits_count=len(ряд),
        last=с_баллом,
        newer_no_score=визит if визит.no_score else None,
        bars=столбики,
        floor=floor,
        weak=_weak(detail.by_process if detail else None, lang=lang),
        last_findings=tuple(detail.findings) if detail else (),
        repeats=_repeats(находки, окно=tuple(row.id for row in по_времени)),
        zone_names=_zone_names(detail.by_zone if detail else {}, lang=lang),
    )
