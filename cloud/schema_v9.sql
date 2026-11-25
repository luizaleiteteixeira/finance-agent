-- v9 (2026-11-24): keep the free project awake. The free plan pauses a project after 7 days without use
-- (it was paused on 2026-11-24). A Vercel cron calls this once a day through /api/keepalive. It reads no
-- table and returns only the time, so visitors can call it too without seeing anything.
create or replace function public.keepalive() returns timestamptz
  language sql stable security invoker set search_path = '' as $$ select now() $$;
revoke all on function public.keepalive() from public;
grant execute on function public.keepalive() to anon, authenticated;
