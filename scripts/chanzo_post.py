#!/usr/bin/env python3
"""Post Chanzo? clips to X and Instagram through their APIs, without the Mac.

    python3 scripts/chanzo_post.py            # SUPABASE_URL, SUPABASE_SERVICE_KEY, X_CLIENT_ID (+ X_CLIENT_SECRET), IG_ACCESS_TOKEN
    python3 scripts/chanzo_post.py --dry-run  # lists what would be posted, posts nothing

Twice a day (Supabase pg_cron 'theluthi-chanzo-post' starts chanzo-post.yml), before the morning Chrome run:
  1. find clips of episodes published in the last 14 days that have a video and post texts;
  2. skip every clip already recorded for that platform in chanzo_social_posts (by this job, the Chrome run or an editor);
  3. X (@Chanzo_KE): upload the video in chunks, wait for X to process it, post the clip's X text with it;
     Instagram (@chanzoke): hand Instagram a one-hour signed link to the video, wait for the Reel, publish it with
     the clip's Instagram caption;
  4. record each link in chanzo_social_posts, so the admin app shows it and nothing is posted twice;
  5. report to the admin app's Health screen (job 'chanzo_post'). A failed post emails the editors.

English first, then Kiswahili, then Sheng; at most 6 posts per platform per run, the rest next run.
Platforms without a sign-in are left to the Chrome run and reported as not connected. Every caption already carries
the AI-voices note. YouTube and TikTok stay with the Chrome run until their API audits are approved.
The GitHub log is public, so this prints counts only.
"""
import base64
import datetime as dt
import json
import os
import sys
import time
import urllib.parse
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from x_watch import X, XError, http  # noqa: E402

IG = "https://graph.instagram.com/v25.0"
BUCKET = "chanzo-episodes"
LANG_ORDER = {"en": 0, "sw": 1, "sheng": 2}
PER_RUN = 6
DAYS = 14
# Episodes published before this job went live were posted by the Chrome run; their links aren't all recorded, so
# this job leaves them alone rather than risk posting them twice.
START = dt.datetime(2026, 12, 30, 12, 0, tzinfo=dt.timezone.utc)
CHUNK = 4 * 1024 * 1024
IG_REFRESH_AFTER = dt.timedelta(days=20)   # long-lived Instagram tokens last 60 days


def multipart(fields, files):
    b = "----chanzo" + uuid.uuid4().hex
    out = b""
    for k, v in fields.items():
        out += f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
    for k, (name, data, ctype) in files.items():
        out += f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{name}\"\r\nContent-Type: {ctype}\r\n\r\n".encode() + data + b"\r\n"
    return out + f"--{b}--\r\n".encode(), "multipart/form-data; boundary=" + b


