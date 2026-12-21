-- 1) Fact-check feed: independent fact-checkers' Kenya election fact-checks, published automatically.
--    Filled by the fact-checks.yml workflow (scripts/fact_checks.py) every 3 hours. KuraMaisha's Alerts and
--    "Is this true?", and the hub's fact-check list, read the published rows. Editors can take any row down.
-- 2) Chanzo? weekly schedule (Nairobi time): Wednesday 06:00 draft, Thursday 10:00 voice what was approved,
--    Friday 07:00 publish what was voiced. Editors approve every script; nothing unapproved is voiced or aired.

create table if not exists fact_checks (
  id text primary key,                          -- hash of the url
  url text not null unique,
  source text not null,                         -- 'Africa Check', 'PesaCheck'
  published_on date,
  title text,                                   -- the fact-checker's headline
  verdict text check (verdict in ('FALSE', 'MISLEADING', 'TRUE', 'UNVERIFIED')),
  claim text check (char_length(claim) <= 400), -- in our own words
  debunk text check (char_length(debunk) <= 600),
  claim_sw text check (char_length(claim_sw) <= 400),
  debunk_sw text check (char_length(debunk_sw) <= 600),
  alert_t text, alert_d text, alert_t_sw text, alert_d_sw text,
  where_seen text,
  status text not null default 'published' check (status in ('published', 'hidden', 'skipped')),
                                                -- skipped: not about Kenya's elections, kept so it isn't read again
  hidden_by text, hidden_at timestamptz,
  created_at timestamptz not null default now()
);
create index if not exists fact_checks_pub_idx on fact_checks (status, published_on desc);
alter table fact_checks enable row level security;
drop policy if exists "read published fact-checks" on fact_checks;
create policy "read published fact-checks" on fact_checks for select to anon, authenticated using (status = 'published' or public.is_editor());
drop policy if exists "editors take down fact-checks" on fact_checks;
create policy "editors take down fact-checks" on fact_checks for update to authenticated using (public.is_editor()) with check (public.is_editor());
grant select on fact_checks to anon, authenticated;
grant update (status, hidden_by, hidden_at) on fact_checks to authenticated;

create or replace function public.fact_check_log() returns trigger language plpgsql security definer set search_path = public as $$
begin
  if new.status is distinct from old.status and auth.uid() is not null then
    new.hidden_by := case when new.status = 'hidden' then auth.jwt() ->> 'email' end;
    new.hidden_at := case when new.status = 'hidden' then now() end;
    insert into admin_log (who, action, target, detail) values (auth.jwt() ->> 'email', 'fact-check ' || new.status, new.id, jsonb_build_object('url', new.url));
  end if;
  return new;
end $$;
drop trigger if exists fact_check_log on fact_checks;
create trigger fact_check_log before update on fact_checks for each row execute function public.fact_check_log();

select cron.unschedule('theluthi-fact-checks') where exists (select 1 from cron.job where jobname = 'theluthi-fact-checks');
select cron.schedule('theluthi-fact-checks', '23 */3 * * *', $$select public.dispatch_workflow('fact-checks.yml', '{}'::jsonb)$$);

insert into job_health (job, label, what, fix, workflow, inputs, max_age, alert_on_fail, sort) values
  ('fact-checks', 'Fact-check feed', 'Brings in Africa Check and PesaCheck fact-checks about Kenya''s elections, in English and Kiswahili, for KuraMaisha', 'Select Run now. If it fails again, check the OpenAI key in GitHub, then ask Claude to read the run log.', 'fact-checks.yml', '{}', '12 hours', true, 72)
on conflict (job) do update set label = excluded.label, what = excluded.what, fix = excluded.fix, workflow = excluded.workflow,
  inputs = excluded.inputs, max_age = excluded.max_age, alert_on_fail = excluded.alert_on_fail, sort = excluded.sort;

