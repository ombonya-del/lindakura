#!/usr/bin/env python3
"""Fact-check feed: bring in independent fact-checkers' Kenya election fact-checks, in English and Kiswahili.

    python3 scripts/fact_checks.py            # uses SUPABASE_URL, SUPABASE_SERVICE_KEY, OPENAI_API_KEY

Every 3 hours (Supabase pg_cron 'theluthi-fact-checks' starts fact-checks.yml):
  1. read the newest items from Africa Check's fact-check listing and PesaCheck's feed;
  2. ask the AI which headlines are about Kenyan politics or elections (cheap, headlines only);
  3. for each new one, read the article and write, in our own words and in both languages, the claim, what the
     evidence shows, and a short alert;
  4. save it to fact_checks as published. Anything not about Kenya's elections is saved as 'skipped' so it is
     never read again. Editors can take any item down in the admin app.

Rules: only fact-checks published by the fact-checkers themselves; our own summaries, never their text; link back.
The GitHub log is public, so this prints counts only.
"""
import datetime as dt
import email.utils
import hashlib
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

MODEL = os.environ.get("FACT_CHECK_MODEL", "gpt-4o-mini")
UA = "Mozilla/5.0 (compatible; theluthi-factcheck/1.0; +https://theluthi.org)"
MAX_NEW = int(os.environ.get("FACT_CHECK_MAX_NEW", "12"))   # articles read per run, to bound cost
MAX_AGE_DAYS = 180                                            # ignore fact-checks older than this

AC_LINK = re.compile(r'href="(/fact-checks/(?:meta-programme-fact-checks|fbchecks|reports|spotchecks|blog)/[^"#?]+)"[^>]*>(.*?)</a>', re.S)
SEARCH = "Kenya (election OR IEBC OR fake OR poll OR candidate OR aspirant OR party)"


def bing(site):
    return "https://www.bing.com/news/search?format=rss&count=50&q=" + urllib.parse.quote(f"site:{site} {SEARCH}")


def google(site):
    return "https://news.google.com/rss/search?hl=en-KE&gl=KE&ceid=KE:en&q=" + urllib.parse.quote(f"site:{site} {SEARCH} when:60d")


# Each fact-checker: public routes tried in order until one gives items. The sites' own pages can turn away
# requests from cloud servers; the publishers' syndication feeds and news search feeds are the fallbacks.
SOURCES = [
    {"name": "Africa Check", "site": "africacheck.org", "routes": [
        ("listing", "https://africacheck.org/fact-checks"), ("search", bing("africacheck.org")), ("search", google("africacheck.org"))],
     "link": AC_LINK, "base": "https://africacheck.org"},
    {"name": "PesaCheck", "site": "pesacheck.org", "routes": [
        ("rss", "https://pesacheck.org/feed"), ("rss", "https://medium.com/feed/pesacheck"),
        ("search", bing("pesacheck.org")), ("search", google("pesacheck.org"))]},
]


def search_items(src, body):
    """Bing or Google News RSS -> items. Bing wraps the real link in url=; Google's links redirect in a browser."""
    out = []
    for it in ET.fromstring(body).iter("item"):
        link = (it.findtext("link") or "").strip()
        q = urllib.parse.parse_qs(urllib.parse.urlparse(link).query)
        if "bing.com" in link and q.get("url"):
            link = q["url"][0]
        title = re.sub(r"\s+[-|]\s+(Africa Check|PesaCheck|Medium)\s*$", "", (it.findtext("title") or "").strip())
        if not link.startswith("https://") or len(title) < 15:
            continue
        if "news.google.com" not in link and src["site"] not in urllib.parse.urlparse(link).netloc:
            continue
        pub = it.findtext("pubDate") or ""
        try:
            pub = email.utils.parsedate_to_datetime(pub).date().isoformat()
        except (TypeError, ValueError, IndexError):
            pub = ""
        out.append({"source": src["name"], "url": link if "news.google.com" in link else link.split("?")[0], "title": title, "published": pub})
    return out


TRIAGE = ("You help a non-partisan Kenyan election-monitoring desk. Below are fact-check headlines, numbered. "
          "Reply with JSON {\"keep\":[numbers]} listing ONLY those about Kenya's politics or elections: the IEBC, voter "
          "registration, voting, results, candidates, aspirants, parties, opinion polls, campaigns, political leaders "
          "or fake political news (e.g. doctored newspaper front pages, fake quotes or memos by Kenyan politicians). "
          "Leave out health, economy, crime, sport and other countries unless they are clearly about Kenya's elections.")

