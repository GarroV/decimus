-- Reuse append-only action_journal; actor always comes from the authenticated session.
create function calendar_notice_record(p_token text, p_stage text) returns boolean
language plpgsql security definer set search_path=pg_catalog,public,pg_temp as $$
declare who uuid; r text; space text;
begin
 if p_stage not in ('issued','settings','oauth_started','connected','denied','error',
                    'calendar_scope','calendar_account','calendar_failed','calendar_db','disconnected') then
  return false;
 end if;
 select v.viewer,v.viewer_role into who,r from public.journal_viewer(p_token) v;
 select tenant_code into space from public.web_users where id=who and disabled_at is null;
 if who is null or space is distinct from 'HQ' then return false; end if;
 perform pg_advisory_xact_lock(hashtextextended('calendar-notice:'||who::text,0));
 if exists(select 1 from public.action_journal where user_id=who
   and action='calendar_notice' and outcome=p_stage
   and occurred_at>now()-case when p_stage='issued' then interval '24 hours' else interval '5 minutes' end)
 then return false; end if;
 insert into public.action_journal(user_id,role,tenant_code,door,action,target,outcome)
 values(who,r,space,'web','calendar_notice','google_calendar',p_stage);
 return true;
end $$;
revoke all on function calendar_notice_record(text,text) from public;
grant execute on function calendar_notice_record(text,text) to dodo_audit_app;

create function calendar_notice_status(p_token text)
returns table(person_id uuid, person text, stage text, stage_at timestamptz,
              grant_state text, grant_at timestamptz, grant_reason text)
language plpgsql stable security definer set search_path=pg_catalog,public,pg_temp as $$
declare who uuid; r text;
begin
 select v.viewer,v.viewer_role into who,r from public.journal_viewer(p_token) v;
 if who is null or r<>'superadmin' or not exists(
  select 1 from public.web_users where id=who and tenant_code='HQ' and disabled_at is null)
 then return; end if;
 return query select u.id,coalesce(u.display_name_latin,u.display_name,u.login),
  a.outcome,a.occurred_at,
  case when g.user_id is null then 'not_connected'
       when g.problem in ('invalid_grant','secret_unreadable') then 'not_connected'
       when g.problem is not null then 'error' else 'connected' end,
  coalesce(g.problem_at,g.connected_at),
  case when g.problem in ('invalid_grant','secret_unreadable','SERVICE_DISABLED',
                         'insufficientPermissions','accessNotConfigured') then g.problem
       when g.problem is not null then 'unavailable' else null end
 from public.web_users u
 left join public.calendar_grants g on g.user_id=u.id
 left join lateral(select j.outcome,j.occurred_at from public.action_journal j
   where j.user_id=u.id and j.action='calendar_notice' order by j.occurred_at desc,j.id desc limit 1) a on true
 where u.tenant_code='HQ' and u.disabled_at is null
 and (u.role in ('developer','admin','superadmin') or g.user_id is not null or a.outcome is not null)
 order by coalesce(a.occurred_at,g.connected_at) desc nulls last,u.id limit 500;
end $$;
revoke all on function calendar_notice_status(text) from public;
grant execute on function calendar_notice_status(text) to dodo_audit_app;