-- ---------- Chanzo? weekly schedule ----------
-- The starting logic, without the editor check, for the schedule. Not callable by users.
create or replace function public.chanzo_episode_start(p_action text, p_id uuid default null) returns uuid
language plpgsql security definer set search_path = public as $$
declare e chanzo_episodes; snap jsonb;
begin
  if p_action = 'draft' then
    if p_id is null then
      select coalesce(jsonb_agg(x order by t, n), '[]') into snap from (
        select jsonb_build_object('id', s.id, 'claim', c.v ->> 'on_air', 'verdict', c.v ->> 'verdict',
                                  'evidence', c.v ->> 'evidence', 'evidence_url', nullif(c.v ->> 'evidence_url', '')) x, s.created_at t, c.n
          from chanzo_submissions s, jsonb_array_elements(s.claims) with ordinality c(v, n)
          where s.status = 'shortlisted' and coalesce(c.v ->> 'verdict', '') <> '' and coalesce(c.v ->> 'on_air', '') <> ''
        union all
        select jsonb_build_object('id', id, 'claim', coalesce(on_air, summary, text), 'verdict', verdict,
                                  'evidence', evidence, 'evidence_url', evidence_url), created_at, 0
          from chanzo_submissions
          where status = 'shortlisted' and verdict is not null and jsonb_array_length(claims) = 0) q;
      if jsonb_array_length(snap) = 0 then raise exception 'Give at least one shortlisted claim a verdict first.'; end if;
      insert into chanzo_episodes (claims, status) values (snap, 'drafting') returning * into e;
    else
      update chanzo_episodes set status = 'drafting', error = null where id = p_id and status in ('ready', 'failed', 'approved', 'voiced') returning * into e;
      if not found then raise exception 'That episode can''t be redrafted now.'; end if;
    end if;
  elsif p_action = 'voice' then
    update chanzo_episodes set status = 'voicing', error = null where id = p_id and status in ('approved', 'voiced') returning * into e;
    if not found then raise exception 'Approve the script before voicing it.'; end if;
  else
    raise exception 'unknown action';
  end if;
  if public.dispatch_workflow('chanzo-episode.yml', jsonb_build_object('action', p_action, 'id', e.id::text)) is null then
    raise exception 'Couldn''t start it: the GitHub token is missing in Supabase.';
  end if;
  return e.id;
end $$;
revoke all on function public.chanzo_episode_start(text, uuid) from public, anon, authenticated;

create or replace function public.chanzo_episode_run(p_action text, p_id uuid default null) returns uuid
language plpgsql security definer set search_path = public as $$
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
  return public.chanzo_episode_start(p_action, p_id);
end $$;
revoke all on function public.chanzo_episode_run(text, uuid) from public, anon;
grant execute on function public.chanzo_episode_run(text, uuid) to authenticated;

-- Wednesday: draft this week's episode from every claim with a verdict, unless one is already in the works.
create or replace function public.chanzo_weekly(p_step text) returns text
language plpgsql security definer set search_path = public as $$
declare e record; n int := 0;
begin
  if p_step = 'draft' then
    if exists (select 1 from chanzo_episodes where status in ('drafting', 'ready', 'approved', 'voicing', 'voiced')) then return 'an episode is already in the works'; end if;
    begin perform public.chanzo_episode_start('draft', null); return 'drafted';
    exception when others then return 'nothing to draft: ' || sqlerrm; end;
  elsif p_step = 'voice' then
    for e in select id from chanzo_episodes where status = 'approved' loop perform public.chanzo_episode_start('voice', e.id); n := n + 1; end loop;
    return n || ' voicing';
  elsif p_step = 'publish' then
    update chanzo_episodes set status = 'published' where status = 'voiced' and approved_by is not null;
    get diagnostics n = row_count; return n || ' published';
  end if;
  raise exception 'unknown step';
end $$;
revoke all on function public.chanzo_weekly(text) from public, anon, authenticated;

-- Nairobi is UTC+3: Wed 06:00 = Wed 03:00 UTC; Thu 10:00 = 07:00 UTC; Fri 07:00 = 04:00 UTC.
select cron.unschedule(j) from unnest(array['theluthi-chanzo-draft', 'theluthi-chanzo-voice', 'theluthi-chanzo-publish']) j
  where exists (select 1 from cron.job where jobname = j);
select cron.schedule('theluthi-chanzo-draft', '0 3 * * 3', $$select public.chanzo_weekly('draft')$$);
select cron.schedule('theluthi-chanzo-voice', '0 7 * * 4', $$select public.chanzo_weekly('voice')$$);
select cron.schedule('theluthi-chanzo-publish', '0 4 * * 5', $$select public.chanzo_weekly('publish')$$);
