-- Chanzo? clips to X and Instagram through their APIs (scripts/chanzo_post.py), so a sleeping Mac no longer delays them.
--  - theluthi-chanzo-post starts chanzo-post.yml at 08:47 and 17:47 Nairobi time, before the morning Chrome run,
--    which still posts YouTube and TikTok and skips anything already on the accounts.
--  - Sign-ins live in x_api_tokens (service key only): 'chanzo' (X, @Chanzo_KE) and 'chanzo_instagram'.
--  - A Health line, with Run now; a failed post emails the editors.

do $$
begin
  perform cron.unschedule(jobid) from cron.job where jobname = 'theluthi-chanzo-post';
end $$;
select cron.schedule('theluthi-chanzo-post', '47 5,14 * * *', $$select public.dispatch_workflow('chanzo-post.yml')$$);

insert into job_health (job, label, what, fix, workflow, inputs, max_age, alert_on_fail, sort) values
  ('chanzo_post', 'Chanzo? on X and Instagram', 'Posts new Chanzo? clips to X and Instagram twice a day, from Supabase',
   'Select Run now. If it says a sign-in is missing or refused, see docs/chanzo-social.md: run "X sign-in" with account chanzo for X, or add a new Instagram token. A 402 from X means the X credits have run out.',
   'chanzo-post.yml', '{}', '26 hours', true, 75)
on conflict (job) do update set label = excluded.label, what = excluded.what, fix = excluded.fix, workflow = excluded.workflow,
  inputs = excluded.inputs, max_age = excluded.max_age, alert_on_fail = excluded.alert_on_fail, sort = excluded.sort;
