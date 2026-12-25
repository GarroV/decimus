-- Space consolidation is explicit, superadmin-only, and transactional.
alter table tenants add column merged_into text references tenants(code);
alter table tenants add column merged_at timestamptz;
alter table inspections add column merge_origin_tenant text references tenants(code);
alter table web_users add column merge_origin_tenant text references tenants(code);

create table space_merge_previews (
    id uuid primary key default gen_random_uuid(),
    actor uuid not null references web_users(id),
    target text not null references tenants(code),
    source text not null references tenants(code),
    revision text not null,
    policy jsonb not null,
    artifacts jsonb not null,
    created_at timestamptz not null default now(),
    completed_at timestamptz
);
revoke all on space_merge_previews from public;

-- Include conventional ownership columns without FKs (notably the ledger),
-- and every actual tenant FK, even if a future feature names it differently.
create view space_merge_columns as
 select table_name::text,column_name::text from information_schema.columns
 where table_schema='public' and column_name in
   ('tenant_code','author_tenant','uploaded_tenant','replied_tenant')
 union
 select c.relname::text,a.attname::text from pg_constraint f
 join pg_class c on c.oid=f.conrelid join pg_namespace n on n.oid=c.relnamespace
 join pg_attribute a on a.attrelid=c.oid and a.attnum=any(f.conkey)
 where f.contype='f' and f.confrelid='public.tenants'::regclass and n.nspname='public';
revoke all on space_merge_columns from public;

create function space_merge_actor(p_token text) returns uuid
language plpgsql security definer set search_path = pg_catalog, public, pg_temp as $$
declare actor uuid;
begin
    select u.id into actor from web_sessions s join web_users u on u.id=s.user_id
     where s.fingerprint=encode(sha256(convert_to(p_token,'UTF8')),'hex')
       and s.closed_at is null and s.expires_at>now() and u.disabled_at is null
       and u.deleted_at is null and u.tenant_code='HQ' and u.role='superadmin';
    if actor is null then raise insufficient_privilege; end if;
    return actor;
end $$;
revoke all on function space_merge_actor(text) from public;

-- Hash complete relevant rows, but return only the public summary. No password,
-- token or ciphertext can enter the page or the persisted preview.
create function space_merge_state(p_target text, p_source text) returns jsonb
language plpgsql security definer set search_path = pg_catalog, public, pg_temp as $$
declare r record; n bigint; stamp text; revision text := ''; conflicts jsonb := '[]';
begin
    if p_target=p_source or p_target in ('HQ','TEST') or p_source in ('HQ','TEST')
       or (select count(*) from tenants where code in(p_target,p_source)
           and merged_into is null and frozen_at is null)<>2 then
        raise exception 'invalid_spaces' using errcode='P0001';
    end if;
    for r in select table_name,column_name from space_merge_columns
              where table_name not in ('space_merge_previews','action_journal','login_journal','web_login_attempts',
                    'partner_events','partner_account_events','model_usage')
              order by table_name,column_name
    loop
        execute format('select count(*) filter(where %I=$2), coalesce(string_agg(to_jsonb(x)::text,'''' order by to_jsonb(x)::text),'''') from public.%I x where %I in ($1,$2)',
            r.column_name,r.table_name,r.column_name) into n,stamp using p_target,p_source;
        revision := revision || r.table_name || r.column_name || stamp;
        if n>0 and r.table_name not in ('tenants','web_users','inspections','space_countries',
              'space_limits','model_key_access','mcp_tokens') then
            conflicts := conflicts || jsonb_build_array(r.table_name);
        end if;
    end loop;
    select revision || coalesce(string_agg(to_jsonb(t)::text,'' order by t.code),'')
      into revision from tenants t where t.code in(p_target,p_source);
    select revision || coalesce(string_agg(to_jsonb(s)::text,'' order by s.name),'')
      into revision from vault.secrets s where name in('model_key.'||p_target,'model_key.'||p_source);
    -- Usage is append-only; changes still invalidate a quoted budget.
    select revision || coalesce(string_agg(to_jsonb(m)::text,'' order by m.id),'')
      into revision from model_usage m where tenant_code in
          (select space_family(p_target) union select space_family(p_source));
    if exists(select 1 from inspections where tenant_code in(p_target,p_source) and status<>'finalized') then
        conflicts := conflicts || '["open_inspections"]'::jsonb;
    end if;
    if exists(select 1 from inspections where tenant_code=p_source and checklist_code<>'bizdev') then
        conflicts := conflicts || '["source_custom_checklist"]'::jsonb;
    end if;
    return jsonb_build_object('revision',encode(sha256(convert_to(revision,'UTF8')),'hex'),
      'conflicts',conflicts,'target',p_target,'source',p_source,
      'countries',(select coalesce(jsonb_agg(country order by country),'[]') from space_countries where tenant_code in(p_target,p_source)),
      'people',(select coalesce(jsonb_agg(jsonb_build_object('id',id,'tenant',tenant_code,'login',login,'email',email,'role',role,'disabled',disabled_at is not null) order by tenant_code,login),'[]') from web_users where tenant_code in(p_target,p_source) and deleted_at is null),
      'inspections',(select count(*) from inspections where tenant_code in(p_target,p_source)),
      'keys',(select coalesce(jsonb_agg(jsonb_build_object('tenant',substring(name from 11),'provider',provider,'last4',last4)),'[]') from vault.secrets where name in('model_key.'||p_target,'model_key.'||p_source)),
      'limits',(select jsonb_agg(jsonb_build_object('tenant_code',t.code,
          'stored',l.tenant_code is not null,'inspections_per_unit',l.inspections_per_unit,
          'monthly_spend_usd',l.monthly_spend_usd))
          from tenants t left join space_limits l on l.tenant_code=t.code where t.code in(p_target,p_source)),
      'unit_usage',(select coalesce(jsonb_agg(to_jsonb(u)),'[]') from (
          select i.unit_id,un.name,count(*) used from inspections i join units un on un.id=i.unit_id
          where i.tenant_code in(p_target,p_source) and i.retracted_at is null and i.origin<>'legacy'
          group by i.unit_id,un.name) u),
      'usage',(select coalesce(jsonb_agg(to_jsonb(u)),'[]') from (
          select tenant_code,key_owner,provider,model,count(*) calls,
            sum(input_tokens) input_tokens,sum(output_tokens) output_tokens,sum(audio_seconds) audio_seconds
          from model_usage where tenant_code in
            (select space_family(p_target) union select space_family(p_source))
          and occurred_at>=date_trunc('month',now() at time zone 'UTC') at time zone 'UTC'
          group by tenant_code,key_owner,provider,model) u));
