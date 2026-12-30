-- Chanzo? relies more on what the·lu·thi harvests while public claims are few.
--  1. The claim finder (scripts/chanzo_claims.py, daily 06:55) reads flagged X posts, news radar headlines and the
--     Desk's shows, finds checkable claims, merges repeats, scores them 0-100 and sends the 5 best a day to the
--     editors' list (channel 'radar', "Ready to read"). The rest wait in chanzo_claim_pool for 14 days.
--  2. Editors can put a fact-checker's fact-check into the next episode (channel 'factcheck', shortlisted, with the
--     fact-checker's verdict, our summary and the link), with public.chanzo_claim_from_fact_check().
--  3. Every shortlisted claim with a verdict goes into Wednesday's draft, whatever its channel (unchanged), and the
--     episode now discusses up to two desk items (scripts/chanzo_episode.py).
--  4. Tuesday 18:00 Nairobi: if nothing has a verdict yet, editors get an email, so Wednesday's draft isn't empty.

alter table chanzo_submissions drop constraint if exists chanzo_submissions_channel_check;
alter table chanzo_submissions add constraint chanzo_submissions_channel_check
  check (channel in ('signed_in', 'public', 'radar', 'factcheck'));
alter table chanzo_submissions add column if not exists source_name text;
alter table chanzo_submissions add column if not exists source_url text check (source_url is null or source_url ~ '^https://');
alter table chanzo_submissions add column if not exists source_id text;   -- claim:<pool id> or fc:<fact-check id>
alter table chanzo_submissions add column if not exists claim_score int check (claim_score between 0 and 100);
alter table chanzo_submissions add column if not exists seen_in jsonb;   -- every place the claim finder saw it
do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'chanzo_submissions_source_unique') then
    alter table chanzo_submissions add constraint chanzo_submissions_source_unique unique (source_id);
  end if;
end $$;

-- Limits apply to people. Radar and fact-check claims have no sender and are written only by the service key or the
-- editors' function below (there is no insert policy for them).
create or replace function public.chanzo_limit() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if new.channel in ('radar', 'factcheck') then
    if new.user_id is not null or new.source_id is null then raise exception 'bad radar claim'; end if;
    return new;
  end if;
  if new.channel = 'public' then
    if new.user_id is not null or new.ip_hash is null then raise exception 'bad public claim'; end if;
    if (select count(*) from chanzo_submissions where ip_hash = new.ip_hash and created_at > now() - interval '1 day') >= 5 then
      raise exception 'You have sent 5 claims today. Try again tomorrow.';
    end if;
    if (select count(*) from chanzo_submissions where channel = 'public' and created_at > now() - interval '1 day') >= 300 then
      raise exception 'Chanzo? has had a lot of claims today. Try again tomorrow.';
    end if;
  else
    if new.user_id is null then raise exception 'Sign in first.'; end if;
    if (select count(*) from chanzo_submissions where user_id = new.user_id and created_at > now() - interval '1 day') >= 10 then
      raise exception 'You have sent 10 claims today. Try again tomorrow.';
    end if;
  end if;
  return new;
end $$;
revoke all on function public.chanzo_limit() from public, anon, authenticated;

-- A fact-check into the next episode: shortlisted, with the fact-checker's verdict, our own summary and the link.
-- Returns the claim's id (the existing one if it was added before).
create or replace function public.chanzo_claim_from_fact_check(p_id text) returns uuid
language plpgsql security definer set search_path = public as $$
declare f fact_checks; sid uuid;
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
  select id into sid from chanzo_submissions where source_id = 'fc:' || p_id;
  if sid is not null then
    update chanzo_submissions set status = 'shortlisted' where id = sid and status in ('transcribed', 'rejected');
    return sid;
  end if;
  select * into f from fact_checks where id = p_id and status = 'published';
  if not found then raise exception 'That fact-check isn''t published.'; end if;
  if f.verdict is null or char_length(coalesce(f.claim, '')) < 10 then raise exception 'That fact-check has no verdict or claim to use.'; end if;
  insert into chanzo_submissions (kind, lang, channel, consent, status, text, summary, on_air, verdict, evidence, evidence_url,
                                  source_name, source_url, source_id, reviewed_by, reviewed_at)
  values ('text', 'en', 'factcheck', true, 'shortlisted', f.claim, left(f.claim, 300), left(f.claim, 300), f.verdict,
          left(coalesce(f.debunk, f.title, ''), 1000), f.url, f.source, f.url, 'fc:' || f.id, auth.jwt() ->> 'email', now())
  returning id into sid;
  return sid;
end $$;
revoke all on function public.chanzo_claim_from_fact_check(text) from public, anon;
grant execute on function public.chanzo_claim_from_fact_check(text) to authenticated;

