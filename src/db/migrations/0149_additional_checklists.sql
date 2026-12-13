-- Internal, unscored questionnaires; no writes to inspections or scoring.
create table additional_templates (
    id uuid primary key default gen_random_uuid(),
    draft jsonb not null,
    revision integer not null default 1,
    published_revision integer,
    archived boolean not null default false,
    created_by text not null,
    updated_at timestamptz not null default now()
);
create table additional_versions (
    template_id uuid not null references additional_templates(id),
    revision integer not null,
    definition jsonb not null,
    published_by text not null,
    published_at timestamptz not null default now(),
    primary key (template_id, revision)
);
create table additional_runs (
    id uuid primary key default gen_random_uuid(),
    template_id uuid not null,
    template_revision integer not null,
    definition jsonb not null,
    author_id text not null,
    author_name text not null,
    subject text not null check (length(subject) between 1 and 300),
    context text not null check (length(context) <= 300),
    integration text not null check (length(integration) <= 300),
    answers jsonb not null default '{}',
    revision integer not null default 1,
    started_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    finished_at timestamptz,
    summary text not null default '' check (length(summary) <= 4000),
    foreign key (template_id, template_revision)
        references additional_versions(template_id, revision)
);
create index additional_runs_recent on additional_runs (started_at desc, id);
create table additional_assets (
    id uuid primary key default gen_random_uuid(),
    template_id uuid references additional_templates(id),
    run_id uuid references additional_runs(id),
    item_id text not null,
    data bytea not null check (octet_length(data) <= 2097152),
    created_at timestamptz not null default now(),
    check ((template_id is null) <> (run_id is null))
);

-- Application roles cannot rewrite historical definitions or completed results.
create function additional_run_frozen() returns trigger language plpgsql as $$
begin
    if old.finished_at is not null
       or new.definition is distinct from old.definition
       or new.author_id is distinct from old.author_id
       or new.template_id is distinct from old.template_id
       or new.template_revision is distinct from old.template_revision then
        raise exception 'additional result is immutable';
    end if;
    return new;
end;
$$;
create trigger additional_run_freeze before update on additional_runs
    for each row execute function additional_run_frozen();

do $$ declare tab text; begin
    foreach tab in array array['additional_templates', 'additional_versions',
                              'additional_runs', 'additional_assets'] loop
        execute format('alter table %I enable row level security', tab);
        execute format('alter table %I force row level security', tab);
        execute format('create policy %I on %I for all to dodo_audit_app '
            'using (decimus_space_is_hq()) with check (decimus_space_is_hq())',
            tab || '_hq', tab);
    end loop;
end $$;
grant select, insert on additional_templates, additional_versions, additional_runs,
    additional_assets to dodo_audit_app;
grant update (draft, revision, published_revision, archived, updated_at)
    on additional_templates to dodo_audit_app;
grant update (answers, revision, updated_at, finished_at, summary)
    on additional_runs to dodo_audit_app;