end $$;
revoke all on function space_merge_state(text,text) from public;

create function space_merge_preview(p_token text,p_target text,p_source text,p_policy jsonb,p_artifacts jsonb)
returns jsonb language plpgsql security definer set search_path = pg_catalog, public, pg_temp as $$
declare a uuid; s jsonb; ticket uuid;
begin
    a := space_merge_actor(p_token);
    s := space_merge_state(p_target,p_source);
    insert into space_merge_previews(actor,target,source,revision,policy,artifacts)
    values(a,p_target,p_source,s->>'revision',p_policy,p_artifacts) returning id into ticket;
    return s || jsonb_build_object('ticket',ticket,'policy',p_policy);
end $$;
revoke all on function space_merge_preview(text,text,text,jsonb,jsonb) from public;
grant execute on function space_merge_preview(text,text,text,jsonb,jsonb) to dodo_audit_admin;

-- Locks protect the snapshot across the adapter's vault write in the SAME
-- transaction. No filesystem mutation occurs in this operation.
create function space_merge_lock(p_token text,p_id uuid,p_artifacts jsonb) returns jsonb
language plpgsql security definer set search_path = pg_catalog, public, pg_temp as $$
declare a uuid; p space_merge_previews; s jsonb; r record;
begin
    a := space_merge_actor(p_token);
    perform pg_advisory_xact_lock(104,160);
    select * into p from space_merge_previews where id=p_id and actor=a for update;
    if p.id is null then raise insufficient_privilege; end if;
    if p.completed_at is not null then return jsonb_build_object('done',true,'target',p.target); end if;
    if p.created_at<now()-interval '10 minutes' or p.artifacts<>p_artifacts then
        raise exception 'stale_preview';
    end if;
    for r in select distinct table_name from space_merge_columns
      where table_name not in('space_merge_previews','action_journal','login_journal','web_login_attempts','partner_events','partner_account_events')
      order by table_name
    loop execute format('lock table public.%I in share row exclusive mode',r.table_name); end loop;
    lock table tenants, vault.secrets in share row exclusive mode;
    s := space_merge_state(p.target,p.source);
    if s->>'revision'<>p.revision then raise exception 'stale_preview'; end if;
    if s->'conflicts'<>'[]'::jsonb or p_artifacts->'conflicts'<>'[]'::jsonb then
        raise exception 'merge_conflicts';
    end if;
    perform set_config('decimus.merge_ticket',p_id::text,true);
    return s || jsonb_build_object('policy',p.policy);
