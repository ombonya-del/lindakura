"""Women among candidates and winners, 2013-2022, by seat, party and county (estimated from names).

Source: Kura254 historical results (IEBC results 2013, 2017, 2022), via github.com/pitsolu/iebc-data.
Credit Kura254 and the original sources.

Candidates' sex is not recorded, so it is estimated from given names, for aggregate statistics only:
- woman-representative candidates are all women by law, so names much more common among them
  (ratio >= 4 against other candidates, seen at least twice) are treated as female;
- common male given names are never treated as female;
- a candidate counts as a woman if any of their names is female.
Checked against official 2022 totals (NDI/IRI observer report, from IEBC): women candidates
governor 26 vs 23, senate 44 vs 45, National Assembly 223 vs 216, MCA 1,345 vs 1,324;
women elected governor 6 vs 7, senate 5 vs 3, MP 28 vs 29, MCA 123 vs 115.
Individual labels are never published. Party x seat cells with fewer than 20 candidates are suppressed.

Usage: python3 scripts/candidate_history.py results.csv scripts/male_names.txt data/candidates_history.json
"""
import collections, csv, json, re, sys

rows = [x for x in csv.DictReader(open(sys.argv[1], encoding="utf-8-sig")) if x["race"] != "president"]
male = set(open(sys.argv[2]).read().split())
tok = lambda s: [t for t in re.findall(r"[A-Z]+", s.upper()) if len(t) >= 3]
wr = [x for x in rows if x["race"] == "women_rep"]
ot = [x for x in rows if x["race"] != "women_rep"]
f = collections.Counter(t for x in wr for t in set(tok(x["candidate"])))
o = collections.Counter(t for x in ot for t in set(tok(x["candidate"])))
F, O = len(wr), len(ot)
female = {t for t, n in f.items() if n >= 2 and (n / F) / ((o[t] + .5) / O) >= 4} - male
is_w = lambda x: x["race"] == "women_rep" or any(t in female for t in tok(x["candidate"]))

# winners: most votes in each contest
best = {}
for x in rows:
    k = (x["year"], x["race"], x["county_code"], x["constituency_code"], x["ward_code"])
    v = int(x["votes"] or 0)
    if k not in best or v > best[k][0]:
        best[k] = (v, id(x))
won = {i for _, i in best.values()}

RACES = ["governor", "senator", "women_rep", "mp", "mca"]
def agg(sel):
    c = dict(cand=0, women=0, won=0, women_won=0)
    for x in sel:
        w, wn = is_w(x), id(x) in won
        c["cand"] += 1; c["women"] += w; c["won"] += wn; c["women_won"] += w and wn
    return c

out = {"method": __doc__.strip().split("\n\n")[1], "national": {}, "party_2022": {}, "county_2022": {}}
for y in ("2013", "2017", "2022"):
    out["national"][y] = {r: agg([x for x in rows if x["year"] == y and x["race"] == r]) for r in RACES}

y22 = [x for x in rows if x["year"] == "2022" and x["race"] in ("mp", "mca", "governor", "senator")]
pc = collections.Counter(x["party"] for x in y22)
for p, n in pc.most_common():
    if n < 150:
        break
    cell = {}
    for r in ("mp", "mca"):
        a = agg([x for x in y22 if x["party"] == p and x["race"] == r])
        cell[r] = a if a["cand"] >= 20 else None
    cell["all"] = agg([x for x in y22 if x["party"] == p])
    out["party_2022"][p] = cell

for cc in sorted({x["county_code"] for x in y22}):
    sel = [x for x in y22 if x["county_code"] == cc and x["race"] in ("mp", "mca")]
    out["county_2022"][cc] = agg(sel)

json.dump(out, open(sys.argv[3], "w"), indent=1)
n = out["national"]
for y in n:
    print(y, {r: f"{n[y][r]['women']}/{n[y][r]['cand']} won {n[y][r]['women_won']}/{n[y][r]['won']}" for r in RACES})
for p, c in list(out["party_2022"].items())[:14]:
    a = c["all"]; print(p, f"{a['women']}/{a['cand']} = {100*a['women']/a['cand']:.1f}%  won {a['women_won']}/{a['won']}")
