-- admin.theluthi.org: review flagged posts, watch the project's health, invite people.
-- Everything here is for editors only (public.is_editor()). Safe to run more than once.
--
-- Email alerts need one secret, added by hand in the SQL editor (never in this repo):
--   select vault.create_secret('<Resend API key, sending access>', 'resend_api_key');
-- Until it exists, problems still show in the admin app but no email is sent.

-- ---------- activity log ----------
create table if not exists admin_log (
  id bigint generated always as identity primary key,
  at timestamptz not null default now(),
  who text, action text not null, target text, detail jsonb
);
alter table admin_log enable row level security;
drop policy if exists "editors read log" on admin_log;
create policy "editors read log" on admin_log for select to authenticated using (public.is_editor());

-- ---------- flagged posts: hide, and log every change ----------
alter table x_watch_items add column if not exists hidden boolean not null default false;
drop policy if exists "read x watch" on x_watch_items;
create policy "read x watch" on x_watch_items for select using (not hidden);
drop policy if exists "editors read all x watch" on x_watch_items;
create policy "editors read all x watch" on x_watch_items for select to authenticated using (public.is_editor());

create or replace function public.log_x_watch_change() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if to_jsonb(old) is distinct from to_jsonb(new) then
    insert into admin_log (who, action, target, detail) values (auth.jwt() ->> 'email', 'post changed', new.id,
      jsonb_build_object(
        'before', jsonb_build_object('section', old.section, 'label', old.label, 'summary', old.summary, 'reviewed', old.reviewed, 'hidden', old.hidden),
        'after',  jsonb_build_object('section', new.section, 'label', new.label, 'summary', new.summary, 'reviewed', new.reviewed, 'hidden', new.hidden)));
  end if;
  return new;
end $$;
revoke all on function public.log_x_watch_change() from public, anon, authenticated;
drop trigger if exists x_watch_log on x_watch_items;
create trigger x_watch_log after update on x_watch_items for each row execute function public.log_x_watch_change();

-- ---------- health ----------
create table if not exists job_health (
  job text primary key,
  label text not null,
  what text not null,                       -- plain-language description
  fix text not null,                        -- what to do when it goes wrong
  workflow text,                            -- GitHub workflow the admin app may start
  inputs jsonb not null default '{}',
  max_age interval not null,                -- longest acceptable gap since the last good run
  alert_on_fail boolean not null default true, -- false: frequent jobs, where one failed run is noise
  sort int not null default 100,
  last_run_at timestamptz,
  last_ok_at timestamptz not null default now(), -- new rows start with a full grace period
  last_status text not null default 'waiting' check (last_status in ('waiting', 'ok', 'failed')),
  detail text,
  probe_id bigint
);
alter table job_health enable row level security;
drop policy if exists "editors read health" on job_health;
create policy "editors read health" on job_health for select to authenticated using (public.is_editor());

insert into job_health (job, label, what, fix, workflow, inputs, max_age, alert_on_fail, sort) values
  ('site', 'Website', 'theluthi.org opens', 'Open theluthi.org. If it is down, check the lindakura project in Vercel.', null, '{}', '45 minutes', false, 10),
  ('x_watch', 'Flagged posts from X', 'Reads the ElectionWatch folder five times a day', 'Wake the Mac, open Chrome and check that X and theluthi.org are signed in. If they are, ask Claude to check the collector.', null, '{}', '26 hours', true, 20),
  ('radar', 'News ticker', 'Looks for election headlines every 15 minutes', 'Select Run now. If other jobs are late too, the GitHub token in Supabase has probably expired.', 'radar-scan.yml', '{}', '2 hours', false, 30),
  ('evidence', 'Evidence archive', 'Saves copies of flagged items every 30 minutes', 'Select Run now. If it fails again, ask Claude to read the run log.', 'evidence-archive.yml', '{}', '3 hours', false, 40),
  ('chain', 'Evidence integrity', 'Checks once a day that no archived item was altered', 'Do not change anything in the archive. Ask Claude to find the item that fails.', null, '{}', '30 hours', true, 50),
  ('gazette', 'Gazette watch', 'Checks IEBC and the Kenya Gazette every morning', 'Select Run now. If it fails again, a source page has probably moved.', 'gazette-watch.yml', '{}', '30 hours', true, 60),
  ('news', 'News history', 'Updates the incidents map every morning', 'Select Run now. If it fails again, ask Claude to read the run log.', 'news-history.yml', '{}', '30 hours', true, 70),
  ('reports', 'Weekly bulletin', 'Builds the bulletin every Monday', 'Select Run now to build last week''s bulletin.', 'reports.yml', '{"what":"weekly"}', '8 days', true, 80),
  ('storage', 'Storage space', 'Database and file space on the Supabase plan', 'Upgrade the Supabase plan, or ask Claude what can be cleared safely.', null, '{}', '30 hours', true, 90)
