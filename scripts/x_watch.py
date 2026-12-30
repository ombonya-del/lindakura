#!/usr/bin/env python3
"""ElectionWatch collector: flagged X posts for the dashboards, without the Mac.

    python3 scripts/x_watch.py            # SUPABASE_URL, SUPABASE_SERVICE_KEY, OPENAI_API_KEY, X_CLIENT_ID (+ X_CLIENT_SECRET)
    python3 scripts/x_watch.py --dry-run  # reads and labels, stores nothing (the X sign-in is still renewed)

Five times a day (Supabase pg_cron 'theluthi-x-watch' starts x-watch.yml):
  1. renew the X sign-in from the refresh token kept in Supabase (x_api_tokens) and save the new one at once,
     because X replaces it on every use;
  2. read the ElectionWatch bookmark folder through the X API, page by page, stopping at a page where every post
     is already known (stored in x_watch_items, or skipped before and remembered in x_watch_seen);
  3. look up each new post: its text, author, date and view count;
  4. ask the AI to apply the rulebook in docs/x-watch.md: skip it, or give a section, a label and a summary in our own
     words;
  5. store the kept posts in x_watch_items (source 'auto', reviewed false) and remember every decision in x_watch_seen.
     The review queue and its emails work exactly as before: they are triggers on x_watch_items.
  6. report to the admin app's Health screen (job 'x_watch'). A failed run emails the editors.

Read only on X: nothing is posted, liked, bookmarked or removed. The GitHub log is public, so this prints counts only,
never post text, handles or tokens.
"""
import base64
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULEBOOK = ROOT / "docs" / "x-watch.md"
X = "https://api.x.com/2"
FOLDER = os.environ.get("X_WATCH_FOLDER", "2126923578222182825")
TOKEN_NAME = "electionwatch"
MODEL = os.environ.get("X_WATCH_MODEL", "gpt-4o")
UA = "theluthi-x-watch/1.0 (+https://theluthi.org)"
SECTIONS = ("violence", "disinfo", "results", "stations", "registration", "id", "nominations")
LABELS = ("Threat", "Ethnic incitement", "Ethnic mobilisation", "Abusive language", "Unverified claim",
          "Unverified allegation", "Disputed", "Reported claim", "Alarmist rhetoric", "Check the bill", "Analysis",
          "News", "Public figure", "Commentary")
MAX_PAGES = 15          # 100 posts a page: far more than the folder holds
COPY_WORDS = 7          # a summary may not share this many words in a row with the post


class XError(RuntimeError):
    pass


def http(method, url, headers=None, data=None, timeout=60):
    h = {"User-Agent": UA}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        body = e.read()[:300].decode("utf-8", "replace")
        raise XError(f"{method} {url.split('?')[0]} answered {e.code}: {body}") from None


def nairobi_date(post_id):
    ms = (int(post_id) >> 22) + 1288834974657
    return (dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc) + dt.timedelta(hours=3)).date().isoformat()


def rulebook():
    text = RULEBOOK.read_text()
    m = re.search(r"^## Rulebook.*?(?=^## )", text, re.S | re.M)
    return (m.group(0) if m else text).strip()


def words(s):
    return re.findall(r"[a-z0-9']+", (s or "").lower())


def copies_post(summary, text, n=COPY_WORDS):
    """True when the summary repeats n or more words in a row from the post."""
    t = words(text)
    grams = {tuple(t[i:i + n]) for i in range(len(t) - n + 1)}
    s = words(summary)
    return any(tuple(s[i:i + n]) in grams for i in range(len(s) - n + 1))


PROMPT = """You label posts on X for the·lu·thi, a strictly non-partisan monitor of Kenya's 2027 general election.
Apply this rulebook exactly:

{rules}

For each post you get its number, author (display name, @username, profile description, verified or not, followers),
views, whether it is a reply, and its text. Answer in JSON: {{"items": [{{"n": 1, "keep": true or false,
"skip_reason": "short reason when keep is false", "section": one of {sections}, "label": one of {labels},
"summary": "one neutral sentence of at most 200 characters in our own words, starting with a verb such as Claims,
Reports, Urges, Alleges, Quotes", "prominent": true when the author is a public figure (a named leader, official,
candidate or well-known commentator) or a media outlet}}]}}.
Never copy the post's wording into the summary, never repeat slurs or threats word for word, never add a verdict
beyond the label. Replies by bots or AI accounts (such as @grok), posts about other countries, adverts and general
commentary with no claim and no threat are skipped. Give every post a line, kept or not."""


