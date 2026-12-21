-- Chanzo?: AI-drafted fact-checks that an editor checks and edits, and several claims per note.
-- One voice note often raises more than one issue. Each becomes its own claim, with its own verdict and evidence.
-- The AI only proposes: an editor writes or accepts every word and chooses every verdict.

alter table chanzo_submissions add column if not exists claims jsonb not null default '[]';
  -- [{ "on_air": "...", "verdict": "FALSE|MISLEADING|TRUE|UNVERIFIED", "evidence": "...", "evidence_url": "https://..." }]
alter table chanzo_submissions add column if not exists ai_draft jsonb;          -- the AI's last proposal, kept for comparison
alter table chanzo_submissions add column if not exists transcript_clean text check (char_length(transcript_clean) <= 4000);
  -- an editor's cleaned-up transcript; the original is kept untouched

do $$ begin
  alter table chanzo_submissions add constraint chanzo_claims_shape check (jsonb_typeof(claims) = 'array' and jsonb_array_length(claims) <= 8);
exception when duplicate_object then null; end $$;

-- A new episode takes every claim with a verdict: each item in "claims", or the single verdict on older notes.
create or replace function public.chanzo_episode_run(p_action text, p_id uuid default null) returns uuid
language plpgsql security definer set search_path = public as $$
declare e chanzo_episodes; snap jsonb;
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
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
revoke all on function public.chanzo_episode_run(text, uuid) from public, anon;
grant execute on function public.chanzo_episode_run(text, uuid) to authenticated;