end $$;
revoke all on function space_merge_lock(text,uuid,jsonb) from public;
grant execute on function space_merge_lock(text,uuid,jsonb) to dodo_audit_admin;

create function space_merge_finish(p_token text,p_id uuid) returns text
language plpgsql security definer set search_path = pg_catalog, public, pg_temp as $$
declare a uuid; p space_merge_previews; u record;
begin
    a := space_merge_actor(p_token);
    select * into p from space_merge_previews where id=p_id and actor=a for update;
    if p.id is null then raise insufficient_privilege; end if;
    if p.completed_at is not null then return p.target; end if;
    -- finish is private to the adapter, under the locks acquired above.
    if not pg_try_advisory_xact_lock(104,160) then raise exception 'merge_not_locked'; end if;
    if p.policy->>'key' not in('target','source','none') then raise exception 'key_choice_required'; end if;
    for u in select id from web_users where tenant_code=p.source loop
        perform close_all_access(u.id);
    end loop;
    update space_countries set tenant_code=p.target where tenant_code=p.source;
    update inspections set merge_origin_tenant=coalesce(merge_origin_tenant,tenant_code),tenant_code=p.target
     where tenant_code=p.source;
    update web_users set merge_origin_tenant=coalesce(merge_origin_tenant,tenant_code),tenant_code=p.target
     where tenant_code=p.source;
    insert into space_limits(tenant_code,inspections_per_unit,monthly_spend_usd,updated_by)
      values(p.target,(p.policy->>'inspections')::integer,(p.policy->>'spend')::numeric,a::text)
      on conflict(tenant_code) do update set inspections_per_unit=excluded.inspections_per_unit,
        monthly_spend_usd=excluded.monthly_spend_usd,updated_by=excluded.updated_by,updated_at=now();
    update model_key_access set hq_allowed=false,hq_until=null,updated_at=now(),updated_by=a::text
      where tenant_code in(p.target,p.source);
    update tenants set merged_into=p.target,merged_at=now() where code=p.source;
    update space_merge_previews set completed_at=now() where id=p_id;
    return p.target;
end $$;
revoke all on function space_merge_finish(text,uuid) from public;
-- finish intentionally has no direct grant: use the adapter's single entry below.

-- Safe adapter capability, issued only by lock(), valid in this transaction.
-- The web never supplies this connection-local value.
create function space_merge_finish_locked(p_token text,p_id uuid) returns text
language plpgsql security definer set search_path = pg_catalog, public, pg_temp as $$
begin
    if current_setting('decimus.merge_ticket',true) is distinct from p_id::text then
        raise insufficient_privilege;
    end if;
    return space_merge_finish(p_token,p_id);
end $$;
revoke all on function space_merge_finish_locked(text,uuid) from public;
grant execute on function space_merge_finish_locked(text,uuid) to dodo_audit_admin;

create function reject_closed_space_write() returns trigger
language plpgsql security definer set search_path = pg_catalog, public, pg_temp as $$
begin
    if exists(select 1 from tenants where code=new.tenant_code and merged_into is not null) then
        raise exception 'space_merged' using errcode='check_violation';
    end if;
    return new;
end $$;
create trigger closed_space_users before insert or update on web_users
 for each row execute function reject_closed_space_write();
create trigger closed_space_inspections before insert or update on inspections
 for each row execute function reject_closed_space_write();
create trigger closed_space_countries before insert or update on space_countries
 for each row execute function reject_closed_space_write();

-- Historical usage remains in its original ledger; budgets include all
-- absorbed sources, so consolidation never replenishes this month's allowance.
create function space_family(p_code text) returns setof text
language sql stable security definer set search_path = pg_catalog, public, pg_temp as $$
 with recursive family(code) as (
   select p_code union all select t.code from tenants t join family f on t.merged_into=f.code
 ) select code from family
$$;
revoke all on function space_family(text) from public;
grant execute on function space_family(text) to dodo_audit_app,dodo_audit_admin;

create or replace function model_usage_spend(p_tenant text,p_from timestamptz)
returns table(model text,input_tokens bigint,output_tokens bigint,audio_seconds numeric)
language sql stable security definer set search_path = pg_catalog, public, pg_temp as $$
 select m.model,coalesce(sum(m.input_tokens),0)::bigint,coalesce(sum(m.output_tokens),0)::bigint,
 coalesce(sum(m.audio_seconds),0) from model_usage m
 where m.tenant_code in(select space_family(p_tenant)) and m.occurred_at>=p_from and m.key_owner='hq'
 and (decimus_space_is_hq() or p_tenant=decimus_space()) group by m.model
$$;
