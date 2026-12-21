-- Chanzo? in election week (Sunday 8 to Saturday 14 August 2027; polling day is Tuesday 10 August):
-- a short bulletin (about 3 minutes) every day, on a same-day cycle, Nairobi time:
--   05:00 draft from claims shortlisted with a verdict;  editors approve the script;
--   08:00 voice what was approved;  09:00 publish what was voiced.
-- The Friday episode pauses that week (its Wednesday draft and Friday release fall inside it) and resumes on 20 August.
-- One timetable decides which release is active on a given day, so nothing doubles up:
--   friday:  all year except election week
--   tuesday: the campaign, 29 May to 7 August 2027
--   daily:   election week, 8 to 14 August 2027
alter table chanzo_episodes add column if not exists kind text not null default 'episode' check (kind in ('episode', 'bulletin'));

create or replace function public.chanzo_episode_kind() returns trigger language plpgsql as $$
begin
  if current_setting('chanzo.kind', true) = 'bulletin' then new.kind := 'bulletin'; end if;
  return new;
end $$;
drop trigger if exists chanzo_episode_kind on chanzo_episodes;
create trigger chanzo_episode_kind before insert on chanzo_episodes for each row execute function public.chanzo_episode_kind();

-- (chanzo.today can be set in a test session to try any date; nothing in the app sets it.)
create or replace function public.chanzo_scheduled(p_slot text, p_step text) returns text
language plpgsql security definer set search_path = public as $$
declare today date := coalesce(nullif(current_setting('chanzo.today', true), '')::date, (now() at time zone 'Africa/Nairobi')::date); e uuid;
  election_week boolean := today between date '2027-08-08' and date '2027-08-14';
begin
  if p_slot = 'friday' and election_week then return 'paused for election week'; end if;
  if p_slot = 'tuesday' and not (today between date '2027-05-29' and date '2027-08-07') then return 'outside the campaign period'; end if;
  if p_slot = 'daily' and not election_week then return 'outside election week'; end if;
  if p_slot = 'daily' and p_step = 'draft' then
    -- One bulletin a day. An unfinished one from an earlier day doesn't block today's.
    if exists (select 1 from chanzo_episodes where kind = 'bulletin' and (created_at at time zone 'Africa/Nairobi')::date = today) then
      return 'today''s bulletin already exists';
    end if;
    perform set_config('chanzo.kind', 'bulletin', true);   -- read by the insert trigger below, before drafting starts
    begin e := public.chanzo_episode_start('draft', null);
    exception when others then perform set_config('chanzo.kind', '', true); return 'nothing to draft: ' || sqlerrm; end;
    perform set_config('chanzo.kind', '', true);
    return 'bulletin drafting';
  end if;
  return public.chanzo_weekly(p_step);
end $$;
revoke all on function public.chanzo_scheduled(text, text) from public, anon, authenticated;

-- The Tuesday function from the previous migration now goes through the same timetable.
create or replace function public.chanzo_campaign(p_step text) returns text
language sql security definer set search_path = public as $$ select public.chanzo_scheduled('tuesday', p_step) $$;
revoke all on function public.chanzo_campaign(text) from public, anon, authenticated;

select cron.unschedule(j) from unnest(array['theluthi-chanzo-draft', 'theluthi-chanzo-voice', 'theluthi-chanzo-publish',
  'theluthi-chanzo-tue-draft', 'theluthi-chanzo-tue-voice', 'theluthi-chanzo-tue-publish',
  'theluthi-chanzo-day-draft', 'theluthi-chanzo-day-voice', 'theluthi-chanzo-day-publish']) j
  where exists (select 1 from cron.job where jobname = j);
-- Friday: Wed 06:00, Thu 10:00, Fri 07:00 Nairobi (UTC+3)
select cron.schedule('theluthi-chanzo-draft', '0 3 * * 3', $$select public.chanzo_scheduled('friday', 'draft')$$);
select cron.schedule('theluthi-chanzo-voice', '0 7 * * 4', $$select public.chanzo_scheduled('friday', 'voice')$$);
select cron.schedule('theluthi-chanzo-publish', '0 4 * * 5', $$select public.chanzo_scheduled('friday', 'publish')$$);
-- Tuesday (campaign): Sun 06:00, Mon 10:00, Tue 07:00
select cron.schedule('theluthi-chanzo-tue-draft', '0 3 * * 0', $$select public.chanzo_scheduled('tuesday', 'draft')$$);
select cron.schedule('theluthi-chanzo-tue-voice', '0 7 * * 1', $$select public.chanzo_scheduled('tuesday', 'voice')$$);
select cron.schedule('theluthi-chanzo-tue-publish', '0 4 * * 2', $$select public.chanzo_scheduled('tuesday', 'publish')$$);
-- Daily (election week): 05:00, 08:00, 09:00
select cron.schedule('theluthi-chanzo-day-draft', '0 2 * * *', $$select public.chanzo_scheduled('daily', 'draft')$$);
select cron.schedule('theluthi-chanzo-day-voice', '0 5 * * *', $$select public.chanzo_scheduled('daily', 'voice')$$);
select cron.schedule('theluthi-chanzo-day-publish', '0 6 * * *', $$select public.chanzo_scheduled('daily', 'publish')$$);

-- A leftover election-week bulletin must not block the Friday episode, so only full episodes count as "in the works".
create or replace function public.chanzo_weekly(p_step text) returns text
language plpgsql security definer set search_path = public as $$
declare e record; n int := 0;
begin
  if p_step = 'draft' then
    if exists (select 1 from chanzo_episodes where kind = 'episode' and status in ('drafting', 'ready', 'approved', 'voicing', 'voiced')) then return 'an episode is already in the works'; end if;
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
