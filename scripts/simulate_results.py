"""Generate simulated election-night feeds for the prototype (anonymised candidates A-D, invented numbers).

Writes data/results_demo/{iebc_stream,peoples_iebc,citizen_photo}.csv from the 2022 station list,
with a few planted problems so every check has something to find. Then run:
  python3 scripts/ingest_results.py --config scripts/results/adapters_demo.json --out data/results_demo.json --simulated
"""
import csv, os, random

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "results_demo")
os.makedirs(OUT, exist_ok=True)
rnd = random.Random(20270810)
CANDS = ["A", "B", "C", "D"]

stations = list(csv.DictReader(open(os.path.join(ROOT, "data", "polling_stations_2022.csv"))))
county_mix = {}
county_speed = {}
for s in stations:
    c = s["code"][:3]
    if c not in county_mix:
        a = rnd.uniform(.15, .75)
        b = (1 - a) * rnd.uniform(.75, .95)
        rest = 1 - a - b
        county_mix[c] = [a, b, rest * .7, rest * .3]
        county_speed[c] = rnd.uniform(.45, .95)

hdr = ["station_code", "registered", "rejected", "total_cast", "image_url", "received_at"] + [f"c_{k}" for k in CANDS]
files = {k: open(os.path.join(OUT, f"{k}.csv"), "w", newline="") for k in ("iebc_stream", "peoples_iebc", "citizen_photo")}
w = {k: csv.writer(f) for k, f in files.items()}
for k in w:
    w[k].writerow(hdr)

for s in stations:
    c = s["code"][:3]
    if rnd.random() > county_speed[c]:
        continue  # not yet reported
    reg = int(s["voters"])
    cast = int(reg * rnd.uniform(.5, .8))
    rej = int(cast * rnd.uniform(0, .015))
    mix = [max(.001, m * rnd.uniform(.8, 1.2)) for m in county_mix[c]]
    tot = sum(mix)
    votes = [int((cast - rej) * m / tot) for m in mix]
    votes[0] += (cast - rej) - sum(votes)
    img = f"https://example.invalid/forms/34a/{s['code']}.jpg"
    r = rnd.random()
    iebc_votes, iebc_cast, iebc_img = list(votes), cast, img
    if r < .003:
        iebc_cast = reg + rnd.randint(5, 60); iebc_votes[0] += iebc_cast - cast   # more votes than voters
    elif r < .008:
        iebc_votes[1] += rnd.randint(10, 90)                                       # candidates don't add up
    elif r < .018:
        iebc_img = ""                                                              # no form image
    w["iebc_stream"].writerow([s["code"], reg, rej, iebc_cast, iebc_img, "2027-08-10T20:00:00+03:00"] + iebc_votes)
    if rnd.random() < .55:
        pv = list(votes)
        if rnd.random() < .012:
            pv[rnd.randrange(4)] -= rnd.randint(20, 120)                           # partner tally differs from IEBC
            pv = [max(0, v) for v in pv]
        w["peoples_iebc"].writerow([s["code"], reg, rej, rej + sum(pv), "", "2027-08-10T21:00:00+03:00"] + pv)
    if rnd.random() < .12:
        w["citizen_photo"].writerow([s["code"], reg, rej, cast, "", "2027-08-10T19:30:00+03:00"] + votes)
for f in files.values():
    f.close()
print("simulated feeds written to", OUT)
