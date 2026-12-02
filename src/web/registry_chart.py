"""«Проверки»: итог, месяцы и график баллов во времени (D795).

Только геометрия и счёт по уже прочитанным строкам: оценка берётся из строки
такой, какой её положил движок (или перенёс старый отчёт, D332), и здесь не
пересчитывается. Исключение одно, и оно не оценка: **средний балл** по месяцу и
по отбору — среднее чисел, которые лежат в базе.

**Проверка без балла** — строка с `no_score` (историческая, D794: визит был, процента
в старом отчёте нет; `pct` и `grade` пусты, причина — `no_score_reason`, источник —
`source_ref`). Она входит в число проверок и пиццерий, но не в средний балл, не в точки
графика и не в линию: её рисует ромб на отдельной полосе под осью.
Признак — `no_score` или пустой `pct`; буква и источник на него не влияют.

График — серверная разметка, без скриптов: линии — SVG в процентах холста
(`viewBox 0 0 100 100`, `preserveAspectRatio="none"`, штрих не масштабируется),
точки и подписи — HTML-ссылки поверх, чтобы кружки, ромбы и буквы не
сплющивались с шириной экрана (приём `ratings_line.py`). Скрипт только
подсвечивает строку списка при наведении на точку.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from urllib.parse import urlsplit

from src.db.models import ORIGIN_LEGACY, InspectionRow

from .ratings_line import tone as score_tone
from .registry_period import Period
from .texts import t

#: Значения отбора «Результат» (`?result=`).
RESULT_SCORED = "score"
RESULT_UNSCORED = "none"
RESULTS = (RESULT_SCORED, RESULT_UNSCORED)

#: Холст графика: баллов от `PLOT_TOP` сверху до `PLOT_TOP + PLOT_SPAN` снизу, в
#: процентах высоты — запас сверху и снизу не даёт кружкам вылезти за рамку.
PLOT_TOP = 5.0
PLOT_SPAN = 90.0
#: Самый низ шкалы по умолчанию и шаг сетки, баллы.
SCALE_FLOOR = 60
GRID_STEP = 10
#: Больше стольких месяцев на оси подписываются только годы / каждый 2-й / 3-й месяц.
MONTHS_ALL = 12
MONTHS_BY_TWO = 24
MONTHS_BY_THREE = 36
#: Предел месяцев, начиная с которого на телефоне прячутся нечётные подписи.
MONTHS_PHONE = 6
#: Точка у краёв холста: подсказка выравнивается к краю, а не вылезает за него.
TIP_EDGE = 18.0
#: Уровни точек в порядке легенды (D552).
TONES = ("good", "mid", "bad")
#: Источники, которые узнаются по ссылке или названию в `source_ref`.
SOURCE_KINDS = (("buildin", "Buildin"), ("qvalon", "Qvalon"), ("decimus", "Decimus"))
# Для ссылки вид определяется по хосту и точному списку доменов, а не по подстроке.
SOURCE_DOMAINS = (("buildin.ai", "Buildin"), ("qvalon.com", "Qvalon"))


def is_scored(row: InspectionRow) -> bool:
    """Есть ли у проверки балл: `no_score` или пустой `pct` — «без балла»."""
    return not row.no_score and row.pct is not None


def score_of(row: InspectionRow) -> float | None:
    """Балл проверки числом; у визита без балла — `None`."""
    return None if row.no_score or row.pct is None else float(row.pct)


def matches_result(row: InspectionRow, result: str) -> bool:
    """Подходит ли строка под «Результат»; пусто или незнакомое — все."""
    if result == RESULT_SCORED:
        return is_scored(row)
    if result == RESULT_UNSCORED:
        return not is_scored(row)
    return True


def mean(values: Iterable[float]) -> float | None:
    """Среднее; пусто — `None` (а не ноль: «средний 0» читался бы как данные)."""
    items = list(values)
    return sum(items) / len(items) if items else None


def scores(rows: Iterable[InspectionRow]) -> list[float]:
    """Баллы только тех проверок, у которых он есть."""
    return [score for row in rows if (score := score_of(row)) is not None]


def fmt_number(value: float, lang: str, *, digits: int = 1, trim: bool = False) -> str:
    """Число с десятичным знаком языка: `94,5` по-русски, `94.5` по-английски."""
    shown = round(value, digits)
    text = f"{shown:g}" if trim else f"{shown:.{digits}f}"
    return text.replace(".", ",") if lang == "ru" else text


# ── итог и месяцы ────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Summary:
    """Строка итога: проверок, из них без балла, пиццерий, средний по тем, у кого балл."""

    total: int
    unscored: int
    units: int
    average: float | None


def summarize(rows: Sequence[InspectionRow]) -> Summary:
    return Summary(
        total=len(rows),
        unscored=sum(1 for row in rows if not is_scored(row)),
        units=len({row.unit_name for row in rows}),
        average=mean(scores(rows)),
    )


@dataclass(frozen=True)
class MonthGroup:
    """Месяц списка: проверки (новые сверху) и средний балл по тем, у кого он есть."""

    year: int
    month: int
    rows: tuple[InspectionRow, ...]
    average: float | None


def group_by_month(rows: Iterable[InspectionRow]) -> tuple[MonthGroup, ...]:
    """Месяцы от новых к старым; внутри — по дате обхода от новой, при равной — по названию."""
    by_month: dict[tuple[int, int], list[InspectionRow]] = defaultdict(list)
    for row in sorted(rows, key=lambda r: r.unit_name):
        by_month[(row.inspection_date.year, row.inspection_date.month)].append(row)
    groups = []
    for (year, month), items in sorted(by_month.items(), reverse=True):
        items.sort(key=lambda r: r.inspection_date, reverse=True)
        groups.append(MonthGroup(year, month, tuple(items), mean(scores(items))))
    return tuple(groups)


def monthly_averages(rows: Iterable[InspectionRow]) -> tuple[tuple[int, int, float, int], ...]:
    """Средний балл за месяц по возрастанию: `(год, месяц, средний, сколько с баллом)`.

    Месяц, где все проверки без балла, в ряд не попадает — линия не проваливается в ноль.
    """
    by_month: dict[tuple[int, int], list[float]] = defaultdict(list)
    for row in rows:
        if (score := score_of(row)) is not None:
            by_month[(row.inspection_date.year, row.inspection_date.month)].append(score)
    return tuple(
        (year, month, sum(values) / len(values), len(values))
        for (year, month), values in sorted(by_month.items())
    )


# ── источник ─────────────────────────────────────────────────────────────────


def source_label(row: InspectionRow, lang: str) -> str:
    """Вид источника: Buildin / Qvalon / Decimus / письмо; не узнали — пусто.

    Узнаётся по `source_ref` (ссылка или название); у обычной проверки без него —
    по происхождению (обход — Decimus, старый отчёт — «Старый отчёт»). Хост ссылки
    сюда не попадает: сама ссылка уже есть в строке.
    """
    ref = row.source_ref.strip().casefold()
    if _looks_like_link(ref):
        # ссылка: только разобранный хост безопасной ссылки; подстрока не в счёт
        host = urlsplit(_safe_link(ref)).hostname or ""
        for domain, label in SOURCE_DOMAINS:
            if host == domain or host.endswith("." + domain):
                return label
        return ""
    for needle, label in SOURCE_KINDS:
        if needle in ref:
            return label
    if any(word in ref for word in ("письм", "mail", "letter")):
        return t("registry.source.letter", lang)
    if ref or row.no_score:
        return ""
    if row.origin == ORIGIN_LEGACY:
        return t("registry.source.legacy", lang)
    return t("registry.source.decimus", lang)


def _looks_like_link(ref: str) -> bool:
    return ref.strip().lower().startswith(("http://", "https://"))


def _safe_link(ref: str) -> str:
    """Ссылка, которую Python и браузер читают одинаково, иначе пусто.

    Не ссылка: обратная косая, пробельные и управляющие символы, userinfo
    (`user@host`), пустой хост. `https://evil.example\\@buildin.ai` Python читает
    как хост buildin.ai, а браузер как evil.example — такой адрес не показываем.
    """
    ref = ref.strip()
    if not _looks_like_link(ref):
        return ""
    if "\\" in ref or any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in ref):
        return ""
    try:
        parts = urlsplit(ref)
        host = parts.hostname
        has_userinfo = parts.username is not None or parts.password is not None
    except ValueError:
        return ""
    return "" if has_userinfo or not host else ref


def source_url(row: InspectionRow) -> str:
    """Ссылка на источник — только безопасный `http(s)`-адрес из `source_ref`, иначе пусто."""
    return _safe_link(row.source_ref)


# ── график ───────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Dot:
    """Точка проверки с баллом (кружок) или без него (ромб): ссылка на проверку."""

    id: str
    left: float  # % ширины холста
    top: float  # % высоты холста; у ромба не используется
    tone: str  # good / mid / bad; у ромба пусто
    tip: str  # подсказка: строки через перевод строки
    href: str
    current: bool
    align: str  # "" / "is-left" / "is-right": куда сдвинуть подсказку у края


@dataclass(frozen=True)
class Tick:
    left: float
    label: str  # месяц; пусто — отметка без подписи
    year: str  # год под подписью: у января и первой отметки
    minor: bool  # на телефоне прячется
    boundary: bool  # вертикальная черта: январь


@dataclass(frozen=True)
class GridLine:
    top: float
    label: str


@dataclass(frozen=True)
class Chart:
    grid: tuple[GridLine, ...]
    ticks: tuple[Tick, ...]
    dots: tuple[Dot, ...]
    diamonds: tuple[Dot, ...]
    average_path: str  # линия среднего за месяц (по отбору, пунктиром при выбранной пиццерии)
    unit_path: str  # линия одной пиццерии; пусто, если пиццерия не выбрана
    unit_mode: bool
    scored: int
    unscored: int
    tones: tuple[str, ...]  # какие уровни точек есть: good / mid / bad — для легенды


def _top(value: float, low: float) -> float:
    return round(PLOT_TOP + (100.0 - min(max(value, low), 100.0)) / (100.0 - low) * PLOT_SPAN, 2)


def _scale_low(values: Sequence[float]) -> int:
    """Низ шкалы: кратный десяти ниже наименьшего балла, но не выше 60 и не ниже нуля."""
    if not values:
        return SCALE_FLOOR
    return max(0, min(SCALE_FLOOR, int(min(values) // GRID_STEP) * GRID_STEP))


def _month_starts(first: date, last: date) -> list[date]:
    out, cursor = [], first.replace(day=1)
    while cursor <= last:
        out.append(cursor)
        cursor = date(cursor.year + cursor.month // 12, cursor.month % 12 + 1, 1)
    return out


def _next_month(day: date) -> date:
    return date(day.year + day.month // 12, day.month % 12 + 1, 1)


def _ticks(months: list[date], to_left: Callable[[date], float], lang: str) -> tuple[Tick, ...]:
    count = len(months)
    if count > MONTHS_BY_THREE:
        step = 0  # только годы
    elif count > MONTHS_BY_TWO:
        step = 3
    elif count > MONTHS_ALL:
        step = 2
    else:
        step = 1
    ticks = []
    labelled_seen = 0
    for index, month in enumerate(months):
        january = month.month == 1
        first = index == 0
        boundary = january and not first
        if step == 0 and not (january or first):
            continue
        # Первая отметка без своего шага месяцем не подписывается: слипалась бы со второй.
        labelled = step > 0 and (month.month - 1) % step == 0
        # Месяц подписан по середине, год (подписи только годов) — у черты января.
        left = to_left(date(month.year, month.month, 15)) if step else to_left(month)
        # На телефоне прячется каждая вторая из подписанных: шаг в 2-3 месяца тоже тесен.
        if labelled:
            labelled_seen += 1
        labelled_minor = labelled and labelled_seen % 2 == 0 and (step > 1 or count > MONTHS_PHONE)
        ticks.append(
            Tick(
                left=round(left, 2),
                label=t(f"date.mon.{month.month}", lang) if labelled else "",
                year=str(month.year) if (january or first) else "",
                minor=labelled_minor,
                boundary=boundary,
            )
        )
    return tuple(ticks)


def _tip(row: InspectionRow, lang: str) -> str:
    when = row.inspection_date.strftime("%d.%m.%Y")
    if not is_scored(row):
        kind = source_label(row, lang)
        tail = (
            t("registry.chart.tip_noscore", lang, source=kind)
            if kind
            else t("registry.chart.tip_noscore_plain", lang)
        )
        if row.no_score_reason:
            tail += "\n" + t("registry.chart.tip_reason", lang, reason=row.no_score_reason)
    else:
        grade = f" · {row.grade}" if row.grade else ""
        tail = t(
            "registry.chart.tip_score",
            lang,
            score=row.pct,
            grade=grade,
            n=row.findings_count,
        )
    return f"{row.unit_name} · {when}\n{tail}"


def _align(left: float) -> str:
    if left < TIP_EDGE:
        return "is-left"
    return "is-right" if left > 100.0 - TIP_EDGE else ""


def _path(points: Sequence[tuple[float, float]]) -> str:
    if len(points) < 2:
        return ""
    return " ".join(f"{'L' if i else 'M'}{x:.2f} {y:.2f}" for i, (x, y) in enumerate(points))


def build_chart(
    rows: Sequence[InspectionRow],
    *,
    period: Period,
    lang: str,
    href: Callable[[str], str],
    current_id: str = "",
    unit: str = "",
    reference_rows: Sequence[InspectionRow] | None = None,
) -> Chart | None:
    """График по отобранным проверкам; нет проверок — `None`.

    Ось X — время по месяцам (от первого месяца периода или данных до последнего),
    ось Y — балл. `unit` — выбранная пиццерия: её проверки соединяет линия, а
    средний по отбору (`reference_rows`, отбор без пиццерии) идёт пунктиром.
    """
    if not rows:
        return None
    dates = [row.inspection_date for row in rows]
    first = period.start or min(dates)
    last = period.end or max(dates)
    start = first.replace(day=1)
    end = _next_month(last.replace(day=1))
    span = (end - start).days or 1

    def to_left(day: date) -> float:
        return (day - start).days / span * 100.0

    scored_values = scores(rows)
    low = _scale_low(scored_values)
    grid = tuple(GridLine(_top(score, low), str(score)) for score in range(low, 101, GRID_STEP))

    def dot(row: InspectionRow) -> Dot:
        left = round(to_left(row.inspection_date), 2)
        score = score_of(row)
        return Dot(
            id=row.id,
            left=left,
            top=_top(score, low) if score is not None else 0.0,
            tone=score_tone(score) if score is not None else "",
            tip=_tip(row, lang),
            href=href(row.id),
            current=row.id == current_id,
            align=_align(left),
        )

    ordered = sorted(rows, key=lambda r: (r.inspection_date, r.unit_name))
    dots = tuple(dot(row) for row in ordered if is_scored(row))
    diamonds = tuple(dot(row) for row in ordered if not is_scored(row))
    average_rows = rows if reference_rows is None or not unit else reference_rows
    # Сравнение — только в окне оси: месяцы до первой проверки пиццерии на график не выходят.
    average_rows = [r for r in average_rows if start <= r.inspection_date < end]
    average_points = [
        (to_left(date(year, month, 15)), _top(average, low))
        for year, month, average, _ in monthly_averages(average_rows)
    ]
    unit_points = [
        (to_left(row.inspection_date), _top(score, low))
        for row in ordered
        if (score := score_of(row)) is not None
    ]
    return Chart(
        grid=grid,
        ticks=_ticks(_month_starts(start, end - timedelta(days=1)), to_left, lang),
        dots=dots,
        diamonds=diamonds,
        average_path=_path(average_points),
        unit_path=_path(unit_points) if unit else "",
        unit_mode=bool(unit),
        scored=len(dots),
        unscored=len(diamonds),
        tones=tuple(tone for tone in TONES if any(d.tone == tone for d in dots)),
    )
