-- Chanzo? ("Source?"): claims sent in from KuraMaisha as voice notes or text, for the weekly show.
--
-- A signed-in person can send a claim and see their own submissions. Only editors can read
-- everyone's, listen to the audio, or change a submission's status. Audio is kept for 30 days
-- (the transcribe workflow deletes it after that); the transcript stays. Voice notes are never
-- played on air: the show's AI cast reads the question.
--
-- Run in the Supabase SQL Editor (or `supabase db push`). Needs public.is_editor(),
-- public.dispatch_workflow() and job_health from the earlier migrations.

create table if not exists chanzo_submissions (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  user_id uuid not null default auth.uid(),
  kind text not null check (kind in ('voice', 'text')),
  lang text not null default 'en' check (lang in ('en', 'sw')),
  county text,
  topic text check (topic in ('disinfo', 'bribery', 'intimidation', 'registration', 'station', 'results', 'other')),
  text text check (char_length(text) <= 1000),
  audio_path text,                           -- chanzo bucket: <user id>/<submission id>.<ext>
  duration_s numeric check (duration_s is null or duration_s between 0 and 75),
  consent boolean not null check (consent),  -- the person agreed to storage and transcription
  status text not null default 'new' check (status in ('new', 'transcribed', 'shortlisted', 'used', 'rejected', 'failed')),
  transcript text,
  summary text,                              -- one neutral sentence in English, for the editors' list
  episode text,                              -- set when it is used on the show
  audio_deleted_at timestamptz,
  reviewed_by text,
  reviewed_at timestamptz,
  check ((kind = 'voice' and audio_path is not null) or (kind = 'text' and char_length(coalesce(text, '')) >= 10))
);
create index if not exists chanzo_status_idx on chanzo_submissions (status, created_at);
alter table chanzo_submissions enable row level security;

drop policy if exists "send own claims" on chanzo_submissions;
create policy "send own claims" on chanzo_submissions for insert to authenticated
  with check (user_id = auth.uid() and status = 'new' and transcript is null and summary is null and reviewed_by is null
              and (audio_path is null or audio_path like auth.uid()::text || '/%'));
drop policy if exists "see own claims" on chanzo_submissions;
create policy "see own claims" on chanzo_submissions for select to authenticated
  using (user_id = auth.uid() or public.is_editor());
drop policy if exists "editors review claims" on chanzo_submissions;
create policy "editors review claims" on chanzo_submissions for update to authenticated
  using (public.is_editor()) with check (public.is_editor());

-- At most 10 submissions a day per person, so one account can't flood the desk.
create or replace function public.chanzo_limit() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if (select count(*) from chanzo_submissions where user_id = new.user_id and created_at > now() - interval '1 day') >= 10 then
    raise exception 'You have sent 10 claims today. Try again tomorrow.';
  end if;
  return new;
end $$;
revoke all on function public.chanzo_limit() from public, anon, authenticated;
drop trigger if exists chanzo_limit on chanzo_submissions;
create trigger chanzo_limit before insert on chanzo_submissions for each row execute function public.chanzo_limit();

-- Editors' changes are recorded in admin_log.
create or replace function public.log_chanzo_change() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if new.status is distinct from old.status and auth.uid() is not null then
    new.reviewed_by := auth.jwt() ->> 'email';
    new.reviewed_at := now();
    insert into admin_log (who, action, target, detail)
    values (auth.jwt() ->> 'email', 'chanzo ' || new.status, new.id::text, jsonb_build_object('summary', left(coalesce(new.summary, new.text, ''), 140)));
  end if;
  return new;
end $$;
revoke all on function public.log_chanzo_change() from public, anon, authenticated;
drop trigger if exists chanzo_log on chanzo_submissions;
create trigger chanzo_log before update on chanzo_submissions for each row execute function public.log_chanzo_change();

-- Private audio bucket: 5 MB per file, audio only.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('chanzo', 'chanzo', false, 5242880, array['audio/webm', 'audio/ogg', 'audio/mp4', 'audio/mpeg', 'audio/aac', 'audio/x-m4a', 'audio/wav'])
on conflict (id) do update set public = false, file_size_limit = excluded.file_size_limit, allowed_mime_types = excluded.allowed_mime_types;

drop policy if exists "chanzo upload own" on storage.objects;
create policy "chanzo upload own" on storage.objects for insert to authenticated
  with check (bucket_id = 'chanzo' and (storage.foldername(name))[1] = auth.uid()::text);
drop policy if exists "chanzo editors listen" on storage.objects;
create policy "chanzo editors listen" on storage.objects for select to authenticated
  using (bucket_id = 'chanzo' and public.is_editor());

-- The clock: every 20 minutes, start the transcribe workflow if there is something to do, and once
-- every morning regardless, so the Health screen knows it still works.
create or replace function public.chanzo_tick() returns bigint
language plpgsql security definer set search_path = public as $$
begin
  if exists (select 1 from chanzo_submissions where status = 'new')
     or exists (select 1 from chanzo_submissions where audio_path is not null and audio_deleted_at is null and created_at < now() - interval '30 days')
     or to_char(now() at time zone 'Africa/Nairobi', 'HH24:MI') between '06:00' and '06:19' then
    return public.dispatch_workflow('chanzo.yml');
  end if;
  return null;
end $$;
revoke all on function public.chanzo_tick() from public, anon, authenticated;
select cron.unschedule('theluthi-chanzo') where exists (select 1 from cron.job where jobname = 'theluthi-chanzo');
select cron.schedule('theluthi-chanzo', '9,29,49 * * * *', $$select public.chanzo_tick()$$);

insert into job_health (job, label, what, fix, workflow, inputs, max_age, alert_on_fail, sort) values
  ('chanzo', 'Chanzo voice notes', 'Transcribes claims sent from KuraMaisha, and deletes audio after 30 days', 'Select Run now. If it fails again, check the OpenAI key in GitHub, then ask Claude to read the run log.', 'chanzo.yml', '{}', '30 hours', true, 75)
on conflict (job) do update set label = excluded.label, what = excluded.what, fix = excluded.fix, workflow = excluded.workflow,
  inputs = excluded.inputs, max_age = excluded.max_age, alert_on_fail = excluded.alert_on_fail, sort = excluded.sort;
