"""Свёртка готовых оценок пиццерий в выборку: кластер, страна, вся сеть (D817).

Чистые функции без базы и веба. Ничего не пересчитывает в методике: итог и блоки
пиццерии приходят готовыми (`quality_data`, D804). Здесь только:

- зона итога пиццерии: 4.5 и выше — устойчиво, 4.0–4.49 — внимание, ниже 4.0 — слабо;
  без итога — «неполные данные» (есть хоть один блок) или «нет данных» (нет ни одного);
- итог и блоки выборки — простое среднее по пиццериям, у которых значение есть
  (как страна в D804); пропуск не становится нулём;
- изменение — среднее сейчас минус среднее раньше по тем же пиццериям выборки;
- «блок ниже 4.0» — у пиццерии хотя бы один видимый блок ниже 4.0, даже без итога.

Пороги 4 / 4.5 — те же предварительные ориентиры, что в разборе страны
(`quality_evidence.LOW`, `TARGET`); они не меняют баллы и буквы аудита.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from . import quality as q

LOW = Decimal(4)
TARGET = Decimal("4.5")

#: Блоки итога: ключ показа и поле готового значения пиццерии.
BLOCKS: tuple[tuple[str, str], ...] = (("lko", "lko"), ("rs", "rs_adj"), ("audit", "audit_adj"))

GOOD, WATCH, RISK, PARTIAL, NODATA = "good", "watch", "risk", "partial", "nodata"
#: Порядок зон в полосе и легенде; две последние вместе — «Без итога».
ZONES = (GOOD, WATCH, RISK, PARTIAL, NODATA)


@dataclass(frozen=True)
class Unit:
    """Пиццерия в выборке: готовые значения сейчас и в прошлом периоде."""

    id: str
    name: str
    country: str
    now: Mapping[str, Decimal | None]
    before: Mapping[str, Decimal | None] | None = None


@dataclass(frozen=True)
class Summary:
    """Свёртка выборки пиццерий."""

    units: int
    with_total: int
    total: Decimal | None
    delta: Decimal | None
    blocks: Mapping[str, Decimal | None]
    zones: Mapping[str, int]
    weak: int


def keys(audit: bool) -> tuple[str, ...]:
    """Видимые блоки: без права на проверки аудита нет (D420)."""
    return tuple(k for k, _ in BLOCKS if audit or k != "audit")


def block(values: Mapping[str, Decimal | None], key: str) -> Decimal | None:
    return values.get(dict(BLOCKS)[key])


def total(values: Mapping[str, Decimal | None] | None, audit: bool) -> Decimal | None:
    """Итог виден только с аудитом: без него он неполный и не показывается."""
    return values.get("total") if values is not None and audit else None


def tone(value: Decimal | None) -> str:
    """Зона одного значения; пустое никогда не становится устойчивым."""
    if value is None:
        return NODATA
    return RISK if value < LOW else WATCH if value < TARGET else GOOD


def zone(values: Mapping[str, Decimal | None], audit: bool) -> str:
    value = total(values, audit)
    if value is not None:
        return tone(value)
    has_block = any(block(values, k) is not None for k in keys(audit))
    return PARTIAL if has_block else NODATA


def weakest(values: Mapping[str, Decimal | None], audit: bool) -> tuple[str, Decimal] | None:
    """Самый низкий видимый блок пиццерии или `None`, если блоков нет."""
    present = [(k, v) for k in keys(audit) if (v := block(values, k)) is not None]
    return min(present, key=lambda p: p[1]) if present else None


def is_weak(values: Mapping[str, Decimal | None], audit: bool) -> bool:
    low = weakest(values, audit)
    return low is not None and low[1] < LOW


def change(unit: Unit, audit: bool) -> Decimal | None:
    now, before = total(unit.now, audit), total(unit.before, audit)
    return None if now is None or before is None else now - before


def _mean(values: Iterable[Decimal | None]) -> Decimal | None:
    return q.mean([v for v in values if v is not None])


def summarize(units: Sequence[Unit], audit: bool) -> Summary:
    """Итог, блоки, зоны и изменение выборки; пустая выборка — всё пусто."""
    totals = [total(u.now, audit) for u in units]
    now = _mean(totals)
    paired = [u for u in units if total(u.before, audit) is not None]
    before = _mean(total(u.before, audit) for u in paired)
    delta = None if now is None or before is None else now - before
    zones = {z: 0 for z in ZONES}
    for u in units:
        zones[zone(u.now, audit)] += 1
    return Summary(
        units=len(units),
        with_total=sum(v is not None for v in totals),
        total=now,
        delta=delta,
        blocks={k: _mean(block(u.now, k) for u in units) for k in keys(audit)},
        zones=zones,
        weak=sum(is_weak(u.now, audit) for u in units),
    )


def ordered(units: Sequence[Unit], audit: bool) -> list[Unit]:
    """Сначала самые низкие по итогу; без итога — в конце, неполные раньше пустых.

    Неполные внутри — по самому слабому блоку, чтобы проблемные стояли выше."""

    def key(u: Unit) -> tuple[int, Decimal, str]:
        value = total(u.now, audit)
        if value is not None:
            return (0, value, u.name.casefold())
        low = weakest(u.now, audit)
        return (1, low[1], u.name.casefold()) if low else (2, Decimal(0), u.name.casefold())

    return sorted(units, key=key)


def lowest(units: Sequence[Unit], audit: bool, n: int = 3) -> list[Unit]:
    return [u for u in ordered(units, audit) if total(u.now, audit) is not None][:n]


def movers(units: Sequence[Unit], audit: bool, n: int = 3, *, up: bool) -> list[Unit]:
    """Сильнее всего выросли (`up`) или упали; без изменения не попадают."""
    moved = [
        (u, d) for u in units if (d := change(u, audit)) is not None and (d > 0 if up else d < 0)
    ]
    moved.sort(key=lambda p: (-p[1] if up else p[1], p[0].name.casefold()))
    return [u for u, _ in moved[:n]]


def weak_blocks(units: Sequence[Unit], audit: bool, n: int = 3) -> list[tuple[Unit, str, Decimal]]:
    """Пиццерии с блоком ниже 4.0, самые низкие блоки первыми."""
    found = [(u, *low) for u in units if (low := weakest(u.now, audit)) and low[1] < LOW]
    found.sort(key=lambda p: (p[2], p[0].name.casefold()))
    return found[:n]
