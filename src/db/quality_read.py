"""Чтения для экрана «Качество» (docs/21-quality.md): РКО, РС и проверки по месяцам.

Только чтение. Баллы РКО и РС — из `ratings.scores`, проверки — процент, который записал
движок (`inspections.pct`): пересчёта нет (CLAUDE.md, «Оценку не считать заново»).
РКО включает недели, задевшие месяц. Даты РС Dodo IS обрабатывает его модуль,
резервная таблица контроля относит период к месяцу начала. Здесь также реестр,
месяцы истории и аудит с подтверждениями исправлений на конец выбранного месяца.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .ratings_read import _rows
from .reach import Reach
from .reach import require_reach as _require_reach
from .reading import reading as _reading
from .source_units import with_registry


def unit_names(countries: Sequence[str]) -> tuple[tuple[str, str, str], ...]:
    """Реестр сохраняет строки пиццерий и в месяце без новых измерений."""
    if not countries:
        return ()
    return tuple(
        (str(uid), str(name), str(country))
        for uid, name, country in _rows(
            with_registry(
                "select dodo_id,name,country_code from source_units where country_code=any(%s)"
            ),
            (list(countries),),
        )
    )


def months_before(
    countries: Sequence[str], before: date, missing: Mapping[str, Sequence[str]] | None = None
) -> tuple[date, ...]:
    """Месяцы с исходными данными для переноса ЛКО и РС, от ближайшего к старому."""
    return tuple(sorted({r[2] for r in _history_rows(countries, before, missing)}, reverse=True))


def history_candidates(
    countries: Sequence[str], before: date, missing: Mapping[str, Sequence[str]]
) -> dict[date, frozenset[tuple[str, str]]]:
    """Only unit/block pairs with an actual input in that month can fill a gap."""
    found: dict[date, set[tuple[str, str]]] = {}
    for unit, block, month in _history_rows(countries, before, missing):
        found.setdefault(month, set()).add((unit, block))
    return {month: frozenset(pairs) for month, pairs in found.items()}


def _history_rows(
    countries: Sequence[str], before: date, missing: Mapping[str, Sequence[str]] | None
) -> tuple[tuple[str, str, date], ...]:
    if not countries:
        return ()
    sql = """with history as (
      select u.country_code, u.dodo_id,
        case when p.rating_type='rs' then 'rs' else 'lko' end as block,
        date_trunc('month',m)::date as month
      from ratings.scores s join ratings.periods p on p.id=s.period_id
      join source_units u on u.dodo_id=s.unit_dodo_id
      cross join lateral generate_series(date_trunc('month',p.begin_on),
        date_trunc('month',coalesce(p.end_on,p.begin_on+6)), interval '1 month') m
      union select u.country_code, u.dodo_id, 'lko', r.month from dodois.unit_kr_month r
      join source_units u on u.dodo_id=r.dodo_id
      union select u.country_code, u.dodo_id, case when r.kind='rs' then 'rs' else 'lko' end,
        date_trunc('month',m)::date
      from dodois.unit_rating_period r join source_units u on u.dodo_id=r.dodo_id
      cross join lateral generate_series(date_trunc('month',r.period_from),
        date_trunc('month',r.period_to),interval '1 month') m
      union select p.country_code, p.dodo_id, 'lko', date_trunc('month',r.on_date)::date
      from agg.ratings r join agg.points p using(aggregator,point_key)
      where p.dodo_id is not null and p.excluded_reason is null
      union select country_code, dodo_id, 'lko', month from agg.manual_ratings
      union select c.country_code, c.dodo_id, 'lko', date_trunc('month',r.published_at)::date
      from maps.reviews r join maps.companies c on c.uuid=r.company_uuid
      where c.dodo_id is not null and c.excluded_reason is null and not r.is_deleted
    ) select distinct dodo_id,block,month from history where country_code=any(%s) and month<%s
      order by month desc"""
    params: tuple[object, ...] = (list(countries), before)
    if missing is not None:
        sql = sql.replace(
            "order by month desc",
            "and ((block='rs' and dodo_id=any(%s)) "
            "or (block='lko' and dodo_id=any(%s))) order by month desc",
        )
        params += (list(missing.get("rs", ())), list(missing.get("lko", ())))
    return tuple((str(r[0]), str(r[1]), r[2]) for r in _rows(with_registry(sql), params))


@dataclass(frozen=True)
class PeriodScore:
    """Оценка пиццерии за один период рейтинга внутри месяца."""

    unit: str
    name: str
    country: str
    rating_type: str
    score: Decimal
    #: Проверок РКО за неделю по собираемости (отчёты зала и доставки); `None` — листа нет.
    collected: int | None
    #: Число проверок, которое принёс сам рейтинг (`checkups_count`); `None` — не принёс.
    checkups: int | None
    #: Границы периода и статус публикации оценки — для строки «Периоды РКО и РС», когда
    #: периодов из Dodo IS нет (#1604); `None` — источник их не принёс.
    begin_on: date | None = None
    end_on: date | None = None
    status: str | None = None


_SCORES_SQL = (
    "select s.unit_dodo_id, u.name, u.country_code, p.rating_type, s.score, "
    "c.restaurant_reports + c.delivery_reports, s.checkups_count, "
    "p.begin_on, p.end_on, s.status "
    "from ratings.scores s join ratings.periods p on p.id = s.period_id "
    "join ratings.units u on u.dodo_id = s.unit_dodo_id "
    "left join ratings.collection c "
    "on c.unit_dodo_id = s.unit_dodo_id and c.period_id = s.period_id "
    "where u.country_code = any(%s) and case when p.rating_type = 'rko' "
    "then p.begin_on < %s and coalesce(p.end_on, p.begin_on + 6) >= %s "
    "else p.begin_on >= %s and p.begin_on < %s end "
    "order by s.unit_dodo_id, p.begin_on"
)


def next_month(month: date) -> date:
    """Первое число следующего месяца."""
    return date(month.year + (month.month == 12), month.month % 12 + 1, 1)


def period_scores(countries: Sequence[str], month: date) -> tuple[PeriodScore, ...]:
    """Оценки РКО (все недели, задевшие месяц, D735) и РС (начавшиеся в месяце) пиццерий стран."""
    if not countries:
        return ()
    after = next_month(month)
    rows = _rows(_SCORES_SQL, (list(countries), after, month, month, after))
    return tuple(
        PeriodScore(
            str(r[0]),
            str(r[1]),
            str(r[2]),
            str(r[3]),
            Decimal(r[4]),
            None if r[5] is None else int(r[5]),
            None if r[6] is None else int(r[6]),
            r[7],
            r[8],
            r[9],
        )
        for r in rows
    )


_AUDIT_SQL = """
select code, case when exists (
    select 1 from findings f where f.inspection_id = audit_latest.inspection_id
      and f.level in ('D1','D2','D3')
) and not exists (
    select 1 from findings f
    left join lateral (
        select history.kind from (
            select e.kind, e.created_at as at, e.id, 1 as source
            from inspection_remediation_events e
            where e.finding_id=f.id and e.created_at < %(end)s::date
            union all
            select case when e.action='row_confirmed' then 'confirmed' else 'open' end,
                   e.at, e.id, 2 as source
            from action_plan_events e join action_plan_rows plan_row on plan_row.id=e.row_id
            where plan_row.finding_id=f.id and e.at < %(end)s::date
              and e.action in ('row_started','row_done','row_confirmed','row_returned')
        ) history order by history.at desc, history.source desc, history.id desc limit 1
    ) last_event on true
    where f.inspection_id=audit_latest.inspection_id and f.level in ('D1','D2','D3')
      and last_event.kind is distinct from 'confirmed'
) then 100 else pct end, inspection_id, inspection_date, pct
from (
    select u.code, i.pct, i.id as inspection_id, i.inspection_date,
           row_number() over (
               partition by u.id order by i.inspection_date desc, i.pushed_at desc
           ) as n
    from inspections i
    join units u on u.id = i.unit_id
    where i.status = 'finalized' and i.retracted_at is null and i.origin <> 'legacy'
      and u.code is not null and u.merged_into is null
      and (%(tenants)s::text[] is null or i.tenant_code = any(%(tenants)s))
      and (%(countries)s::text[] is null or u.country = any(%(countries)s))
      and (%(reader)s::text <> 'HQ' or i.tenant_code = 'HQ' or i.status <> 'finalized')
      and u.country = any(%(slice)s)
      and i.pct is not null and i.inspection_date < %(end)s::date
      and coalesce(i.accepted_at, i.pushed_at) < %(end)s::date
) audit_latest
where n = 1
"""


def _audit_rows(
    reach: Reach, countries: Sequence[str], month: date
) -> list[tuple[str, Decimal, str, date, Decimal]]:
    охват = _require_reach(reach)
    if not countries:
        return []
    with _reading("проверки для «Качества»") as conn, conn.cursor() as cur:
        cur.execute(
            _AUDIT_SQL,
            {**охват.params(), "slice": list(countries), "end": next_month(month)},
        )
        return [
            (str(code), Decimal(pct), str(iid), day, Decimal(original))
            for code, pct, iid, day, original in cur.fetchall()
        ]


def audit_inspections(reach: Reach, countries: Sequence[str], month: date) -> dict[str, str]:
    """Идентификатор той же последней проверки, чей процент в `audit_pcts`: ссылка из ячейки
    «Проверка» (#1603)."""
    return {row[0]: row[2] for row in _audit_rows(reach, countries, month)}


def audit_pcts(reach: Reach, countries: Sequence[str], month: date) -> dict[str, Decimal]:
    """Последний принятый аудит на конец месяца, с переносом из предыдущих месяцев.

    Все нарушения подтверждены проверяющим к концу месяца — 100%; последующее
    переоткрытие возвращает исходный процент. Исходный отчёт не меняется.

    Исторические проверки (`origin = 'legacy'`, D332) не участвуют: их оценка перенесена
    из старого отчёта. Охват — вошедшего: партнёр читает проверки своего пространства."""
    return {row[0]: row[1] for row in _audit_rows(reach, countries, month)}


@dataclass(frozen=True)
class AuditObservation:
    pct: Decimal
    inspection_id: str
    inspected_on: date
    original: Decimal


def audit_observations(
    reach: Reach, countries: Sequence[str], month: date
) -> dict[str, AuditObservation]:
    """Значение здоровья и ссылка на исходный неизменённый отчёт."""
    return {
        code: AuditObservation(pct, iid, day, original)
        for code, pct, iid, day, original in _audit_rows(reach, countries, month)
    }
