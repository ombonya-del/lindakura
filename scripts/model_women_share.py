"""Estimate women's share of registered voters per county and per constituency.

Usage:
  python3 scripts/model_women_share.py V3_T2.3.rda \
      data/iebc_2022_registered_voters_per_constituency.csv data/women_share_estimates.json

Inputs: KNBS 2019 census single-year age x sex x county/sub-county (rKenyaCensus V3_T2.3),
IEBC 2022 registered voters per constituency, IEBC national 2022 share of women (49.12%),
IEBC 2017->2022 youth enrolment change (female -7.75%, male -2.89%).
See docs/women-on-register.md for the method and its limits.
"""
import csv, json, re, sys
import pyreadr

NAT_SHARE = 0.4912
YOUTH = (1 - 0.0775) / (1 - 0.0289)  # ~0.950
BETAS = (0, .3, .6)
YS = (.90, YOUTH, 1.0)
norm = lambda s: re.sub(r"[^a-z]", "", s.lower().replace("city", ""))


def ages(g):
    e = {"f15": 0, "m15": 0, "fco": 0, "mco": 0}
    for _, r in g.iterrows():
        a = r.Age
        n = 100 if a == "100+" else int(a) if a.isdigit() else None
        if n is None:
            continue
        if n >= 15:
            e["f15"] += r.Female; e["m15"] += r.Male
        if 11 <= n <= 14:
            e["fco"] += r.Female; e["mco"] += r.Male
    return e


df = pyreadr.read_r(sys.argv[1])["V3_T2.3"]
df[["Male", "Female"]] = df[["Male", "Female"]].fillna(0)  # suppressed cells: ages 90+, forests
cen, sub = {}, {}
for (c, s), g in df.groupby(["County", "SubCounty"]):
    e = ages(g)
    if s == "ALL":
        cen[norm(c)] = e
    else:
        sub.setdefault(norm(c), {})[norm(s)] = (s, e)

cons = {}
for r in csv.DictReader(open(sys.argv[2])):
    cons.setdefault(norm(r["county_name"]), []).append((r["constituency_name"], int(r["registered_voters"])))
assert set(cons) == set(cen)

reg_c = {c: sum(r for _, r in l) for c, l in cons.items()}
# statistical units: constituencies matched to a same-name sub-county, plus one residual group per county
units = {}
for c, lst in cons.items():
    S = sub[c]; U = []; used = {"f15": 0, "m15": 0, "fco": 0, "mco": 0}
    rest = []
    for name, R in lst:
        k = norm(name)
        ccov = reg_c[c] / (cen[c]["f15"] + cen[c]["m15"])
        ok = k in S and (S[k][1]["f15"] + S[k][1]["m15"]) > 0 and \
            .6 <= (R / (S[k][1]["f15"] + S[k][1]["m15"])) / ccov <= 1.5  # same name, plausibly same area
        if ok:
            e = S[k][1]; U.append(dict(cons=[name], R=R, e=e, grouped=False))
            for x in used: used[x] += e[x]
        else:
            rest.append((name, R))
    if rest:
        e = {x: max(0, cen[c][x] - used[x]) for x in used}
        U.append(dict(cons=[n for n, _ in rest], R=sum(r for _, r in rest), e=e, grouped=True))
    units[c] = U

reg = {c: sum(r for _, r in l) for c, l in cons.items()}
E = sum(v["f15"] + v["m15"] for v in cen.values()); R = sum(reg.values()); covn = R / E


def unit_calc(e, Rr, th, y):
    Ef, Em = e["f15"], e["m15"]
    # women register at th x men's rate; rates above 1 just mean people registered from elsewhere
    pm = Rr / (th * Ef + Em)
    F = Rr * th * Ef / (th * Ef + Em); M = Rr - F
    Pf = e["fco"] + max(0, Ef - F); Pm = e["mco"] + max(0, Em - M)
    ny = th * y
    return dict(F=F, R=Rr, sh=F / Rr, nf=ny * Pf, nm=Pm, miss=max(0, Ef * pm - F), Ef=Ef, Em=Em)


def theta(t0, b, cov):
    return t0 * (min(max(cov, .05), 1.2) / covn) ** b


