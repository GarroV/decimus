"""Расчёты сводки рейтингов (D324): чистые функции над уже прочитанными фактами.

Средние не округляются; граница Top/Bottom и зоны риска судится по значению
с точностью показа (`SCORE_DIGITS`, P38) — экран и раскладка не расходятся.
Решения плана: страна — среднее
пиццерий (каждая — среднее своих периодов), итог группы — среднее всех
пиццерий группы; ровно порог — в Bottom; зона риска — строго ниже порога во
всех последних N периодах.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from statistics import fmean

from .model import AUTO_MARKS, CATEGORY_REMARK, CATEGORY_VIOLATION, RKO, RS

TOP_LIMIT = 10
VIOLATIONS_LIMIT = 5
_COUNTED = (CATEGORY_VIOLATION, CATEGORY_REMARK)
DELTA_DIGITS = 1  # точность показа на экране; знак дельты судится по ней
SCORE_DIGITS = 1  # точность показа оценки; с порогом сравнивается показанное (P38)


def shown(score: float) -> float:
    """Оценка так, как её видит человек: с порогом сравнивается она, а не хвост."""
    return round(score, SCORE_DIGITS)


def _strip_mark(text: str) -> str:
    """Текст без пробелов-повторов и без хвостовой пометки автодетекции."""
    clean = " ".join(text.split())
    for mark in AUTO_MARKS:
        if clean.endswith(mark):
            return clean[: -len(mark)].rstrip()
    return clean


def normalize_text(text: str) -> str:
    """Ключ сравнения нарушения: без пометки (ML)/(ИИ)/(AI), пробелы схлопнуты, casefold."""
    return _strip_mark(text).casefold()


@dataclass(frozen=True)
class Fact:
    unit: str
    unit_name: str
    country: str
    rating_type: str
    period_id: int
    begin_on: date
    score: float
    end_on: date | None = None


@dataclass(frozen=True)
class ViolationFact:
    unit: str
    unit_name: str
    country: str
    text: str
    parent_name: str | None
    category: str
    amount: int


@dataclass(frozen=True)
class HardRule:
    rating_type: str
    match: str
    pattern: str


def unit_averages(facts: Sequence[Fact], rating_type: str) -> dict[str, float]:
    by_unit: dict[str, list[float]] = {}
    for fact in facts:
        if fact.rating_type == rating_type:
            by_unit.setdefault(fact.unit, []).append(fact.score)
    return {unit: fmean(scores) for unit, scores in by_unit.items()}


def unit_counts(facts: Sequence[Fact], rating_type: str) -> dict[str, int]:
    """Страна → сколько пиццерий с оценкой этого типа в фактах."""
    where = _countries(facts)
    counts: dict[str, int] = {}
    for unit in unit_averages(facts, rating_type):
        counts[where[unit]] = counts.get(where[unit], 0) + 1
    return counts


def _countries(facts: Sequence[Fact]) -> dict[str, str]:
    return {fact.unit: fact.country for fact in facts}


def _group_mean(
    averages: dict[str, float], where: dict[str, str], countries: Sequence[str]
) -> float | None:
    values = [avg for unit, avg in averages.items() if where[unit] in countries]
    return fmean(values) if values else None


def group_average(
    facts: Sequence[Fact], rating_type: str, countries: Sequence[str]
) -> float | None:
    return _group_mean(unit_averages(facts, rating_type), _countries(facts), countries)


def country_average(facts: Sequence[Fact], rating_type: str, country: str) -> float | None:
    return group_average(facts, rating_type, [country])


@dataclass(frozen=True)
class Point:
    """Точка графика (D396): средняя группы за один период рейтинга — по
    пиццериям (D353); `units` — сколько пиццерий в ней."""

    begin: date
    end: date
    avg: float
    units: int


def points(facts: Sequence[Fact], rating_type: str, countries: Sequence[str]) -> tuple[Point, ...]:
    """Точка на каждый период рейтинга в фактах, старые первыми. Факты — те же,
    что у средней за период: график показывает, из чего она сложилась."""
    by_period: dict[int, tuple[date, date, list[float]]] = {}
    for fact in facts:
        if fact.rating_type == rating_type and fact.country in countries:
            entry = by_period.setdefault(
                fact.period_id, (fact.begin_on, fact.end_on or fact.begin_on, [])
            )
            entry[2].append(fact.score)
    return tuple(
        Point(begin, end, fmean(scores), len(scores))
        for begin, end, scores in sorted(by_period.values(), key=lambda e: e[0])
    )


def delta(current: float | None, previous: float | None) -> float | None:
    if current is None or previous is None:
        return None
    return round(current - previous, DELTA_DIGITS) + 0.0  # + 0.0 убирает «-0.0»


@dataclass(frozen=True)
class CountryLine:
    country: str
    rs: float | None
    rko: float | None
    rs_delta: float | None
    rko_delta: float | None


@dataclass(frozen=True)
class _Means:
    """Средние по пиццериям одного набора фактов, посчитанные один раз.

    Строка на каждую страну и итог раньше пересчитывали средние всего набора
    заново — 100 проходов по фактам на экран «Рейтинги» (~0,3 с, замер
    14.10.2026). Средняя группы та же: те же значения в том же порядке.
    """

    rs: dict[str, float]
    rko: dict[str, float]
    where: dict[str, str]

    @classmethod
    def of(cls, facts: Sequence[Fact]) -> _Means:
        return cls(unit_averages(facts, RS), unit_averages(facts, RKO), _countries(facts))

    def group(self, rating_type: str, countries: Sequence[str]) -> float | None:
        return _group_mean(self.rs if rating_type == RS else self.rko, self.where, countries)


def _line(code: str, current: _Means, previous: _Means, countries: Sequence[str]) -> CountryLine:
    rs = current.group(RS, countries)
    rko = current.group(RKO, countries)
    return CountryLine(
        code,
        rs,
        rko,
        delta(rs, previous.group(RS, countries)),
        delta(rko, previous.group(RKO, countries)),
    )


def score_lines(
    current: Sequence[Fact], previous: Sequence[Fact], countries: Sequence[str]
) -> tuple[tuple[CountryLine, ...], CountryLine]:
    сейчас, было = _Means.of(current), _Means.of(previous)
    lines = tuple(_line(code, сейчас, было, [code]) for code in countries)
    return lines, _line("", сейчас, было, countries)


@dataclass(frozen=True)
class UnitScore:
    unit: str
    unit_name: str
    country: str
    score: float
    delta: float | None = None  # к своей средней за прошлый период; не было — None


def top_bottom(
    facts: Sequence[Fact],
    rating_type: str,
    *,
    threshold: float,
    limit: int = TOP_LIMIT,
    previous: Sequence[Fact] = (),
) -> tuple[tuple[UnitScore, ...], tuple[UnitScore, ...]]:
    names = {fact.unit: (fact.unit_name, fact.country) for fact in facts}
    before = unit_averages(previous, rating_type)
    scored = [
        UnitScore(unit, *names[unit], avg, delta(avg, before.get(unit)))
        for unit, avg in unit_averages(facts, rating_type).items()
    ]
    top = sorted(
        (u for u in scored if shown(u.score) > threshold),
        key=lambda u: (-u.score, u.unit_name, u.unit),
    )
    bottom = sorted(
        (u for u in scored if shown(u.score) <= threshold),
        key=lambda u: (u.score, u.unit_name, u.unit),
    )
    return tuple(top[:limit]), tuple(bottom[:limit])


@dataclass(frozen=True)
class ViolationLine:
    text: str
    count: int


@dataclass(frozen=True)
class ViolationBlock:
    """checkups == 0 сохраняется: «нет данных» отличимо от «нарушений нет»."""

    total: int
    checkups: int
    per_checkup: float | None
    top: tuple[ViolationLine, ...]

    @property
    def has_data(self) -> bool:
        """Есть проверки или нарушения: РС таблицы контроля — нарушения без числа проверок."""
        return self.checkups != 0 or self.total != 0


def violation_block(
    facts: Sequence[ViolationFact], *, checkups: int, limit: int = VIOLATIONS_LIMIT
) -> ViolationBlock:
    counts: Counter[str] = Counter()
    shown: dict[str, str] = {}  # ключ -> первое встретившееся написание без пометки
    for fact in facts:
        if fact.category in _COUNTED:
            key = normalize_text(fact.text)
            counts[key] += fact.amount
            shown.setdefault(key, _strip_mark(fact.text))
    total = sum(counts.values())
    top = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:limit]
    return ViolationBlock(
        total,
        checkups,
        total / checkups if checkups else None,
        tuple(ViolationLine(shown[key], n) for key, n in top),
    )


def _hard_patterns(
    rules: Sequence[HardRule], rating_type: str
) -> tuple[tuple[str, str, re.Pattern[str]], ...]:
    return tuple(
        (rule.match, pattern, re.compile(r"(?<!\w)" + re.escape(pattern), re.IGNORECASE))
        for rule in rules
        if rule.rating_type == rating_type
        for pattern in (normalize_text(rule.pattern),)
    )


def _matches_hard(
    fact: ViolationFact, patterns: Sequence[tuple[str, str, re.Pattern[str]]]
) -> bool:
    text = normalize_text(fact.text)
    parent = normalize_text(fact.parent_name or "")
    for match, pattern, compiled in patterns:
        if match == "text" and text == pattern:
            return True
        if match == "contains" and (
            compiled.search(text) is not None or compiled.search(parent) is not None
        ):
            return True
    return False


def hard_lines(
    facts: Sequence[ViolationFact], rules: Sequence[HardRule], rating_type: str
) -> tuple[ViolationFact, ...]:
    patterns = _hard_patterns(rules, rating_type)
    hard = (fact for fact in facts if _matches_hard(fact, patterns))
    return tuple(
        sorted(
            hard,
            key=lambda fact: (
                fact.country,
                fact.unit_name,
                fact.unit,
                normalize_text(fact.text),
                fact.parent_name or "",
                fact.amount,
            ),
        )
    )


@dataclass(frozen=True)
class RiskUnit:
    unit: str
    unit_name: str
    country: str
    rating_type: str
    scores: tuple[float, ...]

    @property
    def average(self) -> float:
        """Средняя оценка окна — по ней пиццерия и попала в зону риска."""
        return fmean(self.scores)


def risk_zone(
    facts: Sequence[Fact], period_ids: Sequence[int], *, rating_type: str, threshold: float
) -> tuple[RiskUnit, ...]:
    """period_ids — последние N периодов типа, старые первыми; неполное окно не судится.

    В зоне — пиццерия, у которой СРЕДНЯЯ оценка этих N периодов ниже порога (с точностью
    показа, P38), а не каждая из них: одна оценка на пороге или чуть выше не выводит из
    зоны того, кто проседает (решение контролинга 23.10.2026, было «N подряд ниже»).
    """
    if not period_ids:
        return ()
    by_unit: dict[str, dict[int, Fact]] = {}
    for fact in facts:
        if fact.rating_type == rating_type and fact.period_id in period_ids:
            by_unit.setdefault(fact.unit, {})[fact.period_id] = fact
    zone = []
    for unit, by_period in by_unit.items():
        if len(by_period) != len(period_ids):
            continue
        scores = tuple(by_period[pid].score for pid in period_ids)
        if shown(fmean(scores)) < threshold:
            sample = by_period[period_ids[-1]]
            zone.append(RiskUnit(unit, sample.unit_name, sample.country, rating_type, scores))
    return tuple(sorted(zone, key=lambda u: (u.country, u.unit_name)))
