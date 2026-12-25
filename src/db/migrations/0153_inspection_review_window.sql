-- One deadline, fixed at first completion; acceptance and edits never extend it.
alter table inspections add column revision_deadline_at timestamptz;
update inspections set revision_deadline_at = coalesce(finished_at, pushed_at) + interval '72 hours'
 where origin = 'field';
create index inspections_review_deadline_idx on inspections (revision_deadline_at, id)
 where origin='field' and status='draft' and retracted_at is null;

create function inspection_revision_head_guard() returns trigger language plpgsql as $$
begin
    if tg_op = 'INSERT' then
        new.revision_deadline_at := case when new.origin='field'
            then coalesce(new.finished_at, new.pushed_at) + interval '72 hours' else null end;
    elsif new.revision_deadline_at is distinct from old.revision_deadline_at then
        raise exception 'inspection revision deadline is immutable' using errcode='check_violation';
    elsif old.status='finalized' and not pg_has_role(current_user, 'dodo_audit_admin', 'member')
       and (to_jsonb(new) - array['pct','grade','deductions','counts','by_zone','by_process'])
           is distinct from
           (to_jsonb(old) - array['pct','grade','deductions','counts','by_zone','by_process']) then
        raise exception 'accepted inspection identity is immutable' using errcode='check_violation';
    end if;
    return new;
end $$;
create trigger inspections_revision_head before insert or update on inspections
 for each row execute function inspection_revision_head_guard();

-- Explicit space check remains mandatory inside the security-definer helper.
create function inspection_body_editable(ident uuid) returns boolean
 language sql stable security definer set search_path=pg_catalog,public,pg_temp as $$
 select exists(select 1 from inspections i where i.id=ident
   and decimus_space_writes(i.tenant_code) and i.retracted_at is null
   and ((i.origin='field' and clock_timestamp() >= i.revision_deadline_at - interval '72 hours'
         and clock_timestamp() < i.revision_deadline_at)
        or (i.origin<>'field' and i.status='draft')))
$$;
revoke all on function inspection_body_editable(uuid) from public;
grant execute on function inspection_body_editable(uuid) to dodo_audit_app,dodo_audit_admin;
alter policy inspections_finalized_is_frozen on inspections using (
 status<>'finalized' or inspection_body_editable(id)
 or (retracted_at is null and pg_has_role(current_user,'dodo_audit_admin','member')));

-- The first accepted version is retained for recovery, alongside immutable PDFs and edit log.
create table inspection_revision_originals (
 inspection_id uuid primary key references inspections(id),
 captured_at timestamptz not null default clock_timestamp(),
 snapshot jsonb not null
);
alter table inspection_revision_originals enable row level security;
alter table inspection_revision_originals force row level security;
create policy inspection_revision_originals_read on inspection_revision_originals for select
 to dodo_audit_app,dodo_audit_admin using (exists(select 1 from inspections i where i.id=inspection_id));
grant select on inspection_revision_originals to dodo_audit_app,dodo_audit_admin;
create function inspection_revision_original_guard() returns trigger
 language plpgsql security definer set search_path=pg_catalog,public,pg_temp as $$
declare ident uuid; parent inspections%rowtype; entity record;
begin
    if tg_op='DELETE' then entity:=old; else entity:=new; end if;
    if tg_table_name='translations' then
        if entity.entity_type='inspection' then ident:=entity.entity_id;
        elsif entity.entity_type='finding' then
            select inspection_id into ident from findings where id=entity.entity_id;
        end if;
    else ident:=entity.inspection_id;
    end if;
    select * into parent from inspections where id=ident for update;
    if found and parent.status='finalized' and parent.origin='field'
       and inspection_body_editable(ident) then
        insert into inspection_revision_originals(inspection_id,snapshot)
        values(ident,jsonb_build_object(
            'inspection',to_jsonb(parent),
            'findings',(select coalesce(jsonb_agg(to_jsonb(f)),'[]') from findings f where f.inspection_id=ident),
            'photos',(select coalesce(jsonb_agg(to_jsonb(p)),'[]') from photos p where p.inspection_id=ident),
            'translations',(select coalesce(jsonb_agg(to_jsonb(t)),'[]') from translations t
              where (t.entity_type='inspection' and t.entity_id=ident)
                 or (t.entity_type='finding' and t.entity_id in(select id from findings where inspection_id=ident)))
        )) on conflict do nothing;
    end if;
    if tg_op='DELETE' then return old; else return new; end if;