on conflict (job) do update set label = excluded.label, what = excluded.what, fix = excluded.fix, workflow = excluded.workflow,
  inputs = excluded.inputs, max_age = excluded.max_age, alert_on_fail = excluded.alert_on_fail, sort = excluded.sort;

create table if not exists health_alerts (
  id bigint generated always as identity primary key,
  job text not null references job_health (job) on delete cascade,
  message text not null,
  opened_at timestamptz not null default now(),
  closed_at timestamptz,
  emailed_at timestamptz,       -- last email about the problem
  close_emailed_at timestamptz  -- email saying it recovered
);
create unique index if not exists health_alerts_one_open on health_alerts (job) where closed_at is null;
alter table health_alerts enable row level security;
drop policy if exists "editors read alerts" on health_alerts;
create policy "editors read alerts" on health_alerts for select to authenticated using (public.is_editor());

create table if not exists health_state (
  one boolean primary key default true check (one),
  scanned_at timestamptz,
  mail_request bigint, mail_at timestamptz, mail_ok boolean, mail_detail text
);
insert into health_state (one) values (true) on conflict do nothing;
alter table health_state enable row level security;  -- read through admin_health() only

create or replace function public.record_job(p_job text, p_ok boolean, p_detail text default null) returns void
language sql security definer set search_path = public as $$
  update job_health set last_run_at = now(), last_status = case when p_ok then 'ok' else 'failed' end,
    last_ok_at = case when p_ok then now() else last_ok_at end, detail = left(p_detail, 300) where job = p_job;
$$;
revoke all on function public.record_job(text, boolean, text) from public, anon, authenticated;

-- Called at the end of each workflow (service key) and by the X collector (signed-in editor).
create or replace function public.job_heartbeat(p_job text, p_ok boolean, p_detail text default null) returns void
language plpgsql security definer set search_path = public as $$
begin
  if not (coalesce(auth.jwt() ->> 'role', '') = 'service_role' or public.is_editor()) then raise exception 'editors only'; end if;
  perform public.record_job(p_job, p_ok, p_detail);
end $$;
revoke all on function public.job_heartbeat(text, boolean, text) from public, anon;
grant execute on function public.job_heartbeat(text, boolean, text) to authenticated, service_role;

-- Emails every editor through Resend. Returns false when the key has not been added.
create or replace function public.send_admin_email(p_subject text, p_text text) returns boolean
language plpgsql security definer set search_path = public, extensions as $$
declare k text; recipients jsonb; rid bigint;
begin
  select decrypted_secret into k from vault.decrypted_secrets where name = 'resend_api_key' limit 1;
  select jsonb_agg(email) into recipients from x_watch_editors;
  if coalesce(k, '') = '' or recipients is null then return false; end if;
  rid := net.http_post(
    url := 'https://api.resend.com/emails',
    body := jsonb_build_object('from', 'the·lu·thi health <admin@theluthi.org>', 'to', recipients, 'subject', p_subject, 'text', p_text),
    headers := jsonb_build_object('Authorization', 'Bearer ' || k, 'Content-Type', 'application/json'),
    timeout_milliseconds := 10000);
  update health_state set mail_request = rid, mail_at = now(), mail_ok = null, mail_detail = null where one;
  return true;
end $$;
revoke all on function public.send_admin_email(text, text) from public, anon, authenticated;

-- Reads Resend's answer to the last email. pg_net answers arrive a moment after the request.
create or replace function public.check_mail_result() returns void
language plpgsql security definer set search_path = public, extensions as $$
declare s health_state; r record;
begin
  select * into s from health_state;
  if s.mail_request is null or s.mail_ok is not null then return; end if;
  select status_code, error_msg, content into r from net._http_response where id = s.mail_request;
  if found then
    update health_state set mail_ok = coalesce(r.status_code between 200 and 299, false),
      mail_detail = case when r.status_code between 200 and 299 then null else left(coalesce(r.error_msg, r.content, 'no answer'), 300) end where one;
  elsif s.mail_at < now() - interval '10 minutes' then
    update health_state set mail_ok = false, mail_detail = 'No answer from the email service' where one;
  end if;
  -- A refused email was not delivered: let the next scan try again (about every two hours).
  if exists (select 1 from health_state where mail_ok = false) then
    update health_alerts set emailed_at = now() - interval '22 hours' where closed_at is null and emailed_at >= s.mail_at - interval '1 minute';
    update health_alerts set close_emailed_at = null where close_emailed_at >= s.mail_at - interval '1 minute' and closed_at > now() - interval '1 day';
  end if;
