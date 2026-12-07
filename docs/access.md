# Access: invite-only gate and email

the·lu·thi is invite-only while it is in development. How it works:

1. `middleware.js` runs on Vercel before every page and data file. Without a valid
   sign-in it sends the visitor to `/login.html`. The only open files are
   `login.html` and `config.json`, which holds the public anon key.
2. On `login.html` an invited person enters their email. Supabase sends a one-time
   link from **admin@theluthi.org** (through Resend). Sign-ups are off, so a
   link only goes to someone who was invited.
3. The link signs them in and sets a short-lived cookie. The page renews it
   quietly while they work. **Sign out** clears it.

Mail to admin@theluthi.org is forwarded to the team Gmail inbox by ImprovMX. Gmail can also
send *as* admin@theluthi.org through Resend.

## One-time setup

### 1. Resend: send from theluthi.org
1. Create a Resend account, then **Domains → Add domain → `theluthi.org`**.
2. Resend shows DNS records (DKIM, plus an MX and an SPF TXT on the `send`
   subdomain). Add each one exactly as shown in **Namecheap → Domain List →
   theluthi.org → Advanced DNS**. Leave the Vercel A and CNAME records alone.
3. Optional but recommended: add a TXT record with host `_dmarc` and value
   `v=DMARC1; p=none;`.
4. Back in Resend, select **Verify**. It can take up to an hour.
5. **API Keys → Create**: make one key called `supabase-smtp` (sending access) and
   another called `gmail-send-as`. Copy each one straight into the place it goes
   (steps 2 and 4). Never paste them into chat or the repo.

### 2. Supabase: email through Resend, invite-only
Project `ctwekfmjkxatixpfbour`:
1. **Authentication → Emails → SMTP Settings → Enable custom SMTP**:
   sender email `admin@theluthi.org`, sender name `the·lu·thi`, host
   `smtp.resend.com`, port `465`, username `resend`, password = the
   `supabase-smtp` key.
2. **Authentication → URL Configuration**: Site URL `https://theluthi.org`.
   Under Redirect URLs, add `https://theluthi.org/login.html`.
3. **Authentication → Sign In / Providers**: keep Email on and turn **off**
   "Allow new users to sign up". Invitations still work.
4. **Authentication → Emails → Templates** (optional wording):
   - *Invite user*. Subject: `You're invited to the·lu·thi`. Body: "You've been
     invited to the the·lu·thi preview, electoral intelligence on who gets to compete
     in Kenya's 2027 election. <a href="{{ .ConfirmationURL }}">Accept the
     invitation</a>. The link works once."
   - *Magic link*. Subject: `Your the·lu·thi sign-in link`. Body: "<a
     href="{{ .ConfirmationURL }}">Sign in to the·lu·thi</a>. The link works once
     and expires within the hour. If you didn't ask for it, ignore this email."

### 3. ImprovMX: receive mail for admin@theluthi.org
Namecheap's free forwarding can't run alongside Resend (Resend needs Mail Settings on
**Custom MX**), so receiving goes through ImprovMX (free):
1. In Namecheap → Advanced DNS, set **Mail Settings** to **Custom MX** and keep Resend's
   MX record on the host `send`.
2. Sign up at improvmx.com, add `theluthi.org`, and create the alias `admin` forwarding to
   the team Gmail address.
3. Add the two MX records and the SPF TXT record ImprovMX shows, with host `@`. A domain
   can have only one SPF record on `@`; Resend's is on `send`, so both stay.
4. Test by emailing admin@theluthi.org from a different address.

### 4. Gmail: reply as admin@theluthi.org
**Gmail → Settings → Accounts and Import → Send mail as → Add another email address.**
Name `the·lu·thi`, address `admin@theluthi.org`, untick "Treat as an alias".
SMTP server `smtp.resend.com`, port `465` (SSL), username `resend`, password =
the `gmail-send-as` key. Gmail sends a confirmation code to admin@, which
forwarding delivers back to the same inbox.

### 5. Vercel
Nothing to set: the middleware has the project URL and public anon key built in.
To point it at another project, set `SUPABASE_URL` and `SUPABASE_ANON_KEY` under
**Settings → Environment Variables**.

### 6. Sign in with Google (optional)
The login page shows **Continue with Google** once the provider is on. It only lets in people who
were already invited, because sign-ups stay off. After one Google sign-in, that browser goes back
through Google by itself when the session lapses, until the person selects **Sign out**.
1. Google Cloud Console → APIs & Services → OAuth consent screen: External, app name `the·lu·thi`,
   support email, then publish it (only the basic email and profile scopes are used).
2. Credentials → Create credentials → OAuth client ID → Web application. Authorised redirect URI:
   `https://ctwekfmjkxatixpfbour.supabase.co/auth/v1/callback`.
3. Supabase → Authentication → Sign In / Providers → Google: turn it on and paste the client ID and
   secret. Never put the secret in the repo or chat. Keep "Allow new users to sign up" off.

**Sign out** ends the session in that browser only, not on the person's other devices.

## Inviting people
- **One at a time:** Supabase → Authentication → Users → **Add user → Send invitation**.
- **In bulk** (service key stays on your machine):
  ```
  export SUPABASE_URL=https://ctwekfmjkxatixpfbour.supabase.co
  export SUPABASE_SERVICE_KEY=...   # Settings → API Keys → service_role
  python scripts/invite_user.py a@example.org b@example.org
  ```
- **Remove access:** Authentication → Users → the person → **Delete user**.
  Their current session lapses within the hour.

## Notes
- The login page never says whether an address has been invited. Everyone gets the same reply.
- `config.json` stays public: it holds the anon key only, never the service key.
- Opening the platform out to the public later means deleting `middleware.js`.
