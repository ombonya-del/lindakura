-- Chanzo? desk: public shows, podcasts and videos found by the content watcher (chanzo-desk.yml, daily), scored for
-- relevance and balance by AI, and offered to editors as debate points. An editor puts items "on the desk"; the next
-- episode discusses the top one fairly (no verdict), and KuraMaisha shows what's on the desk. Links only: nothing is
-- re-uploaded. Sources are in data/chanzo/desk_sources.json.
create table if not exists chanzo_desk (
  id text primary key,                 -- hash of the url
  url text not null unique,
  source text not null,
  title text not null,
  published_on date,
  description text,                    -- the publisher's own short description, for editors
  score int,                           -- 0-10, AI relevance to the show
  one_sided boolean not null default false,  -- AI flag: presents one side or one candidate
  question_en text, question_sw text,  -- the debate question, our words
  why_en text, why_sw text,            -- why it matters for the show, our words
  status text not null default 'suggested' check (status in ('suggested', 'picked', 'dismissed', 'used', 'skipped')),
  picked_by text, picked_at timestamptz,
  created_at timestamptz not null default now()
);
create index if not exists chanzo_desk_status_idx on chanzo_desk (status, score desc, published_on desc);
alter table chanzo_desk enable row level security;
drop policy if exists "editors run the desk" on chanzo_desk;
create policy "editors run the desk" on chanzo_desk for all to authenticated using (public.is_editor()) with check (public.is_editor());
drop policy if exists "everyone sees the desk" on chanzo_desk;
create policy "everyone sees the desk" on chanzo_desk for select to authenticated using (status = 'picked');

create or replace function public.chanzo_desk_log() returns trigger language plpgsql security definer set search_path = public as $$
begin
  if new.status is distinct from old.status and auth.uid() is not null then
    if new.status = 'picked' then new.picked_by := auth.jwt() ->> 'email'; new.picked_at := now(); end if;
    insert into admin_log (who, action, target, detail) values (auth.jwt() ->> 'email', 'desk ' || new.status, new.id, jsonb_build_object('url', new.url));
  end if;
  return new;
end $$;
drop trigger if exists chanzo_desk_log on chanzo_desk;
create trigger chanzo_desk_log before update on chanzo_desk for each row execute function public.chanzo_desk_log();

-- When an episode is published, the desk items it discussed are marked used (they leave the desk).
create or replace function public.chanzo_desk_used() returns trigger language plpgsql security definer set search_path = public as $$
begin
  if new.status = 'published' and old.status is distinct from 'published' then
    update chanzo_desk set status = 'used' where id in (select d ->> 'id' from jsonb_array_elements(coalesce(new.debate, '[]')) d);
  end if;
  return new;
end $$;
drop trigger if exists chanzo_desk_used on chanzo_episodes;
create trigger chanzo_desk_used after update on chanzo_episodes for each row execute function public.chanzo_desk_used();

select cron.unschedule('theluthi-chanzo-desk') where exists (select 1 from cron.job where jobname = 'theluthi-chanzo-desk');
select cron.schedule('theluthi-chanzo-desk', '41 3 * * *', $$select public.dispatch_workflow('chanzo-desk.yml', '{}'::jsonb)$$);   -- 06:41 Nairobi

insert into job_health (job, label, what, fix, workflow, inputs, max_age, alert_on_fail, sort) values
  ('chanzo-desk', 'Chanzo? content watcher', 'Finds new public shows, podcasts and videos about the election for the Chanzo? desk', 'Select Run now. If it fails again, ask Claude to read the run log.', 'chanzo-desk.yml', '{}', '30 hours', true, 76)
on conflict (job) do update set label = excluded.label, what = excluded.what, fix = excluded.fix, workflow = excluded.workflow,
  inputs = excluded.inputs, max_age = excluded.max_age, alert_on_fail = excluded.alert_on_fail, sort = excluded.sort;

-- The item added by hand before the watcher existed (data/chanzo/episodes.json) goes on the desk, so KuraMaisha and the
-- next episode both read from this table.
insert into chanzo_desk (id, url, source, title, published_on, score, question_en, question_sw, why_en, why_sw, status, picked_by, picked_at)
values ('6f1768e133f06590ee336f8c', 'https://www.youtube.com/watch?v=qlJpdEjbklQ', 'Under The Acacia', 'Under The Acacia, season 2, episode 4: Youth, Politics and the Future', '2026-12-20', 9, 'From qualifying to voting: what gets young people to the ballot?', 'Kutoka kustahili hadi kupiga kura: nini huwafikisha vijana kwenye debe?', 'IEBC''s December register: women are 47.4% of registered voters aged 18 to 35, against 50.6% of eligible young adults.', 'Daftari la IEBC la Desemba: wanawake ni asilimia 47.4 ya wapiga kura waliosajiliwa wenye umri wa miaka 18 hadi 35, ikilinganishwa na asilimia 50.6 ya vijana wanaostahili.', 'picked', 'editors', now())
on conflict (id) do nothing;
