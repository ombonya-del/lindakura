-- Radar: election news headlines for the live ticker (filled by scripts/radar_scan.py).
create table if not exists radar_items (
  id            text primary key,          -- hash of the normalised headline
  url           text not null,
  title         text not null,
  source        text,
  category      text not null,             -- registration, id, stations, results, disinfo, violence, gender, nominations, iebc, politics
  lang          text not null default 'en',
  published_at  timestamptz not null,
  scanned_at    timestamptz not null default now()
);
create index if not exists radar_items_published on radar_items (published_at desc);

alter table radar_items enable row level security;
drop policy if exists "public read radar" on radar_items;
create policy "public read radar" on radar_items for select using (true);
