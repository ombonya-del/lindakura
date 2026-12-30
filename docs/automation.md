# Automation runbook: gazette watch and results watch

The gazette watch, radar scanner and ElectionWatch run publish on their own. The results watch still needs a person to check each form image before anything is said publicly.

## 1. Gazette watch (daily)

| | |
| --- | --- |
| Workflow | `.github/workflows/gazette-watch.yml`, daily at 07:17 Nairobi time, or on demand |
| Script | `scripts/watch_gazette.py` (parser: `scripts/gazette_parse.py`) |
| Sources | `scripts/watch/sources.json`: IEBC pages and Kenya Law's gazette listing. Edit if they move. |
| Output | A commit to `main` ("Gazette watch: new IEBC notices") touching only `data/`, with the run summary in `data/watch/last_run.md`. Vercel deploys it. |

What a run does:
1. Collects PDF links on the source pages that it hasn't seen before (`data/watch/seen.json`).
2. Downloads each one (up to 25 a run, 250 MB each) and labels it: polling stations, registration centres, register, tallying centres, results, or other.
3. Parses polling-station schedules (the 2022 gazette layout) into `data/polling_stations_2027.csv`, merged by station code.
4. Writes `data/gazetted_2027_summary.json`. The Polling stations 2027 tab shows gazetted counts next to the projection once this file exists.

Checking a run (after it is live):
- Open each polling-station notice listed in `data/watch/last_run.md` and compare five or six rows with the PDF. To undo a bad run: `git revert <commit>` and push.
- If a notice parsed to 0 stations but is a polling-station schedule, IEBC changed the layout: update `LINE` / `_from_table_row` in `scripts/gazette_parse.py` and run the watch again.
- "Sources that could not be read" usually means a page moved. Update `sources.json`.

Test locally on a PDF: `python3 scripts/watch_gazette.py path/to/notice.pdf`

## 2. Results watch (election night)

| | |
| --- | --- |
| Feeds | `scripts/results/adapters.json`: IEBC livestream, People's IEBC, citizen photos, observers (all disabled until their address is known) |
| Script | `scripts/ingest_results.py` |
| Database | Supabase: `supabase/migrations/20261128000000_results_watch.sql` (tables `results_station`, `results_summary`; views `results_checks`, `results_source_mismatch`) |
| Dashboard | Results watch tab. Reads Supabase if `config.json` exists, else `data/results_live.json`, else the simulated demo |

Checks on every station: more votes than registered voters; candidate votes plus rejected not equal to votes cast; IEBC row with no form image; an independent source disagreeing with IEBC; station codes not on the gazetted list.

Legal position: Section 39(1G) of the Elections Act, upheld by the High Court on 22 September 2026, requires IEBC to livestream results as announced at polling stations, for public information only. The Form 34A declared at the polling station is the result. Label everything provisional.

### When IEBC publishes its livestream format
1. In `scripts/results/adapters.json`, set the `iebc_stream` adapter's `location`, `list_key` and `fields` to match the feed, and set `"enabled": true`.
2. Test it without touching the live dashboard:
   `python3 scripts/ingest_results.py --out data/results_test.json`
3. Check the counts printed and a few stations in `data/results_test.json`.

### Election night
- Run the ingest every minute on a dedicated machine, with the Supabase keys in its environment:
  `SUPABASE_URL=... SUPABASE_SERVICE_KEY=... python3 scripts/ingest_results.py --watch 60`
- As a backup, uncomment the 5-minute schedule in `.github/workflows/results-ingest.yml`.
- Verification desk: work the "More votes than voters" and "Sources disagree" flags first. Open the form image and the partner's photo before saying anything publicly.

### Demo data
`python3 scripts/simulate_results.py` then
`python3 scripts/ingest_results.py --config scripts/results/adapters_demo.json --out data/results_demo.json --simulated`
regenerates the simulated demo (anonymised candidates A–D, invented numbers).

## Live radar (ticker)

`scripts/radar_scan.py` searches Google News (Kenya edition, English and Swahili) every 15 minutes
for the key response areas: registration, ID cards, polling stations, disinformation, violence,
women in politics, nominations and IEBC. It keeps headlines from the last 72 hours, tags each one,
and stores them in the Supabase table `radar_items`. The dashboards' ticker reads that table every
minute, together with new IEBC documents from the gazette watch and verified reports.

