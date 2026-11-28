"""Project 2027 polling stations from the 2022 registration centres.

IEBC splits each registration centre into streams (polling stations) of at most CAP voters,
after the register closes. Applied to the 2022 centres, ceil(voters / 700) reproduces all
45,931 stations in the data exactly. This script adds projected new voters and re-applies the rule.

New voters per ward follow the ward's 2017->2022 growth (wards that shrank get a small floor);
within a ward they are spread across centres in proportion to 2022 size. No new centres are
assumed: IEBC may also open centres closer to voters, which this cannot predict.

Usage: python3 scripts/project_polling_stations.py data/
Writes data/polling_projection_2027.json
"""
import csv, json, math, os, sys
from collections import defaultdict

D = sys.argv[1]
SCEN = {"so_far": 2_612_725, "target": 6_300_000}   # IEBC: registered Sept 2025-Apr 2026; 2027 target
CAPS = (700, 1000)
FLOOR = 0.02

wards = {r[0]: dict(n=r[1], con=r[2], v22=r[3], v17=r[4]) for r in json.load(open(os.path.join(D, "wards_2022.json")))["rows"]}
cent = defaultdict(lambda: dict(v=0, s=0, ward=None, name=None))
for r in csv.DictReader(open(os.path.join(D, "polling_stations_2022.csv"))):
    c = cent[r["code"][:13]]
    c["v"] += int(r["voters"]); c["s"] += 1; c["ward"] = r["ward_code"]
    c["name"] = c["name"] or r["name"].split(" - Stream")[0]
by_ward = defaultdict(list)
for k, c in cent.items():
    by_ward[c["ward"]].append(k)

w_weight = {}
for k, w in wards.items():
    g = (w["v22"] / w["v17"] - 1) if w["v17"] else FLOOR
    w_weight[k] = w["v22"] * max(g, FLOOR)
tw = sum(w_weight[k] for k in wards if by_ward.get(k))

out = {"scenarios": SCEN, "caps": CAPS, "baseline_stations": sum(c["s"] for c in cent.values()),
       "baseline_centres": len(cent), "wards": {}, "totals": {}, "centres_over": {}}
for sk, N in SCEN.items():
    for cap in CAPS:
        out["totals"][f"{sk}_{cap}"] = 0
for wk, ks in by_ward.items():
    vw = sum(cent[k]["v"] for k in ks)
    row = dict(c=len(ks), s22=sum(cent[k]["s"] for k in ks), v22=vw)
    for sk, N in SCEN.items():
        new_w = N * w_weight.get(wk, 0) / tw
        row[f"new_{sk}"] = round(new_w)
        for cap in CAPS:
            s = 0; over = 0
            for k in ks:
                v = cent[k]["v"] + (new_w * cent[k]["v"] / vw if vw else new_w / len(ks))
                s += max(1, math.ceil(v / cap))
            row[f"s_{sk}_{cap}"] = s
            out["totals"][f"{sk}_{cap}"] += s
    out["wards"][wk] = row
json.dump(out, open(os.path.join(D, "polling_projection_2027.json"), "w"), separators=(",", ":"))
print("baseline", out["baseline_stations"], "centres", out["baseline_centres"])
for k, v in out["totals"].items():
    print(k, v, "change", v - out["baseline_stations"])
