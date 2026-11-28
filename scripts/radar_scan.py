#!/usr/bin/env python3
"""Radar scanner: election news for the live ticker on theluthi.org.

Searches Google News (Kenya edition) for each key response area, keeps items from
the last few days, tags each with a category, and upserts them into the Supabase
table `radar_items`, which the dashboards read every minute.

    python3 scripts/radar_scan.py --dry-run          # print what it would store
    SUPABASE_URL=... SUPABASE_SERVICE_KEY=... python3 scripts/radar_scan.py

Only headlines, outlet names, links and times are stored. Articles stay with their
publishers and the ticker links out to them.
"""
import argparse, hashlib, json, os, re, sys, time
import urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

UA = "Theluthi-radar/1.0 (+https://theluthi.org)"
MAX_AGE_H = 72
KEEP_DAYS = 30

# category -> search queries (Google News search syntax)
QUERIES = {
    "registration": ['IEBC "voter registration"', '"voter registration" Kenya', 'IEBC "register of voters"'],
    "id": ['"Maisha Namba" OR "ID cards" Kenya', '"national identity cards" Kenya registration'],
    "stations": ['IEBC "polling stations"', '"polling station" Kenya IEBC'],
    "disinfo": ['Kenya election disinformation', 'IEBC "fake" notice OR claims', 'Kenya "deepfake" politician'],
    "violence": ['Kenya political violence rally', 'NCIC "hate speech" Kenya', 'Kenya election violence'],
    "gender": ['"two-thirds gender" Kenya', 'women candidates Kenya 2027', '"women in politics" Kenya'],
    "nominations": ['Kenya party primaries 2027', 'ORPP political parties Kenya', 'Kenya by-election IEBC'],
    "iebc": ['IEBC commissioners', 'IEBC 2027 election'],
}
SW_QUERIES = {"iebc": ["IEBC uchaguzi"], "registration": ["IEBC usajili wapiga kura"]}

# Keyword rules refine the query's category (first match wins).
RULES = [
    ("disinfo", r"\b(fake|disinformation|misinformation|propaganda|deepfake|doctored|false claim|hoax|uongo)\b"),
    ("violence", r"\b(violence|violent|attack(ed)?|clash(es)?|teargas|goons|injured|killed|hate speech|incitement|ncic|threat(s|ened)?)\b"),
    ("id", r"\b(maisha namba|id cards?|identity cards?|nrb|registration of persons)\b"),
    ("stations", r"\b(polling (station|centre|center)s?|tallying centre)\b"),
    ("registration", r"\b(voter registration|register of voters|registered voters|enlist|usajili)\b"),
    ("gender", r"\b(women|woman|gender|two-thirds|female)\b"),
    ("nominations", r"\b(primar(y|ies)|nominations?|aspirants?|by-election|orpp|party tickets?)\b"),
]
RELEVANT = re.compile(r"\b(iebc|election|elections|electoral|vote|voters?|voting|poll(s|ing)?|ballot|campaigns?|aspirants?|candidates?|mps?|mcas?|governors?|senators?|party|parties|politic\w*|id cards?|maisha namba|ncic|uchaguzi|kura)\b", re.I)


def feed_url(q, lang="en"):
    params = {"q": f"{q} when:3d", "hl": "en-KE" if lang == "en" else "sw", "gl": "KE", "ceid": f"KE:{'en' if lang == 'en' else 'sw'}"}
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode(params)


def fetch(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            if i == tries - 1:
                print(f"  ! {e} for {url[:90]}", file=sys.stderr)
                return None
            time.sleep(2 * (i + 1))


def classify(title, default):
    t = title.lower()
    for cat, rx in RULES:
        if re.search(rx, t):
            return cat
    return default


def parse(xml_bytes, default_cat, lang="en", now=None):
    now = now or datetime.now(timezone.utc)
    out = []
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return out
    for it in root.iter("item"):
        raw = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        src_el = it.find("source")
        source = (src_el.text or "").strip() if src_el is not None else ""
        title = raw
        if source and title.endswith(" - " + source):
            title = title[: -len(source) - 3].strip()
        try:
            pub = parsedate_to_datetime(it.findtext("pubDate") or "")
            if pub.tzinfo is None:
                pub = pub.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            continue
        if not title or not link or now - pub > timedelta(hours=MAX_AGE_H) or pub - now > timedelta(hours=1):
            continue
        if not RELEVANT.search(title):
            continue
        key = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
        out.append({
            "id": hashlib.sha1(key.encode()).hexdigest()[:20],
            "url": link, "title": title[:300], "source": source[:120],
            "category": classify(title, default_cat),
            "published_at": pub.astimezone(timezone.utc).isoformat(), "lang": lang,
        })
    return out


def scan():
    items = {}
    jobs = [(c, q, "en") for c, qs in QUERIES.items() for q in qs] + [(c, q, "sw") for c, qs in SW_QUERIES.items() for q in qs]
    for cat, q, lang in jobs:
        data = fetch(feed_url(q, lang))
        if data:
            for x in parse(data, cat, lang):
                if x["id"] not in items or x["published_at"] < items[x["id"]]["published_at"]:
                    items[x["id"]] = x
        time.sleep(1)
    return sorted(items.values(), key=lambda x: x["published_at"], reverse=True)


def supabase(method, path, key, base, body=None, prefer=None):
    headers = {"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    if prefer:
        headers["Prefer"] = prefer
    req = urllib.request.Request(base.rstrip("/") + "/rest/v1/" + path, method=method, headers=headers,
                                 data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.status


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    items = scan()
    print(f"{len(items)} items in the last {MAX_AGE_H} h")
    for x in items[:15]:
        print(f"  [{x['category']}] {x['title']} · {x['source']}")
    if a.dry_run:
        return 0
    base, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_SERVICE_KEY")
    if not base or not key:
        print("SUPABASE_URL and SUPABASE_SERVICE_KEY are needed (or use --dry-run)", file=sys.stderr)
        return 2
    if items:
        supabase("POST", "radar_items?on_conflict=id", key, base, items, "resolution=ignore-duplicates,return=minimal")
    cutoff = (datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS)).isoformat()
    supabase("DELETE", "radar_items?published_at=lt." + urllib.parse.quote(cutoff), key, base)
    print("stored")
    return 0


if __name__ == "__main__":
    sys.exit(main())
