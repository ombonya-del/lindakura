"""Build the ward and polling-station files the dashboard loads.

Sources (public compilations of IEBC schedules, via github.com/pitsolu/iebc-data):
  - Kura254 ward register, 2022 (1,450 wards; matches IEBC constituency totals exactly)
  - IEBC 2017 registered voters by ward
  - CitizenGuide.KE polling stations, 2022 (45,931 stations; 99.6% of registered voters)

Usage:
  python3 scripts/build_ward_station_data.py <iebc-data checkout> data/
"""
import json, sys, zipfile, os

src, out = sys.argv[1], sys.argv[2]
w = json.load(open(os.path.join(src, "2022/data/kura254/kura254-wards-2026-09-11.json")))["rows"]
w17 = {r["ward_code"]: int(r["voters"].replace(",", "")) for r in json.load(open(os.path.join(src, "2017/data/stats/by-ward.json")))}
import re
tc = lambda s: re.sub(r"(^|[\s/(-])([a-z])", lambda m: m.group(1) + m.group(2).upper(), " ".join(s.lower().split()))
wards = [[r["ward_code"], tc(r["ward_name"]), r["constituency_code"], r["registered_voters_2022"], w17.get(r["ward_code"])] for r in w]
json.dump({"source": "Kura254 ward register (IEBC 2022); IEBC 2017 voters by ward",
           "columns": ["ward_code", "ward", "constituency_code", "voters_2022", "voters_2017"], "rows": wards},
          open(os.path.join(out, "wards_2022.json"), "w"), separators=(",", ":"), ensure_ascii=False)

z = zipfile.ZipFile(os.path.join(src, "2022/data/citizenguide.ke/kenya-polling-stations-2026-09-24.zip"))
ps = json.loads(z.read(z.namelist()[0]))
import csv
with open(os.path.join(out, "polling_stations_2022.csv"), "w", newline="") as f:
    wr = csv.writer(f, lineterminator="\n")
    wr.writerow(["code", "name", "ward_code", "voters"])
    for p in sorted(ps, key=lambda p: p["polling_station_code"]):
        wr.writerow([p["polling_station_code"], tc(" ".join(p["name"].split())), p["ward_code"], p["registered_voters_2022"] or 0])
print(len(wards), "wards;", len(ps), "stations")
