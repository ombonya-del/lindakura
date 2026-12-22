#!/usr/bin/env python3
"""ID gate index: how ID applications line up with youth voter registration, county by county.

    python3 scripts/id_index.py <rKenyaCensus data folder> data/id_index.json

Inputs (all public):
  - 2019 census, KNBS (via the rKenyaCensus package): single-year ages by county (V3_T2.3), urban and rural population
    (V2_T2.2a/b), highest education completed (V4_T2.5), mobile phone ownership (V4_T2.32).
  - IEBC register at 8 December 2026 by county and age band (data/iebc_register_2026-12-08.json).
  - KNBS 2025 Statistical Abstract, Table 17.13: new ID applications, IDs produced and IDs collected by county,
    2020-2024 (2024 provisional), National Registration Bureau (data/knbs_id_county_2020_2024.csv).
  - KNBS Economic Survey 2026, Facts and Figures Table 55: national totals 2021-2025 (2025 provisional).
  - IEBC register by constituency at the 2022 election (data/iebc_2022_registered_voters_per_constituency.csv).

Measures per county:
  - youth share: registered voters aged 18-35 / all registered (IEBC only; the figure ELOG and most infographics show).
    It mirrors a county's age structure, not how well it registers.
  - youth registration rate: registered 18-35 (Dec 2026) / census residents aged 11-28 in 2019 (18-35 in 2026).
  - older registration rate: registered 36+ / census residents aged 29+ in 2019.
  - youth gap: youth rate / older rate. Census errors that affect all ages in a county (the 2019 count in the
    north-east is disputed in court) largely cancel, so this is the sturdiest county measure of a youth-specific gap.
  - ID applications 2024 per young person (census cohort aged 10-14 in 2019, i.e. 15-19 in 2024); growth 2022-2024.
  - production rate: IDs produced / applications, 2021-2024; collection rate: IDs collected / produced, 2021-2024
    (both from KNBS alone, no census). A rate above 100% means older applications were cleared.
  - take-up since 2022: new voters since the 2022 election / adults (18+ in 2026) not registered in 2022.
Ignores deaths and migration since 2019. Vetting for ID applicants in border counties ended on 5 February 2025
(presidential proclamation); county figures for 2025 are not yet published by KNBS, so the county series ends in 2024.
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

KNBS_COUNTY = ROOT / "data" / "knbs_id_county_2020_2024.csv"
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
    kn = pd.read_csv(KNBS_COUNTY)
    K = {norm(r.county): r for _, r in kn.iterrows()}
    A, P, C = (["%s%d" % (x, y) for y in range(2021, 2025)] for x in "apc")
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
               "cohort": v["cohort"], "apps_2024": int(K[k].a2024), "apps_per_young": round(K[k].a2024 / v["cohort"], 2),
               "apps_growth_22_24": round(100 * (K[k].a2024 / K[k].a2022 - 1), 1),
               "prod_rate": round(100 * sum(K[k][c_] for c_ in P) / sum(K[k][c_] for c_ in A), 1),
               "coll_rate": round(100 * sum(K[k][c_] for c_ in C) / sum(K[k][c_] for c_ in P), 1),
               "uncollected_21_24": int(sum(K[k][c_] for c_ in P) - sum(K[k][c_] for c_ in C)),
               "reg_2022": reg22[k],
               # new voters since the 2022 election as a share of adults (18+ in 2026) who were not registered in 2022
               "takeup_since_2022": round(100 * (reg + old - reg22[k]) / (v["youth"] + v["older"] - reg22[k]), 1),
               "group": "named" if k in NAMED else "rift_core" if k in RIFT_CORE else "nyanza" if k in NYANZA else "other",
               "phone": v.get("phone"), "secondary": v.get("secondary"), "urban": v.get("urban"), "north": k in NORTH}
        rows.append(row)
    df = pd.DataFrame(rows)
    rho = df[["apps_per_young", "prod_rate", "coll_rate", "reg_rate", "youth_gap", "takeup_since_2022", "youth_share",
              "young_pop_share", "phone", "urban", "secondary"]].corr(method="spearman").round(2)
    med = lambda col, mask: float(df[mask][col].median())
    N_, S_ = df.north, ~df.north
    summary = {
        "national_reg_rate": round(100 * df.reg_18_35.sum() / df.youth_18_35.sum(), 1),
        "national_older_rate": round(100 * df.reg_36_plus.sum() / sum(c[norm(x["county"])]["older"] for x in ie["counties"]), 1),
        "national_youth_share": round(100 * df.reg_18_35.sum() / (df.reg_18_35.sum() + df.reg_36_plus.sum()), 1),
        "national_apps_growth_22_24": round(100 * (NATIONAL["applications"][3] / NATIONAL["applications"][1] - 1), 1),
        "apps_per_young_2024": round(df.apps_2024.sum() / df.cohort.sum(), 2),
        "national_coll_rate": round(100 * kn[C].values.sum() / kn[P].values.sum(), 1),
        "gap_median": float(df.youth_gap.median()),
        **{f"rho_{a_}_{b_}": float(rho.loc[a_, b_]) for a_, b_ in [
            ("apps_per_young", "reg_rate"), ("apps_per_young", "youth_gap"), ("prod_rate", "reg_rate"), ("coll_rate", "reg_rate"),
            ("coll_rate", "youth_gap"), ("youth_share", "reg_rate"), ("young_pop_share", "reg_rate"), ("phone", "youth_gap"),
            ("urban", "reg_rate")]},
        "north_reg_median": med("reg_rate", N_), "rest_reg_median": med("reg_rate", S_),
        "north_older_median": med("older_rate", N_), "rest_older_median": med("older_rate", S_),
        "north_coll_median": med("coll_rate", N_), "rest_coll_median": med("coll_rate", S_),
        "claim": {g: {"counties": int((df.group == g).sum()),
                      **{m_: float(df[df.group == g][m_].median()) for m_ in ("apps_per_young", "prod_rate", "coll_rate", "takeup_since_2022", "youth_gap")},
                      "takeup_min": float(df[df.group == g].takeup_since_2022.min()),
                      "takeup_max": float(df[df.group == g].takeup_since_2022.max())}
                  for g in ("named", "rift_core", "nyanza", "other")},
    }
    Path(out).write_text(json.dumps({"national": NATIONAL, "summary": summary, "counties": rows}, indent=1))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
