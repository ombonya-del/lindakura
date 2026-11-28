-- LindaKura Results watch: polling-station results from several sources, with integrity checks.
-- Results forms are public records, so rows are publicly readable. Only the ingest job
-- (service role) writes. Nothing here identifies a voter.

create table if not exists results_station (
  id            bigint generated always as identity primary key,
  election      text not null default '2027-presidential',
  station_code  text not null check (station_code ~ '^[0-9]{15}$'),
  centre_code   text generated always as (left(station_code, 13)) stored,
  county_code   text generated always as (left(station_code, 3)) stored,
  const_code    text generated always as (substring(station_code from 4 for 3)) stored,
  ward_code     text generated always as (substring(station_code from 7 for 4)) stored,
  source        text not null check (source in ('iebc_stream','iebc_portal','peoples_iebc','citizen_photo','observer')),
  registered    int  check (registered >= 0),
  rejected      int  check (rejected >= 0),
  total_cast    int  check (total_cast >= 0),
  votes         jsonb not null default '{}'::jsonb,   -- {"A": 123, "B": 98, ...}
  image_url     text,
  received_at   timestamptz,
  ingested_at   timestamptz not null default now(),
  raw           jsonb,
  unique (election, station_code, source)
);
create index if not exists results_station_county on results_station (election, county_code);
create index if not exists results_station_centre on results_station (election, centre_code);

-- Per-row checks
create or replace view results_checks as
select r.*,
  (select coalesce(sum(value::int), 0) from jsonb_each_text(r.votes)) as votes_sum,
  (r.total_cast is not null and r.registered is not null and r.total_cast > r.registered) as over_registered,
  (r.total_cast is not null and
     (select coalesce(sum(value::int), 0) from jsonb_each_text(r.votes)) + coalesce(r.rejected, 0) <> r.total_cast) as sum_mismatch,
  (r.source in ('iebc_stream','iebc_portal') and r.image_url is null) as missing_image
from results_station r;

-- Where an independent source disagrees with IEBC's stream for the same station and candidate
create or replace view results_source_mismatch as
select a.election, a.station_code, b.source as other_source, k.key as candidate,
       (a.votes->>k.key)::int as iebc_votes, (b.votes->>k.key)::int as other_votes
from results_station a
join results_station b on b.election = a.election and b.station_code = a.station_code
  and a.source = 'iebc_stream' and b.source <> 'iebc_stream'
cross join lateral jsonb_object_keys(a.votes) as k(key)
where (b.votes ? k.key) and (a.votes->>k.key)::int <> (b.votes->>k.key)::int;

-- One-row JSON summary the dashboard reads (written by scripts/ingest_results.py)
create table if not exists results_summary (
  election   text primary key,
  summary    jsonb not null,
  updated_at timestamptz not null default now()
);

alter table results_station enable row level security;
alter table results_summary enable row level security;
drop policy if exists "public read results" on results_station;
create policy "public read results" on results_station for select using (true);
drop policy if exists "public read summary" on results_summary;
create policy "public read summary" on results_summary for select using (true);
-- No insert/update policies: only the service role (which bypasses RLS) can write.
