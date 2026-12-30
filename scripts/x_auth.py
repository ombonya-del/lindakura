#!/usr/bin/env python3
"""One-time X sign-ins for the·lu·thi's X jobs.

From a Terminal, in one go (opens the approval page, then asks for the code):

    python3 scripts/x_auth.py login [account]

Or from GitHub → Actions → "X sign-in" (x-sign-in.yml), in two steps:

    python3 scripts/x_auth.py start [account]           # writes the X approval link to the run summary
    python3 scripts/x_auth.py finish <code> [account]   # <code>: the code shown on the page X sends you back to

Accounts:
    electionwatch (default)  @vombonya reads the ElectionWatch folder (scripts/x_watch.py)
    chanzo                   @Chanzo_KE posts Chanzo? clips (scripts/chanzo_post.py)

Uses SUPABASE_URL, SUPABASE_SERVICE_KEY, X_CLIENT_ID (+ X_CLIENT_SECRET for a confidential app). The refresh token is
kept in Supabase (x_api_tokens, one row per account), where only the service key can read it; nothing secret is printed.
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
from x_watch import X, http  # noqa: E402

REDIRECT = os.environ.get("X_REDIRECT_URI", "https://admin.theluthi.org/admin/x-callback.html")
ACCOUNTS = {
    "electionwatch": {"scopes": "tweet.read users.read bookmark.read offline.access", "user": "vombonya",
                      "then": "select **Run workflow** on **X watch** to try it now"},
    "chanzo": {"scopes": "tweet.read tweet.write users.read media.write offline.access", "user": "Chanzo_KE",
               "then": "select **Run workflow** on **Chanzo post** to try it now"},
}


def sbh(key, extra=None):
    h = {"apikey": key, "Authorization": "Bearer " + key}
    h.update(extra or {})
    return h


def save(env, fields, fetch=http, account="electionwatch"):
    row = {"name": account, **fields}
    fetch("POST", env["SUPABASE_URL"].rstrip("/") + "/rest/v1/x_api_tokens?on_conflict=name",
          sbh(env["SUPABASE_SERVICE_KEY"], {"Content-Type": "application/json", "Prefer": "resolution=merge-duplicates,return=minimal"}),
          json.dumps([row]).encode())


def load(env, fetch=http, account="electionwatch"):
    rows = json.loads(fetch("GET", env["SUPABASE_URL"].rstrip("/") + f"/rest/v1/x_api_tokens?select=pending_verifier,pending_state&name=eq.{account}",
                            sbh(env["SUPABASE_SERVICE_KEY"])) or b"[]")
    return rows[0] if rows else {}


def summary(text):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a") as f:
            f.write(text + "\n")
    print(text)


def start(env, fetch=http, account="electionwatch"):
    acc = ACCOUNTS[account]
    verifier = secrets.token_urlsafe(64)[:96]
    state = secrets.token_urlsafe(16)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    save(env, {"pending_verifier": verifier, "pending_state": state}, fetch, account)
    # The Client ID is public (it shows in the browser's address bar), but it is stored as a GitHub secret, and GitHub
    # replaces secrets with *** wherever they appear in a run's output, which broke the link. Writing every character
    # percent-encoded keeps it intact; X decodes it as usual.
    cid = "".join("%{:02X}".format(b) for b in env["X_CLIENT_ID"].encode())
    url = "https://x.com/i/oauth2/authorize?client_id=" + cid + "&" + urllib.parse.urlencode({
        "response_type": "code", "redirect_uri": REDIRECT, "scope": acc["scopes"],
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256"})
    summary(f"## Step 1 of 2: approve on X\n\nSigned in to X as **@{acc['user']}** (and no other account), open this link and select **Authorize app**:\n\n"
            f"{url}\n\nX then opens a the·lu·thi page that shows a code. Copy it, then run **X sign-in** again with "
            f"step `finish`, account `{account}`, and paste the code. Do it within a few minutes: the code expires quickly.")
    return url


def finish(env, pasted, fetch=http, account="electionwatch"):
    acc = ACCOUNTS[account]
    pasted = pasted.strip()
    q = urllib.parse.parse_qs(urllib.parse.urlparse(pasted).query) if pasted.startswith("http") else {}
    code = (q.get("code") or [pasted])[0]
    pend = load(env, fetch, account)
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
               "pending_verifier": None, "pending_state": None}, fetch, account)
    me = json.loads(fetch("GET", f"{X}/users/me", {"Authorization": "Bearer " + tok["access_token"]}))["data"]
    who = me.get("username", "?")
    note = "" if who.lower() == acc["user"].lower() else (
        f"\n\n**Warning:** this is not @{acc['user']}. Sign out of X, sign in as @{acc['user']} and run both steps again.")
    summary(f"## Step 2 of 2: done\n\nSigned in as **@{who}** for `{account}`. It runs on its own from now on; "
            f"{acc['then']}.{note}")
    return who


def main(argv):
    for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "X_CLIENT_ID"):
        if not os.environ.get(k):
            sys.exit(f"{k} is not set")
    step = argv[:1]
    if step == ["login"]:
        account = (argv[1:2] or ["electionwatch"])[0] or "electionwatch"
        if account not in ACCOUNTS:
            sys.exit("Unknown account: " + account)
        url = start(os.environ, account=account)
        try:
            import webbrowser
            webbrowser.open(url)
        except Exception:  # noqa: BLE001
            pass
        print(f"\nYour browser should open X. If it opens the wrong account, copy the link above into a private window "
              f"signed in as @{ACCOUNTS[account]['user']}.")
        code = input("\nPaste the code from the the·lu·thi page, then press Enter: ").strip()
        finish(os.environ, code, account=account)
    elif step == ["start"]:
        account = (argv[1:2] or ["electionwatch"])[0] or "electionwatch"
        if account not in ACCOUNTS:
            sys.exit("Unknown account: " + account)
        start(os.environ, account=account)
    elif step == ["finish"] and len(argv) > 1 and argv[1].strip():
        account = (argv[2:3] or ["electionwatch"])[0] or "electionwatch"
        if account not in ACCOUNTS:
            sys.exit("Unknown account: " + account)
        finish(os.environ, argv[1], account=account)
    else:
        sys.exit("Use: x_auth.py login [account] | x_auth.py start [account] | x_auth.py finish <code> [account]")


if __name__ == "__main__":
    main(sys.argv[1:])
