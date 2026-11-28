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

## The county model (live in the prototype)

`scripts/model_women_share.py` produces `data/women_share_estimates.json`.

Inputs:
- KNBS 2019 census, population by single year of age, sex and county (Vol. III Table 2.3, via the rKenyaCensus package).
- IEBC registered voters per constituency for 2022 (`data/iebc_2022_registered_voters_per_constituency.csv`, 22,102,532 in total).
- IEBC's national 2022 figure: 49.12% of registered voters are women.
- IEBC's 2017–22 youth enrolment change: female −7.75%, male −2.89%.

Steps:
1. Eligible adults in 2022 per county = census residents aged 15+ in 2019, by sex.
2. Women's registration rate = θ × men's rate, with θ falling where county coverage (registered ÷ eligible) is low:
   θ = θ₀ × (coverage ÷ national coverage)^β. θ₀ is calibrated so the national total is 49.12% women. Central β = 0.3.
3. The 2022 register share of women follows from θ and each county's registered total.
4. New registrants (2025–26) come from the pool of people aged 11–14 in 2019 (now of voting age) plus adults still unregistered in 2022. They are weighted by θ × 0.95, the ratio implied by the faster fall in female youth enrolment.
5. Ranges cover β ∈ {0, 0.3, 0.6} and youth factor ∈ {0.90, 0.95, 1.00}, plus 0.5 points either side.

Constituencies: each constituency is paired with the census sub-county of the same name. A pairing is kept only if its registration coverage is within 0.6–1.5× the county's; otherwise the name matches but the area probably doesn't. Each county's unpaired constituencies are pooled with its leftover sub-counties and share one estimate, marked "Grouped" (130 of 290 constituencies at present). Constituency estimates are then scaled so they add up to the county estimate. Ranges for grouped constituencies are widened by a further 1 point. To give every constituency its own figure, map census sub-locations to IEBC wards.

Wards and polling stations: `scripts/build_ward_station_data.py` writes `data/wards_2022.json` (1,450 wards, 2022 and 2017 voters) and `data/polling_stations_2022.csv` (45,931 stations). Both come from public compilations of IEBC schedules in github.com/pitsolu/iebc-data: the Kura254 ward register, which matches IEBC's constituency totals exactly, and CitizenGuide.KE's polling-station list, which covers 99.6% of voters (13 constituencies differ slightly; Eldas is missing about 6,000). No source gives adults by sex per ward, so wards and stations take their constituency's share. Their value is the voter counts, which turn that share into an expected range of women per station. Observer tallies are checked against that range and flagged as below, within or above it. The station sampler picks stations with probability proportional to their size.

## Polling stations 2027 (projection)

`scripts/project_polling_stations.py` writes `data/polling_projection_2027.json`.

- IEBC splits each registration centre into streams of at most 700 voters after the register closes. Applied to the 2022 centres, ceil(voters ÷ 700) reproduces all 45,931 stations in the data, matching all 27,188 centres.
- New voters per ward follow the ward's 2017–22 growth, with a 2% floor for wards that shrank. Within a ward they are spread across centres in proportion to 2022 size.
- Scenarios: 2,612,725 new voters (registered September 2025 to April 2026) or 6.3 million (IEBC's target); cap of 700 (Section 38A, current law) or 1,000 (the Elections (Amendment) Bill, 2024).
- Check: with 6.3 million new voters and the 700 cap, the projection gives 54,468 stations, against IEBC's own projection of 55,393. The gap is mostly new centres, which the method cannot predict.
- Limits: past growth may not repeat (fast-growing areas in 2017–22, such as Banissa, drive large projections). Deletions of dead voters and transfers are ignored.

What it changes:
- **Observer tallies are taken per registration centre, across all streams.** IEBC streams voters alphabetically by first name, and first names often signal sex, so a single stream is not representative.
- Expected women at a centre now uses the projected 2027 register: 2022 voters at the constituency register share, plus projected new voters at the new-registrant share.
- Station (stream) codes from 2022 will not hold the same voters in 2027. Evidence is filed by centre code.

Limits: no published 2017 or 2022 register figures by sex exist below national level, so θ's link to coverage is an assumption, not a fitted result. People who migrated between 2019 and 2022, or who registered somewhere other than where they live, add error. The first official or observed figures should be used to check and recalibrate β.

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
