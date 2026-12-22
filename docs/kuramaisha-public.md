# Public KuraMaisha: kuramaisha.theluthi.org

KuraMaisha is open to everyone at kuramaisha.theluthi.org. The·lu·thi and Electoral Watch stay invite-only on theluthi.org, and the public app keeps links to them, marked with a lock.

- **Same page, public mode.** On the kuramaisha host, `index.html` opens straight into KuraMaisha, uses its own install name and icon (the speech bubble, `kuramaisha/icons/`), and sends the·lu·thi and Electoral Watch links to theluthi.org.
- **Only the app's files.** `middleware.js` lets that host reach the app and its data files, nothing else (no admin, no Chanzo? app files, no reports).
- **The gate is stricter.** An anonymous Supabase session never passes the invite gate on theluthi.org.
- **Report waits.** The Report tab says reporting opens with the 2027 election cycle, and points people to Chanzo? instead.
- **Chanzo? tab.** Episodes and the desk come from the public views; sending a claim needs no account.

## Sending a claim without an account
The phone sends the claim to the `chanzo-submit` edge function along with a Cloudflare Turnstile token. The function:
1. checks the token with Cloudflare Siteverify, and refuses everything if `TURNSTILE_SECRET` isn't set. A token counts only if:
   - Cloudflare answers `success`, within 8 seconds;
   - its action is `chanzo_claim`;
   - its hostname is `kuramaisha.theluthi.org`.

   Tokens are single-use, so after any failure the phone gets a fresh one. The phone also picks the claim's id, so pressing Send twice never makes two claims;
2. stores the claim as `channel = 'public'`, with no user. Instead of the sender's IP address, it keeps a hash that changes every day and is wiped after two days;
3. lets the `chanzo_limit` trigger refuse more than 5 claims a day per sender and 300 a day in total. Signed-in partners keep their 10 a day.

The claim is transcribed within seconds: `chanzo-submit` starts `chanzo-transcribe` straight away, and `chanzo.yml` (every 20 minutes) is the backup. The phone remembers what it sent, under "Your questions".

## Setting it up (once)
1. **Vercel:** add the domain `kuramaisha.theluthi.org` to the theluthi project, plus its DNS record (a CNAME to `cname.vercel-dns.com`).
2. **Supabase SQL:** run `supabase/migrations/20261222220000_kuramaisha_public.sql`.
3. **Cloudflare Turnstile** (free):
   - At dash.cloudflare.com → Turnstile, add a widget for `kuramaisha.theluthi.org` and `theluthi.org`, in Managed mode.
   - The **site key** is public. It is in `config.json` as `turnstileSiteKey` (0x4AAAAAADumRx6DdoO40I8b).
   - The **secret key** goes in Supabase → Edge Functions → Secrets, as `TURNSTILE_SECRET`.
4. **Deploy the function:** `supabase functions deploy chanzo-submit --project-ref ctwekfmjkxatixpfbour`

Until steps 3 and 4 are done, the Send button says "Sending claims opens very soon", and nothing is written.
