-- Redraft takes the latest claims: a claim shortlisted or corrected after the first draft goes into the redraft, as
-- long as the episode hasn't been voiced. Otherwise as before.
create or replace function public.chanzo_episode_start(p_action text, p_id uuid default null) returns uuid
language plpgsql security definer set search_path = public as $$
declare e chanzo_episodes; snap jsonb;
begin
  if p_action = 'draft' then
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
    if p_id is null then
      if jsonb_array_length(snap) = 0 then raise exception 'Give at least one shortlisted claim a verdict first.'; end if;
      insert into chanzo_episodes (claims, status) values (snap, 'drafting') returning * into e;
    else
      -- A redraft before voicing takes the claims as they stand now: claims shortlisted or corrected since the first
      -- draft are included. A voiced episode keeps its claims, so its clips still match.
      update chanzo_episodes set status = 'drafting', error = null,
             claims = case when status in ('ready', 'failed', 'approved') and jsonb_array_length(snap) > 0 then snap else claims end
        where id = p_id and status in ('ready', 'failed', 'approved', 'voiced') returning * into e;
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