def county_run(t0, b, y):
    out = {}
    for c, e in cen.items():
        Rc = reg[c]; th = theta(t0, b, Rc / (e["f15"] + e["m15"]))
        out[c] = unit_calc(e, Rc, th, y)
    return out


def calib(b):
    lo, hi = .5, 1.2
    for _ in range(60):
        mid = (lo + hi) / 2
        s = sum(v["F"] for v in county_run(mid, b, YOUTH).values()) / R
        lo, hi = (mid, hi) if s < NAT_SHARE else (lo, mid)
    return mid


def solve(f, target, lo=.2, hi=5.0):
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) < target else (lo, mid)
    return (lo + hi) / 2


def full(b, y, t0):
    C = county_run(t0, b, y); res = {}
    for c, U in units.items():
        base = []
        for u in U:
            Eu = u["e"]["f15"] + u["e"]["m15"]
            base.append(theta(t0, b, u["R"] / Eu) if Eu > 0 else theta(t0, b, C[c]["R"] / (C[c]["Ef"] + C[c]["Em"])))
        def calc(k):
            return [unit_calc(u["e"], u["R"], th * k, y) if (u["e"]["f15"] + u["e"]["m15"]) > 0 else None for u, th in zip(U, base)]
        k = solve(lambda k: sum((r or {"F": 0})["F"] for r in calc(k)), C[c]["F"])
        rs = calc(k)
        cnew = C[c]["nf"] / (C[c]["nf"] + C[c]["nm"])
        def newshare(j):
            rr = [unit_calc(u["e"], u["R"], th * k, y * j) if r else None for u, th, r in zip(U, base, rs)]
            nf = sum(x["nf"] for x in rr if x); nm = sum(x["nm"] for x in rr if x)
            return nf / (nf + nm), rr
        j = solve(lambda j: newshare(j)[0], cnew, .2, 5)
        rn = newshare(j)[1]
        res[c] = dict(county=C[c], cnew=cnew,
                      units=[dict(sh=(r or C[c])["sh"], new=(x["nf"] / (x["nf"] + x["nm"])) if x else cnew,
                                  F=(r or {"F": 0})["F"], miss=(r or {"miss": 0})["miss"]) for r, x in zip(rs, rn)])
    return res


T = {b: calib(b) for b in BETAS}
runs = {(b, y): full(b, y, T[b]) for b in BETAS for y in YS}
central = runs[(.3, YOUTH)]
p = lambda x: round(100 * x, 1)
out = {"counties": {}, "constituencies": []}
for c in cons:
    cc = central[c]["county"]
    allv = [runs[g][c]["county"]["sh"] for g in runs]; newv = [runs[g][c]["cnew"] for g in runs]
    out["counties"][c] = dict(all=dict(est=p(cc["sh"]), lo=p(min(allv) - .005), hi=p(max(allv) + .005)),
                              fresh=dict(est=p(central[c]["cnew"]), lo=p(min(newv) - .005), hi=p(max(newv) + .005)),
                              reg=cc["R"], women=round(cc["F"]), missing=round(cc["miss"]))
    for i, u in enumerate(units[c]):
        allv = [runs[g][c]["units"][i]["sh"] for g in runs]; newv = [runs[g][c]["units"][i]["new"] for g in runs]
        cu = central[c]["units"][i]; pad = .015 if u["grouped"] else .005
        for name in u["cons"]:
            Rn = next(r for n, r in cons[c] if n == name)
            out["constituencies"].append(dict(county=c, name=name, reg=Rn, grouped=u["grouped"], group=u["cons"] if u["grouped"] else [],
                all=dict(est=p(cu["sh"]), lo=p(min(allv) - pad), hi=p(max(allv) + pad)),
                fresh=dict(est=p(cu["new"]), lo=p(min(newv) - pad), hi=p(max(newv) + pad)),
                women=round(cu["F"] * Rn / u["R"]), missing=round(cu["miss"] * Rn / u["R"])))
out["meta"] = dict(registered=R, eligible=round(E), national_share=NAT_SHARE, theta0=T, youth_factor=YOUTH)
json.dump(out, open(sys.argv[3], "w"), indent=1)
print("units grouped:", sum(1 for x in out["constituencies"] if x["grouped"]), "of", len(out["constituencies"]))
