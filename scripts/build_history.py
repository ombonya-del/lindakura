#!/usr/bin/env python3
"""Build the record series (2022 cycle to today) behind the integrity indices.

Put CSV or Excel files in data/history/ (any number, any file names). Each row is one
event, or several if you fill in `count`. Columns (names are case-insensitive):

    date         YYYY-MM-DD (or DD/MM/YYYY)            required
    category     disinfo, violence, registration, id,  required (synonyms below are fine)
                 stations, nominations, gender, bribery
    source_type  police, news, social, observer, official   optional
    county       one of the 47 counties                 optional
    count        number of events this row stands for  optional, default 1

Any other columns (titles, links, notes) are ignored and never published. Only daily
counts by category, county and source type go into data/history.json, so the
site never shows names, posts or report text.

    python3 scripts/build_history.py            # builds data/history.json
"""
import csv, glob, json, os, re, sys
from collections import defaultdict
from datetime import date, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ELECTION = date(2022, 8, 9)
COUNTIES = ["Baringo", "Bomet", "Bungoma", "Busia", "Elgeyo-Marakwet", "Embu", "Garissa", "Homa Bay", "Isiolo", "Kajiado", "Kakamega", "Kericho", "Kiambu", "Kilifi", "Kirinyaga", "Kisii", "Kisumu", "Kitui", "Kwale", "Laikipia", "Lamu", "Machakos", "Makueni", "Mandera", "Marsabit", "Meru", "Migori", "Mombasa", "Murang'a", "Nairobi", "Nakuru", "Nandi", "Narok", "Nyamira", "Nyandarua", "Nyeri", "Samburu", "Siaya", "Taita-Taveta", "Tana River", "Tharaka-Nithi", "Trans Nzoia", "Turkana", "Uasin Gishu", "Vihiga", "Wajir", "West Pokot"]
_KEY = {c.lower().replace("-", " ").replace("'", ""): c for c in COUNTIES}
WINDOW = (date(2021, 6, 1), date.today())   # 2022 pre-cycle up to today

SYN = {
    "disinfo": "disinfo", "disinformation": "disinfo", "misinformation": "disinfo", "fake news": "disinfo",
    "propaganda": "disinfo", "hate speech": "violence", "violence": "violence", "intimidation": "violence",
    "assault": "violence", "attack": "violence", "threat": "violence", "threats": "violence", "riot": "violence",
    "registration": "registration", "voter registration": "registration", "id": "id", "id cards": "id",
    "identity cards": "id", "national id": "id", "stations": "stations", "polling stations": "stations",
    "polling station": "stations", "transfer": "stations", "transfers": "stations", "nominations": "nominations",
    "primaries": "nominations", "gender": "gender", "women": "gender", "vawp": "gender", "bribery": "bribery",
    "vote buying": "bribery",
}
SRC = {"police": "police", "ocs": "police", "nps": "police", "news": "news", "newspaper": "news", "media": "news",
       "social": "social", "social media": "social", "twitter": "social", "x": "social", "facebook": "social",
       "tiktok": "social", "whatsapp": "social", "observer": "observer", "monitor": "observer", "official": "official",
       "iebc": "official"}


def norm_county(c):
    k = re.sub(r"\s+", " ", str(c or "").strip().lower().replace("-", " ").replace("'", "").replace("’", ""))
    k = re.sub(r"\s*(county|city)$", "", k).strip()
    k = {"homabay": "homa bay", "transnzoia": "trans nzoia", "tana": "tana river", "elgeyo": "elgeyo marakwet",
         "taita": "taita taveta", "tharaka": "tharaka nithi", "uasingishu": "uasin gishu", "west pokot": "west pokot"}.get(k, k)
    return _KEY.get(k, "")


def parse_date(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    v = str(v or "").strip()
    for f in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%m/%d/%Y", "%Y-%m-%d %H:%M:%S", "%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(v[:19], f).date()
        except ValueError:
            pass
    return None


def rows_from(path):
    if path.lower().endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook  # pip install openpyxl
        wb = load_workbook(path, read_only=True, data_only=True)
        for ws in wb.worksheets:
            it = ws.iter_rows(values_only=True)
            head = [str(h or "").strip().lower() for h in next(it, [])]
            for r in it:
                yield dict(zip(head, r))
    else:
        with open(path, newline="", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                yield {str(k or "").strip().lower(): v for k, v in r.items()}


def build(files):
    days = defaultdict(lambda: defaultdict(int))
    counties = defaultdict(lambda: defaultdict(int))
    sources = defaultdict(lambda: defaultdict(int))
    skipped = defaultdict(int)
    n = 0
    for path in files:
        for r in rows_from(path):
            d = parse_date(r.get("date"))
            cat = SYN.get(str(r.get("category") or "").strip().lower())
            if not d:
                skipped["no date"] += 1; continue
            if not cat:
                skipped["unknown category"] += 1; continue
            if not (WINDOW[0] <= d <= WINDOW[1]):
                skipped["before June 2021 or in the future"] += 1; continue
            try:
                k = max(1, int(float(r.get("count") or 1)))
            except ValueError:
                k = 1
            days[cat][d.isoformat()] += k
            c = norm_county(r.get("county"))
            if c:
                counties[cat][c] += k
            sources[cat][SRC.get(str(r.get("source_type") or "").strip().lower(), "other")] += k
            n += k
    return {
        "election": ELECTION.isoformat(), "events": n,
        "days": {c: dict(sorted(v.items())) for c, v in days.items()},
        "counties": {c: dict(v) for c, v in counties.items()},
        "sources": {c: dict(v) for c, v in sources.items()},
        "skipped": dict(skipped), "built": datetime.now().strftime("%Y-%m-%dT%H:%M"),
    }


def main():
    files = sorted(glob.glob(os.path.join(ROOT, "data/history/*.csv")) + glob.glob(os.path.join(ROOT, "data/history/*.xlsx")))
    files = [f for f in files if not os.path.basename(f).startswith(("_", "TEMPLATE"))]
    if not files:
        print("No files in data/history/ yet (see data/history/TEMPLATE.csv)."); return 1
    out = build(files)
    with open(os.path.join(ROOT, "data/history.json"), "w") as f:
        json.dump(out, f, separators=(",", ":"))
    print(f"{out['events']} events from {len(files)} files → data/history.json")
    for c, v in out["days"].items():
        print(f"  {c}: {sum(v.values())}")
    if out["skipped"]:
        print("  skipped:", out["skipped"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