WRITE = """You write for KuraMaisha, a non-partisan app that helps young Kenyans spot election misinformation before the August 2027 general election. Below is a fact-check published by {source}. Summarise it IN YOUR OWN WORDS: never copy sentences from it.

Return ONLY JSON with these keys:
- "kenya_election": true if it is about Kenya's politics or elections, else false (then leave the rest empty).
- "verdict": FALSE, MISLEADING, TRUE or UNVERIFIED, matching the fact-checker's finding (fake, fabricated, altered, doctored, manipulated, AI-generated → FALSE; missing context or partly wrong → MISLEADING).
- "claim": the claim that circulated, as one neutral sentence (max 30 words). State it, don't judge it.
- "debunk": what the fact-checker found and who confirmed it, 1-2 sentences (max 45 words).
- "where": where it spread, a few words (e.g. "Facebook graphic", "TikTok video").
- "alert_t": a short headline for an alert (max 14 words), e.g. "No, X did not ..." or "That poll is fake".
- "alert_d": one sentence (max 30 words) saying what's wrong and what to check before sharing.
- "claim_sw", "debunk_sw", "alert_t_sw", "alert_d_sw": the same four, in natural, plain Kiswahili as used in Kenyan news.
- "published": the fact-check's publication date as YYYY-MM-DD if stated, else "".
Rules: strictly non-partisan; describe every party and politician the same way; no opinions; keep names of public figures, leave out private people; no facts that are not in the fact-check."""


def http(method, url, headers=None, data=None, timeout=60):
    h = {"User-Agent": UA}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def text_of(page):
    """Visible text of an article page, roughly: scripts, styles and tags removed."""
    s = re.sub(r"(?is)<(script|style|noscript|svg|header|footer|nav)\b.*?</\1>", " ", page)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def meta_date(page):
    m = re.search(r'(?:article:published_time|datePublished)"?\s*(?:content=|:)\s*"(\d{4}-\d{2}-\d{2})', page)
    if m:
        return m.group(1)
    m = re.search(r"Published on (\d{1,2} \w+ \d{4})", page)
    if m:
        try:
            return dt.datetime.strptime(m.group(1), "%d %B %Y").date().isoformat()
        except ValueError:
            pass
    return ""


def listing_items(src, page):
    out, seen = [], set()
    for href, inner in src["link"].findall(page):
        title = re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", inner))).strip()
        url = urllib.parse.urljoin(src["base"], href)
        if len(title) < 15 or url in seen:
            continue
        seen.add(url)
        out.append({"source": src["name"], "url": url, "title": title})
    return out


def rss_items(src, body):
    out = []
    root = ET.fromstring(body)
    ns = {"content": "http://purl.org/rss/1.0/modules/content/"}
    for it in root.iter("item"):
        url = (it.findtext("link") or "").split("?")[0].strip()
        title = (it.findtext("title") or "").strip()
        if not url or not title:
            continue
        pub = it.findtext("pubDate") or ""
        try:
            pub = dt.datetime.strptime(pub[:16].strip(), "%a, %d %b %Y").date().isoformat()
        except ValueError:
            pub = ""
        body_html = it.findtext("content:encoded", namespaces=ns) or it.findtext("description") or ""
        tags = " ".join(c.text or "" for c in it.findall("category"))
        out.append({"source": src["name"], "url": url, "title": title, "published": pub, "text": text_of(body_html), "tags": tags})
    return out


