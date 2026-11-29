-- A reliable clock for the GitHub workflows.
--
-- GitHub's own schedules have been skipping most runs on this repository (the 15-minute radar
-- ran twice in a day). Supabase's pg_cron is dependable, so it starts the workflows instead,
-- through GitHub's API. The GitHub schedules stay as a backup; overlapping runs simply queue.
--
-- Needs one secret in Supabase Vault, added by hand in the SQL editor (never in this repo):
--   select vault.create_secret('<fine-grained GitHub token with Actions: read and write>', 'github_actions_token');
-- Until it exists, the jobs do nothing.

create extension if not exists pg_cron;
create extension if not exists pg_net with schema extensions;

create or replace function public.dispatch_workflow(workflow text, inputs jsonb default '{}'::jsonb)
returns bigint
language plpgsql security definer set search_path = public, extensions as $$
declare
  tok text;
begin
  select decrypted_secret into tok from vault.decrypted_secrets where name = 'github_actions_token' limit 1;
  if tok is null or tok = '' then
    return null;
  end if;
  return net.http_post(
    url := 'https://api.github.com/repos/ombonya-del/lindakura/actions/workflows/' || workflow || '/dispatches',
    body := jsonb_build_object('ref', 'main', 'inputs', inputs),
    headers := jsonb_build_object(
      'Authorization', 'Bearer ' || tok,
      'Accept', 'application/vnd.github+json',
      'X-GitHub-Api-Version', '2022-11-28',
      'User-Agent', 'theluthi-clock'),
    timeout_milliseconds := 10000);
end $$;
revoke all on function public.dispatch_workflow(text, jsonb) from public, anon, authenticated;

-- (Re)create the jobs. Times are UTC; Nairobi is UTC+3.
do $$
declare j text;
begin
  foreach j in array array['theluthi-radar', 'theluthi-evidence', 'theluthi-evidence-anchor', 'theluthi-gazette'] loop
    perform cron.unschedule(jobid) from cron.job where jobname = j;
  end loop;
end $$;

select cron.schedule('theluthi-radar',           '*/15 * * * *', $$select public.dispatch_workflow('radar-scan.yml')$$);
select cron.schedule('theluthi-evidence',        '11,41 * * * *', $$select public.dispatch_workflow('evidence-archive.yml')$$);
select cron.schedule('theluthi-evidence-anchor', '53 3 * * *',   $$select public.dispatch_workflow('evidence-archive.yml', '{"anchor":"true"}')$$);
select cron.schedule('theluthi-gazette',         '17 4 * * *',   $$select public.dispatch_workflow('gazette-watch.yml')$$);
