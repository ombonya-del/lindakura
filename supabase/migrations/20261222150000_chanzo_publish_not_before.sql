-- An episode can carry a release date: the scheduled Friday (or Tuesday) run won't publish it before that day, even
-- if it was approved and voiced early. Lets editors voice a special ahead of time and still release it on its day.
-- Publishing by hand in the admin app is not affected.
alter table chanzo_episodes add column if not exists publish_not_before date;

create or replace function public.chanzo_weekly(p_step text) returns text
language plpgsql security definer set search_path = public as $$
declare e record; n int := 0;
  today date := coalesce(nullif(current_setting('chanzo.today', true), '')::date, (now() at time zone 'Africa/Nairobi')::date);
begin
  if p_step = 'draft' then
    if exists (select 1 from chanzo_episodes where kind = 'episode' and status in ('drafting', 'ready', 'approved', 'voicing', 'voiced')) then return 'an episode is already in the works'; end if;
    begin perform public.chanzo_episode_start('draft', null); return 'drafted';
    exception when others then return 'nothing to draft: ' || sqlerrm; end;
  elsif p_step = 'voice' then
    for e in select id from chanzo_episodes where status = 'approved' loop perform public.chanzo_episode_start('voice', e.id); n := n + 1; end loop;
    return n || ' voicing';
  elsif p_step = 'publish' then
    update chanzo_episodes set status = 'published' where status = 'voiced' and approved_by is not null
      and (publish_not_before is null or publish_not_before <= today);
    get diagnostics n = row_count; return n || ' published';
  end if;
  raise exception 'unknown step';
end $$;
revoke all on function public.chanzo_weekly(text) from public, anon, authenticated;
