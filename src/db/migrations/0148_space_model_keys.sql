-- OpenAI credentials and explicit HQ funding access per space (#2440).
alter table vault.secrets drop constraint secrets_name_check;
alter table vault.secrets add constraint secrets_name_check check (
    name in ('model_key', 'pointer.api_key', 'ispring.client_id', 'ispring.client_secret',
             'dodois.client_id', 'dodois.client_secret')
    or name ~ '^dodois\.(access|refresh)\.[a-z]{2}$'
    or name ~ '^model_key\.[A-Z][A-Z0-9_-]{1,31}$'
);

create table model_key_access (
    tenant_code text primary key references tenants(code),
    hq_allowed boolean not null default false,
    updated_by text not null,
    updated_at timestamptz not null default now(),
    probe_state text check (probe_state in ('ok', 'rejected', 'unavailable')),
    checked_at timestamptz,
    checked_key_version timestamptz
);
grant select on model_key_access to dodo_audit_app, dodo_audit_admin;
grant insert, update, delete on model_key_access to dodo_audit_admin;
grant update (probe_state, checked_at, checked_key_version) on model_key_access to dodo_audit_app;

-- The owner's pilot exception; all other/new spaces default to no HQ funding.
insert into model_key_access (tenant_code, hq_allowed, updated_by)
select code, true, 'migration: pilot funding' from tenants where code = 'ARMENIA';

alter table model_usage add column key_owner text not null default 'hq'
    check (key_owner in ('hq', 'space'));
comment on column model_usage.key_owner is 'Credential owner that paid for the call; historical calls used HQ.';

drop function model_usage_read(text, timestamptz, timestamptz);
create function model_usage_read(p_token text, p_from timestamptz, p_to timestamptz, p_tenant text default null)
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
           and (пространство = 'HQ' or m.tenant_code = пространство)
           and (p_tenant is null or m.tenant_code = p_tenant)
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

revoke all on function model_usage_read(text, timestamptz, timestamptz, text) from public;
grant execute on function model_usage_read(text, timestamptz, timestamptz, text) to dodo_audit_app;

create or replace function model_usage_spend(p_tenant text, p_from timestamptz)
returns table (model text, input_tokens bigint, output_tokens bigint, audio_seconds numeric)
language sql stable security definer set search_path = pg_catalog, public, pg_temp as $$
    select m.model,
           coalesce(sum(m.input_tokens), 0)::bigint,
           coalesce(sum(m.output_tokens), 0)::bigint,
           coalesce(sum(m.audio_seconds), 0)
      from public.model_usage m
     where m.tenant_code = p_tenant and m.occurred_at >= p_from and m.key_owner = 'hq'
       and (public.decimus_space_is_hq() or p_tenant = public.decimus_space())
     group by m.model
$$;

revoke all on function model_usage_spend(text, timestamptz) from public;
grant execute on function model_usage_spend(text, timestamptz) to dodo_audit_app;
