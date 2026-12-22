-- Fix: public visitors could not play Chanzo? audio. The storage rule checked chanzo_episodes, which anon cannot read
-- (row-level security), so every file looked missing. Check the public view instead: it lists published episodes only.
drop policy if exists "chanzo published media for all" on storage.objects;
create policy "chanzo published media for all" on storage.objects for select to anon
  using (bucket_id = 'chanzo-episodes' and exists (
    select 1 from public.chanzo_public_episodes p where p.id::text = (storage.foldername(name))[1]));
