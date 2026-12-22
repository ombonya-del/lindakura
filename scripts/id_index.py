#!/usr/bin/env python3
"""ID gate index: how ID applications line up with youth voter registration, county by county.

    python3 scripts/id_index.py <rKenyaCensus data folder> data/id_index.json

Inputs (all public):
  - 2019 census, KNBS (via the rKenyaCensus package): single-year ages by county (V3_T2.3), urban and rural population
    (V2_T2.2a/b), highest education completed (V4_T2.5), mobile phone ownership (V4_T2.32).
  - IEBC register at 8 December 2026 by county and age band (data/iebc_register_2026-12-08.json).
  - KNBS Economic Survey 2026: national ID applications, production and collection 2021-2025 (Facts and Figures,
    Table 55) and 2025 applications by county as reported by The Star (6 May 2026); 9 counties were not reported.

Measures per county:
  - youth share: registered voters aged 18-35 / all registered (IEBC only; the figure ELOG and most infographics show).
    It mirrors a county's age structure, not how well it registers.
  - youth registration rate: registered 18-35 (Dec 2026) / census residents aged 11-28 in 2019 (18-35 in 2026).
  - older registration rate: registered 36+ / census residents aged 29+ in 2019.
  - youth gap: youth rate / older rate. Census errors that affect all ages in a county (the 2019 count in the
    north-east is disputed in court) largely cancel, so this is the sturdiest county measure of a youth-specific gap.
  - ID applications 2025, per young person (census cohort aged 10-14 in 2019) and per 1,000 registered voters (no
    census). The two disagree on direction against registration, so neither supports a causal claim; both are shown.
    The reported county figures sum to about 77% of the national total.
Ignores deaths and migration since 2019. Vetting for ID applicants in border counties ended on 5 February 2025
(presidential proclamation), so 2025 applications are the first full year without it.
The output feeds the hub's ID gate (pipeline stage 1 and the ID gate panel).
"""
import json
import re
import sys
from pathlib import Path

import pandas as pd
import pyreadr

ROOT = Path(__file__).resolve().parent.parent
norm = lambda s: re.sub(r"[^a-z]", "", str(s).lower().replace("city", "").replace("'", ""))

# KNBS Economic Survey 2026 (2025 data), applications by county, as reported by The Star, 6 May 2026.
APPS_2025 = {
    "Nairobi": 83839, "Kakamega": 57988, "Nakuru": 51858, "Bungoma": 44907, "Kiambu": 41983, "Kisii": 41378,
    "Kitui": 35968, "Homa Bay": 35653, "Kisumu": 33133, "Meru": 32368, "Machakos": 32191, "Kilifi": 32189,
    "Lamu": 3677, "Isiolo": 4294, "Samburu": 5898, "Taita Taveta": 7157, "Tana River": 8217, "Tharaka Nithi": 11035,
    "Turkana": 11041, "Laikipia": 12375, "Wajir": 12947, "Kirinyaga": 13438, "Garissa": 14701, "West Pokot": 14246,
    "Nyeri": 15192, "Embu": 15335, "Elgeyo Marakwet": 15380, "Nyamira": 15887, "Baringo": 17359, "Marsabit": 19096,
    "Kwale": 19731, "Nyandarua": 20832, "Mombasa": 21789, "Murang'a": 22831, "Nandi": 23262, "Trans Nzoia": 24526,
    "Uasin Gishu": 27781, "Makueni": 28651,
}
NATIONAL = {  # KNBS Economic Survey 2026, Facts and Figures, Table 55 (2025 provisional)
    "years": [2021, 2022, 2023, 2024, 2025],
    "applications": [1167954, 1209033, 1285179, 1012916, 1509957],
    "produced": [986377, 1558230, 1102167, 1064662, 1225299],
    "collected": [846573, 1267320, 1058247, 966962, 1147395],
}
# The claim under test (Gachagua, Nov-Dec 2026): young people in Mt Kenya, Western, Kisii, Ukambani and Nairobi wait
# months for IDs while parts of the Rift Valley get them in days. "Named" = those regions; "Rift core" = the President's
# home region; Nyanza (an ODM base) is shown separately. Groupings follow the claim, not our view of anyone's politics.
NAMED = {"nyeri", "kirinyaga", "muranga", "kiambu", "nyandarua", "meru", "embu", "tharakanithi", "laikipia", "kakamega",
         "vihiga", "bungoma", "busia", "kisii", "nyamira", "machakos", "kitui", "makueni", "nairobi"}
