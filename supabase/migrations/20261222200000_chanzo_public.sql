-- Chanzo? app (chanzo.theluthi.org): open to everyone, no sign-in, read-only.
-- The public sees published episodes and the picked desk items through two views that carry only public columns
-- (no scripts, no editor names, no errors), and can play the audio and videos of published episodes.
-- Kept lines (_lines/), the sound kit and listeners' voice notes stay private.

create or replace view public.chanzo_public_episodes as
  select id, number, kind, title_en, title_sw, published_at, duration_en, duration_sw, audio_en, audio_sw,
         (select coalesce(jsonb_agg(jsonb_build_object('claim', c ->> 'claim', 'claim_sw', c ->> 'claim_sw', 'verdict', c ->> 'verdict',
                    'evidence', c ->> 'evidence', 'evidence_sw', c ->> 'evidence_sw', 'evidence_url', c ->> 'evidence_url') order by o), '[]'::jsonb)
            from jsonb_array_elements(coalesce(e.claims, '[]'::jsonb)) with ordinality x(c, o)) as claims,
         (select coalesce(jsonb_agg(jsonb_build_object('n', c -> 'n', 'lang', c ->> 'lang', 'path', c ->> 'path', 'seconds', c -> 'seconds',
                    'video', c ->> 'video') order by o), '[]'::jsonb)
            from jsonb_array_elements(coalesce(e.clips, '[]'::jsonb)) with ordinality x(c, o)) as clips
  from chanzo_episodes e
  where status = 'published';

create or replace view public.chanzo_public_desk as
  select id, url, source, title, question_en, question_sw, why_en, why_sw, published_on, picked_at
  from chanzo_desk
  where status = 'picked';

revoke all on public.chanzo_public_episodes, public.chanzo_public_desk from public;
grant select on public.chanzo_public_episodes, public.chanzo_public_desk to anon, authenticated;

-- Audio and videos of published episodes, for anyone. Paths are <episode id>/<file>.
drop policy if exists "chanzo published media for all" on storage.objects;
create policy "chanzo published media for all" on storage.objects for select to anon
  using (bucket_id = 'chanzo-episodes' and exists (
    select 1 from chanzo_episodes e where e.id::text = (storage.foldername(name))[1] and e.status = 'published'));
