#!/usr/bin/env python3
"""Invite people to the·lu·thi by email (invite-only gate).

Supabase sends each person an invitation from admin@theluthi.org (once SMTP
is set up, see docs/access.md). The link signs them in at /login.html.

    export SUPABASE_URL=https://ctwekfmjkxatixpfbour.supabase.co
    export SUPABASE_SERVICE_KEY=...   # service_role key: keep it out of the repo
    python scripts/invite_user.py someone@example.org other@example.org

The service key never goes into config.json, the site or chat.
"""
import json, os, sys, urllib.error, urllib.parse, urllib.request

SITE = os.environ.get("SITE_URL", "https://theluthi.org")


def invite(base, key, email):
    url = f"{base}/auth/v1/invite?redirect_to=" + urllib.parse.quote(SITE + "/login.html", safe="")
    req = urllib.request.Request(url, data=json.dumps({"email": email}).encode(), method="POST",
                                 headers={"apikey": key, "Authorization": f"Bearer {key}",
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, "invited"
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        try:
            body = json.loads(body).get("msg") or json.loads(body).get("message") or body
        except ValueError:
            pass
        return e.code, body


def main(argv):
    base, key = os.environ.get("SUPABASE_URL", "").rstrip("/"), os.environ.get("SUPABASE_SERVICE_KEY", "")
    if not base or not key or len(argv) < 2:
        print(__doc__)
        return 2
    bad = 0
    for email in argv[1:]:
        code, msg = invite(base, key, email.strip())
        print(f"{email}: {code} {msg}")
        bad += code >= 300
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
