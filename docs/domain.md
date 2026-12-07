# Domains

| Domain | Role |
| --- | --- |
| theluthi.org | Main site (canonical address in `index.html`) |
| www.theluthi.org | Redirects to theluthi.org (`vercel.json`) |
| lindakura.org, www.lindakura.org | Redirect to LindaKura Electoral Watch, theluthi.org/#watch (`vercel.json`) |
| lindakura.theluthi.org | Redirects to the dashboard for now; becomes the partner portal once logins are needed |
| admin.theluthi.org | Admin app (`admin/`, see `docs/admin.md`) |
| lindakura.vercel.app | Keeps working as the prototype address |

## Connecting a domain
1. Register it at a registrar.
2. In Vercel, open the lindakura project, go to **Settings → Domains**, and add it. For lindakura.theluthi.org, add it there too; at the registrar it needs a `CNAME` record named `lindakura` pointing to `cname.vercel-dns.com` (Vercel shows the exact value).
3. Add the DNS records Vercel shows (usually an `A` record for the bare domain and a `CNAME` for `www`) at the registrar.
4. Wait for Vercel to show the domain as valid; it issues the HTTPS certificate itself.

The redirects in `vercel.json` only apply once a domain is added in Vercel, so they are safe to keep before registration.
