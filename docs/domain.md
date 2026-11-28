# Domains

| Domain | Role |
| --- | --- |
| theluthi.org | Main site (canonical address in `index.html`) |
| www.theluthi.org | Redirects to theluthi.org (`vercel.json`) |
| lindakura.org, www.lindakura.org | Redirect to the dashboard, theluthi.org/#dashboard (`vercel.json`) |
| lindakura.vercel.app | Keeps working as the prototype address |

## Connecting a domain
1. Register it at a registrar.
2. In Vercel, open the lindakura project, go to **Settings → Domains**, and add it.
3. Add the DNS records Vercel shows (usually an `A` record for the bare domain and a `CNAME` for `www`) at the registrar.
4. Wait for Vercel to show the domain as valid; it issues the HTTPS certificate itself.

The redirects in `vercel.json` only apply once a domain is added in Vercel, so they are safe to keep before registration.