end $$;
revoke all on function inspection_revision_original_guard() from public;
create trigger findings_revision_original before insert or update or delete on findings
 for each row execute function inspection_revision_original_guard();
create trigger photos_revision_original before insert or delete on photos
 for each row execute function inspection_revision_original_guard();
create trigger translations_revision_original before insert or update or delete on translations
 for each row execute function inspection_revision_original_guard();

-- Existing visibility and tenant policies still apply. Both old and new parents must be editable.
alter policy findings_frozen_with_inspection on findings
 using (inspection_body_editable(inspection_id)) with check (inspection_body_editable(inspection_id));
alter policy findings_undeletable_with_inspection on findings using (inspection_body_editable(inspection_id));
alter policy findings_not_added_to_finalized on findings with check (inspection_body_editable(inspection_id));
alter policy photos_not_added_to_finalized on photos with check (inspection_body_editable(inspection_id));
alter policy photos_undeletable_with_inspection on photos using (inspection_body_editable(inspection_id));
-- Uploaded photo rows remain immutable; corrections add a new row and retain original objects.
create function inspection_translation_editable(kind text, ident uuid) returns boolean
 language sql stable security definer set search_path=pg_catalog,public,pg_temp as $$
 select case when kind='inspection' then inspection_body_editable(ident)
 when kind='finding' then coalesce((select inspection_body_editable(inspection_id) from findings where id=ident),false)
 else false end
$$;
revoke all on function inspection_translation_editable(text,uuid) from public;
grant execute on function inspection_translation_editable(text,uuid) to dodo_audit_app,dodo_audit_admin;
alter policy translations_frozen_with_inspection on translations
 using (inspection_translation_editable(entity_type,entity_id))
 with check (inspection_translation_editable(entity_type,entity_id));
alter policy translations_undeletable_with_inspection on translations
 using (inspection_translation_editable(entity_type,entity_id));
alter policy translations_not_added_to_finalized on translations
 with check (inspection_translation_editable(entity_type,entity_id));

-- Technical photo versions share the inspection deadline; original evidence stays untouched.
create or replace function technical_photo_edits_guard() returns trigger
 language plpgsql security definer set search_path=pg_catalog,public,pg_temp as $$
declare parent inspections%rowtype; point jsonb; previous integer;
begin
 select * into parent from inspections where id=new.inspection_id for update;
 if not found or parent.status<>'finalized' or parent.retracted_at is not null
    or parent.tenant_code<>new.author_tenant or not decimus_space_writes(parent.tenant_code)
    or not inspection_body_editable(parent.id) then
    raise exception 'technical photo window unavailable' using errcode='check_violation';
 end if;
 select value into point from jsonb_array_elements(parent.technical_snapshot->'checks')
 where value->>'id'=new.check_id and value->>'zone'=new.zone;
 if not found or coalesce(point->>'status','') not in ('ok','issue','recorded') then
    raise exception 'technical photo checkpoint unavailable' using errcode='check_violation';
 end if;
 select coalesce(max(version),0) into previous from technical_photo_edits
 where inspection_id=new.inspection_id and check_id=new.check_id and zone=new.zone;
 if new.version<>previous+1 then
    raise exception 'technical photo version conflict' using errcode='serialization_failure';
 end if;
 new.created_at:=clock_timestamp(); return new;
end $$;
comment on column inspections.revision_deadline_at is
 'Immutable completion + 72 hours: field review auto-acceptance and edits share this deadline.';
comment on table technical_photo_edits is
 'Append-only technical photo selections until inspection completion + 72 hours. Original evidence is preserved.';
