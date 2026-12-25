-- Historical ledger rows keep the original tenant and payer.
create or replace function model_usage_read(p_token text, p_from timestamptz, p_to timestamptz, p_tenant text default null)
returns table (
    dim text, key text, label text, model text, calls bigint, failed bigint,
    input_tokens bigint, output_tokens bigint, audio_seconds numeric
)
language plpgsql stable security definer set search_path = pg_catalog, public, pg_temp as $$
declare
    роль text;
    пространство text;
begin
    select u.role, u.tenant_code into роль, пространство
      from public.web_sessions s
      join public.web_users u on u.id = s.user_id
     where s.fingerprint = encode(sha256(convert_to(p_token, 'UTF8')), 'hex')
       and s.closed_at is null
       and s.expires_at > now()
       and u.disabled_at is null;
    if роль is null or not (роль = 'admin' or (роль = 'superadmin' and пространство = 'HQ')) then
        return;
    end if;
    if пространство <> 'HQ' and p_tenant is not null and p_tenant <> пространство then
        return;
    end if;
    return query
    with base as (
        select m.*, coalesce(m.user_id, bound.user_id) as who_user,
               coalesce(m.user_id::text, bound.user_id::text, 'tg:' || m.telegram_id::text, '') as who
          from public.model_usage m
          left join lateral (
              select bb.user_id
                from public.bot_bindings bb
               where bb.telegram_id = m.telegram_id and m.user_id is null
               order by (bb.unbound_at is null) desc, bb.bound_at desc
               limit 1
          ) bound on true
         where (p_from is null or m.occurred_at >= p_from)
           and (p_to is null or m.occurred_at < p_to)
           and (пространство = 'HQ' or m.tenant_code in (select space_family(пространство)))
           and (p_tenant is null or m.tenant_code in (select space_family(p_tenant)))
    ),
    top_inspections as (
        select b.inspection_ref
          from base b
         where b.inspection_ref is not null
         group by b.inspection_ref
         order by sum(coalesce(b.input_tokens, 0) + coalesce(b.output_tokens, 0)) desc,
                  b.inspection_ref
         limit 20
    )
    select 'day'::text, to_char(b.occurred_at at time zone 'UTC', 'YYYY-MM-DD'), ''::text, b.model,
           count(*), count(*) filter (where not b.ok),
           coalesce(sum(b.input_tokens), 0)::bigint, coalesce(sum(b.output_tokens), 0)::bigint,
           coalesce(sum(b.audio_seconds), 0)
      from base b group by 2, 4
    union all
    select 'kind', b.kind, '', b.model,
           count(*), count(*) filter (where not b.ok),
           coalesce(sum(b.input_tokens), 0)::bigint, coalesce(sum(b.output_tokens), 0)::bigint,
           coalesce(sum(b.audio_seconds), 0)
      from base b group by 2, 4
    union all
    select 'key_owner', b.key_owner, '', b.model,
           count(*), count(*) filter (where not b.ok),
           coalesce(sum(b.input_tokens), 0)::bigint, coalesce(sum(b.output_tokens), 0)::bigint,
           coalesce(sum(b.audio_seconds), 0)
      from base b group by 2, 4
    union all
    select 'person', b.who, coalesce(u.login, ''), b.model,
           count(*), count(*) filter (where not b.ok),
           coalesce(sum(b.input_tokens), 0)::bigint, coalesce(sum(b.output_tokens), 0)::bigint,
           coalesce(sum(b.audio_seconds), 0)
      from base b
      left join public.web_users u on u.id = b.who_user
     group by b.who, u.login, b.model
    union all
    select 'inspection', b.inspection_ref,
           coalesce(max(un.name || ' · ' || to_char(i.inspection_date, 'YYYY-MM-DD')),
                    max(b.inspection_label), ''),
           b.model,
           count(*), count(*) filter (where not b.ok),
           coalesce(sum(b.input_tokens), 0)::bigint, coalesce(sum(b.output_tokens), 0)::bigint,
           coalesce(sum(b.audio_seconds), 0)
      from base b
      join top_inspections t on t.inspection_ref = b.inspection_ref
      left join public.inspections i on i.id::text = b.inspection_ref
      left join public.units un on un.id = i.unit_id
     group by b.inspection_ref, b.model;
end $$;