end $$;
revoke all on function public.check_mail_result() from public, anon, authenticated;

create or replace function public.run_health_scan() returns void
language plpgsql security definer set search_path = public, extensions as $$
declare j job_health; r record; n bigint; db bigint; files bigint; msg text; bad text := ''; good text := ''; nbad int := 0; first_bad text;
begin
  perform public.check_mail_result();

  -- Website: read the answer to the last probe, then send the next one.
  begin
    select * into j from job_health where job = 'site';
    if j.probe_id is not null then
      select status_code, error_msg into r from net._http_response where id = j.probe_id;
      if found then perform record_job('site', coalesce(r.status_code = 200, false), case when r.status_code = 200 then null else coalesce('Answered with ' || r.status_code, r.error_msg, 'No answer') end); end if;
    end if;
    update job_health set probe_id = net.http_get(url := 'https://theluthi.org/login.html', timeout_milliseconds := 15000) where job = 'site';
  exception when others then perform record_job('site', false, sqlerrm); end;

  -- Once a day: evidence chain and storage space.
  if exists (select 1 from job_health where job = 'chain' and (last_run_at is null or last_run_at < now() - interval '24 hours')) then
    begin
      select count(*) into n from public.evidence_verify() v where not v.ok;
      perform record_job('chain', n = 0, case when n = 0 then 'Every item matches' else n || ' item(s) do not match' end);
    exception when others then perform record_job('chain', false, sqlerrm); end;
  end if;
  if exists (select 1 from job_health where job = 'storage' and (last_run_at is null or last_run_at < now() - interval '24 hours')) then
    begin
      db := pg_database_size(current_database()) / 1048576;
      select coalesce(sum((metadata ->> 'size')::bigint), 0) / 1048576 into files from storage.objects;
      perform record_job('storage', db < 400 and files < 820, format('Database %s of 500 MB, files %s of 1,024 MB', db, files));
    exception when others then perform record_job('storage', false, sqlerrm); end;
  end if;

  -- Open an alert for each problem, close the ones that recovered.
  for j in select * from job_health order by sort loop
    msg := case
      when j.last_status = 'failed' and j.alert_on_fail then 'The last run failed' || coalesce(': ' || j.detail, '')
      when j.last_ok_at < now() - j.max_age then 'No successful run since ' || to_char(j.last_ok_at at time zone 'Africa/Nairobi', 'FMDD Mon, HH24:MI') || coalesce(' (' || j.detail || ')', '')
    end;
    if msg is not null then
      insert into health_alerts (job, message) values (j.job, msg) on conflict (job) where closed_at is null do update set message = excluded.message;
    else
      update health_alerts set closed_at = now() where job = j.job and closed_at is null;
    end if;
  end loop;

  -- One email for everything new, with a daily reminder while a problem lasts.
  for r in select a.*, h.label, h.fix from health_alerts a join job_health h using (job)
           where a.closed_at is null and (a.emailed_at is null or a.emailed_at < now() - interval '24 hours') order by h.sort loop
    nbad := nbad + 1; first_bad := coalesce(first_bad, r.label);
    bad := bad || r.label || E'\n' || r.message || E'\nWhat to do: ' || r.fix || E'\n\n';
  end loop;
  for r in select h.label from health_alerts a join job_health h using (job)
           where a.closed_at is not null and a.emailed_at is not null and a.close_emailed_at is null order by h.sort loop
    good := good || r.label || E' is working again.\n';
  end loop;
  if bad <> '' or good <> '' then
    if public.send_admin_email(
      case when nbad = 1 then first_bad || ' needs attention' when nbad > 1 then nbad || ' things need attention' else 'Working again' end || ' · the·lu·thi',
      bad || good || E'\nOpen the admin app: https://admin.theluthi.org/#health') then
      update health_alerts set emailed_at = now() where closed_at is null and (emailed_at is null or emailed_at < now() - interval '24 hours');
      update health_alerts set close_emailed_at = now() where closed_at is not null and emailed_at is not null and close_emailed_at is null;
    end if;
  end if;
  update health_state set scanned_at = now() where one;
end $$;
revoke all on function public.run_health_scan() from public, anon, authenticated;

