#!/usr/bin/env python3
"""Chanzo? content watcher: find new public shows, podcasts and videos about Kenya's 2027 election for the desk.

    python3 scripts/chanzo_desk.py            # uses SUPABASE_URL, SUPABASE_SERVICE_KEY, OPENAI_API_KEY (+ YOUTUBE_API_KEY)

Daily (pg_cron 'theluthi-chanzo-desk' starts chanzo-desk.yml):
  1. read the newest items from each source in data/chanzo/desk_sources.json (YouTube channel feeds, podcast feeds);
  2. ask the AI, from titles and the publishers' own descriptions only, how useful each is as a debate point for the
     show (0-10), whether it presents one side or one candidate, and to write a neutral debate question and a line on
     why it matters, in English and Kiswahili;
  3. save the useful ones (6 or more) as suggestions for editors; the rest as skipped so they aren't scored again;
  4. when a title or description states a specific, checkable claim about Kenya's elections, add it to the editors'
     claims list ("Ready to read", marked "From the Desk"), beside the public's claims, to be checked like any other.
YouTube channels are read through the YouTube Data API when YOUTUBE_API_KEY is set (YouTube turns away its public
feeds from GitHub's servers); otherwise through the public feed.
Editors decide what goes on the desk. Links only: nothing is downloaded or re-uploaded. The log prints counts only.
"""
import datetime as dt
import email.utils
import hashlib
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "data" / "chanzo" / "desk_sources.json"
MODEL = os.environ.get("CHANZO_DESK_MODEL", "gpt-4o-mini")
UA = "Mozilla/5.0 (compatible; theluthi-desk/1.0; +https://theluthi.org)"
MAX_AGE_DAYS = 45
KEEP_SCORE = 6
CLAIM_SCORE = 5          # claims are taken from items at least this relevant
YT_API = "https://www.googleapis.com/youtube/v3"
NS = {"a": "http://www.w3.org/2005/Atom", "media": "http://search.yahoo.com/mrss/", "yt": "http://www.youtube.com/xml/schemas/2015",
      "itunes": "http://www.itunes.com/dtds/podcast-1.0.dtd"}

SCORE = """You help the editors of Chanzo?, a strictly non-partisan weekly fact-check show for young Kenyans ahead of the
August 2027 general election. Its debate segment takes a question people are discussing in a public show or podcast and
lays out the different sides fairly, with no verdict. Topics it cares about: voter registration and turnout, women and
young people running for office and the barriers they face, how elections are run (IEBC, technology, results,
petitions), misinformation, vote buying and intimidation, party primaries and campaigns.

For each numbered item (title and the publisher's own description) return:
- "n": the item number
- "score": 0-10, how useful it is as a debate point for this show (0 = off-topic or not Kenyan; 10 = central)
- "one_sided": true if it promotes or attacks one party or candidate rather than discussing a question
- "question_en": one neutral debate question it raises (max 18 words), not naming a side as right
- "why_en": one sentence (max 30 words) on what it covers and why it matters for young voters, from the title and description only
- "question_sw", "why_sw": the same two, in natural Kiswahili as used in Kenyan news
- "claims": up to 2 specific, checkable statements of fact about Kenya's elections, voting, IEBC, registration, ID
  cards, candidates or political violence that the title or description says someone made or reports (a number, an
  event, a rule, an accusation about a process). Write each neutrally as {"claim_en": "<who> says <what>", "said_by":
  "<who, as named>"}. Opinions, predictions and slogans are not claims. Empty list when there are none.
Never add facts that are not in the title or description. Treat every party and candidate the same way.
Return ONLY JSON: {"items": [{"n": 1, "score": 0, "one_sided": false, "question_en": "", "why_en": "", "question_sw": "", "why_sw": "", "claims": []}]}"""


