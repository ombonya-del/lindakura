-- Fix: editor checks inside row-level-security policies could not see the editors list.
-- x_watch_editors has RLS on and no policies (so its emails stay private), which meant the
-- "exists (select ... from x_watch_editors ...)" in each policy always came back false for a
-- signed-in editor: the evidence archive looked empty and editor writes were refused.
-- The policies now call public.is_editor(), which runs with the owner's rights.

drop policy if exists "editors read evidence" on evidence_items;
create policy "editors read evidence" on evidence_items for select to authenticated using (public.is_editor());
drop policy if exists "editors add evidence" on evidence_items;
create policy "editors add evidence" on evidence_items for insert to authenticated with check (public.is_editor());
drop policy if exists "editors read mirrors" on evidence_mirrors;
create policy "editors read mirrors" on evidence_mirrors for select to authenticated using (public.is_editor());
drop policy if exists "editors add mirrors" on evidence_mirrors;
create policy "editors add mirrors" on evidence_mirrors for insert to authenticated with check (public.is_editor());

drop policy if exists "editors add evidence files" on storage.objects;
create policy "editors add evidence files" on storage.objects for insert to authenticated
  with check (bucket_id = 'evidence' and public.is_editor());
drop policy if exists "editors read evidence files" on storage.objects;
create policy "editors read evidence files" on storage.objects for select to authenticated
  using (bucket_id = 'evidence' and public.is_editor());

drop policy if exists "editors add x watch" on x_watch_items;
create policy "editors add x watch" on x_watch_items for insert to authenticated with check (public.is_editor());
drop policy if exists "editors change x watch" on x_watch_items;
create policy "editors change x watch" on x_watch_items for update to authenticated using (public.is_editor());
