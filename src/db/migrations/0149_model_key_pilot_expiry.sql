-- Optional end date for explicit HQ-funded partner pilots.
alter table model_key_access add column hq_until date;
comment on column model_key_access.hq_until is
    'HQ pilot is active through this UTC date; NULL has no end date. Own keys never fall back.';
