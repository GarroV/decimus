"""Нарушения D1–D3 и покрытие принятых аудитов в обязательном охвате чтения."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from .errors import DbError
from .reach import Reach, require_reach
from .reading import reading


@dataclass(frozen=True)
class Finding:
    id: str
    inspection: str
    unit: str
    unit_name: str
    country: str
    day: date
    version: str
    code: str
    text: str
    loaded_at: datetime


@dataclass(frozen=True)
class Coverage:
    checks: int = 0
    countries: int = 0


_FACTS_SQL = """
select f.id::text, i.id::text, u.id::text, u.name, u.country,
       i.inspection_date, i.checklist_version, f.code,
       coalesce((select t.text from translations t
         where t.entity_type = 'finding' and t.entity_id = f.id and t.field = 'text'
         order by (t.lang = %(lang)s) desc, (t.lang = 'en') desc, t.lang limit 1),
         nullif(f.words, ''), f.code), i.pushed_at
from inspections i join units u on u.id = i.unit_id
join findings f on f.inspection_id = i.id
where (%(tenants)s::text[] is null or i.tenant_code = any(%(tenants)s))
  and (%(countries)s::text[] is null or u.country = any(%(countries)s))
  and (%(reader)s::text <> 'HQ' or i.tenant_code = 'HQ' or i.status <> 'finalized')
  and u.country = any(%(selected)s::text[])
  and i.status = 'finalized'
  and i.inspection_date between %(begin)s and %(end)s
  and f.level in ('D1', 'D2', 'D3')
order by i.inspection_date, i.id, f.n
"""

_COVERAGE_SQL = """
select count(*), count(distinct u.country)
from inspections i join units u on u.id = i.unit_id
where (%(tenants)s::text[] is null or i.tenant_code = any(%(tenants)s))
  and (%(countries)s::text[] is null or u.country = any(%(countries)s))
  and (%(reader)s::text <> 'HQ' or i.tenant_code = 'HQ' or i.status <> 'finalized')
  and u.country = any(%(selected)s::text[])
  and i.status = 'finalized'
  and i.inspection_date between %(begin)s and %(end)s
"""


def load(
    *, reach: Reach, countries: tuple[str, ...], begin: date, end: date, lang: str
) -> tuple[tuple[Finding, ...], Coverage]:
    """Дата аудита, не дата загрузки; пустой отбор стран ничего не расширяет."""
    scope = require_reach(reach)
    if not countries:
        return (), Coverage()
    params = {
        **scope.params(),
        "selected": list(countries),
        "begin": begin,
        "end": end,
        "lang": lang,
    }
    with reading("нарушения аудитов") as conn:
        rows = conn.execute(_FACTS_SQL, params).fetchall()
        coverage = conn.execute(_COVERAGE_SQL, params).fetchone()
    if coverage is None:
        raise DbError("Audit coverage could not be read")
    return tuple(Finding(*row) for row in rows), Coverage(*coverage)
