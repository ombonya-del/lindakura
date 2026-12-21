-- Chanzo?: which voice setup an episode is voiced with ('podcast' or 'inuka'; empty = the default in
-- supabase/functions/_shared/chanzo_voice.json). Chosen by an editor after comparing samples in the admin app.
alter table chanzo_episodes add column if not exists voice_setup text check (voice_setup in ('podcast', 'inuka'));
