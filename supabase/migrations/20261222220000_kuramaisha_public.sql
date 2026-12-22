-- KuraMaisha is public (kuramaisha.theluthi.org). Anyone can send a claim to Chanzo? without an account, through the
-- chanzo-submit edge function, which checks a Cloudflare Turnstile token before it writes anything.
-- Public claims have no user; the function stores a daily-rotating hash of the sender's IP address, used only for
-- the limits below and never shown. Signed-in partners keep the 10-a-day limit.

alter table chanzo_submissions alter column user_id drop not null;
alter table chanzo_submissions add column if not exists channel text not null default 'signed_in'
  check (channel in ('signed_in', 'public'));
alter table chanzo_submissions add column if not exists ip_hash text;

-- Only the service role (the edge function) may write public claims; the signed-in rule already requires user_id = auth.uid().
create or replace function public.chanzo_limit() returns trigger
language plpgsql security definer set search_path = public as $$
begin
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

-- A signed-in insert can never claim to be public.
drop policy if exists "send own claims" on chanzo_submissions;
create policy "send own claims" on chanzo_submissions for insert to authenticated
  with check (user_id = auth.uid() and channel = 'signed_in' and ip_hash is null and status = 'new' and transcript is null
              and summary is null and reviewed_by is null and (audio_path is null or audio_path like auth.uid()::text || '/%'));

-- The hash is for limits only: drop it once the day has passed.
create or replace function public.chanzo_forget_ips() returns void
language sql security definer set search_path = public as $$
  update chanzo_submissions set ip_hash = null where ip_hash is not null and created_at < now() - interval '2 days';
$$;
revoke all on function public.chanzo_forget_ips() from public, anon, authenticated;
select cron.unschedule('theluthi-chanzo-forget-ips') where exists (select 1 from cron.job where jobname = 'theluthi-chanzo-forget-ips');
select cron.schedule('theluthi-chanzo-forget-ips', '17 3 * * *', $$select public.chanzo_forget_ips()$$);
