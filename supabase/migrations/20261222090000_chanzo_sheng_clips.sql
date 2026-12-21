-- Chanzo?: Sheng clips. Full episodes stay in English and Kiswahili; each claim also gets a 60-90 second Sheng clip
-- for WhatsApp and TikTok. The Sheng clip scripts are drafted with the episode and must be approved like the others.
alter table chanzo_episodes add column if not exists script_sheng text;   -- one ## CLAIM section per claim

-- Same guard as before, now also watching the Sheng script: editing it after approval sends the episode back.
create or replace function public.chanzo_episode_guard() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if auth.uid() is null then return new; end if;   -- the workflow (service role)
  if (new.script_en is distinct from old.script_en or new.script_sw is distinct from old.script_sw or new.script_sheng is distinct from old.script_sheng)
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
