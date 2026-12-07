-- Lets the admin app read evidence files from Backblaze B2. Gives a signed-in editor a link to one
-- file that works for 10 minutes. Safe to run more than once.
--
-- Needs four secrets, added by hand in the SQL editor (never in this repo). Use a Read Only key:
--   select vault.create_secret('<keyID>', 'b2_read_key_id');
--   select vault.create_secret('<applicationKey>', 'b2_read_app_key');
--   select vault.create_secret('<bucket name>', 'b2_bucket');
--   select vault.create_secret('<endpoint, like s3.eu-central-003.backblazeb2.com>', 'b2_endpoint');
-- Until they exist the app keeps using the Supabase copies.

create extension if not exists pgcrypto with schema extensions;

-- AWS Signature V4 for a GET link, which B2's S3 service accepts.
create or replace function public.b2_presign(p_path text, p_key_id text, p_secret text, p_bucket text, p_host text, p_at timestamptz, p_seconds int)
returns text language plpgsql immutable set search_path = '' as $$
declare
  d text := to_char(p_at at time zone 'UTC', 'YYYYMMDD');
  ts text := to_char(p_at at time zone 'UTC', 'YYYYMMDD"T"HH24MISS"Z"');
  region text := split_part(p_host, '.', 2);
  scope text := d || '/' || region || '/s3/aws4_request';
  uri text := '/' || p_bucket || '/' || p_path;
  q text; canon text; k bytea;
begin
  if p_path !~ '^[A-Za-z0-9_./-]+$' or p_path ~ '\.\.' then raise exception 'unexpected file name'; end if;
  q := 'X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential=' || p_key_id || '%2F' || replace(scope, '/', '%2F')
    || '&X-Amz-Date=' || ts || '&X-Amz-Expires=' || p_seconds || '&X-Amz-SignedHeaders=host';
  canon := concat_ws(E'\n', 'GET', uri, q, 'host:' || p_host, '', 'host', 'UNSIGNED-PAYLOAD');
  k := extensions.hmac(convert_to(d, 'UTF8'), convert_to('AWS4' || p_secret, 'UTF8'), 'sha256');
  k := extensions.hmac(convert_to(region, 'UTF8'), k, 'sha256');
  k := extensions.hmac(convert_to('s3', 'UTF8'), k, 'sha256');
  k := extensions.hmac(convert_to('aws4_request', 'UTF8'), k, 'sha256');
  return 'https://' || p_host || uri || '?' || q || '&X-Amz-Signature=' || encode(extensions.hmac(convert_to(
    concat_ws(E'\n', 'AWS4-HMAC-SHA256', ts, scope, encode(extensions.digest(convert_to(canon, 'UTF8'), 'sha256'), 'hex')), 'UTF8'), k, 'sha256'), 'hex');
end $$;
revoke all on function public.b2_presign(text, text, text, text, text, timestamptz, int) from public, anon, authenticated;

create or replace function public.admin_evidence_url(p_seq bigint) returns text
language plpgsql security definer set search_path = public as $$
declare s jsonb; path text;
begin
  if not public.is_editor() then raise exception 'editors only'; end if;
  select storage_path into path from evidence_items where seq = p_seq;
  select jsonb_object_agg(name, trim(decrypted_secret)) into s from vault.decrypted_secrets where name in ('b2_read_key_id', 'b2_read_app_key', 'b2_bucket', 'b2_endpoint');
  if path is null or s is null or not s ?& array['b2_read_key_id', 'b2_read_app_key', 'b2_bucket', 'b2_endpoint'] then return null; end if;
  return public.b2_presign(path, s ->> 'b2_read_key_id', s ->> 'b2_read_app_key', s ->> 'b2_bucket',
    regexp_replace(s ->> 'b2_endpoint', '^https://|/+$', '', 'g'), now(), 600);
end $$;
revoke all on function public.admin_evidence_url(bigint) from public, anon;
grant execute on function public.admin_evidence_url(bigint) to authenticated;
