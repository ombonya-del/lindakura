#!/usr/bin/env python3
"""Media-reported election incidents in Kenya, January 2022 to today.

Searches Google News (Kenya edition) month by month for each incident type, keeps headlines
that are about Kenya's elections, tags each with a type and (where the headline names one) a
county, and writes data/incidents_history.json. The incidents map, feed, KPIs and indices read
that file, so every number on them traces to a published news report.

    python3 scripts/news_history.py                 # full rebuild, 2022-01 to this month (~25 min)
    python3 scripts/news_history.py --recent 2      # refresh only the last 2 months and merge
    python3 scripts/news_history.py --dry-run --recent 1

Only headlines, outlets, links and dates are stored; articles stay with their publishers.
These are reports, not verified incidents: the site labels them "reported in the media".
"""
import argparse, hashlib, json, os, re, sys, time
import urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "incidents_history.json")
UA = "Theluthi-history/1.0 (+https://theluthi.org)"
START = date(2022, 1, 1)

# incident type -> Google News queries (Kenya-specific)
QUERIES = {
    "intimidation": ['Kenya election violence', 'Kenya political rally chaos goons', 'Kenya aspirant attacked',
                     'NCIC hate speech Kenya politician', 'Kenya woman candidate attacked'],
    "bribery": ['Kenya voter bribery', 'Kenya vote buying election', 'Kenya voters paid election offence'],
    "disinfo": ['Kenya election fake news', 'IEBC fake notice', 'Kenya election disinformation', 'IEBC fake results'],
    "registration": ['IEBC voter registration', 'Kenya voters register audit', 'Kenya ID cards voters registration'],
    "station": ['IEBC polling station', 'Kenya polling centre voters stranded'],
    "results": ['IEBC Form 34A', 'Kenya election results dispute', 'IEBC KIEMS failure', 'Kenya election petition results'],
}
# keyword rules refine the type (first match wins)
RULES = [
    ("disinfo", r"\b(fake|disinformation|misinformation|propaganda|deepfake|doctored|false|hoax|fabricated)\b"),
    ("bribery", r"\b(brib\w*|vote[- ]buying|buy(ing)? votes|handouts?|cash for votes)\b"),
    ("results", r"\b(form 34[abc]?|results?|tally\w*|kiems|petition|recount)\b"),
    ("station", r"\b(polling (station|centre|center)s?|ballot (papers|boxes))\b"),
    ("registration", r"\b(register|registration|registered voters|id cards?|maisha namba|dead voters|audit)\b"),
    ("intimidation", r"\b(violen\w*|attack\w*|clash\w*|chaos|goons|teargas|injur\w*|kill\w*|shot|hate speech|incite\w*|threat\w*|intimidat\w*|harass\w*|stoned|assault\w*)\b"),
]
RELEVANT = re.compile(r"\b(iebc|election|elections|electoral|vote|voters?|voting|poll(s|ing)?|ballot|campaigns?|aspirants?|candidates?|rally|rallies|mps?|mcas?|governors?|senators?|party|parties|politic\w*|ncic|primaries|nominations?|by-elections?)\b", re.I)
KENYA = re.compile(r"\b(kenya\w*|iebc|ncic|nairobi|ruto|raila|odinga|gachagua|kalonzo|azimio|kenya kwanza|uda|odm|jubilee|wiper|ford-?kenya|dcp|mombasa|kisumu|nakuru|eldoret)\b", re.I)

COUNTIES = ["Mombasa", "Kwale", "Kilifi", "Tana River", "Lamu", "Taita-Taveta", "Garissa", "Wajir", "Mandera", "Marsabit",
            "Isiolo", "Meru", "Tharaka-Nithi", "Embu", "Kitui", "Machakos", "Makueni", "Nyandarua", "Nyeri", "Kirinyaga",
            "Murang'a", "Kiambu", "Turkana", "West Pokot", "Samburu", "Trans Nzoia", "Uasin Gishu", "Elgeyo-Marakwet", "Nandi",
            "Baringo", "Laikipia", "Nakuru", "Narok", "Kajiado", "Kericho", "Bomet", "Kakamega", "Vihiga", "Bungoma", "Busia",
            "Siaya", "Kisumu", "Homa Bay", "Migori", "Kisii", "Nyamira", "Nairobi"]
