# Flagged X posts: ElectionWatch automation

Posts bookmarked into the **ElectionWatch** folder on X (@vombonya) are picked up by a
scheduled Claude run on Victor's Mac. It reads the folder in Chrome, labels each new post with
the rulebook below, and adds it to the Supabase table `x_watch_items`. The dashboards read
that table every five minutes, so nothing needs pushing to GitHub.

Folder URL: https://x.com/i/history/bookmarks/2126923578222182825

## One-time setup
1. Apply the migration: `supabase db push` (creates `x_watch_items`, `x_watch_editors`
   and loads the first 27 posts).
2. In Supabase → SQL Editor, allow your own account to write. Use the address you sign in to
   theluthi.org with:
   ```sql
   insert into x_watch_editors (email) values ('you@example.org');
   ```
3. Stay signed in to theluthi.org in the same Chrome profile as X. The scheduled run writes
   with that sign-in, so no keys are stored anywhere.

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

Every row from the scheduled run is stored with `source = 'auto'` and `reviewed = false`, and goes
straight to the dashboards. A post is also queued for review in the admin app when its label is
`Threat`, `Ethnic incitement` or `Unverified allegation` and it has 1,000 views or more. The queue
holds at most 9; editors get one email when a post has waited 30 minutes.

## Evidence copies
Within 30 minutes of a post landing in `x_watch_items`, the evidence archive stores X's own
record of it (text, author, date, counts) and a Wayback Machine copy, privately and unchangeably.
The public dashboards keep showing only our summary. See `docs/evidence.md`.