-- Tuesday evening: warn editors when nothing is ready for Wednesday's draft.
create or replace function public.chanzo_nothing_ready() returns boolean
language plpgsql security definer set search_path = public as $$
begin
  if exists (select 1 from chanzo_submissions where status = 'shortlisted'
               and (verdict is not null or exists (select 1 from jsonb_array_elements(claims) c where coalesce(c ->> 'verdict', '') <> '')))
     or exists (select 1 from chanzo_episodes where kind = 'episode' and status in ('drafting', 'ready', 'approved', 'voicing', 'voiced')) then
    return false;
  end if;
  return public.send_admin_email('Chanzo?: nothing is ready for tomorrow''s episode',
    'No claim has a verdict yet, so Wednesday''s 06:00 draft would make no episode.' || chr(10) || chr(10) ||
    'In admin.theluthi.org → Chanzo, any of these will do before 06:00:' || chr(10) ||
    '- To read: check a claim (the public''s, or one marked From the radar), give it a verdict and Save and shortlist.' || chr(10) ||
    '- Fact-checks: select Use in next episode on a recent fact-check.' || chr(10) ||
    '- Desk: put a debate question on the desk (it joins the episode once there is at least one claim).');
end $$;
revoke all on function public.chanzo_nothing_ready() from public, anon, authenticated;

select cron.unschedule('theluthi-chanzo-nothing-ready') where exists (select 1 from cron.job where jobname = 'theluthi-chanzo-nothing-ready');
select cron.schedule('theluthi-chanzo-nothing-ready', '0 15 * * 2', $$select public.chanzo_nothing_ready()$$);   -- Tue 18:00 Nairobi

-- ---------- The claim finder ----------
create table if not exists chanzo_claim_pool (
  id         text primary key,                 -- c + hash of the first wording
  claim      text not null,                    -- neutral, credited: "<who> says <what>"
  heading    text,
  checkable  int,
  about      jsonb not null default '[]',      -- parties and politicians it concerns, for the balance check
  seen_in    jsonb not null default '[]',      -- [{kind: x|news|show, source, url, at, views}]
  score      int,
  sent_on    date,                             -- the day it went to the editors' list
  created_at timestamptz not null default now()
);
alter table chanzo_claim_pool enable row level security;
drop policy if exists "editors read the claim pool" on chanzo_claim_pool;
create policy "editors read the claim pool" on chanzo_claim_pool for select to authenticated using (public.is_editor());

create table if not exists chanzo_claim_seen (
  source_key text primary key,                 -- x:<post id> | news:<radar id> | show:<desk id>, read once
  seen_at    timestamptz not null default now()
);
alter table chanzo_claim_seen enable row level security;   -- service key only

create or replace function public.chanzo_claims_tidy() returns void
language sql security definer set search_path = public as $$
  delete from chanzo_claim_pool where created_at < now() - interval '30 days';
  delete from chanzo_claim_seen where seen_at < now() - interval '45 days';
$$;
revoke all on function public.chanzo_claims_tidy() from public, anon, authenticated;

-- The Monday balance note, sent by the claim finder with the service key.
create or replace function public.chanzo_balance_note(p_text text) returns boolean
language plpgsql security definer set search_path = public as $$
begin
  if coalesce(auth.jwt() ->> 'role', '') <> 'service_role' then raise exception 'service only'; end if;
  return public.send_admin_email('Chanzo?: this week''s claims lean one way', left(p_text, 1000));
end $$;
revoke all on function public.chanzo_balance_note(text) from public, anon, authenticated;
grant execute on function public.chanzo_balance_note(text) to service_role;

select cron.unschedule(j) from unnest(array['theluthi-chanzo-claims', 'theluthi-chanzo-claims-tidy']) j
  where exists (select 1 from cron.job where jobname = j);
select cron.schedule('theluthi-chanzo-claims', '55 3 * * *', $$select public.dispatch_workflow('chanzo-claims.yml')$$);   -- 06:55 Nairobi
select cron.schedule('theluthi-chanzo-claims-tidy', '30 0 * * *', $$select public.chanzo_claims_tidy()$$);

insert into job_health (job, label, what, fix, workflow, inputs, max_age, alert_on_fail, sort) values
  ('chanzo-claims', 'Chanzo? claim finder', 'Finds checkable claims in flagged X posts, news headlines and shows, and sends the 5 best a day to Chanzo → To read',
   'Select Run now. If it fails again, check the OpenAI key in GitHub, then ask Claude to read the run log.', 'chanzo-claims.yml', '{}', '30 hours', true, 77)
on conflict (job) do update set label = excluded.label, what = excluded.what, fix = excluded.fix, workflow = excluded.workflow,
  inputs = excluded.inputs, max_age = excluded.max_age, alert_on_fail = excluded.alert_on_fail, sort = excluded.sort;
