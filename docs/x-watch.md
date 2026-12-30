# Flagged X posts: ElectionWatch automation

Posts bookmarked into the **ElectionWatch** folder on X (@vombonya) are picked up by the **X watch**, which runs
from Supabase and GitHub Actions, not from a computer: Supabase's clock (`theluthi-x-watch`) starts
`.github/workflows/x-watch.yml` at 07:43, 11:43, 15:43, 19:43 and 23:43 Nairobi time. `scripts/x_watch.py` reads the
folder through the X API, labels each new post with the rulebook below (OpenAI, the repository's existing key) and
adds it to the Supabase table `x_watch_items`. The dashboards read that table every five minutes.

Folder URL: https://x.com/i/history/bookmarks/2126923578222182825

## What it costs and what it touches
- X API, pay-per-use credits on @vombonya's developer account: reading your own bookmarks is $0.001 a post
  (repeats within a UTC day are free), looking up a new post $0.005. A few dollars a month at most.
- Read only on X: nothing is posted, liked, bookmarked or removed.
- Skipped posts are remembered in `x_watch_seen`, so they are not looked up or labelled again.
- The review queue and its emails are unchanged. A failed run shows on the admin app's Health screen and emails the
  editors; **Run now** there starts the workflow.

## One-time setup
1. Apply the migrations: `supabase db push` (adds `x_api_tokens`, `x_watch_seen` and the clock).
2. X developer console → your app (owned by @vombonya) → **User authentication settings**: OAuth 2.0 on, type
   **Web App** (confidential), permissions **Read and write** (Chanzo? posting uses the same app), callback URL
   `https://admin.theluthi.org/admin/x-callback.html`. Copy the OAuth 2.0 **Client ID** and **Client Secret**.
3. GitHub → Settings → Secrets and variables → Actions: add `X_CLIENT_ID` and `X_CLIENT_SECRET`.
   (`SUPABASE_URL`, `SUPABASE_SERVICE_KEY` and `OPENAI_API_KEY` are already there.)
4. GitHub → Actions → **X sign-in** → Run workflow, step `start`. Open the link in the run summary while signed in
   to X as @vombonya and select **Authorize app**. The page X opens shows a code: copy it.
5. Run **X sign-in** again with step `finish` and paste the code, within a few minutes. The summary should say
   "signed in as @vombonya".
6. Actions → **X watch** → Run workflow, first with **dry run** ticked (stores nothing), then without.

Run **X sign-in** again only if the X watch reports that the sign-in is missing or was refused. A 402 answer means
the X credits have run out.

## Rulebook (used by every run)
**Keep** posts about Kenya's elections, voting, IEBC, registration, ID cards, polling stations,
results, candidates or political violence. **Skip** posts about other countries, bot or AI
replies, adverts, duplicates of a post already kept, and general commentary that makes no
claim and carries no threat.

**Section** (one only): `violence` (threats, incitement, ethnic mobilisation, abusive
language by leaders, attacks) · `disinfo` (claims about rigging or the vote's integrity,
alarmist or fear claims, disputed facts) · `results` (transmission, livestreaming, Forms 34A,
tallying) · `stations` (polling stations, ballots, materials) · `registration` (voters'
register) · `id` (ID cards, Maisha Namba, cards for votes) · `nominations` (candidates,
eligibility, withdrawals, primaries).

**Label** (one only): `Threat` (explicit or reported threat of violence) · `Ethnic incitement`
· `Ethnic mobilisation` (vote pledges framed by ethnicity) · `Abusive language` ·
`Unverified claim` · `Unverified allegation` (wrongdoing alleged against a person or body) ·
`Disputed` (a correction or rebuttal is attached) · `Reported claim` (someone repeating what a
politician said) · `Alarmist rhetoric` · `Check the bill` (claims about a law that can be
checked) · `Analysis` · `News` · `Public figure` (a named leader's own statement) ·
`Commentary`.

**Summary**: one sentence of up to about 200 characters, in our own words, neutral, and
describing what the post claims or does ("Claims…", "Reports…", "Urges…"). Never copy the post
text, never repeat slurs or threats word for word, and never add our own verdict beyond the
label.

**Handle**: keep it for accounts with 1,000 views or more on the post, public figures and media
outlets; otherwise store `null` (shown as "Small account, handle withheld").

**Date**: X shows "25m", "20h", "Nov 25" or "Aug 6, 2025". Convert to a calendar date in Nairobi
time; a date without a year is the current year unless that would be in the future, in which
case it is last year.

Every row from the X watch is stored with `source = 'auto'` and `reviewed = false`, and goes
straight to the dashboards. A post is also queued for review in the admin app when its label is
`Threat`, `Ethnic incitement` or `Unverified allegation` and it has 1,000 views or more. The queue
holds at most 9; editors get one email when a post has waited 30 minutes.

## Evidence copies
Within 30 minutes of a post landing in `x_watch_items`, the evidence archive stores X's own
record of it (text, author, date, counts) and a Wayback Machine copy, privately and unchangeably.
The public dashboards keep showing only our summary. See `docs/evidence.md`.
