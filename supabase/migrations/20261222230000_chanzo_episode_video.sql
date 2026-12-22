-- Chanzo?: the whole episode as a 16:9 video (English and Kiswahili), made at voicing, for the apps' "Watch" and YouTube.
alter table chanzo_episodes add column if not exists video_en text, add column if not exists video_sw text;

create or replace view public.chanzo_public_episodes as
  select id, number, kind, title_en, title_sw, published_at, duration_en, duration_sw, audio_en, audio_sw,
         (select coalesce(jsonb_agg(jsonb_build_object('claim', c ->> 'claim', 'claim_sw', c ->> 'claim_sw', 'verdict', c ->> 'verdict',
                    'evidence', c ->> 'evidence', 'evidence_sw', c ->> 'evidence_sw', 'evidence_url', c ->> 'evidence_url') order by o), '[]'::jsonb)
            from jsonb_array_elements(coalesce(e.claims, '[]'::jsonb)) with ordinality x(c, o)) as claims,
         (select coalesce(jsonb_agg(jsonb_build_object('n', c -> 'n', 'lang', c ->> 'lang', 'path', c ->> 'path', 'seconds', c -> 'seconds',
                    'video', c ->> 'video') order by o), '[]'::jsonb)
            from jsonb_array_elements(coalesce(e.clips, '[]'::jsonb)) with ordinality x(c, o)) as clips,
         video_en, video_sw
  from chanzo_episodes e
  where status = 'published';

grant select on public.chanzo_public_episodes to anon, authenticated;
