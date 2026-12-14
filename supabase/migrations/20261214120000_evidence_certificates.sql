-- Electronically signed Evidence Act s.106B certificates for archive items. Safe to run more than once.
--
-- How it works (docs/evidence.md, "Signed certificates"):
--   1. The certificates workflow (scripts/sign_certificates.py) puts archive items without a signed
--      certificate into a batch, re-runs the chain check, re-hashes every file and stores the result.
--   2. The signer reviews that result in the admin app and selects Sign: one approval per batch.
--   3. The workflow builds one PDF certificate per item that passed, signs it with the signer's
--      certificate (PAdES, with a trusted timestamp) and records it here. Certificates are dated the
--      day they are signed, never backdated.
--
-- Who may sign is set by the database owner only, in the SQL editor:
--   insert into signer_profiles (email, can_sign) values ('you@example.org', true)
--     on conflict (email) do update set can_sign = true;
-- The signer then fills in their name, position and address in the admin app.

-- ---------- signer ----------
create table if not exists signer_profiles (
  email      text primary key,
  full_name  text not null default '',
  position   text not null default '',
  address    text not null default '',
  can_sign   boolean not null default false,   -- only the database owner changes this
  updated_at timestamptz not null default now()
);
alter table signer_profiles enable row level security;
revoke insert, update, delete, truncate on signer_profiles from anon, authenticated;
drop policy if exists "editors read signers" on signer_profiles;
create policy "editors read signers" on signer_profiles for select to authenticated using (public.is_editor());

-- An editor saves their own name, position and address (never can_sign).
create or replace function public.cert_save_profile(p_name text, p_position text, p_address text) returns void
language plpgsql security definer set search_path = public as $$
declare me text := lower(auth.jwt() ->> 'email');
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
  if length(trim(coalesce(p_name, ''))) < 3 or length(trim(coalesce(p_position, ''))) < 2 or length(trim(coalesce(p_address, ''))) < 5 then
    raise exception 'Fill in your full name, position and address.';
  end if;
  insert into signer_profiles (email, full_name, position, address, updated_at)
    values (me, trim(p_name), trim(p_position), trim(p_address), now())
  on conflict (email) do update set full_name = excluded.full_name, position = excluded.position,
    address = excluded.address, updated_at = now();
  insert into admin_log (who, action, target) values (me, 'signer details saved', me);
end $$;
revoke all on function public.cert_save_profile(text, text, text) from public, anon;
grant execute on function public.cert_save_profile(text, text, text) to authenticated;

-- ---------- batches ----------
create table if not exists cert_batches (
  id           bigint generated always as identity primary key,
  created_at   timestamptz not null default now(),
  requested_by text not null default 'system',
  status       text not null default 'requested'
               check (status in ('requested', 'checking', 'ready', 'approved', 'signing', 'signed', 'failed', 'cancelled')),
  test         boolean not null default false,  -- prepared for a test signing certificate
  checked_at   timestamptz,                     -- when the chain check and re-hashing ran
  report       jsonb,                           -- {chain_ok, items: [{seq, ok, reason}], ok, bad}
  approved_by  text,
  approved_at  timestamptz,
  signed_at    timestamptz,
  signed_count int,
  detail       text
);
alter table cert_batches enable row level security;
revoke insert, update, delete, truncate on cert_batches from anon, authenticated;
drop policy if exists "editors read batches" on cert_batches;
create policy "editors read batches" on cert_batches for select to authenticated using (public.is_editor());
-- At most one batch in progress at a time.
create unique index if not exists cert_batches_one_open on cert_batches ((true))
  where status in ('requested', 'checking', 'ready', 'approved', 'signing');

