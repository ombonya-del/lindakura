#!/usr/bin/env python3
"""Send the invitations queued in the admin app (table admin_invites).

Run by .github/workflows/admin-invite.yml. That log is public, so no address is ever printed.
"""
import json, os, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

from invite_user import invite


def rest(base, key, method, path, body=None):
    req = urllib.request.Request(f"{base}/rest/v1/{path}", method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"apikey": key, "Authorization": f"Bearer {key}",
                                          "Content-Type": "application/json", "Prefer": "return=minimal"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        return json.loads(raw) if raw else None


def main():
    base, key = os.environ["SUPABASE_URL"].rstrip("/"), os.environ["SUPABASE_SERVICE_KEY"]
    since = urllib.parse.quote((datetime.now(timezone.utc) - timedelta(days=1)).isoformat())
    rows = rest(base, key, "GET", f"admin_invites?select=id,email&status=eq.queued&created_at=gte.{since}&order=created_at&limit=20")
    bad = 0
    for row in rows:
        try:
            code, msg = invite(base, key, row["email"])
        except (urllib.error.URLError, TimeoutError):
            code, msg = 599, "The sign-in service did not answer."
        ok = code < 300
        bad += not ok
        rest(base, key, "PATCH", f"admin_invites?id=eq.{row['id']}",
             {"status": "sent" if ok else "failed", "detail": None if ok else str(msg)[:300]})
    print(f"{len(rows)} queued, {len(rows) - bad} sent, {bad} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
