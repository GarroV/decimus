-- One persistent receipt per account and stable published release, including
-- simultaneous first-page requests. Other notification kinds are unaffected.
create unique index notifications_product_release_unique
    on notifications (user_id, (params ->> 'release_id'))
    where kind = 'product_update';