-- ---------- signed certificates (append-only) ----------
create table if not exists evidence_certificates (
  id              bigint generated always as identity primary key,
  evidence_seq    bigint not null references evidence_items (seq),
  batch_id        bigint not null references cert_batches (id),
  signer_email    text not null,
  signer_name     text not null,
  signer_position text not null,
  checked_at      timestamptz not null,         -- the integrity check the signer approved
  signed_at       timestamptz not null default now(),
  pdf_path        text not null,                -- object in bucket "evidence"
  pdf_sha256      text not null check (pdf_sha256 ~ '^[0-9a-f]{64}$'),
  cert_subject    text not null,                -- the signing certificate: subject, issuer, fingerprint
  cert_issuer     text not null,
  cert_sha256     text not null,
  timestamped     boolean not null,
  test            boolean not null              -- signed with a test certificate: not for use as evidence
);
create index if not exists evidence_certificates_seq on evidence_certificates (evidence_seq);
alter table evidence_certificates enable row level security;
revoke insert, update, delete, truncate on evidence_certificates from anon, authenticated;
drop policy if exists "editors read certificates" on evidence_certificates;
create policy "editors read certificates" on evidence_certificates for select to authenticated using (public.is_editor());
drop trigger if exists evidence_certificates_lock on evidence_certificates;
create trigger evidence_certificates_lock before update or delete on evidence_certificates
  for each row execute function evidence_append_only();
drop trigger if exists evidence_certificates_notrunc on evidence_certificates;
create trigger evidence_certificates_notrunc before truncate on evidence_certificates
  for each statement execute function evidence_append_only();

-- ---------- export log (append-only): who sent which item to whom, and why ----------
create table if not exists evidence_exports (
  id             bigint generated always as identity primary key,
  at             timestamptz not null default now(),
  evidence_seq   bigint not null references evidence_items (seq),
  certificate_id bigint references evidence_certificates (id),
  recipient      text not null check (length(trim(recipient)) >= 2),
  purpose        text not null check (length(trim(purpose)) >= 3),
  sent_by        text not null default 'system'
);
create index if not exists evidence_exports_seq on evidence_exports (evidence_seq);
create or replace function public.evidence_export_stamp() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  new.at := now();                                  -- server clock
  new.sent_by := coalesce(nullif(auth.jwt() ->> 'email', ''), 'system');
  return new;
end $$;
revoke all on function public.evidence_export_stamp() from public, anon, authenticated;
drop trigger if exists evidence_exports_stamp on evidence_exports;
create trigger evidence_exports_stamp before insert on evidence_exports for each row execute function public.evidence_export_stamp();
drop trigger if exists evidence_exports_lock on evidence_exports;
create trigger evidence_exports_lock before update or delete on evidence_exports
  for each row execute function evidence_append_only();
drop trigger if exists evidence_exports_notrunc on evidence_exports;
create trigger evidence_exports_notrunc before truncate on evidence_exports
  for each statement execute function evidence_append_only();
alter table evidence_exports enable row level security;
revoke update, delete, truncate on evidence_exports from anon, authenticated;
drop policy if exists "editors read exports" on evidence_exports;
create policy "editors read exports" on evidence_exports for select to authenticated using (public.is_editor());
drop policy if exists "editors log exports" on evidence_exports;
create policy "editors log exports" on evidence_exports for insert to authenticated with check (public.is_editor());

-- ---------- what the admin app shows ----------
create or replace function public.cert_status() returns jsonb
language plpgsql stable security definer set search_path = public as $$
declare me text := lower(auth.jwt() ->> 'email'); p signer_profiles; b cert_batches;
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
  select * into p from signer_profiles where email = me;
  select * into b from cert_batches order by id desc limit 1;
  return jsonb_build_object(
    'can_sign', coalesce(p.can_sign, false),
    'profile', case when p.email is null then null else jsonb_build_object('full_name', p.full_name, 'position', p.position, 'address', p.address) end,
    'batch', case when b.id is null then null else jsonb_build_object('id', b.id, 'status', b.status, 'test', b.test, 'checked_at', b.checked_at,
      'report', b.report, 'approved_by', b.approved_by, 'signed_at', b.signed_at, 'signed_count', b.signed_count, 'detail', b.detail, 'created_at', b.created_at) end,
    'unsigned', (select count(*) from evidence_items e where not exists (select 1 from evidence_certificates c where c.evidence_seq = e.seq)),
    'test_only', (select count(*) from evidence_items e where exists (select 1 from evidence_certificates c where c.evidence_seq = e.seq)
                   and not exists (select 1 from evidence_certificates c where c.evidence_seq = e.seq and not c.test)),
    'signed', (select count(distinct evidence_seq) from evidence_certificates where not test));
