-- Claude researches Chanzo? claims (scripts/chanzo_research.py): every claim waiting in To read gets a complete,
-- sourced fact-check with a proposed verdict, stored in chanzo_submissions.research. An editor approves it (or edits it,
-- or asks Claude to dig further) in the admin app; nothing reaches an episode before that.
--  - theluthi-chanzo-research: hourly 07:15-22:15 Nairobi, starts chanzo-research.yml only when a claim is waiting.
--  - public.chanzo_research(id, note): "Ask Claude to dig further" from the admin app.

alter table chanzo_submissions add column if not exists research jsonb;
alter table chanzo_submissions add column if not exists research_status text
  check (research_status in ('queued', 'researching', 'done', 'failed'));
alter table chanzo_submissions add column if not exists research_note text check (char_length(research_note) <= 1000);

create or replace function public.chanzo_research_tick() returns bigint
language plpgsql security definer set search_path = public as $$
begin
  if exists (select 1 from chanzo_submissions where status = 'transcribed' and channel <> 'factcheck'
               and (research_status is null or research_status = 'queued')) then
    return public.dispatch_workflow('chanzo-research.yml');
  end if;
  return null;
end $$;
revoke all on function public.chanzo_research_tick() from public, anon, authenticated;

create or replace function public.chanzo_research(p_id uuid, p_note text default null) returns void
language plpgsql security definer set search_path = public as $$
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
  update chanzo_submissions set research_status = 'queued', research_note = nullif(left(trim(coalesce(p_note, '')), 1000), '')
    where id = p_id and status in ('transcribed', 'shortlisted');
  if not found then raise exception 'That claim isn''t waiting to be checked.'; end if;
  if public.dispatch_workflow('chanzo-research.yml', jsonb_build_object('id', p_id::text)) is null then
    raise exception 'Couldn''t start it: the GitHub token is missing in Supabase.';
  end if;
end $$;
revoke all on function public.chanzo_research(uuid, text) from public, anon;
grant execute on function public.chanzo_research(uuid, text) to authenticated;

select cron.unschedule('theluthi-chanzo-research') where exists (select 1 from cron.job where jobname = 'theluthi-chanzo-research');
select cron.schedule('theluthi-chanzo-research', '15 4-19 * * *', $$select public.chanzo_research_tick()$$);

insert into job_health (job, label, what, fix, workflow, inputs, max_age, alert_on_fail, sort) values
  ('chanzo-research', 'Chanzo? research (Claude)', 'Claude researches each claim in To read and proposes a verdict with sources, for an editor to approve',
   'Select Run now. If it fails again, check the ANTHROPIC_API_KEY secret in GitHub and the Anthropic account''s credit, then ask Claude to read the run log.',
   'chanzo-research.yml', '{}', '7 days', true, 78)
on conflict (job) do update set label = excluded.label, what = excluded.what, fix = excluded.fix, workflow = excluded.workflow,
  inputs = excluded.inputs, max_age = excluded.max_age, alert_on_fail = excluded.alert_on_fail, sort = excluded.sort;

-- The draft also takes each claim's full fact-check: Claude's sources (publisher, title, date) and what couldn't be
-- confirmed, so the script names who found what and stays honest about the gaps. Otherwise as before.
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
                                  'evidence', evidence, 'evidence_url', evidence_url,
                                  'sources', case when research_status = 'done' then research -> 'sources' end,
                                  'unconfirmed', case when research_status = 'done' then nullif(research ->> 'unconfirmed', '') end,
                                  'source_name', case when channel = 'factcheck' then source_name end), created_at, 0
          from chanzo_submissions
          where status = 'shortlisted' and verdict is not null and jsonb_array_length(claims) = 0) q;
      if jsonb_array_length(snap) = 0 then raise exception 'Give at least one shortlisted claim a verdict first.'; end if;
      insert into chanzo_episodes (claims, status) values (snap, 'drafting') returning * into e;
    else
      update chanzo_episodes set status = 'drafting', error = null where id = p_id and status in ('ready', 'failed', 'approved', 'voiced') returning * into e;
      if not found then raise exception 'That episode can''t be redrafted now.'; end if;
    end if;
  elsif p_action in ('voice', 'revoice') then
    update chanzo_episodes set status = 'voicing', error = null where id = p_id and status in ('approved', 'voiced') returning * into e;
    if not found then raise exception 'Approve the script before voicing it.'; end if;
  elsif p_action = 'videos' then
    -- Clip videos only: re-mixes from the kept lines (no new voice credits) and leaves the status as it is.
    select * into e from chanzo_episodes where id = p_id and status in ('voiced', 'published');
    if not found then raise exception 'Voice the episode first.'; end if;
    update chanzo_episodes set error = null where id = p_id;
  else
    raise exception 'unknown action';
  end if;
  if public.dispatch_workflow('chanzo-episode.yml', jsonb_build_object('action', p_action, 'id', e.id::text)) is null then
    raise exception 'Couldn''t start it: the GitHub token is missing in Supabase.';
  end if;
  return e.id;
end $$;
revoke all on function public.chanzo_episode_start(text, uuid) from public, anon, authenticated;
