-- Historical calls have no reliable provider metadata: retain unknown, never mislabel.
alter table model_usage add column provider text;
comment on column model_usage.provider is 'Explicit runtime provider; NULL for historical calls without metadata.';
