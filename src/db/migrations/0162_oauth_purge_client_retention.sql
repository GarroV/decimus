-- Клиенты OAuth без подключений живут 90 дней, а не сутки (GarroV/backlog#2436).
-- Claude Code кеширует регистрацию клиента (DCR) бессрочно; после суток чистка удаляла
-- клиента, и вход тем же client_id отвечал «клиент не зарегистрирован». Коды и токены
-- по-прежнему убираются через сутки после истечения (обнаружение повтора refresh).
create or replace function oauth_purge()
    returns integer
    language plpgsql
    security definer
    set search_path = pg_catalog, public, pg_temp
as $$
declare
    коды integer;
    токены integer;
    клиенты integer;
begin
    delete from public.oauth_codes where expires_at < now() - interval '1 day';
    get diagnostics коды = row_count;
    delete from public.oauth_tokens where expires_at < now() - interval '1 day';
    get diagnostics токены = row_count;
    delete from public.oauth_clients c
     where c.created_at < now() - interval '90 days'
       and not exists (select 1 from public.oauth_grants g where g.client_id = c.id)
       and not exists (select 1 from public.oauth_codes k where k.client_id = c.id);
    get diagnostics клиенты = row_count;
    return коды + токены + клиенты;
end;
$$;

comment on function oauth_purge() is
    'Чистка OAuth (D417): коды и токены, истёкшие больше суток назад; клиенты старше 90 дней '
    'без подключений и кодов. Права DELETE у приложения нет — только эта функция.';
