-- Daily refresh of the media-reported incidents history (news-history.yml), 08:07 Nairobi.
select cron.unschedule(jobid) from cron.job where jobname = 'theluthi-news';
select cron.schedule('theluthi-news', '7 5 * * *', $$select public.dispatch_workflow('news-history.yml')$$);
