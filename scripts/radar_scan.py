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
import argparse, hashlib, json, math, os, re, sys, time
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

# Every headline is tagged from its own words, never from the query that found it:
# Google News search is loose, so a query for "women candidates" also returns ICC
# judges and opinion polls. Rules run in order and the first match wins. A relevant
# headline that matches none of them is "politics" (general 2027 race news): it
# shows on the ticker but does not count towards any integrity index.
RULES = [
    ("disinfo", r"\b(fake|disinformation|misinformation|propaganda|deepfake|doctored|false claims?|hoax|uongo|rig|rigged|rigging|stolen (vote|election)s?)\b"),
    ("violence", r"\b(violence|violent|teargas|tear gas|goons|gangs?|militias?|injured|killed|shot dead|stoned|chaos|disrupted|hate speech|incitement|ncic|intimidat\w*|(supporters|youths|rivals?|aspirants) clash\w*|clash(es|ed)? (at|in|during) )"),
    ("id", r"\b(maisha namba|id cards?|identity cards?|nrb|registration of persons)\b"),
    ("stations", r"\b(polling (station|centre|center)s?|ballot (papers?|boxes?))\b"),
    ("results", r"\b(tallying|tally|forms? 34[abc]|livestream\w*|results transmission|transmi(t|ssion) of results)\b"),
    ("registration", r"\b(voter registration|register of voters|voters'? register|registered voters|registration of voters|usajili)\b"),
    ("gender", r"\b((women|woman|female) (leaders?|candidates?|aspirants?|politicians?|mps|mcas|representatives?|reps?|in politics|in leadership)|two-thirds|gender (rule|principle|parity|bill|quota))\b"),
    ("nominations", r"\b(primar(y|ies)|nominations?|aspirants?|by-elections?|orpp|party tickets?|running mate|vie|vying|contest|running for|eyes? [\w' ]{0,25}seat|(joins?|quits?|launch\w*|forms?|new) [\w' ]{0,25}party|defect\w*|(drops?|abandons?|quits?) [\w' ]{0,25}(bid|race|quest))"),
    ("iebc", r"\b(iebc|kiems|smartmatic)\b"),
]
# A headline is kept only if it is about Kenya's elections ...
RELEVANT = re.compile(r"\b(iebc|elections?|electoral|re-?election|by-elections?|vote|voters?|voting|polls?|ballot|aspirants?|candidates?|candidacy|presidential|running mate|primaries|nominations?|(ahead of|before|in|for|by) (the )?2027(?![/-]\d)|2027 (polls?|elections?|general election|race|politics|vote|bid|ticket|state house|succession)|uchaguzi|kura|maisha namba|id cards?|ncic|tallying|kiems|orpp"
                      r"|women in (politics|leadership)|two-thirds gender|bid|seats?|contest|running for|vie|vying|defect\w*|(joins?|quits?|launch\w*|unveils?|forms?|new) [\w' ]{0,25}party|party (officials|tickets?|leaders?|line-up))\b", re.I)
# ... and not about another country's vote or an election to some other body.
EXCLUDE = re.compile(r"\b(icc|international criminal court|judge-elect|njoki|nigeria\w*|uganda\w*|tanzania\w*|south sudan\w*|ethiopia\w*|somalia|trump|u\.?s\. (election|midterms)|gender-based violence|gbv|grade 10|jamb|utme|kcse|kcpe|kjsea|unesco|miss \w+|fkf|lsk elections?|student (union|elections?)|india\w*|iit\w*|mba|cbse|jee|neet|admissions? (rules|criteria|process|cycle|policy))\b", re.I)


def classify(title):
    t = title.lower()
    for cat, rx in RULES:
        if re.search(rx, t):
            return cat
    return "politics"


def relevant(title):
    return bool(RELEVANT.search(title)) and not EXCLUDE.search(title)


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


def clean_title(title):
    """Drop site taglines such as ' | Chagua | Know | Choose | Vote'."""
    return re.sub(r"(\s+\|\s+[^|]{1,30}){2,}$", "", title).strip()


# Words that say nothing about which story a headline is: every headline has them.
GENERIC = set("""a an the and or of to in on at for by with from as is are was were be been it its this that
these those after over under into about amid ahead before against after new latest says said say tells
kenya kenyan kenyans 2027 election elections poll polls vote votes general his her their he she they
we you i will would can could should may might not no yes who what why how when where watch live""".split())
DUP_WINDOW_H = 48


def tokens(title):
    words = re.findall(r"[a-z0-9]+", clean_title(title).lower().replace("infortrak", "infotrak"))
    out = set()
    for w in words:
        if w in GENERIC or len(w) < 2:
            continue
        for suf in ("ing", "es", "s"):
            if len(w) > 4 and w.endswith(suf):
                w = w[: -len(suf)]
                break
        out.add(w)
    return out


def same_story(a, b, w):
    """Two headlines tell the same story when the words they share carry most of the weight
    of the shorter one. Rare words (names, places) weigh more than common ones (IEBC, Ruto),
    so two different Gachagua-and-IEBC stories are not merged. Tuned on real
    stored headlines: 0.5 merges reworded copies while keeping follow-ups apart."""
    shared = a & b
    if len(shared) < 3:
        return False
    return sum(w[x] for x in shared) / max(1e-9, min(sum(w[x] for x in a), sum(w[x] for x in b))) >= 0.5


