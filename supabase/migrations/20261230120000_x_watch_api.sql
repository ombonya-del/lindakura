-- ElectionWatch without the Mac: scripts/x_watch.py reads the folder through the X API, started by pg_cron.
--
-- x_api_tokens  the X sign-in (refresh token), written by scripts/x_auth.py and renewed on every run. Row-level
--               security with no policies: only the service key can read or write it.
-- x_watch_seen  every post the collector has decided on, so skipped posts are not looked up and labelled again.
-- The clock     theluthi-x-watch starts x-watch.yml at 07:43, 11:43, 15:43, 19:43 and 23:43 Nairobi time,
--               the same times as the old Mac run.
-- Health        the x_watch line gets a Run now button and new advice. A failed run still emails the editors,
--               and the review queue and its emails are untouched (they are triggers on x_watch_items).

create table if not exists x_api_tokens (
  name             text primary key,
  refresh_token    text,
  renewed_at       timestamptz,
  pending_verifier text,
  pending_state    text
);
alter table x_api_tokens enable row level security;  -- no policies: invisible to the API except with the service key
revoke all on x_api_tokens from anon, authenticated;

create table if not exists x_watch_seen (
  id       text primary key,          -- X post id
  decision text not null,             -- kept | skipped: <reason> | gone
  seen_at  timestamptz not null default now()
);
alter table x_watch_seen enable row level security;
drop policy if exists "editors read x seen" on x_watch_seen;
create policy "editors read x seen" on x_watch_seen for select to authenticated using (public.is_editor());
revoke insert, update, delete on x_watch_seen from anon, authenticated;

-- Posts already on the dashboards count as seen.
insert into x_watch_seen (id, decision) select id, 'kept' from x_watch_items on conflict (id) do nothing;

do $$
begin
  perform cron.unschedule(jobid) from cron.job where jobname = 'theluthi-x-watch';
end $$;
select cron.schedule('theluthi-x-watch', '43 4,8,12,16,20 * * *', $$select public.dispatch_workflow('x-watch.yml')$$);

update job_health set
  what = 'Reads the ElectionWatch folder on X five times a day, from Supabase',
  fix = 'Select Run now. If it says the X sign-in is missing or was refused, run "X sign-in" in GitHub Actions (docs/x-watch.md). If it says 402, top up the X developer account.',
  workflow = 'x-watch.yml',
  inputs = '{}',
  max_age = '9 hours',
  alert_on_fail = true
where job = 'x_watch';
