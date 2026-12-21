-- Chanzo? episodes: verdicts on shortlisted claims, then a drafted script, approved by an editor,
-- voiced by the AI cast (Chanzo, the host; Miss FactCheka, the fact-checker), then published in KuraMaisha.
--
-- Drafting and voicing run in GitHub (chanzo-episode.yml), started from the admin app through
-- public.chanzo_episode_run(). Only editors can see drafts; signed-in people see published episodes.

-- ---------- verdicts on claims ----------
alter table chanzo_submissions add column if not exists on_air text check (char_length(on_air) <= 300);  -- the claim as it will be read
alter table chanzo_submissions add column if not exists verdict text check (verdict in ('FALSE', 'MISLEADING', 'TRUE', 'UNVERIFIED'));
alter table chanzo_submissions add column if not exists evidence text check (char_length(evidence) <= 1000);  -- what shows it, in plain words
alter table chanzo_submissions add column if not exists evidence_url text check (evidence_url ~ '^https://');

-- ---------- episodes ----------
create table if not exists chanzo_episodes (
  id uuid primary key default gen_random_uuid(),
  number int generated always as identity,
  created_at timestamptz not null default now(),
  created_by text default auth.jwt() ->> 'email',
  status text not null default 'drafting' check (status in ('drafting', 'ready', 'approved', 'voicing', 'voiced', 'published', 'failed')),
  title_en text, title_sw text,
  claims jsonb not null default '[]',        -- snapshot: [{id, claim, verdict, evidence, evidence_url}]
  debate jsonb not null default '[]',        -- desk items used as debate points
  script_en text, script_sw text,            -- editable; see docs/chanzo.md for the format
  audio_en text, audio_sw text,              -- chanzo-episodes bucket: <episode id>/<file>
  duration_en numeric, duration_sw numeric,
  clips jsonb not null default '[]',         -- [{claim_id, lang, path, seconds}]
  approved_by text, approved_at timestamptz,
  published_at timestamptz,
  error text
);
alter table chanzo_episodes enable row level security;
drop policy if exists "editors manage episodes" on chanzo_episodes;
create policy "editors manage episodes" on chanzo_episodes for all to authenticated
  using (public.is_editor()) with check (public.is_editor());
drop policy if exists "everyone sees published episodes" on chanzo_episodes;
create policy "everyone sees published episodes" on chanzo_episodes for select to authenticated
  using (status = 'published');

-- Approving and publishing are recorded; a script edit after approval sends it back for approval.
create or replace function public.chanzo_episode_guard() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if auth.uid() is null then return new; end if;   -- the workflow (service role)
  if (new.script_en is distinct from old.script_en or new.script_sw is distinct from old.script_sw)
     and old.status in ('approved', 'voiced', 'published') then
    new.status := 'ready'; new.approved_by := null; new.approved_at := null;
  end if;
  if new.status = 'approved' and old.status is distinct from 'approved' then
    if old.status not in ('ready', 'voiced') then raise exception 'Only a ready script can be approved.'; end if;
    new.approved_by := auth.jwt() ->> 'email'; new.approved_at := now();
  end if;
  if new.status = 'published' and old.status is distinct from 'published' then
    if old.status <> 'voiced' then raise exception 'Voice the episode before publishing it.'; end if;
    new.published_at := now();
    update chanzo_submissions set status = 'used', episode = 'Episode ' || new.number
      where id in (select (c ->> 'id')::uuid from jsonb_array_elements(new.claims) c);
  end if;
  if new.status is distinct from old.status then
    insert into admin_log (who, action, target, detail)
    values (auth.jwt() ->> 'email', 'episode ' || new.status, new.id::text, jsonb_build_object('number', new.number));
  end if;
  return new;
end $$;
revoke all on function public.chanzo_episode_guard() from public, anon, authenticated;
drop trigger if exists chanzo_episode_guard on chanzo_episodes;
create trigger chanzo_episode_guard before update on chanzo_episodes for each row execute function public.chanzo_episode_guard();

-- ---------- starting the workflow from the admin app ----------
-- p_action 'draft' with p_id null: a new episode from every shortlisted claim that has a verdict.
-- p_action 'draft' with an id: redraft that episode.  p_action 'voice': voice an approved episode.
create or replace function public.chanzo_episode_run(p_action text, p_id uuid default null) returns uuid
language plpgsql security definer set search_path = public as $$
declare e chanzo_episodes; snap jsonb;
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
  if p_action = 'draft' then
    if p_id is null then
      select coalesce(jsonb_agg(jsonb_build_object('id', id, 'claim', coalesce(on_air, summary, text), 'verdict', verdict,
                                                   'evidence', evidence, 'evidence_url', evidence_url) order by created_at), '[]')
        into snap from chanzo_submissions where status = 'shortlisted' and verdict is not null;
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
revoke all on function public.chanzo_episode_run(text, uuid) from public, anon;
grant execute on function public.chanzo_episode_run(text, uuid) to authenticated;

-- ---------- audio ----------
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('chanzo-episodes', 'chanzo-episodes', false, 52428800, array['audio/mpeg', 'image/png'])
on conflict (id) do update set public = false, file_size_limit = excluded.file_size_limit, allowed_mime_types = excluded.allowed_mime_types;

drop policy if exists "chanzo episodes listen" on storage.objects;
create policy "chanzo episodes listen" on storage.objects for select to authenticated
  using (bucket_id = 'chanzo-episodes' and (public.is_editor() or exists (
    select 1 from chanzo_episodes e where e.id::text = (storage.foldername(name))[1] and e.status = 'published')));
