-- Evidence archive: tamper-evident captures of flagged posts, news items and IEBC notices,
-- kept so they can be produced later even if the original is deleted.
--
-- * Append-only: rows can never be updated or deleted (trigger below).
-- * Hash-chained: every row's row_hash covers the previous row's hash, so removing or editing
--   any row breaks the chain from that point on. evidence_verify() re-checks it.
-- * Private: only emails in x_watch_editors can read or add. Nothing here is public.
-- * Captured files live in the private storage bucket "evidence" (no update/delete either).

-- Supabase keeps pgcrypto in the "extensions" schema, so digest() is called by its full name.
create schema if not exists extensions;
create extension if not exists pgcrypto with schema extensions;

create table if not exists evidence_items (
  seq             bigserial primary key,
  kind            text not null check (kind in ('x','radar','gazette','manual')),
  ref             text not null,                 -- X post id, radar id, notice URL hash, or a label
  url             text not null,
  method          text not null,                 -- x-oembed | x-syndication | http-fetch | gazette-pdf | manual
  content_sha256  text not null check (content_sha256 ~ '^[0-9a-f]{64}$'),
  bytes           integer,
  storage_path    text,                          -- object in bucket "evidence"
  meta            jsonb not null default '{}',   -- http status, final URL, author, posted time, counts
  captured_at     timestamptz not null default now(),
  captured_by     text not null default 'system',
  prev_hash       text,
  row_hash        text,
  unique (kind, ref, content_sha256)             -- an edited post is a new capture; the same bytes are not
);
create index if not exists evidence_items_ref on evidence_items (kind, ref);

-- Copies held by outside archives (Wayback Machine). Append-only too.
create table if not exists evidence_mirrors (
  id           bigserial primary key,
  evidence_seq bigint not null references evidence_items (seq),
  service      text not null,                    -- wayback
  mirror_url   text not null,
  added_at     timestamptz not null default now(),
  unique (evidence_seq, service, mirror_url)
);

create or replace function evidence_row_hash(e evidence_items) returns text
language sql immutable as $$
  select encode(extensions.digest(concat_ws('|', coalesce(e.prev_hash, 'genesis'), e.seq::text, e.kind, e.ref, e.url,
    e.method, e.content_sha256, coalesce(e.storage_path, ''),
    to_char(e.captured_at at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'), e.captured_by), 'sha256'::text), 'hex')
$$;

create or replace function evidence_before_insert() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  perform pg_advisory_xact_lock(hashtext('evidence_chain'));
  new.captured_at := now();                       -- server clock, never the client's
  new.captured_by := coalesce(nullif(auth.jwt() ->> 'email', ''), 'system');
  select row_hash into new.prev_hash from evidence_items order by seq desc limit 1;
  new.row_hash := evidence_row_hash(new);
  return new;
end $$;

create or replace function evidence_append_only() returns trigger
language plpgsql as $$
begin
  raise exception 'The evidence archive is append-only: % is not allowed', tg_op;
end $$;

drop trigger if exists evidence_items_chain on evidence_items;
create trigger evidence_items_chain before insert on evidence_items
  for each row execute function evidence_before_insert();
drop trigger if exists evidence_items_lock on evidence_items;
create trigger evidence_items_lock before update or delete on evidence_items
  for each row execute function evidence_append_only();
drop trigger if exists evidence_items_notrunc on evidence_items;
create trigger evidence_items_notrunc before truncate on evidence_items
  for each statement execute function evidence_append_only();
drop trigger if exists evidence_mirrors_lock on evidence_mirrors;
create trigger evidence_mirrors_lock before update or delete on evidence_mirrors
  for each row execute function evidence_append_only();
drop trigger if exists evidence_mirrors_notrunc on evidence_mirrors;
create trigger evidence_mirrors_notrunc before truncate on evidence_mirrors
  for each statement execute function evidence_append_only();

-- Re-check the whole chain. Every row should come back ok = true.
create or replace function evidence_verify()
returns table (seq bigint, ok boolean, reason text)
language plpgsql stable security definer set search_path = public as $$
declare r evidence_items; prev text := null;
begin
  for r in select * from evidence_items order by evidence_items.seq loop
    seq := r.seq;
    if r.prev_hash is distinct from prev then ok := false; reason := 'previous hash does not match';
    elsif r.row_hash is distinct from evidence_row_hash(r) then ok := false; reason := 'row changed after capture';
    else ok := true; reason := null; end if;
    return next;
    prev := r.row_hash;
  end loop;
end $$;

-- The chain's head: published daily to the public repo (data/evidence_head.json) so the
-- archive's state at that date can be proven later. Counts and a hash only, no content.
create or replace view evidence_head as
  select count(*)::bigint as items,
         (select e.seq from evidence_items e order by e.seq desc limit 1) as last_seq,
         (select e.row_hash from evidence_items e order by e.seq desc limit 1) as last_row_hash
  from evidence_items;

alter table evidence_items enable row level security;
alter table evidence_mirrors enable row level security;
revoke update, delete, truncate on evidence_items, evidence_mirrors from anon, authenticated;
revoke all on evidence_head from anon, authenticated;
grant select on evidence_head to service_role;
revoke execute on function evidence_verify() from anon, public;
grant execute on function evidence_verify() to authenticated, service_role;

drop policy if exists "editors read evidence" on evidence_items;
create policy "editors read evidence" on evidence_items for select to authenticated
  using (exists (select 1 from x_watch_editors e where lower(e.email) = lower(auth.jwt() ->> 'email')));
drop policy if exists "editors add evidence" on evidence_items;
create policy "editors add evidence" on evidence_items for insert to authenticated
  with check (exists (select 1 from x_watch_editors e where lower(e.email) = lower(auth.jwt() ->> 'email')));
drop policy if exists "editors read mirrors" on evidence_mirrors;
create policy "editors read mirrors" on evidence_mirrors for select to authenticated
  using (exists (select 1 from x_watch_editors e where lower(e.email) = lower(auth.jwt() ->> 'email')));
drop policy if exists "editors add mirrors" on evidence_mirrors;
create policy "editors add mirrors" on evidence_mirrors for insert to authenticated
  with check (exists (select 1 from x_watch_editors e where lower(e.email) = lower(auth.jwt() ->> 'email')));

-- Private bucket for the captured files. Editors may add and read; nobody may overwrite or delete.
insert into storage.buckets (id, name, public) values ('evidence', 'evidence', false)
  on conflict (id) do update set public = false;
drop policy if exists "editors add evidence files" on storage.objects;
create policy "editors add evidence files" on storage.objects for insert to authenticated
  with check (bucket_id = 'evidence' and exists (select 1 from x_watch_editors e where lower(e.email) = lower(auth.jwt() ->> 'email')));
drop policy if exists "editors read evidence files" on storage.objects;
create policy "editors read evidence files" on storage.objects for select to authenticated
  using (bucket_id = 'evidence' and exists (select 1 from x_watch_editors e where lower(e.email) = lower(auth.jwt() ->> 'email')));