# places named in headlines -> county (towns and constituencies; ethnic names left out on purpose)
PLACES = {
    "taita taveta": "Taita-Taveta", "taveta": "Taita-Taveta", "voi": "Taita-Taveta", "wundanyi": "Taita-Taveta",
    "tharaka": "Tharaka-Nithi", "chuka": "Tharaka-Nithi", "elgeyo": "Elgeyo-Marakwet", "marakwet": "Elgeyo-Marakwet", "iten": "Elgeyo-Marakwet",
    "muranga": "Murang'a", "murang'a": "Murang'a", "uasin gishu": "Uasin Gishu", "eldoret": "Uasin Gishu", "trans nzoia": "Trans Nzoia", "kitale": "Trans Nzoia",
    "west pokot": "West Pokot", "kapenguria": "West Pokot", "tana river": "Tana River", "hola": "Tana River", "homa bay": "Homa Bay", "homabay": "Homa Bay",
    "thika": "Kiambu", "ruiru": "Kiambu", "juja": "Kiambu", "limuru": "Kiambu", "githunguri": "Kiambu", "gatundu": "Kiambu", "kiambaa": "Kiambu",
    "naivasha": "Nakuru", "molo": "Nakuru", "gilgil": "Nakuru", "njoro": "Nakuru", "subukia": "Nakuru", "kuresoi": "Nakuru",
    "malindi": "Kilifi", "mtwapa": "Kilifi", "ganze": "Kilifi", "magarini": "Kilifi", "likoni": "Mombasa", "nyali": "Mombasa", "kisauni": "Mombasa", "changamwe": "Mombasa", "jomvu": "Mombasa", "mvita": "Mombasa",
    "ukunda": "Kwale", "diani": "Kwale", "msambweni": "Kwale", "lunga lunga": "Kwale", "kitengela": "Kajiado", "ongata rongai": "Kajiado", "rongai": "Kajiado", "ngong": "Kajiado", "loitokitok": "Kajiado",
    "athi river": "Machakos", "mavoko": "Machakos", "kangundo": "Machakos", "mlolongo": "Machakos", "wote": "Makueni", "mbooni": "Makueni", "kibwezi": "Makueni",
    "nanyuki": "Laikipia", "rumuruti": "Laikipia", "ol kalou": "Nyandarua", "kinangop": "Nyandarua", "kerugoya": "Kirinyaga", "mwea": "Kirinyaga",
    "othaya": "Nyeri", "mukurweini": "Nyeri", "karatina": "Nyeri", "kapsabet": "Nandi", "kabarnet": "Baringo", "eldama ravine": "Baringo", "tiaty": "Baringo",
    "maralal": "Samburu", "lodwar": "Turkana", "kakuma": "Turkana", "moyale": "Marsabit", "mumias": "Kakamega", "malava": "Kakamega", "lurambi": "Kakamega", "butere": "Kakamega",
    "webuye": "Bungoma", "kimilili": "Bungoma", "kanduyi": "Bungoma", "sirisia": "Bungoma", "teso": "Busia", "nambale": "Busia", "matayos": "Busia",
    "bondo": "Siaya", "ugenya": "Siaya", "rarieda": "Siaya", "kondele": "Kisumu", "nyando": "Kisumu", "muhoroni": "Kisumu", "seme": "Kisumu", "nyakach": "Kisumu",
    "rongo": "Migori", "awendo": "Migori", "kuria": "Migori", "mbita": "Homa Bay", "ndhiwa": "Homa Bay", "kasipul": "Homa Bay", "rangwe": "Homa Bay",
    "bobasi": "Kisii", "bomachoge": "Kisii", "nyaribari": "Kisii", "south mugirango": "Kisii", "kitutu": "Kisii", "borabu": "Nyamira", "kitutu masaba": "Nyamira",
    "sotik": "Bomet", "chepalungu": "Bomet", "konoin": "Bomet", "kipkelion": "Kericho", "londiani": "Kericho", "ainamoi": "Kericho", "belgut": "Kericho",
    "emuhaya": "Vihiga", "sabatia": "Vihiga", "hamisi": "Vihiga", "luanda": "Vihiga", "maua": "Meru", "igembe": "Meru", "tigania": "Meru", "imenti": "Meru",
    "mwingi": "Kitui", "mutomo": "Kitui", "dadaab": "Garissa", "fafi": "Garissa", "eldas": "Wajir", "tarbaj": "Wajir", "elwak": "Mandera", "lafey": "Mandera",
    "kibra": "Nairobi", "kibera": "Nairobi", "embakasi": "Nairobi", "kasarani": "Nairobi", "westlands": "Nairobi", "mathare": "Nairobi", "dagoretti": "Nairobi",
    "langata": "Nairobi", "lang'ata": "Nairobi", "starehe": "Nairobi", "kamukunji": "Nairobi", "makadara": "Nairobi", "ruaraka": "Nairobi", "roysambu": "Nairobi",
    "kayole": "Nairobi", "kawangware": "Nairobi", "eastleigh": "Nairobi", "kariobangi": "Nairobi", "huruma": "Nairobi", "githurai": "Kiambu", "kahawa": "Nairobi",
}
PLACE_RX = [(re.compile(r"\b" + re.escape(k) + r"\b", re.I), v) for k, v in sorted(PLACES.items(), key=lambda kv: -len(kv[0]))]
COUNTY_RX = [(re.compile(r"\b" + re.escape(c).replace(r"\-", r"[- ]?").replace("'", "'?") + r"\b", re.I), c) for c in COUNTIES]