class Watch:
    def __init__(self, env, fetch=http, dry_run=False):
        self.sb = env["SUPABASE_URL"].rstrip("/")
        self.key = env["SUPABASE_SERVICE_KEY"]
        self.oa = env["OPENAI_API_KEY"]
        self.client_id = env["X_CLIENT_ID"]
        self.client_secret = env.get("X_CLIENT_SECRET") or ""
        self.fetch, self.dry_run = fetch, dry_run
        self.access = None

    # ---------- Supabase ----------
    def _sbh(self, extra=None):
        h = {"apikey": self.key, "Authorization": "Bearer " + self.key}
        h.update(extra or {})
        return h

    def sb_get(self, path):
        return json.loads(self.fetch("GET", f"{self.sb}/rest/v1/{path}", self._sbh()) or b"[]")

    def sb_post(self, path, rows, prefer="resolution=merge-duplicates,return=minimal"):
        self.fetch("POST", f"{self.sb}/rest/v1/{path}", self._sbh({"Content-Type": "application/json", "Prefer": prefer}),
                   json.dumps(rows).encode())

    def known(self, ids):
        out = set()
        for k in range(0, len(ids), 80):
            chunk = ",".join(ids[k:k + 80])
            out |= {r["id"] for r in self.sb_get(f"x_watch_items?select=id&id=in.({chunk})")}
            out |= {r["id"] for r in self.sb_get(f"x_watch_seen?select=id&id=in.({chunk})")}
        return out

    def heartbeat(self, ok, detail):
        self.fetch("POST", f"{self.sb}/rest/v1/rpc/job_heartbeat", self._sbh({"Content-Type": "application/json"}),
                   json.dumps({"p_job": "x_watch", "p_ok": ok, "p_detail": detail[:300]}).encode())

    # ---------- X sign-in ----------
    def renew(self):
        rows = self.sb_get(f"x_api_tokens?select=refresh_token&name=eq.{TOKEN_NAME}")
        refresh = rows[0]["refresh_token"] if rows else None
        if not refresh:
            raise XError("No X sign-in stored yet: run the 'X sign-in' workflow (see docs/x-watch.md)")
        form = {"grant_type": "refresh_token", "refresh_token": refresh}
        h = {"Content-Type": "application/x-www-form-urlencoded"}
        if self.client_secret:
            h["Authorization"] = "Basic " + base64.b64encode(f"{self.client_id}:{self.client_secret}".encode()).decode()
        else:
            form["client_id"] = self.client_id
        tok = json.loads(self.fetch("POST", f"{X}/oauth2/token", h, urllib.parse.urlencode(form).encode()))
        self.access = tok["access_token"]
        if tok.get("refresh_token"):
            # X retires the old refresh token now, so the new one is saved before anything else can fail.
            last = None
            for _ in range(3):
                try:
                    self.sb_post("x_api_tokens?on_conflict=name", [{"name": TOKEN_NAME, "refresh_token": tok["refresh_token"],
                                                                     "renewed_at": dt.datetime.now(dt.timezone.utc).isoformat()}])
                    break
                except Exception as e:  # noqa: BLE001
                    last = e
            else:
                raise XError(f"Renewed the X sign-in but could not save it ({last}); run 'X sign-in' again")

    def x_get(self, path, params=None):
        q = ("?" + urllib.parse.urlencode(params)) if params else ""
        return json.loads(self.fetch("GET", f"{X}/{path}{q}", {"Authorization": "Bearer " + self.access}))

    # ---------- reading ----------
    def folder_ids(self, known_of):
        """Post ids in the folder, newest first; stops after a page where every post is already known."""
        me = self.x_get("users/me")["data"]["id"]
        ids, token, pages = [], None, 0
        while pages < MAX_PAGES:
            params = {"max_results": 100}
            if token:
                params["pagination_token"] = token
            page = self.x_get(f"users/{me}/bookmarks/folders/{FOLDER}", params)
            got = [str(p["id"]) for p in page.get("data") or []]
            ids += [i for i in got if i not in ids]
            pages += 1
            token = (page.get("meta") or {}).get("next_token")
            if not token or not got or not (set(got) - known_of(got)):
                break
        return ids

    def lookup(self, ids):
        posts, users = {}, {}
        for k in range(0, len(ids), 100):
            r = self.x_get("tweets", {"ids": ",".join(ids[k:k + 100]),
                                      "tweet.fields": "created_at,public_metrics,note_tweet,author_id,referenced_tweets,lang",
                                      "expansions": "author_id",
                                      "user.fields": "username,name,description,verified,public_metrics"})
            for u in (r.get("includes") or {}).get("users", []):
                users[u["id"]] = u
            for p in r.get("data") or []:
                posts[str(p["id"])] = p
        out = []
        for i in ids:
            p = posts.get(i)
            if not p:
                continue        # deleted, or from a private or suspended account
            u = users.get(p.get("author_id"), {})
            text = (p.get("note_tweet") or {}).get("text") or p.get("text") or ""
            out.append({"id": i, "text": text, "username": u.get("username"), "name": u.get("name") or "",
                        "description": u.get("description") or "", "verified": bool(u.get("verified")),
                        "followers": (u.get("public_metrics") or {}).get("followers_count"),
                        "views": (p.get("public_metrics") or {}).get("impression_count"),
                        "reply": any(r.get("type") == "replied_to" for r in p.get("referenced_tweets") or [])})
        return out

    # ---------- labelling ----------
    def label(self, posts):
        lines = []
        for n, p in enumerate(posts, 1):
            lines.append(f"{n}. author: {p['name']} (@{p['username']}); profile: {p['description'][:200]}; "
                         f"verified: {p['verified']}; followers: {p['followers']}; views: {p['views']}; "
                         f"reply: {p['reply']}\ntext: {p['text'][:2000]}")
        system = PROMPT.format(rules=rulebook(), sections=", ".join(SECTIONS), labels=", ".join(LABELS))
        body = {"model": MODEL, "temperature": 0, "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": "\n\n".join(lines)}]}
        out = json.loads(self.fetch("POST", "https://api.openai.com/v1/chat/completions",
                                    {"Authorization": "Bearer " + self.oa, "Content-Type": "application/json"},
                                    json.dumps(body).encode(), timeout=180))
        return {int(x.get("n", 0)): x for x in json.loads(out["choices"][0]["message"]["content"]).get("items", [])}

    def row(self, p, a):
        """The stored row, or (None, reason) when the post is skipped or held."""
        if not a:
            return None, "held: no answer from the AI"
        if not a.get("keep"):
            return None, "skipped: " + str(a.get("skip_reason") or "rulebook")[:120]
        section, label = a.get("section"), a.get("label")
        summary = re.sub(r"\s+", " ", str(a.get("summary") or "")).strip()
        if section not in SECTIONS or label not in LABELS or not summary:
            return None, "held: incomplete label"
        if len(summary) > 240 or copies_post(summary, p["text"]):
            return None, "held: summary too close to the post"
        views = p["views"] if isinstance(p["views"], int) else None
        keep_handle = bool(p["username"]) and ((views or 0) >= 1000 or bool(a.get("prominent")))
        handle = p["username"] if keep_handle else None
        url = f"https://x.com/{handle}/status/{p['id']}" if handle else f"https://x.com/i/web/status/{p['id']}"
        return {"id": p["id"], "url": url, "handle": handle, "posted_on": nairobi_date(p["id"]), "views": views,
                "section": section, "label": label, "summary": summary, "source": "auto", "reviewed": False}, "kept"

    # ---------- run ----------
    def run(self):
        self.renew()
        ids = self.folder_ids(self.known)
        if not ids:
            raise XError("Found no posts in the folder")
        new = [i for i in ids if i not in self.known(ids)]
        posts = self.lookup(new) if new else []
        stats = {"read": len(ids), "new": len(new), "added": 0, "skipped": 0, "held": 0, "gone": len(new) - len(posts),
                 "sections": {}}
        rows, seen = [], []
        for k in range(0, len(posts), 20):
            batch = posts[k:k + 20]
            answers = self.label(batch)
            for n, p in enumerate(batch, 1):
                r, why = self.row(p, answers.get(n))
                if r:
                    rows.append(r)
                    seen.append({"id": p["id"], "decision": "kept"})
                    stats["added"] += 1
                    key = f"{r['section']}/{r['label']}"
                    stats["sections"][key] = stats["sections"].get(key, 0) + 1
                elif why.startswith("skipped"):
                    seen.append({"id": p["id"], "decision": why[:160]})
                    stats["skipped"] += 1
                else:
                    stats["held"] += 1      # tried again next run
        seen += [{"id": i, "decision": "gone"} for i in new if i not in {p["id"] for p in posts}]
        if not self.dry_run:
            if rows:
                self.sb_post("x_watch_items?on_conflict=id", rows, "resolution=ignore-duplicates,return=minimal")
            if seen:
                self.sb_post("x_watch_seen?on_conflict=id", seen)
        return stats


def detail(stats):
    d = f"{stats['read']} read, {stats['new']} new, {stats['added']} added"
    if stats["skipped"]:
        d += f", {stats['skipped']} skipped"
    if stats["held"]:
        d += f", {stats['held']} held for the next run"
    return d


def main(argv):
    need = ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "OPENAI_API_KEY", "X_CLIENT_ID")
    missing = [k for k in need if not os.environ.get(k)]
    if missing:
        sys.exit("Not set: " + ", ".join(missing))
    w = Watch(os.environ, dry_run="--dry-run" in argv)
    try:
        stats = w.run()
    except Exception as e:  # noqa: BLE001
        msg = str(e)[:280]
        print("Failed:", msg)
        if not w.dry_run:
            try:
                w.heartbeat(False, msg)
            except Exception:  # noqa: BLE001
                pass
        return 1
    print(json.dumps(stats))
    if not w.dry_run:
        w.heartbeat(True, detail(stats))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