RIFT_CORE = {"uasingishu", "nandi", "elgeyomarakwet", "baringo", "kericho", "bomet", "westpokot"}
NYANZA = {"siaya", "kisumu", "homabay", "migori"}
# Northern pastoralist and border counties (arid north): grouped for comparison.
NORTH = {"garissa", "wajir", "mandera", "marsabit", "isiolo", "turkana", "samburu"}


def main(census_dir, out):
    R = Path(census_dir)
    age = pyreadr.read_r(R / "V3_T2.3.rda")["V3_T2.3"]
    a = age[age.SubCounty == "ALL"].copy()
    a["n"] = pd.to_numeric(a.Age, errors="coerce")
    c = {}
    for county, g in a.groupby("County"):
        g = g.dropna(subset=["n"])
        c[norm(county)] = {"cohort": int(g[g.n.between(10, 14)].Total.sum() / 5), "youth": int(g[g.n.between(11, 28)].Total.sum()),
                           "older": int(g[g.n >= 29].Total.sum())}
    urb = pyreadr.read_r(R / "V2_T2.2b.rda")["V2_T2.2b"]
    rur = pyreadr.read_r(R / "V2_T2.2a.rda")["V2_T2.2a"]
    U = {norm(r.County): r.Sex_Total for _, r in urb.iterrows()}
    Rr = {norm(r.County): (0 if r.Sex_Total != r.Sex_Total else r.Sex_Total) for _, r in rur.iterrows()}
    for k in c:
        u, r = U.get(k, 0) or 0, Rr.get(k, 0) or 0
        c[k]["urban"] = round(100 * u / (u + r), 1)
    ed = pyreadr.read_r(R / "V4_T2.5.rda")["V4_T2.5"]
    for _, r in ed[ed.Gender == "Total"].iterrows():
        if norm(r.SubCounty) in c:
            c[norm(r.SubCounty)]["secondary"] = round(100 * (r.Secondary + r.TVET + r.University) / r.Total, 1)
    mp = pyreadr.read_r(R / "V4_T2.32.rda")["V4_T2.32"]
    for _, r in mp[mp.AdminArea == "County"].iterrows():
        if norm(r.County) in c:
            c[norm(r.County)]["phone"] = float(r.MPO_Total_Perc)
    ie = json.loads((ROOT / "data" / "iebc_register_2026-12-08.json").read_text())
    r22 = pd.read_csv(ROOT / "data" / "iebc_2022_registered_voters_per_constituency.csv", dtype=str)
    r22["v"] = r22.registered_voters.astype(int)
    reg22 = {norm(k): int(v) for k, v in r22.groupby("county_name").v.sum().items()}
    apps = {norm(k): v for k, v in APPS_2025.items()}
    rows = []
    for x in ie["counties"]:
        k = norm(x["county"])
        y = x["youth_18_35"]
        reg = y["male"] + y["female"] + y["others"]
        o = x["age_36_plus"]
        old = o["male"] + o["female"] + o["others"]
        v = c[k]
        yr, orr = 100 * reg / v["youth"], 100 * old / v["older"]
        row = {"county": x["county"], "reg_18_35": reg, "reg_36_plus": old, "youth_18_35": v["youth"], "reg_rate": round(yr, 1),
               "older_rate": round(orr, 1), "youth_gap": round(yr / orr, 2), "youth_share": round(100 * reg / (reg + old), 1),
               "young_pop_share": round(100 * v["youth"] / (v["youth"] + v["older"]), 1),
               "cohort": v["cohort"], "apps_2025": apps.get(k), "apps_per_young": round(apps[k] / v["cohort"], 2) if k in apps else None,
               "apps_per_1000_voters": round(1000 * apps[k] / (reg + old), 1) if k in apps else None,
               "reg_2022": reg22[k],
               # new voters since the 2022 election as a share of adults (18+ in 2026) who were not registered in 2022
               "takeup_since_2022": round(100 * (reg + old - reg22[k]) / (v["youth"] + v["older"] - reg22[k]), 1),
               "group": "named" if k in NAMED else "rift_core" if k in RIFT_CORE else "nyanza" if k in NYANZA else "other",
               "phone": v.get("phone"), "secondary": v.get("secondary"), "urban": v.get("urban"), "north": k in NORTH}
        rows.append(row)
    df = pd.DataFrame(rows)
    known = df.dropna(subset=["apps_per_young"])
    rho = known[["apps_per_young", "apps_per_1000_voters", "reg_rate", "youth_gap", "phone", "urban", "secondary"]].corr(method="spearman").round(2)
    rall = df[["youth_share", "young_pop_share", "reg_rate", "youth_gap", "phone"]].corr(method="spearman").round(2)
    med = lambda col, mask: float(df[mask][col].median())
    ratio = known.apps_2025.sum() / known.cohort.sum()
    missing_est = ratio * df[df.apps_per_young.isna()].cohort.sum()
    summary = {
        "national_reg_rate": round(100 * df.reg_18_35.sum() / df.youth_18_35.sum(), 1),
        "apps_per_young_38": round(ratio, 2),
        "counties_with_apps": int(len(known)),
        "apps_attributed_share": round(100 * (known.apps_2025.sum() + missing_est) / NATIONAL["applications"][-1]),
        "rho_apps_reg": float(rho.loc["apps_per_young", "reg_rate"]),
        "rho_phone_reg": float(rho.loc["phone", "reg_rate"]),
        "rho_urban_reg": float(rho.loc["urban", "reg_rate"]),
        "rho_secondary_reg": float(rho.loc["secondary", "reg_rate"]),
        "north_reg_median": float(df[df.north].reg_rate.median()), "rest_reg_median": float(df[~df.north].reg_rate.median()),
        "north_apps_median": float(known[known.north].apps_per_young.median()), "rest_apps_median": float(known[~known.north].apps_per_young.median()),
        "north_phone_median": float(df[df.north].phone.median()), "rest_phone_median": float(df[~df.north].phone.median()),
        "national_older_rate": round(100 * df.reg_36_plus.sum() / sum(c[norm(x["county"])]["older"] for x in ie["counties"]), 1),
        "national_youth_share": round(100 * df.reg_18_35.sum() / (df.reg_18_35.sum() + df.reg_36_plus.sum()), 1),
        "rho_apps1000_reg": float(rho.loc["apps_per_1000_voters", "reg_rate"]),
        "rho_apps1000_gap": float(rho.loc["apps_per_1000_voters", "youth_gap"]),
        "rho_apps_gap": float(rho.loc["apps_per_young", "youth_gap"]),
        "rho_share_reg": float(rall.loc["youth_share", "reg_rate"]),
        "rho_youngpop_reg": float(rall.loc["young_pop_share", "reg_rate"]),
        "rho_youngpop_gap": float(rall.loc["young_pop_share", "youth_gap"]),
        "rho_phone_gap": float(rall.loc["phone", "youth_gap"]),
        "north_older_median": med("older_rate", df.north), "rest_older_median": med("older_rate", ~df.north),
        "north_gap_median": med("youth_gap", df.north), "rest_gap_median": med("youth_gap", ~df.north),
        "north_share_median": med("youth_share", df.north), "rest_share_median": med("youth_share", ~df.north),
        "north_apps1000_median": float(known[known.north].apps_per_1000_voters.median()),
        "rest_apps1000_median": float(known[~known.north].apps_per_1000_voters.median()),
        "gap_median": float(df.youth_gap.median()),
        "claim": {g: {"counties": int((df.group == g).sum()),
                      "apps_per_young": float(df[df.group == g].apps_per_young.median()),
                      "takeup_since_2022": float(df[df.group == g].takeup_since_2022.median()),
                      "takeup_min": float(df[df.group == g].takeup_since_2022.min()),
                      "takeup_max": float(df[df.group == g].takeup_since_2022.max()),
                      "youth_gap": float(df[df.group == g].youth_gap.median())}
                  for g in ("named", "rift_core", "nyanza", "other")},
    }
    Path(out).write_text(json.dumps({"national": NATIONAL, "summary": summary, "counties": rows}, indent=1))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