- Workflow: `.github/workflows/radar-scan.yml` (uses the `SUPABASE_URL` and `SUPABASE_SERVICE_KEY` secrets).
- Table: `supabase/migrations/20261129000000_radar.sql`. Apply it once with `supabase db push`.
- Test locally: `python3 scripts/radar_scan.py --dry-run`.
- Only headlines, outlet names, times and links are stored; the ticker links out to the publisher.
- Items older than 30 days are deleted on each run.
- Tags come from each headline's own words, never from the search that found it. Headlines about
  another country's vote or an election to another body (an ICC judge, say) are dropped. Election
  news that fits no response area is tagged "2027 race": it shows on the ticker but counts towards
  no index. Each run re-checks stored headlines against the current rules, so a rule change also
  cleans what is already in the table.
- Near-duplicates are dropped: when several outlets carry the same story within 48 hours, only the
  earliest headline is kept. Headlines are compared by their words, with names and places counting
  more than words every story shares (IEBC, Ruto, 2027), so follow-ups and different stories about
  the same people stay separate. Site taglines such as "| Chagua | Know | Choose | Vote" are trimmed.

The integrity indices above the dashboards combine these headlines with verified reports and the
register model. "How they're calculated" on the dashboard explains each one.

## Flagged X posts (ElectionWatch folder)

`x_watch_items` holds posts from the ElectionWatch bookmark folder on X, each with a provisional label (threat,
ethnic incitement, unverified claim, disputed, news and so on), a summary written by us, the date, views and a link
to the original. Post text is not copied, and handles of small accounts (under 1,000 views) are withheld. The posts
appear as "Flagged on X" panels in Incidents, Disinformation, Polling stations, Results, Register red flags and
Nominations, and the index tiles show how many are flagged.

The **X watch** fills it five times a day without any computer: Supabase job `theluthi-x-watch` starts
`.github/workflows/x-watch.yml` (`scripts/x_watch.py`), which reads the folder through the X API and labels new posts
with the rulebook in `docs/x-watch.md`. Setup, costs and the one-time X sign-in: `docs/x-watch.md`.

## Evidence archive (every 30 minutes)

Everything the watch flags (X posts, all radar news, IEBC notices) and the sources behind the indices and the library are
captured into a private, append-only, hash-chained archive in Supabase and saved to the Wayback
Machine, so it can be produced later even if the original is deleted. Workflow
`.github/workflows/evidence-archive.yml`, script `scripts/archive_evidence.py`. Full guide,
including how to produce an item with an Evidence Act s.106B certificate: `docs/evidence.md`.
Signed certificates: `.github/workflows/evidence-certificates.yml` checks new items every morning and
signs them after one approval in the admin app (`scripts/sign_certificates.py`, same guide).

## The clock (Supabase pg_cron)

GitHub's own schedules skip most runs on this repository, so Supabase starts the workflows
instead (`supabase/migrations/20261130180000_workflow_clock.sql`): radar every 15 minutes,
evidence archive at :11 and :41, the evidence anchor daily at 06:53 and the gazette watch daily
at 07:17 Nairobi time; the X watch (`theluthi-x-watch`) five times a day. GitHub's schedules stay as a backup.

It needs a GitHub token kept in Supabase Vault (never in this repo):
1. GitHub → Settings → Developer settings → Personal access tokens → Fine-grained tokens →
   Generate new token. Repository access: only `ombonya-del/lindakura`. Permissions:
   Actions → Read and write. Expiry: after the 2027 election, e.g. 31 Dec 2027.
2. Supabase → SQL Editor:
   `select vault.create_secret('<the token>', 'github_actions_token');`
3. Check: Supabase → Integrations → Cron shows four `theluthi-` jobs; GitHub → Actions shows
   new runs started by "workflow_dispatch".

To replace the token later: `select vault.update_secret((select id from vault.secrets where name = 'github_actions_token'), '<new token>');`
To pause everything: `select cron.unschedule(jobid) from cron.job where jobname like 'theluthi-%';`

## News history (daily)

`scripts/news_history.py` searches Google News month by month since January 2022 for each
incident type (intimidation and violence, vote buying, disinformation, registration and ID,
polling stations, results), keeps headlines about Kenya's elections, tags the type and any county
named, and writes `data/incidents_history.json`. The incidents map, latest reports, KPIs, register
tab and the indices' 2022 comparison all read it. Workflow `.github/workflows/news-history.yml`:
daily refresh of the last two months (Supabase job `theluthi-news`, 08:07 Nairobi); run it by
hand with `full = true` to rebuild from 2022 (about 25 minutes). These are news reports, not
verified incidents, and the site says so.
