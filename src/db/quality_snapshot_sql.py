"""One statement for the quality calculation's complete source snapshot."""

# ruff: noqa: S608
# Composition joins only static SQL fragments; source values are always bound parameters.

from .dodois_metrics_sql import (
    AGG_ORDERS_SQL,
    HISTORY_SQL,
    KR_SQL,
    RATING_PERIODS_SQL,
    SALES_SQL,
)
from .quality_read import _AUDIT_SQL, _SCORES_SQL
from .source_units import with_registry


def _named(query: str, *bindings: str) -> str:
    parts = query.split("%s")
    if len(parts) != len(bindings) + 1:
        raise ValueError("Source query bindings do not match")
    return "".join(part + value for part, value in zip(parts, (*bindings, ""), strict=True))


def _array(query: str, columns: int) -> str:
    names = ",".join(f"c{i}" for i in range(columns))
    return (
        "(select coalesce(jsonb_agg(jsonb_build_array(" + names + ")), '[]'::jsonb) "
        "from (" + query + ") as rows(" + names + "))"
    )


def _monthly(query: str, alias: str) -> str:
    raw = query.replace("select ", f"select {alias}.month,", 1)
    raw = raw.replace(f"{alias}.month = %s", f"{alias}.month = any(select month from months)")
    return _named(raw, "%(scope)s")


def query(*, audit: bool) -> str:
    """Only static SQL fragments are composed; every external value stays a parameter."""
    scope = "%(scope)s"
    floor = "(select min(month) from months)"
    scores = _named(_SCORES_SQL, scope, "%(before)s", floor, floor, "%(before)s")
    sales = _monthly(SALES_SQL, "s")
    orders = _monthly(AGG_ORDERS_SQL, "a")
    kr = _monthly(KR_SQL, "k")
    periods = _named(RATING_PERIODS_SQL, scope, floor, "(select max(month) from months)")
    history = _named(HISTORY_SQL, scope, "%(before)s")
    audit_rows = (
        "select a.*,u.country from ("
        + _AUDIT_SQL.replace("%(end)s::date", "m.after")
        + ") a(code,pct,inspection_id,inspected_on,original) "
        "join inspections i on i.id=a.inspection_id join units u on u.id=i.unit_id"
    )
    audit_sql = (
        "case when m.month=any(%(months)s) then " + _array(audit_rows, 6) + " else '[]'::jsonb end"
        if audit
        else "'[]'::jsonb"
    )
    latest = """
        select distinct on (r.aggregator,r.point_key,date_trunc('month',r.on_date))
            p.country_code,r.aggregator,p.dodo_id,r.score,r.scale,r.votes,r.on_date,r.point_key
        from agg.ratings r join agg.points p using(aggregator,point_key)
        where p.country_code=any(%(scope)s) and p.dodo_id is not null
          and p.excluded_reason is null and r.on_date <= %(until)s
        order by r.aggregator,r.point_key,date_trunc('month',r.on_date),r.on_date desc
    """
    manual = """
        select distinct on (month,dodo_id,aggregator)
            month,dodo_id,aggregator,score,scale,observed_on,id
        from agg.manual_ratings where country_code=any(%(scope)s)
          and month=any(select month from months)
        order by month,dodo_id,aggregator,id desc
    """
    names = "select dodo_id,name,country_code from source_units where country_code=any(%(scope)s)"
    registry = (
        "select dodo_id,name,country_code from agg.units "
        "where country_code=any(%(scope)s) and working order by country_code,name,dodo_id"
    )
    maps = """
        select r.provider_id,c.dodo_id,date_trunc('month',r.published_at)::date,
            count(*),sum(r.rating)
        from maps.reviews r join maps.companies c on c.uuid=r.company_uuid
        where not r.is_deleted and r.published_at <= %(until)s
          and c.dodo_id in (select dodo_id from source_units where country_code=any(%(scope)s)
              union select dodo_id from agg.units where country_code=any(%(scope)s) and working)
          and c.excluded_reason is null group by 1,2,3
    """
    providers = "select id,name from maps.providers order by id"
    floors = (
        "select provider_id,date_trunc('month',max(backfilled_from))::date "
        "from maps.reviews_sync where backfilled_from is not null group by provider_id"
    )
    raw_fields = {
        "scores": _array(scores, 10),
        "sales": _array(sales, 7),
        "orders": _array(orders, 5),
        "kr": _array(kr, 6),
        "periods": _array(periods, 7),
        "aggregators": _array(latest, 8),
        "manual": _array(manual, 7),
    }
    raw_values = ",".join(f"'{key}',{value}" for key, value in raw_fields.items())
    sql = (
        "with candidates as (" + history + "), months as ("
        "select month,(month+interval '1 month')::date as after from ("
        "select unnest(%(months)s::date[]) as month union select month from candidates) dates) "
        "select jsonb_build_object("
        "'names'," + _array(names, 3) + ","
        "'registry'," + _array(registry, 3) + ","
        "'providers'," + _array(providers, 2) + ","
        "'floors'," + _array(floors, 2) + ","
        "'maps'," + _array(maps, 5) + ","
        "'connected',(select coalesce(jsonb_agg(country),'[]'::jsonb) from dodois.logins),"
        "'history'," + _array("select * from candidates", 3) + "," + raw_values + ","
        "'months',(select jsonb_object_agg(m.month::text,jsonb_build_object('audits',"
        + audit_sql
        + ")) from months m))::text"
    )
    # Resolve primary identities first, then restrict the shared input once for every branch.
    sql = sql.replace("source_units", "scoped_units")
    sql = sql.replace(
        "with candidates as (",
        "with scoped_units as materialized (select * from source_units "
        "where country_code=any(%(scope)s)), candidates as (",
        1,
    )
    return with_registry(sql) + " /* quality-source-snapshot */"
