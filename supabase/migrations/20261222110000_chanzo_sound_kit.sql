-- Chanzo?: the sound kit (signature tune, bumpers, claim reveal, a sound for each verdict).
-- The chanzo-sounds.yml workflow makes takes with ElevenLabs Music and Sound Effects (prompts in data/chanzo/sound_kit.json)
-- and stores them in the private chanzo-episodes bucket under _kit/. Editors listen in the admin app and choose one take
-- per sound; voicing mixes the chosen takes into every episode and clip. With nothing chosen, episodes use the plain buzzer.
create table if not exists chanzo_sounds (
  id uuid primary key default gen_random_uuid(),
  name text not null,              -- theme_intro, theme_outro, reveal, verdict_false, verdict_misleading, verdict_true, verdict_unverified
  take int not null,
  path text not null unique,       -- chanzo-episodes bucket: _kit/<name>-<take>.mp3
  prompt text,
  seconds numeric,
  chosen boolean not null default false,
  chosen_by text,
  created_at timestamptz not null default now()
);
create unique index if not exists chanzo_sounds_one_chosen on chanzo_sounds (name) where chosen;
alter table chanzo_sounds enable row level security;
drop policy if exists "editors see sounds" on chanzo_sounds;
create policy "editors see sounds" on chanzo_sounds for select to authenticated using (public.is_editor());

-- Choose a take: it becomes the one in use for that sound.
create or replace function public.chanzo_sound_choose(p_id uuid) returns void
language plpgsql security definer set search_path = public as $$
declare n text;
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
  select name into n from chanzo_sounds where id = p_id;
  if n is null then raise exception 'That take no longer exists.'; end if;
  update chanzo_sounds set chosen = false, chosen_by = null where name = n and chosen;
  update chanzo_sounds set chosen = true, chosen_by = auth.jwt() ->> 'email' where id = p_id;
  insert into admin_log (who, action, target, detail) values (auth.jwt() ->> 'email', 'chanzo sound chosen', n, jsonb_build_object('id', p_id));
end $$;
revoke all on function public.chanzo_sound_choose(uuid) from public, anon;
grant execute on function public.chanzo_sound_choose(uuid) to authenticated;

-- Make new takes (all sounds, or the ones named). Uses ElevenLabs credits.
create or replace function public.chanzo_sounds_make(p_names text default '') returns void
language plpgsql security definer set search_path = public as $$
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
  if public.dispatch_workflow('chanzo-sounds.yml', jsonb_build_object('names', coalesce(p_names, ''))) is null then
    raise exception 'Couldn''t start it: the GitHub token is missing in Supabase.';
  end if;
  insert into admin_log (who, action, target, detail) values (auth.jwt() ->> 'email', 'chanzo sounds requested', coalesce(nullif(p_names, ''), 'all'), null);
end $$;
revoke all on function public.chanzo_sounds_make(text) from public, anon;
grant execute on function public.chanzo_sounds_make(text) to authenticated;
