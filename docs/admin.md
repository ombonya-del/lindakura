# Admin app: admin.theluthi.org

An installable app for editors (emails in `x_watch_editors`): **Review** flagged posts, search
the **Evidence** archive, open **Reports** (with the private annexes and dossiers), see the project's
**Health**, and manage **People** (with a log of recent activity). The app is static files in `admin/` with no data in
them; Supabase refuses anyone who is not an editor.

## One-time setup
1. Supabase → SQL Editor: run `supabase/migrations/20261207180000_admin.sql`. Do this **before**
   merging, because the reports script reads the new `hidden` column.
2. Supabase → Authentication → URL Configuration → Redirect URLs: add `https://admin.theluthi.org/`.
3. Vercel → lindakura → Settings → Domains: add `admin.theluthi.org`, then add the CNAME it shows
   (host `admin`) in Namecheap → Advanced DNS.
4. Resend → API Keys: create `theluthi-alerts` with sending access. Then in the SQL Editor:
   `select vault.create_secret('<the key>', 'resend_api_key');` Never put the key in chat or the repo.

## How it works
- **What needs review:** see `docs/x-watch.md`. The bar is `x_needs_review()` in
  `supabase/migrations/20261207193000_review_bar.sql` (run it in the SQL Editor after the first one).
- **Review:** approving sets `reviewed`; hiding sets `hidden`, which removes the post from the
  dashboards and future reports but keeps it in the database and the evidence archive. Every change is
  recorded in `admin_log`.
- **Evidence:** captured web pages are only ever downloaded, never opened inside the app. **Check file**
  downloads the stored copy and compares its SHA-256 fingerprint. **Certificate** fills in the s.106B form.
- **Health:** each workflow reports its result (`scripts/heartbeat.py`), and so does the X collector.
  Supabase checks every 15 minutes (`run_health_scan`, cron job `theluthi-health`), and also tests that
  the site opens, the evidence chain is intact and there is storage space left. Limits are in `job_health`.
- **Email alerts:** one email when something breaks, a reminder each day until it is fixed, and one
  when it recovers. They are sent from Supabase, so if Supabase itself is down no alert can go out.
- **Invitations:** the app queues the address, and the `admin-invite` workflow sends it with the service
  key GitHub already holds. That log is public, so addresses are never printed.