class Poster:
    def __init__(self, env, fetch=http, sleep=time.sleep, dry_run=False, now=None):
        self.sb, self.key = env["SUPABASE_URL"].rstrip("/"), env["SUPABASE_SERVICE_KEY"]
        self.client_id, self.client_secret = env.get("X_CLIENT_ID") or "", env.get("X_CLIENT_SECRET") or ""
        self.ig_seed = env.get("IG_ACCESS_TOKEN") or ""
        self.fetch, self.sleep, self.dry_run = fetch, sleep, dry_run
        self.now = now or dt.datetime.now(dt.timezone.utc)
        self.platforms = [p.strip() for p in (env.get("CHANZO_POST_PLATFORMS") or "x,instagram").split(",") if p.strip()]
        self.x_token = self.ig_token = self.ig_user = None

    # ---------- Supabase ----------
    def _h(self, extra=None):
        h = {"apikey": self.key, "Authorization": "Bearer " + self.key}
        h.update(extra or {})
        return h

    def sb_get(self, path):
        return json.loads(self.fetch("GET", f"{self.sb}/rest/v1/{path}", self._h()) or b"[]")

    def sb_post(self, path, rows, prefer="resolution=merge-duplicates,return=minimal"):
        self.fetch("POST", f"{self.sb}/rest/v1/{path}", self._h({"Content-Type": "application/json", "Prefer": prefer}), json.dumps(rows).encode())

    def token_row(self, name):
        rows = self.sb_get(f"x_api_tokens?select=refresh_token,renewed_at&name=eq.{name}")
        return rows[0] if rows else {}

    def save_token(self, name, value):
        for _ in range(3):
            try:
                self.sb_post("x_api_tokens?on_conflict=name", [{"name": name, "refresh_token": value, "renewed_at": self.now.isoformat()}])
                return
            except Exception:  # noqa: BLE001
                continue
        raise XError(f"Renewed the {name} sign-in but could not save it; sign in again")

    def heartbeat(self, ok, detail):
        self.fetch("POST", f"{self.sb}/rest/v1/rpc/job_heartbeat", self._h({"Content-Type": "application/json"}),
                   json.dumps({"p_job": "chanzo_post", "p_ok": ok, "p_detail": detail[:300]}).encode())

    # ---------- what to post ----------
    def todo(self):
        since = max(self.now - dt.timedelta(days=DAYS), START).isoformat()
        eps = self.sb_get(f"chanzo_episodes?status=eq.published&published_at=gte.{urllib.parse.quote(since)}"
                          "&select=id,number,clips,published_at&order=published_at.asc")
        if not eps:
            return []
        ids = ",".join(e["id"] for e in eps)
        done = {(r["episode"], r["item"], r["platform"]) for r in self.sb_get(f"chanzo_social_posts?select=episode,item,platform&episode=in.({ids})")}
        out = []
        for e in eps:
            for c in e.get("clips") or []:
                if not c.get("video") or not c.get("post") or not c.get("n"):
                    continue
                item = f"clip-{c['n']}-{c['lang']}"
                for p in self.platforms:
                    text = (c["post"].get(p) or {}).get("text" if p == "x" else "caption")
                    if text and (e["id"], item, p) not in done:
                        out.append({"episode": e["id"], "number": e.get("number"), "item": item, "platform": p,
                                    "lang": c["lang"], "n": c["n"], "video": c["video"], "text": text})
        out.sort(key=lambda t: (LANG_ORDER.get(t["lang"], 9), t["number"] or 0, t["n"]))
        return out

    def video(self, path):
        return self.fetch("GET", f"{self.sb}/storage/v1/object/{BUCKET}/{urllib.parse.quote(path)}", self._h(), timeout=300)

    def signed_url(self, path):
        r = json.loads(self.fetch("POST", f"{self.sb}/storage/v1/object/sign/{BUCKET}/{urllib.parse.quote(path)}",
                                  self._h({"Content-Type": "application/json"}), json.dumps({"expiresIn": 3600}).encode()))
        return self.sb + "/storage/v1" + r["signedURL"]

    # ---------- X ----------
    def x_connect(self):
        refresh = self.token_row("chanzo").get("refresh_token")
        if not refresh or not self.client_id:
            return False
        form = {"grant_type": "refresh_token", "refresh_token": refresh}
        h = {"Content-Type": "application/x-www-form-urlencoded"}
        if self.client_secret:
            h["Authorization"] = "Basic " + base64.b64encode(f"{self.client_id}:{self.client_secret}".encode()).decode()
        else:
            form["client_id"] = self.client_id
        tok = json.loads(self.fetch("POST", f"{X}/oauth2/token", h, urllib.parse.urlencode(form).encode()))
        self.x_token = tok["access_token"]
        if tok.get("refresh_token"):
            self.save_token("chanzo", tok["refresh_token"])     # X retires the old one now
        return True

    def x_post(self, t):
        auth = {"Authorization": "Bearer " + self.x_token}
        data = self.video(t["video"])
        init = json.loads(self.fetch("POST", f"{X}/media/upload/initialize", {**auth, "Content-Type": "application/json"},
                                     json.dumps({"media_type": "video/mp4", "total_bytes": len(data), "media_category": "tweet_video"}).encode()))
        mid = init["data"]["id"]
        for i in range(0, len(data), CHUNK):
            body, ctype = multipart({"segment_index": i // CHUNK}, {"media": ("clip.mp4", data[i:i + CHUNK], "application/octet-stream")})
            self.fetch("POST", f"{X}/media/upload/{mid}/append", {**auth, "Content-Type": ctype}, body, timeout=300)
        info = json.loads(self.fetch("POST", f"{X}/media/upload/{mid}/finalize", auth) or b"{}").get("data", {}).get("processing_info")
        for _ in range(30):
            if not info or info.get("state") == "succeeded":
                break
            if info.get("state") == "failed":
                raise XError("X could not process the video")
            self.sleep(max(2, int(info.get("check_after_secs") or 5)))
            info = json.loads(self.fetch("GET", f"{X}/media/upload?command=STATUS&media_id={mid}", auth)).get("data", {}).get("processing_info")
        else:
            raise XError("X took too long to process the video")
        r = json.loads(self.fetch("POST", f"{X}/tweets", {**auth, "Content-Type": "application/json"},
                                  json.dumps({"text": t["text"], "media": {"media_ids": [str(mid)]}}).encode()))
        return f"https://x.com/Chanzo_KE/status/{r['data']['id']}"

    # ---------- Instagram ----------
    def ig_connect(self):
        row = self.token_row("chanzo_instagram")
        tok = row.get("refresh_token") or self.ig_seed
        if not tok:
            return False
        renewed = row.get("renewed_at")
        stale = not renewed or self.now - dt.datetime.fromisoformat(renewed.replace("Z", "+00:00")) > IG_REFRESH_AFTER
        if stale:
            r = json.loads(self.fetch("GET", "https://graph.instagram.com/refresh_access_token?" +
                                      urllib.parse.urlencode({"grant_type": "ig_refresh_token", "access_token": tok})))
            tok = r["access_token"]
            self.save_token("chanzo_instagram", tok)
        self.ig_token = tok
        me = json.loads(self.fetch("GET", f"{IG}/me?fields=user_id,username", {"Authorization": "Bearer " + tok}))
        self.ig_user = me.get("user_id") or me.get("id")
        return True

    def ig_post(self, t):
        auth = {"Authorization": "Bearer " + self.ig_token}
        c = json.loads(self.fetch("POST", f"{IG}/{self.ig_user}/media", {**auth, "Content-Type": "application/json"},
                                  json.dumps({"media_type": "REELS", "video_url": self.signed_url(t["video"]),
                                              "caption": t["text"], "share_to_feed": True}).encode()))
        cid = c["id"]
        for _ in range(20):                         # Instagram asks for at most once a minute, up to five minutes
            self.sleep(20)
            st = json.loads(self.fetch("GET", f"{IG}/{cid}?fields=status_code", auth)).get("status_code")
            if st == "FINISHED":
                break
            if st in ("ERROR", "EXPIRED"):
                raise XError(f"Instagram could not prepare the Reel ({st})")
        else:
            raise XError("Instagram took too long to prepare the Reel")
        mid = json.loads(self.fetch("POST", f"{IG}/{self.ig_user}/media_publish", {**auth, "Content-Type": "application/json"},
                                    json.dumps({"creation_id": cid}).encode()))["id"]
        link = json.loads(self.fetch("GET", f"{IG}/{mid}?fields=permalink", auth)).get("permalink")
        return link or "https://www.instagram.com/chanzoke/"

    # ---------- run ----------
    def run(self):
        todo = self.todo()
        stats = {"waiting": len(todo), "posted": {}, "failed": {}, "not_connected": [], "left": 0}
        if self.dry_run or not todo:
            stats["plan"] = [f"{t['platform']}:episode-{t['number']}:{t['item']}" for t in todo]
            return stats
        live = {}
        for p, connect in (("x", self.x_connect), ("instagram", self.ig_connect)):
            if p not in self.platforms or not any(t["platform"] == p for t in todo):
                continue
            try:
                live[p] = connect()
            except Exception as e:  # noqa: BLE001
                live[p] = False
                stats["failed"][p] = f"sign-in: {str(e)[:120]}"
            if live[p] is False and p not in stats["failed"]:
                stats["not_connected"].append(p)
        count = {}
        for t in todo:
            p = t["platform"]
            if not live.get(p) or p in stats["failed"]:
                continue        # after a failure, that platform waits for the next run
            if count.get(p, 0) >= PER_RUN:
                stats["left"] += 1
                continue
            count[p] = count.get(p, 0) + 1
            try:
                url = self.x_post(t) if p == "x" else self.ig_post(t)
            except Exception as e:  # noqa: BLE001
                stats["failed"][p] = str(e)[:160]
                continue
            self.sb_post("chanzo_social_posts?on_conflict=episode,item,platform",
                         [{"episode": t["episode"], "item": t["item"], "platform": p, "url": url, "posted_by": "chanzo-post (API)"}])
            stats["posted"][p] = stats["posted"].get(p, 0) + 1
        return stats


def detail(stats):
    parts = [f"{p} {n}" for p, n in stats["posted"].items()]
    d = ("posted: " + ", ".join(parts)) if parts else "nothing new to post" if not stats["waiting"] else "nothing posted"
    if stats["left"]:
        d += f"; {stats['left']} left for the next run"
    if stats["not_connected"]:
        d += "; not connected yet: " + ", ".join(stats["not_connected"])
    if stats["failed"]:
        d += "; failed: " + "; ".join(f"{p}: {m}" for p, m in stats["failed"].items())
    return d


def main(argv):
    for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY"):
        if not os.environ.get(k):
            sys.exit(f"{k} is not set")
    p = Poster(os.environ, dry_run="--dry-run" in argv)
    try:
        stats = p.run()
    except Exception as e:  # noqa: BLE001
        print("Failed:", str(e)[:280])
        if not p.dry_run:
            try:
                p.heartbeat(False, str(e))
            except Exception:  # noqa: BLE001
                pass
        return 1
    print(json.dumps({k: v for k, v in stats.items() if k != "plan"}))
    for line in stats.get("plan", []):
        print("would post", line)           # platform, episode number and clip only: nothing private
    if not p.dry_run:
        p.heartbeat(not stats["failed"], detail(stats))
    return 1 if stats["failed"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
