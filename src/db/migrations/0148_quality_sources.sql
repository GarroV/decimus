-- Monthly manual aggregator observations are append-only, including withdrawals.
-- Automatic collectors write agg.ratings and cannot overwrite these observations.
create table agg.manual_ratings (
    id bigint generated always as identity primary key,
    dodo_id text not null check (dodo_id ~ '^[0-9a-f]{32}$'),
    country_code text not null references ratings.countries(code),
    aggregator text not null check (aggregator ~ '^[a-z][a-z0-9_]{1,63}$'),
    month date not null check (extract(day from month) = 1),
    score numeric check (score >= 0 and score <= scale),
    scale smallint not null check (scale in (5, 10, 100)),
    observed_on date not null,
    actor text not null check (length(btrim(actor)) between 1 and 200),
    created_at timestamptz not null default now(),
    check (date_trunc('month', observed_on)::date = month)
);
create index manual_ratings_month_unit on agg.manual_ratings
    (month, country_code, dodo_id, aggregator, id desc);
grant select on agg.manual_ratings to dodo_audit_app, dodo_audit_admin;
grant insert on agg.manual_ratings to dodo_audit_admin;
grant usage on sequence agg.manual_ratings_id_seq to dodo_audit_admin;

-- Names and IDs come from Pointer /providers; page requests never call Pointer.
create table maps.providers (
    id integer primary key check (id > 0),
    name text not null check (length(btrim(name)) between 1 and 100)
);
insert into maps.providers values (1, 'Yandex'), (2, 'Google');
grant select, insert, update on maps.providers to dodo_audit_app, dodo_audit_admin;
