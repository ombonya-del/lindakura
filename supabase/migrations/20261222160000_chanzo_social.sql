-- Chanzo? on social media: clip videos, a release pack on publish, and a log of where each video was posted.
--  - Voicing renders a 9:16 video per clip (chanzo-episodes bucket, <episode>/video-<n>-<lang>.mp4) with post texts.
--  - Publishing an episode starts chanzo-social.yml, which packs the videos and texts into a public GitHub release
--    (chanzo-episode-<number>). The posting run picks the release up and posts to YouTube, Instagram, TikTok and X.
--  - chanzo_social_posts records each posted link (editors, the admin app, or the posting run's report).

update storage.buckets set allowed_mime_types = array['audio/mpeg', 'image/png', 'video/mp4', 'application/json']
where id = 'chanzo-episodes';

create table if not exists chanzo_social_posts (
  id bigint generated always as identity primary key,
  episode uuid not null references chanzo_episodes(id) on delete cascade,
  item text not null,                                   -- clip-1-en, clip-2-sheng, episode-en ...
  platform text not null check (platform in ('youtube', 'instagram', 'tiktok', 'x', 'facebook', 'whatsapp')),
  url text check (url is null or url ~ '^https://'),
  posted_at timestamptz not null default now(),
  posted_by text default auth.jwt() ->> 'email',
  unique (episode, item, platform)
);
alter table chanzo_social_posts enable row level security;
drop policy if exists "editors manage social posts" on chanzo_social_posts;
create policy "editors manage social posts" on chanzo_social_posts for all to authenticated
  using (public.is_editor()) with check (public.is_editor());

create or replace function public.chanzo_social_release() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if new.status = 'published' and old.status is distinct from 'published' then
    perform public.dispatch_workflow('chanzo-social.yml', jsonb_build_object('id', new.id::text));
  end if;
  return new;
exception when others then
  return new;   -- a failed dispatch must never block publishing; editors can run the workflow by hand
end $$;
revoke all on function public.chanzo_social_release() from public, anon, authenticated;
drop trigger if exists chanzo_social_release on chanzo_episodes;
create trigger chanzo_social_release after update on chanzo_episodes for each row execute function public.chanzo_social_release();
