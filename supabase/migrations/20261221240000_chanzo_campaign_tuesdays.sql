-- Chanzo? during the campaign: a second release every Tuesday, from 29 May to 7 August 2027 (IEBC's campaign period).
-- Same cycle as Friday's, two days earlier (Nairobi time): Sunday 06:00 draft, Monday 10:00 voice what was approved,
-- Tuesday 07:00 publish what was voiced. Outside the campaign these jobs do nothing. Editors still approve every script.
create or replace function public.chanzo_campaign(p_step text) returns text
language plpgsql security definer set search_path = public as $$
declare today date := (now() at time zone 'Africa/Nairobi')::date;
begin
  if today < date '2027-05-29' or today > date '2027-08-07' then return 'outside the campaign period'; end if;
  return public.chanzo_weekly(p_step);
end $$;
revoke all on function public.chanzo_campaign(text) from public, anon, authenticated;

-- Nairobi is UTC+3: Sun 06:00 = Sun 03:00 UTC; Mon 10:00 = 07:00 UTC; Tue 07:00 = 04:00 UTC.
select cron.unschedule(j) from unnest(array['theluthi-chanzo-tue-draft', 'theluthi-chanzo-tue-voice', 'theluthi-chanzo-tue-publish']) j
  where exists (select 1 from cron.job where jobname = j);
select cron.schedule('theluthi-chanzo-tue-draft', '0 3 * * 0', $$select public.chanzo_campaign('draft')$$);
select cron.schedule('theluthi-chanzo-tue-voice', '0 7 * * 1', $$select public.chanzo_campaign('voice')$$);
select cron.schedule('theluthi-chanzo-tue-publish', '0 4 * * 2', $$select public.chanzo_campaign('publish')$$);
