-- Independent connections share the existing vault and its encryption/AAD.
alter table vault.secrets drop constraint secrets_name_check;
alter table vault.secrets add constraint secrets_name_check check (
 name in ('model_key','pointer.api_key','ispring.client_id','ispring.client_secret',
 'dodois.client_id','dodois.client_secret')
 or name ~ '^dodois\.(access|refresh)\.[a-z]{2}$'
 or name ~ '^model_key\.[A-Z][A-Z0-9_-]{1,31}$'
 or name ~ '^model_connection\.[0-9a-f-]{36}$');
create table model_connection_policy (
 tenant_code text primary key references tenants(code)
);
create table model_connections (
 id uuid primary key default gen_random_uuid(),
 tenant_code text not null references model_connection_policy(tenant_code),
 secret_name text not null unique references vault.secrets(name),
 provider text not null check(provider in ('openai','anthropic','deepseek')),
 label text not null check(length(label) between 1 and 80),
 priority integer not null default 100 check(priority between 0 and 10000),
 enabled boolean not null default true,
 state text not null default 'unchecked',
 checked_at timestamptz,
 cooldown_until timestamptz,
 version integer not null default 1
);
insert into model_connection_policy select t.code from tenants t join vault.secrets s
 on s.name=case when t.code='HQ' then 'model_key' else 'model_key.'||t.code end;
insert into model_connections(tenant_code,secret_name,provider,label)
 select p.tenant_code,s.name,s.provider,initcap(s.provider)||' #1'
 from model_connection_policy p join vault.secrets s
 on s.name=case when p.tenant_code='HQ' then 'model_key' else 'model_key.'||p.tenant_code end;
revoke all on model_connection_policy, model_connections from public;
grant select on model_connection_policy,model_connections to dodo_audit_app;
grant all on model_connection_policy,model_connections to dodo_audit_admin;
grant update(state,checked_at,cooldown_until) on model_connections to dodo_audit_app;
alter table model_usage add column connection_id uuid;
comment on column model_usage.connection_id is 'Actual connection, retained after deletion; historical calls NULL.';