def county_of(title):
    for rx, c in PLACE_RX + COUNTY_RX:
        if rx.search(title):
            return c
    return None


NOISE = re.compile(r"\b(heart attack|kcse|kcpe|kpsea|exam(s|ination)?|football|fifa|premier league|road accident|crash kills)\b", re.I)
SOCIAL = {"Facebook", "Instagram", "YouTube", "TikTok", "X", "Twitter", "LinkedIn", "Threads"}


def classify(title, default=None):
    """The incident type a headline's own words support, or None (then it is left out)."""
    if NOISE.search(title):
        return None
    t = title.lower()
    for typ, rx in RULES:
        if re.search(rx, t):
            return typ
    return default


def months(start, end):
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        a = date(y, m, 1)
        y2, m2 = (y + 1, 1) if m == 12 else (y, m + 1)
        yield a, date(y2, m2, 1)
        y, m = y2, m2


def feed_url(q, a, b):
    params = {"q": f"{q} after:{a.isoformat()} before:{b.isoformat()}", "hl": "en-KE", "gl": "KE", "ceid": "KE:en"}
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode(params)


def fetch(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            if i == tries - 1:
                print(f"  ! {e} for {url[:100]}", file=sys.stderr, flush=True)
                return None
            time.sleep(3 * (i + 1))


def parse(xml_bytes, default_type, a, b):
    out = []
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return out
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        src_el = it.find("source")
        src = (src_el.text or "").strip() if src_el is not None else ""
        if src and title.endswith(" - " + src):
            title = title[: -len(src) - 3].strip()
        try:
            pub = parsedate_to_datetime(it.findtext("pubDate") or "")
        except (TypeError, ValueError):
            continue
        d = pub.astimezone(timezone.utc).date()
        if not (a <= d < b) or not title or not link:
            continue
        if src in SOCIAL or not RELEVANT.search(title) or not (KENYA.search(title) or KENYA.search(src) or county_of(title)):
            continue
        typ = classify(title)
        if not typ:
            continue
        key = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
        out.append({"id": hashlib.sha1(key.encode()).hexdigest()[:16], "d": d.isoformat(),
                    "type": typ, "county": county_of(title),
                    "title": title[:240], "src": src[:80], "url": link})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--recent", type=int, help="only the last N months, merged into the existing file")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    today = datetime.now(timezone.utc).date()
    items = {}
    if a.recent and os.path.exists(OUT):
        for x in json.load(open(OUT, encoding="utf-8")).get("items", []):
            t = classify(x["title"])  # re-check older rows against today's rules
            if t and x.get("src") not in SOCIAL:
                items[x["id"]] = dict(x, type=t, county=county_of(x["title"]))
    start = START
    if a.recent:
        y, m = today.year, today.month - (a.recent - 1)
        while m < 1:
            y, m = y - 1, m + 12
        start = date(y, m, 1)
    jobs = [(t, q, ma, mb) for ma, mb in months(start, today) for t, qs in QUERIES.items() for q in qs]
    print(f"{len(jobs)} searches, {start} to {today}", flush=True)
    for i, (t, q, ma, mb) in enumerate(jobs):
        data = fetch(feed_url(q, ma, mb))
        for x in parse(data or b"", t, ma, mb):
            old = items.get(x["id"])
            if not old or x["d"] < old["d"]:
                items[x["id"]] = x
        if i % 50 == 0:
            print(f"  {i}/{len(jobs)} · {ma:%Y-%m} · {len(items)} items", flush=True)
        time.sleep(1)
    rows = sorted(items.values(), key=lambda x: (x["d"], x["id"]), reverse=True)
    out = {"updated": datetime.now(timezone.utc).replace(microsecond=0).isoformat(), "from": START.isoformat(),
           "note": "Election news reports since January 2022 (violence and intimidation, vote buying, disinformation, "
                   "register and ID cards, polling stations, results), found by searching Google News month by month "
                   "and kept only when the headline itself names the issue. Each is a published report, not an incident we "
                   "have verified. Counties are given only where the headline names one.",
           "items": rows}
    print(f"{len(rows)} reports; {sum(1 for r in rows if r['county'])} with a county", flush=True)
    by = {}
    for r in rows:
        by[r["type"]] = by.get(r["type"], 0) + 1
    print("  by type:", by, flush=True)
    if not a.dry_run:
        with open(OUT, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
