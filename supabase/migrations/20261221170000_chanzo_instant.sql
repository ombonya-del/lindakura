-- Chanzo? claims are now transcribed the moment they are sent, by the Edge Function chanzo-transcribe.
-- The 20-minute clock stays as a backup: it only starts the workflow for claims still new after 10 minutes.
create or replace function public.chanzo_tick() returns bigint
language plpgsql security definer set search_path = public as $$
begin
  if exists (select 1 from chanzo_submissions where status = 'new' and created_at < now() - interval '10 minutes')
     or exists (select 1 from chanzo_submissions where audio_path is not null and audio_deleted_at is null and created_at < now() - interval '30 days')
     or to_char(now() at time zone 'Africa/Nairobi', 'HH24:MI') between '06:00' and '06:19' then
    return public.dispatch_workflow('chanzo.yml');
  end if;
  return null;
end $$;
revoke all on function public.chanzo_tick() from public, anon, authenticated;
