-- Editors-only tools on the hub: who counts as an editor, and private report files.

-- True when the signed-in person is on the editors list. The hub uses it to decide whether to
-- show the Evidence archive page; the data itself stays protected by row-level security.
create or replace function public.is_editor()
returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from x_watch_editors e where lower(e.email) = lower(auth.jwt() ->> 'email'))
$$;
revoke all on function public.is_editor() from public, anon;
grant execute on function public.is_editor() to authenticated;

-- Only editors may run the chain check from the hub.
revoke execute on function public.evidence_verify() from authenticated;
create or replace function public.evidence_verify_editor()
returns table (seq bigint, ok boolean, reason text)
language plpgsql stable security definer set search_path = public as $$
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
  return query select * from public.evidence_verify();
end $$;
revoke all on function public.evidence_verify_editor() from public, anon;
grant execute on function public.evidence_verify_editor() to authenticated;

-- Report schedule (Nairobi = UTC+3): weekly bulletin Mondays 07:23, monthly brief on the 1st at
-- 08:23, quarterly brief on 1 Jan/Apr/Jul/Oct at 08:53.
do $$ declare j text; begin
  foreach j in array array['theluthi-bulletin', 'theluthi-monthly', 'theluthi-quarterly'] loop
    perform cron.unschedule(jobid) from cron.job where jobname = j;
  end loop;
end $$;
select cron.schedule('theluthi-bulletin',  '23 4 * * 1',        $$select public.dispatch_workflow('reports.yml', '{"what":"weekly"}')$$);
select cron.schedule('theluthi-monthly',   '23 5 1 * *',        $$select public.dispatch_workflow('reports.yml', '{"what":"monthly"}')$$);
select cron.schedule('theluthi-quarterly', '53 5 1 1,4,7,10 *', $$select public.dispatch_workflow('reports.yml', '{"what":"quarterly"}')$$);
