# Reports: weekly bulletin, monthly and quarterly briefs

| Report | When | For | Where it goes | Built by |
| --- | --- | --- | --- | --- |
| Weekly bulletin + social card | Mondays 07:23 | Partners, public, media | `reports/bulletin-<week>.html` and `.png`; hub → Electoral Watch → Reports | `scripts/build_bulletin.py` |
| Monthly brief | 1st of the month, 08:23 | Partners, funders, media | `reports/<yyyy-mm>.html`; hub → Reports | `scripts/build_reports.py` |
| Quarterly brief | 1 Jan/Apr/Jul/Oct, 08:53 | Funders, institutions, public | `reports/<yyyy-Qn>.html`; hub → Reports | `scripts/build_reports.py` |
| Referral annex (restricted) | With each brief | NCIC, IEBC, police, ORPP, platforms | Supabase `evidence/reports/<id>/referrals.html`; hub → Reports, editors only | `scripts/build_reports.py` |
| Evidence dossier (restricted) | With each brief | Counsel, petitions | Supabase `evidence/reports/<id>/dossier.html`; editors only | `scripts/build_reports.py` |

Times are Nairobi. Supabase pg_cron starts `.github/workflows/reports.yml`; run it by hand from
GitHub → Actions → Reports with a period (`2026-W48`, `2026-11` or `2026-Q4`) to build any period.

## What each contains

**Weekly bulletin**: four headline numbers; *what's concerning* (any issue at 1.5× its eight-week
average and at least 3 reports, or 2+ flagged posts with threats or incitement), each with *why it
matters* and *what should happen*, by actor; nine-week trend lines for the six issues; top stories;
counties named; flagged-post labels; fact-checks. The PNG card (1080×1350) is for WhatsApp, X,
Facebook and LinkedIn. The "why" and "what should happen" text is in `PLAYBOOK` in
`scripts/build_bulletin.py`; edit it there.

**Monthly and quarterly briefs**: key findings in sentences; change against the previous period by
issue; counties; months; an example per issue; fact-checked claims; flagged posts (only accounts
with 1,000+ views, our summaries); the pipeline indices; evidence preserved; method and limits.

**Referral annex**: items grouped by the institution that can act on them, each with its evidence
number, capture time, fingerprint and Wayback copy. Send each section only to the named institution.

**Evidence dossier**: every item preserved in the period with its chain hash and the integrity-check
result, ready for an Evidence Act s.106B certificate (the hub's Evidence archive page fills one in).

## Rules
- Public reports never show handles of small accounts (under 1,000 views) or raw post text.
- Counts are news reports, not verified incidents, and every report says so.
- Fact-checks come from `data/narratives.json`, which must match `NARRATIVES` in `index.html`
  (`tests/test_reports.py` checks).