-- What the Health screen shows besides job_health.
create or replace function public.admin_health() returns jsonb
language plpgsql security definer set search_path = public as $$
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
  perform public.check_mail_result();
  return (select jsonb_build_object('scanned_at', scanned_at, 'mail_at', mail_at, 'mail_ok', mail_ok, 'mail_detail', mail_detail,
    'mail_ready', exists (select 1 from vault.decrypted_secrets where name = 'resend_api_key' and coalesce(decrypted_secret, '') <> '')) from health_state);
end $$;

create or replace function public.admin_scan_now() returns void
language plpgsql security definer set search_path = public as $$
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
  perform public.run_health_scan();
end $$;

create or replace function public.admin_test_email() returns boolean
language plpgsql security definer set search_path = public as $$
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
  return public.send_admin_email('Test email · the·lu·thi', E'Email alerts are working.\n\nYou will hear from this address when something on theluthi.org needs attention.\n\nhttps://admin.theluthi.org/#health');
end $$;

create or replace function public.admin_run_job(p_job text) returns boolean
language plpgsql security definer set search_path = public as $$
declare j job_health;
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
  select * into j from job_health where job = p_job and workflow is not null;
  if not found then raise exception 'unknown job'; end if;
  insert into admin_log (who, action, target) values (auth.jwt() ->> 'email', 'job started', p_job);
  return public.dispatch_workflow(j.workflow, j.inputs) is not null;
end $$;

-- ---------- people ----------
create table if not exists admin_invites (
  id uuid primary key default gen_random_uuid(),
  email text not null, invited_by text, created_at timestamptz not null default now(),
  status text not null default 'queued' check (status in ('queued', 'sent', 'failed')), detail text
);
create unique index if not exists admin_invites_one_queued on admin_invites (email) where status = 'queued';
alter table admin_invites enable row level security;
drop policy if exists "editors read invites" on admin_invites;
create policy "editors read invites" on admin_invites for select to authenticated using (public.is_editor());

create or replace function public.admin_people()
returns table (id uuid, email text, invited_at timestamptz, joined_at timestamptz, last_seen_at timestamptz, admin boolean)
language plpgsql stable security definer set search_path = public as $$
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
  return query select u.id, u.email::text, coalesce(u.invited_at, u.created_at), u.email_confirmed_at, u.last_sign_in_at,
    exists (select 1 from x_watch_editors e where lower(e.email) = lower(u.email)) from auth.users u order by u.created_at desc;
end $$;

-- Queues the invitation; the admin-invite workflow sends it with the service key it already holds.
create or replace function public.admin_invite(p_email text) returns uuid
language plpgsql security definer set search_path = public as $$
declare e text := lower(trim(p_email)); i uuid;
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
  if e !~ '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$' or length(e) > 254 then raise exception 'That email address does not look right.'; end if;
  if exists (select 1 from auth.users u where lower(u.email) = e and u.email_confirmed_at is not null) then raise exception 'That person already has access.'; end if;
  insert into admin_invites (email, invited_by) values (e, auth.jwt() ->> 'email')
    on conflict (email) where status = 'queued' do update set created_at = now() returning admin_invites.id into i;
  if public.dispatch_workflow('admin-invite.yml') is null then raise exception 'The invitation could not be started: the GitHub token is missing in Supabase.'; end if;
  insert into admin_log (who, action, target) values (auth.jwt() ->> 'email', 'invited', e);
  return i;
end $$;

create or replace function public.admin_remove_person(p_id uuid) returns void
language plpgsql security definer set search_path = public as $$
declare e text;
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
  select lower(u.email) into e from auth.users u where u.id = p_id;
  if e is null then raise exception 'That person was not found.'; end if;
  if exists (select 1 from x_watch_editors x where lower(x.email) = e) then raise exception 'Admins cannot be removed here.'; end if;
  delete from auth.users u where u.id = p_id;
  insert into admin_log (who, action, target) values (auth.jwt() ->> 'email', 'removed', e);
end $$;

do $$ declare f text; begin
  foreach f in array array['admin_health()', 'admin_scan_now()', 'admin_test_email()', 'admin_run_job(text)', 'admin_people()', 'admin_invite(text)', 'admin_remove_person(uuid)'] loop
    execute format('revoke all on function public.%s from public, anon', f);
    execute format('grant execute on function public.%s to authenticated', f);
  end loop;
  perform cron.unschedule(jobid) from cron.job where jobname = 'theluthi-health';
end $$;
select cron.schedule('theluthi-health', '4,19,34,49 * * * *', $$select public.run_health_scan()$$);
