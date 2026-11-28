# Women on the register: layer design

IEBC has not published the 2025–26 voter registration figures by sex. This layer
tracks the request for that data and fills the gap with labelled estimates until
official figures arrive.

## Sources, strongest first

| Label | Source | Lowest level | Status |
| --- | --- | --- | --- |
| Official | IEBC figures by sex (ATI request CMT/LK/ATI/001) | Polling station | Requested |
| Observed | Observer counts during the 30-day public inspection of the register | Sampled polling stations | Opens with inspection |
| Estimated | Model: 2019 census adults by sex × IEBC totals per ward/station × 2017/2022 constituency pattern | Ward | To build |
| Estimated | National ID issuance by sex (ATI to State Department for Immigration) | County / sub-county | To request |

A stronger source always replaces a weaker one for the same area.

## Rules

- Counts only. Observers never copy or photograph names, ID numbers or any other
  personal data from the register.
- No scraping of IEBC's voter verification service, and no name-based gender
  inference on personal data.
- Every number on the dashboard shows its source label and, for estimates, a range.

## Supabase schema (proposed)

```sql
create table admin_units (
  code text primary key,            -- IEBC code
  name text not null,
  level text not null check (level in ('county','constituency','ward','station')),
  parent_code text references admin_units(code)
);

create table registration_counts (
  id bigint generated always as identity primary key,
  unit_code text not null references admin_units(code),
  cohort text not null check (cohort in ('new_2025_26','whole_register')),
  source text not null check (source in ('official','observed','estimated')),
  women int, men int, unrecorded int,
  share_women numeric(5,2),          -- best estimate, %
  share_low numeric(5,2), share_high numeric(5,2),
  method text, as_of date not null,
  created_at timestamptz default now()
);

create table observer_tallies (
  id bigint generated always as identity primary key,
  station_code text not null references admin_units(code),
  observer_id uuid not null,         -- auth user, never shown publicly
  women int not null check (women >= 0),
  men int not null check (men >= 0),
  unclear int not null default 0 check (unclear >= 0),
  counted_on date not null,
  verified boolean default false
);

create table ati_requests (
  ref text primary key,              -- e.g. CMT/LK/ATI/001
  recipient text not null,
  subject text not null,
  delivered_on date,
  due_on date generated always as (delivered_on + 21) stored,
  escalated_on date,                 -- review application to CAJ
  outcome text check (outcome in ('released','part_released','refused')),
  outcome_url text
);
```

Public reads go through views that expose only aggregated rows: never
`observer_id`, and never single-station tallies until they have been verified.
