-- Editors add a claim they've heard (Chanzo → To read → "Add a claim"), with a link if there is one. It joins To read
-- as "Added by an editor" and Claude starts researching it straight away.

alter table chanzo_submissions drop constraint if exists chanzo_submissions_channel_check;
alter table chanzo_submissions add constraint chanzo_submissions_channel_check
  check (channel in ('signed_in', 'public', 'radar', 'factcheck', 'editor'));

create or replace function public.chanzo_limit() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if new.channel in ('radar', 'factcheck', 'editor') then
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

create or replace function public.chanzo_add_claim(p_text text, p_url text default null, p_note text default null) returns uuid
language plpgsql security definer set search_path = public as $$
declare sid uuid; t text := trim(coalesce(p_text, '')); u text := nullif(trim(coalesce(p_url, '')), '');
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
  if char_length(t) < 15 then raise exception 'Write the claim in a full sentence.'; end if;
  if char_length(t) > 600 then raise exception 'Keep the claim under 600 characters.'; end if;
  if u is not null and u !~ '^https://' then raise exception 'The link must start with https://'; end if;
  insert into chanzo_submissions (kind, lang, channel, consent, status, text, summary, source_name, source_url, source_id,
                                  research_status, research_note, reviewed_by)
  values ('text', 'en', 'editor', true, 'transcribed', t, left(t, 300), 'Added by ' || coalesce(auth.jwt() ->> 'email', 'an editor'),
          u, 'editor:' || gen_random_uuid()::text, 'queued', nullif(left(trim(coalesce(p_note, '')), 1000), ''), auth.jwt() ->> 'email')
  returning id into sid;
  perform public.dispatch_workflow('chanzo-research.yml', jsonb_build_object('id', sid::text));
  return sid;
end $$;
revoke all on function public.chanzo_add_claim(text, text, text) from public, anon;
grant execute on function public.chanzo_add_claim(text, text, text) to authenticated;
