-- Only risky posts need a person. Every post goes straight to the dashboards; one is queued for
-- review when it was added automatically, its label is Threat, Ethnic incitement or Unverified
-- allegation, and it has 1,000 views or more. The queue never holds more than 9: when a tenth
-- arrives, the one that has waited longest leaves the queue and stays live, unreviewed.
-- Editors get one email when a post has waited 30 minutes. Safe to run more than once.

alter table x_watch_items add column if not exists needs_review boolean not null default false;
alter table x_watch_items add column if not exists review_since timestamptz;
alter table x_watch_items add column if not exists review_emailed_at timestamptz;

create or replace function public.x_needs_review(p_source text, p_label text, p_views integer) returns boolean
language sql immutable as $$
  select p_source = 'auto' and p_label in ('Threat', 'Ethnic incitement', 'Unverified allegation') and coalesce(p_views, 0) >= 1000
$$;

-- Log only what a person can change, not the queue's own bookkeeping.
create or replace function public.log_x_watch_change() returns trigger
language plpgsql security definer set search_path = public as $$
declare b jsonb := jsonb_build_object('section', old.section, 'label', old.label, 'summary', old.summary, 'reviewed', old.reviewed, 'hidden', old.hidden);
        a jsonb := jsonb_build_object('section', new.section, 'label', new.label, 'summary', new.summary, 'reviewed', new.reviewed, 'hidden', new.hidden);
begin
  if a is distinct from b then
    insert into admin_log (who, action, target, detail) values (auth.jwt() ->> 'email', 'post changed', new.id, jsonb_build_object('before', b, 'after', a));
  end if;
  return new;
end $$;

create or replace function public.x_watch_set_review() returns trigger
language plpgsql set search_path = public as $$
begin
  new.needs_review := public.x_needs_review(new.source, new.label, new.views) and not new.reviewed and not new.hidden;
  new.review_since := case when new.needs_review then now() end;
  new.review_emailed_at := null;
  return new;
end $$;
drop trigger if exists x_watch_review on x_watch_items;
create trigger x_watch_review before insert on x_watch_items for each row execute function public.x_watch_set_review();

create or replace function public.x_watch_cap() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  update x_watch_items set needs_review = false where id in (
    select id from x_watch_items where needs_review and not reviewed and not hidden
    order by review_since desc, views desc nulls last offset 9);
  return null;
end $$;
revoke all on function public.x_watch_cap() from public, anon, authenticated;
drop trigger if exists x_watch_cap on x_watch_items;
create trigger x_watch_cap after insert on x_watch_items for each statement execute function public.x_watch_cap();

-- Posts already stored: queue the ones that meet the bar, once.
update x_watch_items set needs_review = true, review_since = now() where id in (
  select id from x_watch_items where public.x_needs_review(source, label, views) and not reviewed and not hidden and review_since is null
  order by views desc limit greatest(0, 9 - (select count(*) from x_watch_items where needs_review and not reviewed and not hidden)));

create or replace function public.send_review_alert() returns void
language plpgsql security definer set search_path = public as $$
declare s health_state; r record; n int := 0; body text := ''; ids text[] := '{}';
begin
  select * into s from health_state;
  perform public.check_mail_result();
  -- The last email was refused just now: put its posts back in line.
  if s.mail_request is not null and s.mail_ok is null and exists (select 1 from health_state where mail_ok = false) then
    update x_watch_items set review_emailed_at = null where review_emailed_at >= s.mail_at - interval '1 minute' and review_since > now() - interval '1 day';
  end if;
  for r in select id, label, summary from x_watch_items where needs_review and not reviewed and not hidden
           and review_emailed_at is null and review_since <= now() - interval '30 minutes' order by review_since, views desc loop
    n := n + 1; ids := ids || r.id; body := body || r.label || ': ' || r.summary || E'\n\n';
  end loop;
  if n > 0 and public.send_admin_email(n || case when n = 1 then ' post needs' else ' posts need' end || ' your review · the·lu·thi',
      body || E'These are live on the dashboards. Approve, edit or hide them here:\nhttps://admin.theluthi.org/#review') then
    update x_watch_items set review_emailed_at = now() where id = any (ids);
  end if;
end $$;
revoke all on function public.send_review_alert() from public, anon, authenticated;

do $$ begin perform cron.unschedule(jobid) from cron.job where jobname = 'theluthi-review'; end $$;
select cron.schedule('theluthi-review', '2-59/5 * * * *', $$select public.send_review_alert()$$);
