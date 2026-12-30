-- Older evidence files kept only in their locked Backblaze copy, to free Supabase storage (scripts/evidence_move.py).
-- One row per file moved: written before the Supabase copy is removed, after the Backblaze copy matched its fingerprint
-- and its lock (until 31 December 2028) was read back. Append-only, like the archive. The archive's own records are not
-- changed. The certificate signer and the admin app read moved files from Backblaze.

create table if not exists evidence_moved (
  seq          bigint primary key references evidence_items (seq),
  storage_path text not null,
  b2_sha256    text not null,
  retain_until timestamptz not null,
  moved_at     timestamptz not null default now()
);
alter table evidence_moved enable row level security;
drop policy if exists "editors read moves" on evidence_moved;
create policy "editors read moves" on evidence_moved for select to authenticated using (public.is_editor());
revoke insert, update, delete, truncate on evidence_moved from anon, authenticated;

create or replace function public.evidence_moved_lock() returns trigger language plpgsql as $$
begin
  raise exception 'evidence_moved is append-only';
end $$;
drop trigger if exists evidence_moved_lock on evidence_moved;
create trigger evidence_moved_lock before update or delete on evidence_moved for each row execute function public.evidence_moved_lock();
