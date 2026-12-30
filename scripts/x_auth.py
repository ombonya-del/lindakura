#!/usr/bin/env python3
"""One-time X sign-in for the ElectionWatch collector (scripts/x_watch.py).

Run from GitHub → Actions → "X sign-in" (x-sign-in.yml), in two steps:

    python3 scripts/x_auth.py start           # writes the X approval link to the run summary
    python3 scripts/x_auth.py finish <code>   # <code>: the code shown on the page X sends you back to

Uses SUPABASE_URL, SUPABASE_SERVICE_KEY, X_CLIENT_ID (+ X_CLIENT_SECRET for a confidential app). The approval must be
given by @vombonya, the account that owns the X developer app and the ElectionWatch folder. The refresh token is
kept in Supabase (x_api_tokens), where only the service key can read it; nothing secret is printed.
"""
import base64
import datetime as dt
import hashlib
import json
import os
import secrets
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from x_watch import TOKEN_NAME, X, http  # noqa: E402

REDIRECT = os.environ.get("X_REDIRECT_URI", "https://admin.theluthi.org/admin/x-callback.html")
SCOPES = "tweet.read users.read bookmark.read offline.access"


def sbh(key, extra=None):
    h = {"apikey": key, "Authorization": "Bearer " + key}
    h.update(extra or {})
    return h


def save(env, fields, fetch=http):
    row = {"name": TOKEN_NAME, **fields}
    fetch("POST", env["SUPABASE_URL"].rstrip("/") + "/rest/v1/x_api_tokens?on_conflict=name",
          sbh(env["SUPABASE_SERVICE_KEY"], {"Content-Type": "application/json", "Prefer": "resolution=merge-duplicates,return=minimal"}),
          json.dumps([row]).encode())


def load(env, fetch=http):
    rows = json.loads(fetch("GET", env["SUPABASE_URL"].rstrip("/") + f"/rest/v1/x_api_tokens?select=pending_verifier,pending_state&name=eq.{TOKEN_NAME}",
                            sbh(env["SUPABASE_SERVICE_KEY"])) or b"[]")
    return rows[0] if rows else {}


def summary(text):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a") as f:
            f.write(text + "\n")
    print(text)


def start(env, fetch=http):
    verifier = secrets.token_urlsafe(64)[:96]
    state = secrets.token_urlsafe(16)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    save(env, {"pending_verifier": verifier, "pending_state": state}, fetch)
    url = "https://x.com/i/oauth2/authorize?" + urllib.parse.urlencode({
        "response_type": "code", "client_id": env["X_CLIENT_ID"], "redirect_uri": REDIRECT, "scope": SCOPES,
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256"})
    summary("## Step 1 of 2: approve on X\n\nSigned in to X as **@vombonya**, open this link and select **Authorize app**:\n\n"
            f"{url}\n\nX then opens a the·lu·thi page that shows a code. Copy it, then run **X sign-in** again with "
            "step `finish` and paste the code. Do it within a few minutes: the code expires quickly.")
    return url


def finish(env, pasted, fetch=http):
    pasted = pasted.strip()
    q = urllib.parse.parse_qs(urllib.parse.urlparse(pasted).query) if pasted.startswith("http") else {}
    code = (q.get("code") or [pasted])[0]
    pend = load(env, fetch)
    if not pend.get("pending_verifier"):
        sys.exit("Run the 'start' step first.")
    if q.get("state") and q["state"][0] != pend.get("pending_state"):
        sys.exit("That link belongs to an older attempt. Run the 'start' step again.")
    form = {"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT, "code_verifier": pend["pending_verifier"]}
    h = {"Content-Type": "application/x-www-form-urlencoded"}
    if env.get("X_CLIENT_SECRET"):
        h["Authorization"] = "Basic " + base64.b64encode(f"{env['X_CLIENT_ID']}:{env['X_CLIENT_SECRET']}".encode()).decode()
    else:
        form["client_id"] = env["X_CLIENT_ID"]
    tok = json.loads(fetch("POST", f"{X}/oauth2/token", h, urllib.parse.urlencode(form).encode()))
    if not tok.get("refresh_token"):
        sys.exit("X did not return a refresh token: check that the app asks for offline.access.")
    save(env, {"refresh_token": tok["refresh_token"], "renewed_at": dt.datetime.now(dt.timezone.utc).isoformat(),
               "pending_verifier": None, "pending_state": None}, fetch)
    me = json.loads(fetch("GET", f"{X}/users/me", {"Authorization": "Bearer " + tok["access_token"]}))["data"]
    who = me.get("username", "?")
    note = "" if who.lower() == "vombonya" else (
        "\n\n**Warning:** this is not @vombonya. The ElectionWatch folder belongs to @vombonya, so sign in as that "
        "account and run both steps again.")
    summary(f"## Step 2 of 2: done\n\nThe collector is signed in as **@{who}**. It runs on its own from now on; "
            f"select **Run workflow** on **X watch** to try it now.{note}")
    return who


def main(argv):
    for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "X_CLIENT_ID"):
        if not os.environ.get(k):
            sys.exit(f"{k} is not set")
    if argv[:1] == ["start"]:
        start(os.environ)
    elif argv[:1] == ["finish"] and len(argv) > 1 and argv[1].strip():
        finish(os.environ, argv[1])
    else:
        sys.exit("Use: x_auth.py start | x_auth.py finish <code>")


if __name__ == "__main__":
    main(sys.argv[1:])