end $$;
revoke all on function public.cert_status() from public, anon;
grant execute on function public.cert_status() to authenticated;

-- Ask for a check now (the workflow also makes one by itself each day).
create or replace function public.cert_request_batch() returns bigint
language plpgsql security definer set search_path = public as $$
declare me text := lower(auth.jwt() ->> 'email'); n bigint;
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
  if exists (select 1 from cert_batches where status in ('requested', 'checking', 'ready', 'approved', 'signing')) then
    raise exception 'A batch is already in progress.';
  end if;
  insert into cert_batches (requested_by) values (me) returning id into n;
  perform public.dispatch_workflow('evidence-certificates.yml');
  return n;
end $$;
revoke all on function public.cert_request_batch() from public, anon;
grant execute on function public.cert_request_batch() to authenticated;

-- The signer's one approval for a checked batch. Only the signer, only with complete details,
-- only while the check is less than 24 hours old.
create or replace function public.cert_approve_batch(p_id bigint) returns void
language plpgsql security definer set search_path = public as $$
declare me text := lower(auth.jwt() ->> 'email'); p signer_profiles; b cert_batches;
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
  select * into p from signer_profiles where email = me;
  if not coalesce(p.can_sign, false) then raise exception 'Only the person named as signer can sign.'; end if;
  if length(p.full_name) < 3 or length(p.position) < 2 or length(p.address) < 5 then raise exception 'Fill in your name, position and address first.'; end if;
  select * into b from cert_batches where id = p_id for update;
  if b.status is distinct from 'ready' then raise exception 'This batch is not ready to sign.'; end if;
  if b.checked_at < now() - interval '24 hours' then raise exception 'The check is more than a day old. Select Check again.'; end if;
  if coalesce((b.report ->> 'ok')::int, 0) = 0 then raise exception 'No item in this batch passed the check.'; end if;
  if not coalesce((b.report ->> 'chain_ok')::boolean, false) then raise exception 'The chain check found a problem. Don''t sign.'; end if;
  update cert_batches set status = 'approved', approved_by = me, approved_at = now() where id = p_id;
  insert into admin_log (who, action, target, detail) values (me, 'certificates approved', 'batch ' || p_id,
    jsonb_build_object('items', b.report ->> 'ok', 'checked_at', b.checked_at));
  perform public.dispatch_workflow('evidence-certificates.yml');
end $$;
revoke all on function public.cert_approve_batch(bigint) from public, anon;
grant execute on function public.cert_approve_batch(bigint) to authenticated;

create or replace function public.cert_cancel_batch(p_id bigint) returns void
language plpgsql security definer set search_path = public as $$
declare me text := lower(auth.jwt() ->> 'email');
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
  update cert_batches set status = 'cancelled', detail = 'Cancelled by ' || me where id = p_id and status in ('requested', 'ready', 'failed');
  if not found then raise exception 'This batch can''t be cancelled now.'; end if;
  insert into admin_log (who, action, target) values (me, 'certificates cancelled', 'batch ' || p_id);
end $$;
revoke all on function public.cert_cancel_batch(bigint) from public, anon;
grant execute on function public.cert_cancel_batch(bigint) to authenticated;

-- ---------- health and clock ----------
insert into job_health (job, label, what, fix, workflow, inputs, max_age, alert_on_fail, sort) values
  ('certificates', 'Evidence certificates', 'Checks new archive items every morning and signs their certificates once you approve',
   'Select Run now. If it fails again, ask Claude to read the run log. Don''t sign anything until it works.', 'evidence-certificates.yml', '{}', '30 hours', true, 55)
on conflict (job) do update set label = excluded.label, what = excluded.what, fix = excluded.fix, workflow = excluded.workflow,
  inputs = excluded.inputs, max_age = excluded.max_age, alert_on_fail = excluded.alert_on_fail, sort = excluded.sort;

do $$ begin perform cron.unschedule(jobid) from cron.job where jobname = 'theluthi-certificates'; end $$;
select cron.schedule('theluthi-certificates', '29 4 * * *', $$select public.dispatch_workflow('evidence-certificates.yml')$$);  -- 07:29 Nairobi
