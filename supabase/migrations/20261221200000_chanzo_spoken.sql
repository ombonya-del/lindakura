-- Chanzo?: the language a person says they will speak in (optional). Transcription forces a language
-- only for English or Kiswahili; Sheng, mixed speech and "not said" are left to the model to work out.
alter table chanzo_submissions add column if not exists spoken text check (spoken in ('en', 'sw', 'sheng'));