class Feed:
    def __init__(self, sb_url, sb_key, openai_key, fetch=http, today=None):
        self.sb, self.key, self.oa, self.fetch = sb_url.rstrip("/"), sb_key, openai_key, fetch
        self.today = today or dt.date.today()

    def _sbh(self, extra=None):
        h = {"apikey": self.key, "Authorization": "Bearer " + self.key}
        h.update(extra or {})
        return h

    def known(self, ids):
        if not ids:
            return set()
        q = "select=id&id=in.(" + ",".join(ids) + ")"
        return {r["id"] for r in json.loads(self.fetch("GET", f"{self.sb}/rest/v1/fact_checks?{q}", self._sbh()) or b"[]")}

    def save(self, rows):
        if rows:
            self.fetch("POST", f"{self.sb}/rest/v1/fact_checks?on_conflict=id",
                       self._sbh({"Content-Type": "application/json", "Prefer": "resolution=ignore-duplicates,return=minimal"}),
                       json.dumps(rows).encode())

    def ai(self, system, user, max_tokens=1200):
        body = {"model": MODEL, "temperature": 0, "max_tokens": max_tokens, "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        out = json.loads(self.fetch("POST", "https://api.openai.com/v1/chat/completions",
                                    {"Authorization": "Bearer " + self.oa, "Content-Type": "application/json"},
                                    json.dumps(body).encode(), timeout=120))
        return json.loads(out["choices"][0]["message"]["content"])

    def collect(self):
        """Each fact-checker's routes in order; the first that gives items is used. self.routes records what happened."""
        items, failed, self.routes = [], 0, {}
        for src in SOURCES:
            got, notes = [], []
            for kind, url in src["routes"]:
                try:
                    body = self.fetch("GET", url)
                    found = (listing_items(src, body.decode("utf-8", "replace")) if kind == "listing"
                             else rss_items(src, body) if kind == "rss" else search_items(src, body))
                    notes.append(f"{kind}:{len(found)}")
                    got += found
                    if got:
                        break
                except urllib.error.HTTPError as e:
                    notes.append(f"{kind}:HTTP {e.code}")
                except Exception as e:  # one route being down must not stop the others
                    notes.append(f"{kind}:{type(e).__name__}")
            self.routes[src["name"]] = notes
            if not got:
                failed += 1
            items += got
        uniq = {}
        for it in items:
            it["id"] = hashlib.sha256(it["url"].encode()).hexdigest()[:24]
            uniq.setdefault(it["id"], it)
        return list(uniq.values()), failed

    def run(self):
        items, failed = self.collect()
        known = set()
        ids = [i["id"] for i in items]
        for k in range(0, len(ids), 80):
            known |= self.known(ids[k:k + 80])
        new = [i for i in items if i["id"] not in known]
        stats = {"listed": len(items), "new": len(new), "sources_failed": failed, "published": 0, "skipped": 0, "errors": 0}
        if not new:
            return stats
        lines = "\n".join(f"{n}. {i['title']} {i.get('tags', '')}".strip() for n, i in enumerate(new, 1))
        keep = set(self.ai(TRIAGE, lines, 400).get("keep") or [])
        skipped = [i for n, i in enumerate(new, 1) if n not in keep]
        self.save([{"id": i["id"], "url": i["url"], "source": i["source"], "title": i["title"][:300], "status": "skipped"} for i in skipped])
        stats["skipped"] += len(skipped)
        for i in [i for n, i in enumerate(new, 1) if n in keep][:MAX_NEW]:
            try:
                row = self.write(i)
                self.save([row])
                stats["published" if row["status"] == "published" else "skipped"] += 1
            except Exception:
                stats["errors"] += 1
        return stats

    def write(self, i):
        text, published = i.get("text", ""), i.get("published", "")
        if len(text) < 300:
            try:
                page = self.fetch("GET", i["url"]).decode("utf-8", "replace")
                text, published = text_of(page), published or meta_date(page)
            except Exception:
                text = ""   # the article page turns us away: write from the headline only
        if len(text) < 300:
            text = ("ONLY THE HEADLINE IS AVAILABLE. Write the claim from the headline, and a debunk that says only what the "
                    f"headline says {i['source']} found. Do not add any detail that is not in the headline.")
        a = self.ai(WRITE.format(source=i["source"]), f"Headline: {i['title']}\nURL: {i['url']}\n\n{text[:9000]}")
        published = published or (a.get("published") or "")
        try:
            pub_date = dt.date.fromisoformat(published) if published else None
        except ValueError:
            pub_date = None
        clip = lambda k, n: (str(a.get(k) or "").strip()[:n]) or None
        ok = bool(a.get("kenya_election")) and clip("claim", 400) and clip("debunk", 600) and clip("claim_sw", 400)
        if pub_date and (self.today - pub_date).days > MAX_AGE_DAYS:
            ok = False
        verdict = str(a.get("verdict") or "").upper()
        return {"id": i["id"], "url": i["url"], "source": i["source"], "title": i["title"][:300],
                "published_on": pub_date.isoformat() if pub_date else None,
                "verdict": verdict if verdict in ("FALSE", "MISLEADING", "TRUE", "UNVERIFIED") else "FALSE",
                "claim": clip("claim", 400), "debunk": clip("debunk", 600), "claim_sw": clip("claim_sw", 400), "debunk_sw": clip("debunk_sw", 600),
                "alert_t": clip("alert_t", 160), "alert_d": clip("alert_d", 300), "alert_t_sw": clip("alert_t_sw", 160), "alert_d_sw": clip("alert_d_sw", 300),
                "where_seen": clip("where", 80), "status": "published" if ok else "skipped"}


def main():
    for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "OPENAI_API_KEY"):
        if not os.environ.get(k):
            sys.exit(f"{k} is not set")
    feed = Feed(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"], os.environ["OPENAI_API_KEY"])
    stats = feed.run()
    print(json.dumps(stats))
    print("Routes: " + json.dumps(feed.routes))
    if stats["sources_failed"] >= len(SOURCES):
        sys.exit("Every source failed: the fact-checkers' sites may have changed. Ask Claude to read this log.")


if __name__ == "__main__":
    main()
