"""Young eligible voters (18-34) in 2026, by sex and county, from the 2019 census.

People aged 11-27 at the August 2019 census are 18-34 in 2026; everyone aged 11+ in 2019 is of
voting age by 2026. Mortality and migration since 2019 are ignored.

Usage: python3 scripts/youth_eligible.py V3_T2.3.rda data/youth_eligible_2026.json
"""
import json, re, sys
import pyreadr

df = pyreadr.read_r(sys.argv[1])["V3_T2.3"]
df[["Male", "Female"]] = df[["Male", "Female"]].fillna(0)
a = df[df.SubCounty == "ALL"]
norm = lambda s: re.sub(r"[^a-z]", "", s.lower().replace("city", ""))
out = {}
for c, g in a.groupby("County"):
    e = dict(adult_f=0, adult_m=0, youth_f=0, youth_m=0)
    for _, r in g.iterrows():
        n = 100 if r.Age == "100+" else int(r.Age) if str(r.Age).isdigit() else None
        if n is None or n < 11:
            continue
        e["adult_f"] += r.Female; e["adult_m"] += r.Male
        if n <= 27:
            e["youth_f"] += r.Female; e["youth_m"] += r.Male
    e = {k: int(v) for k, v in e.items()}
    e["youth_share"] = round(100 * (e["youth_f"] + e["youth_m"]) / (e["adult_f"] + e["adult_m"]), 1)
    e["youth_women_share"] = round(100 * e["youth_f"] / (e["youth_f"] + e["youth_m"]), 1)
    out[norm(c)] = e
tot = {k: sum(v[k] for v in out.values()) for k in ("adult_f", "adult_m", "youth_f", "youth_m")}
json.dump({"note": "2019 census residents aged 11-27 (18-34 in 2026) and 11+ (adults in 2026)", "national": tot, "counties": out},
          open(sys.argv[2], "w"), indent=1)
print(tot, round(100 * (tot["youth_f"] + tot["youth_m"]) / (tot["adult_f"] + tot["adult_m"]), 1))
