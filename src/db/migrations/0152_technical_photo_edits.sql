-- Photo corrections are immutable versions beside the original accepted report.
create table technical_photo_edits (
    inspection_id uuid not null references inspections(id),
    check_id text not null check (length(check_id) between 1 and 100),
    zone text not null check (length(zone) between 1 and 100),
    version integer not null check (version between 1 and 1000),
    author_tenant text not null references tenants(code),
    author text not null check (length(author) between 1 and 200),
    created_at timestamptz not null default clock_timestamp(),
    photos jsonb not null check (jsonb_typeof(photos) = 'array' and jsonb_array_length(photos) between 1 and 100),
    primary key (inspection_id, check_id, zone, version)
);

create function technical_photo_edits_guard() returns trigger
    language plpgsql security definer
    set search_path = pg_catalog, public, pg_temp
as $$
declare
    parent inspections%rowtype;
    point jsonb;
    initial timestamptz;
    previous integer;
    stamp text;
begin
    -- The ordinary application role cannot lock an accepted parent under RLS.
    -- Serialize against retraction and competing versions without changing that parent.
    select * into parent from inspections where id = new.inspection_id for update;
    if not found or parent.status <> 'finalized' or parent.retracted_at is not null
       or parent.tenant_code <> new.author_tenant
       or not decimus_space_writes(parent.tenant_code) then
        raise exception 'technical photo parent unavailable' using errcode = 'check_violation';
    end if;
    select value into point from jsonb_array_elements(parent.technical_snapshot->'checks')
     where value->>'id' = new.check_id and value->>'zone' = new.zone;
    stamp := coalesce(nullif(point->>'recorded_at', ''), point->>'confirmed_at');
    if stamp is null or stamp !~ '(Z|[+-][0-9]{2}:[0-9]{2})$'
       or coalesce(point->>'status', '') not in ('ok', 'issue', 'recorded') then
        raise exception 'technical photo timestamp unavailable' using errcode = 'check_violation';
    end if;
    initial := stamp::timestamptz;
    if clock_timestamp() < initial or clock_timestamp() >= initial + interval '72 hours' then
        raise exception 'technical photo window expired' using errcode = 'check_violation';
    end if;
    select coalesce(max(version), 0) into previous from technical_photo_edits
     where inspection_id = new.inspection_id and check_id = new.check_id and zone = new.zone;
    if new.version <> previous + 1 then
        raise exception 'technical photo version conflict' using errcode = 'serialization_failure';
    end if;
    new.created_at := clock_timestamp();
    return new;
end
$$;
revoke all on function technical_photo_edits_guard() from public;
create trigger technical_photo_edits_parent before insert on technical_photo_edits
    for each row execute function technical_photo_edits_guard();

alter table technical_photo_edits enable row level security;
alter table technical_photo_edits force row level security;
create policy technical_photo_edits_read on technical_photo_edits
    for select to dodo_audit_app, dodo_audit_admin
    using (exists (select 1 from inspections i where i.id = inspection_id));
create policy technical_photo_edits_add on technical_photo_edits
    for insert to dodo_audit_app
    with check (decimus_space_writes(author_tenant)
        and exists (select 1 from inspections i where i.id = inspection_id
            and i.tenant_code = author_tenant and i.status = 'finalized' and i.retracted_at is null));
grant select, insert on technical_photo_edits to dodo_audit_app;
grant select on technical_photo_edits to dodo_audit_admin;
comment on table technical_photo_edits is
    'Append-only technical photo selections, limited to 72 hours from the original record. Original audit evidence is preserved.';