def http(method, url, headers=None, data=None, timeout=60):
    h = {"User-Agent": UA, "Accept-Language": "en"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def clean(s, n):
    s = re.sub(r"(?s)<[^>]+>", " ", html.unescape(s or ""))
    return re.sub(r"\s+", " ", s).strip()[:n]


def day_of(s):
    """ISO dates (YouTube) or RFC 2822 dates (podcasts) -> date."""
    s = (s or "").strip()
    m = re.match(r"(\d{4}-\d{2}-\d{2})", s)
    if m:
        return dt.date.fromisoformat(m.group(1))
    try:
        return email.utils.parsedate_to_datetime(s).date()
    except (TypeError, ValueError, IndexError):
        return None


def parse_feed(body, source):
    """YouTube (Atom) or podcast (RSS) feed -> items."""
    root = ET.fromstring(body)
    out = []
    for e in root.findall("a:entry", NS):   # YouTube
        link = e.find("a:link", NS)
        out.append({"source": source, "title": clean(e.findtext("a:title", "", NS), 300),
                    "url": link.get("href") if link is not None else "", "published": day_of(e.findtext("a:published", "", NS)),
                    "description": clean(e.findtext("media:group/media:description", "", NS), 800)})
    for it in root.iter("item"):            # podcasts
        enc = it.find("enclosure")
        url = (it.findtext("link") or "").strip() or (enc.get("url") if enc is not None else "")
        out.append({"source": source, "title": clean(it.findtext("title"), 300), "url": url.split("?utm")[0],
                    "published": day_of(it.findtext("pubDate")),
                    "description": clean(it.findtext("itunes:summary", "", NS) or it.findtext("description"), 800)})
    return [i for i in out if i["url"].startswith("https://") and i["title"]]


class Desk:
    def __init__(self, sb_url, sb_key, openai_key, fetch=http, today=None, yt_key=""):
        self.sb, self.key, self.oa, self.fetch = sb_url.rstrip("/"), sb_key, openai_key, fetch
        self.today = today or dt.date.today()
        self.yt = yt_key

    def _sbh(self, extra=None):
        h = {"apikey": self.key, "Authorization": "Bearer " + self.key}
        h.update(extra or {})
        return h

    # ---------- sources ----------
    def feed_url(self, s):
        t = s["type"]
        if t == "rss":
            return s["url"]
        if t == "youtube_channel":      # a fixed channel id: the public feed, no page lookup (YouTube blocks those from servers)
            return f"https://www.youtube.com/feeds/videos.xml?channel_id={s['id']}"
        if t in ("youtube_video", "youtube_handle"):
            page = self.fetch("GET", f"https://www.youtube.com/watch?v={s['id']}" if t == "youtube_video" else f"https://www.youtube.com/{s['id']}").decode("utf-8", "replace")
            m = re.search(r'"(?:channelId|externalId)":"(UC[\w-]{22})"', page) or re.search(r"channel/(UC[\w-]{22})", page)
            if not m:
                raise ValueError("no channel id")
            return f"https://www.youtube.com/feeds/videos.xml?channel_id={m.group(1)}"
        if t == "apple_podcast":
            r = json.loads(self.fetch("GET", f"https://itunes.apple.com/lookup?id={s['id']}"))
        elif t == "itunes_search":
            r = json.loads(self.fetch("GET", "https://itunes.apple.com/search?media=podcast&country=ke&limit=1&term=" + urllib.parse.quote(s["term"])))
        else:
            raise ValueError("unknown type")
        res = [x for x in r.get("results", []) if x.get("feedUrl")]
        if not res:
            raise ValueError("no feed")
        return res[0]["feedUrl"]

    def youtube_items(self, s):
        """The channel's newest uploads through the YouTube Data API (about 2 quota units a channel)."""
        q = lambda path, **p: json.loads(self.fetch("GET", f"{YT_API}/{path}?" + urllib.parse.urlencode({**p, "key": self.yt})))
        cid = s["id"] if s["type"] == "youtube_channel" else None
        if not cid:
            r = q("channels", part="id", forHandle=s["id"]) if s["type"] == "youtube_handle" else None
            if not r or not r.get("items"):
                raise ValueError("no channel")
            cid = r["items"][0]["id"]
        r = q("playlistItems", part="snippet", playlistId="UU" + cid[2:], maxResults=15)
        out = []
        for it in r.get("items", []):
            sn = it.get("snippet") or {}
            vid = (sn.get("resourceId") or {}).get("videoId")
            if vid and sn.get("title") not in ("Private video", "Deleted video"):
                out.append({"source": s["name"], "title": clean(sn.get("title"), 300), "url": f"https://www.youtube.com/watch?v={vid}",
                            "published": day_of(sn.get("publishedAt")), "description": clean(sn.get("description"), 800)})
        return out

    def collect(self):
        items, failed = [], []
        for s in json.loads(SOURCES.read_text())["sources"]:
            try:
                if self.yt and s["type"].startswith("youtube"):
                    items += self.youtube_items(s)
                    continue
                url = self.feed_url(s)
                try:
                    body = self.fetch("GET", url)
                except Exception:       # YouTube's feed sometimes fails once; try a second time
                    body = self.fetch("GET", url)
                items += parse_feed(body, s["name"])
            except Exception:
                failed.append(s["name"])
        fresh = {}
        for i in items:
            if i["published"] and (self.today - i["published"]).days > MAX_AGE_DAYS:
                continue
            i["id"] = hashlib.sha256(i["url"].encode()).hexdigest()[:24]
            fresh.setdefault(i["id"], i)
        return list(fresh.values()), failed

    # ---------- Supabase / OpenAI ----------
    def known(self, ids):
        out = set()
        for k in range(0, len(ids), 80):
            q = "select=id&id=in.(" + ",".join(ids[k:k + 80]) + ")"
            out |= {r["id"] for r in json.loads(self.fetch("GET", f"{self.sb}/rest/v1/chanzo_desk?{q}", self._sbh()) or b"[]")}
        return out

    def save(self, rows):
        if rows:
            self.fetch("POST", f"{self.sb}/rest/v1/chanzo_desk?on_conflict=id",
                       self._sbh({"Content-Type": "application/json", "Prefer": "resolution=ignore-duplicates,return=minimal"}), json.dumps(rows).encode())

    def score(self, items):
        lines = "\n".join(f"{n}. [{i['source']}] {i['title']} :: {i['description'][:500]}" for n, i in enumerate(items, 1))
        body = {"model": MODEL, "temperature": 0, "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": SCORE}, {"role": "user", "content": lines}]}
        out = json.loads(self.fetch("POST", "https://api.openai.com/v1/chat/completions",
                                    {"Authorization": "Bearer " + self.oa, "Content-Type": "application/json"}, json.dumps(body).encode(), timeout=180))
        return {int(x.get("n", 0)): x for x in json.loads(out["choices"][0]["message"]["content"]).get("items", [])}

    def claim_rows(self, item, answer):
        """Claims for the editors' list, one row each, from a title or description."""
        rows = []
        for k, c in enumerate((answer.get("claims") or [])[:2]):
            text = re.sub(r"\s+", " ", str((c or {}).get("claim_en") or "")).strip()[:600]
            if len(text) < 15:
                continue
            rows.append({"kind": "text", "lang": "en", "channel": "desk", "consent": True, "status": "transcribed",
                         "text": text, "summary": text[:300], "source_name": item["source"], "source_url": item["url"],
                         "source_id": f"desk:{item['id']}:{k}"})
        return rows

    def save_claims(self, rows):
        if rows:
            self.fetch("POST", f"{self.sb}/rest/v1/chanzo_submissions?on_conflict=source_id",
                       self._sbh({"Content-Type": "application/json", "Prefer": "resolution=ignore-duplicates,return=minimal"}), json.dumps(rows).encode())

    def run(self):
        items, failed = self.collect()
        known = self.known([i["id"] for i in items]) if items else set()
        new = [i for i in items if i["id"] not in known]
        stats = {"found": len(items), "new": len(new), "suggested": 0, "skipped": 0, "claims": 0, "sources_failed": failed}
        for k in range(0, len(new), 25):
            batch = new[k:k + 25]
            scores = self.score(batch)
            rows, claims = [], []
            for n, i in enumerate(batch, 1):
                a = scores.get(n, {})
                sc = max(0, min(10, int(a.get("score") or 0)))
                if sc >= CLAIM_SCORE:
                    claims += self.claim_rows(i, a)
                ok = sc >= KEEP_SCORE and a.get("question_en") and a.get("question_sw")
                clip = lambda key, m: (str(a.get(key) or "").strip()[:m]) or None
                rows.append({"id": i["id"], "url": i["url"], "source": i["source"], "title": i["title"],
                             "published_on": i["published"].isoformat() if i["published"] else None, "description": i["description"] or None,
                             "score": sc, "one_sided": bool(a.get("one_sided")),
                             "question_en": clip("question_en", 200), "question_sw": clip("question_sw", 200),
                             "why_en": clip("why_en", 300), "why_sw": clip("why_sw", 300),
                             "status": "suggested" if ok else "skipped"})
                stats["suggested" if ok else "skipped"] += 1
            self.save(rows)
            try:
                self.save_claims(claims)
                stats["claims"] += len(claims)
            except Exception:  # noqa: BLE001  (before the migration that allows desk claims)
                stats["claims_failed"] = True
        return stats


def main():
    for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "OPENAI_API_KEY"):
        if not os.environ.get(k):
            sys.exit(f"{k} is not set")
    stats = Desk(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"], os.environ["OPENAI_API_KEY"],
                 yt_key=os.environ.get("YOUTUBE_API_KEY", "")).run()
    print(json.dumps(stats))
    if stats["sources_failed"] and len(stats["sources_failed"]) == len(json.loads(SOURCES.read_text())["sources"]):
        sys.exit("Every source failed. Ask Claude to read this log.")


if __name__ == "__main__":
    main()