def dedupe(rows):
    """Split rows into (kept, duplicates). The earliest report of a story is kept; a later
    headline within DUP_WINDOW_H hours that tells the same story is a duplicate."""
    toks = {r["id"]: tokens(r["title"]) for r in rows}
    df = {}
    for t in toks.values():
        for x in t:
            df[x] = df.get(x, 0) + 1
    n = max(len(rows), 2)
    w = {x: math.log(n / c) + 0.1 for x, c in df.items()}
    kept, dups = [], []
    for r in sorted(rows, key=lambda x: (x["published_at"], x["id"])):
        t, tk = datetime.fromisoformat(r["published_at"].replace("Z", "+00:00")), toks[r["id"]]
        if any(abs((t - k[0]).total_seconds()) <= DUP_WINDOW_H * 3600 and same_story(tk, k[1], w) for k in kept):
            dups.append(r)
        else:
            kept.append((t, tk, r))
    return [k[2] for k in kept], dups


def parse(xml_bytes, lang="en", now=None):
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
        title = clean_title(title)
        try:
            pub = parsedate_to_datetime(it.findtext("pubDate") or "")
            if pub.tzinfo is None:
                pub = pub.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            continue
        if not title or not link or now - pub > timedelta(hours=MAX_AGE_H) or pub - now > timedelta(hours=1):
            continue
        if not relevant(title):
            continue
        key = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
        out.append({
            "id": hashlib.sha1(key.encode()).hexdigest()[:20],
            "url": link, "title": title[:300], "source": source[:120],
            "category": classify(title),
            "published_at": pub.astimezone(timezone.utc).isoformat(), "lang": lang,
        })
    return out


def scan():
    items = {}
    jobs = [(c, q, "en") for c, qs in QUERIES.items() for q in qs] + [(c, q, "sw") for c, qs in SW_QUERIES.items() for q in qs]
    for _cat, q, lang in jobs:
        data = fetch(feed_url(q, lang))
        if data:
            for x in parse(data, lang):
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
        return json.loads(r.read() or b"null") if method == "GET" else r.status


def retag(key, base):
    """Re-check stored headlines against the current rules: fix their tags and drop
    the ones that are no longer relevant, so a rule change also cleans the ticker."""
    rows = supabase("GET", "radar_items?select=id,title,category,published_at&limit=5000", key, base) or []
    drop, moves = [], {}
    for r in rows:
        if not relevant(r["title"]):
            drop.append(r["id"])
        else:
            c = classify(r["title"])
            if c != r["category"]:
                moves.setdefault(c, []).append(r["id"])
    delete_ids(drop, key, base)
    for r in rows:
        if r["id"] not in drop and clean_title(r["title"]) != r["title"]:
            r["title"] = clean_title(r["title"])
            supabase("PATCH", "radar_items?id=eq." + r["id"], key, base, {"title": r["title"]}, "return=minimal")
    for c, ids in moves.items():
        for i in range(0, len(ids), 100):
            supabase("PATCH", "radar_items?id=in.(" + ",".join(ids[i:i + 100]) + ")", key, base, {"category": c}, "return=minimal")
    print(f"retagged {sum(map(len, moves.values()))}, removed {len(drop)} of {len(rows)} stored")
    gone = set(drop)
    return [r for r in rows if r["id"] not in gone]


def delete_ids(ids, key, base):
    for i in range(0, len(ids), 100):
        supabase("DELETE", "radar_items?id=in.(" + ",".join(ids[i:i + 100]) + ")", key, base)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    items, dup_new = dedupe(scan())
    print(f"{len(items)} stories in the last {MAX_AGE_H} h ({len(dup_new)} near-duplicate headlines skipped)")
    for x in items[:15]:
        print(f"  [{x['category']}] {x['title']} · {x['source']}")
    if a.dry_run:
        return 0
    base, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_SERVICE_KEY")
    if not base or not key:
        print("SUPABASE_URL and SUPABASE_SERVICE_KEY are needed (or use --dry-run)", file=sys.stderr)
        return 2
    stored = retag(key, base)
    have = {r["id"] for r in stored}
    _, dups = dedupe(stored + [x for x in items if x["id"] not in have])
    dup_ids = {d["id"] for d in dups}
    delete_ids([i for i in dup_ids if i in have], key, base)
    items = [x for x in items if x["id"] not in dup_ids]
    print(f"near-duplicates: removed {len(dup_ids & have)} stored, skipped {len(dup_ids - have)} new")
    if items:
        supabase("POST", "radar_items?on_conflict=id", key, base, items, "resolution=ignore-duplicates,return=minimal")
    cutoff = (datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS)).isoformat()
    supabase("DELETE", "radar_items?published_at=lt." + urllib.parse.quote(cutoff), key, base)
    print("stored")
    return 0


if __name__ == "__main__":
    sys.exit(main())
