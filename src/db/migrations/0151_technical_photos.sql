-- Independent technical observations own their evidence without scoring findings.
alter table photos add column technical_key text;
alter table photos drop constraint photos_belong_to_one_owner;
alter table photos add constraint photos_belong_to_one_owner
    check (num_nonnulls(finding_id, info_id, technical_key) = 1);
alter table photos add constraint photos_technical_key_nonempty
    check (technical_key is null or length(technical_key) between 1 and 100);
create index photos_technical_idx on photos (inspection_id, technical_key)
    where technical_key is not null;
comment on column photos.technical_key is
    'Stable checkpoint id:zone within inspection_id; informational evidence without a finding.';
