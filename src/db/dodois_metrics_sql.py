"""Shared parameterized source queries for individual reads and quality snapshots."""

SALES_SQL = (
    'select s.dodo_id, s.order_source, s.sales_channel, s.orders, s.revenue, s.currency from '
    'dodois.unit_sales_month s join source_units u on u.dodo_id = s.dodo_id where '
    'u.country_code = any(%s) and s.month = %s order by s.dodo_id, s.order_source, '
    's.sales_channel'
)

AGG_ORDERS_SQL = (
    'select a.dodo_id, a.aggregator, a.orders, a.revenue from dodois.unit_aggregator_month a '
    'join source_units u on u.dodo_id = a.dodo_id where u.country_code = any(%s) and a.month '
    '= %s order by a.dodo_id, a.aggregator'
)

KR_SQL = (
    'select k.dodo_id, k.dine_in_avg, k.dine_in_count, k.delivery_avg, k.delivery_count from '
    'dodois.unit_kr_month k join source_units u on u.dodo_id = k.dodo_id where u.country_code '
    '= any(%s) and k.month = %s order by k.dodo_id'
)

RATING_PERIODS_SQL = (
    'select r.dodo_id, r.kind, r.period_from, r.period_to, r.rate, r.publish_status, '
    'c.checkups from dodois.unit_rating_period r join source_units u on u.dodo_id = r.dodo_id '
    'left join dodois.unit_checkup_period c on c.dodo_id = r.dodo_id and c.kind = r.kind and '
    'c.period_from = r.period_from where u.country_code = any(%s) and r.period_from >= '
    "(%s::date - interval '1 month')::date and r.period_from < (%s::date + interval '1 "
    "month')::date order by r.dodo_id, r.kind, r.period_from"
)

HISTORY_SQL = (
    'with history as (       select u.country_code, u.dodo_id,         case when '
    "p.rating_type='rs' then 'rs' else 'lko' end as block, date_trunc('month',m)::date as "
    'month       from ratings.scores s join ratings.periods p on p.id=s.period_id       join '
    'source_units u on u.dodo_id=s.unit_dodo_id       cross join lateral '
    "generate_series(date_trunc('month',p.begin_on), "
    "date_trunc('month',coalesce(p.end_on,p.begin_on+6)), interval '1 month') m       union "
    "all select u.country_code, u.dodo_id, 'lko', r.month from dodois.unit_kr_month r "
    'join source_units u on u.dodo_id=r.dodo_id       union all select u.country_code, '
    "u.dodo_id, case when r.kind='rs' then 'rs' else 'lko' end, "
    "date_trunc('month',m)::date from dodois.unit_rating_period r join source_units u on "
    'u.dodo_id=r.dodo_id       cross join lateral '
    "generate_series(date_trunc('month',r.period_from), "
    "date_trunc('month',r.period_to),interval '1 month') m       union all select "
    "p.country_code, p.dodo_id, 'lko', date_trunc('month',r.on_date)::date       from "
    'agg.ratings r join agg.points p using(aggregator,point_key)       where p.dodo_id is not '
    "null and p.excluded_reason is null       union all select country_code, dodo_id, 'lko', "
    "month from agg.manual_ratings       union all select c.country_code, c.dodo_id, 'lko', "
    "date_trunc('month',r.published_at)::date       from maps.reviews r join maps.companies c "
    'on c.uuid=r.company_uuid       where c.dodo_id is not null and c.excluded_reason is null '
    'and not r.is_deleted     ) select distinct dodo_id,block,month from history where '
    'country_code=any(%s) and month<%s       order by month desc'
)
