"""Ingest polling-station results from several sources, check them, and publish a summary.

Sources are configured in scripts/results/adapters.json. Each adapter reads one feed into the
canonical row format:
  station_code (15 digits), source, registered, rejected, total_cast, votes {candidate: n},
  image_url, received_at
Built-in adapter kinds:
  - "csv":  a CSV file or URL with columns station_code, registered, rejected, total_cast,
            image_url, received_at, and one column per candidate named c_<ID> (e.g. c_A, c_B).
  - "json": a JSON file or URL (a list of objects, or an object holding the list under "list_key"),
            with a "fields" mapping from canonical names to the feed's keys (dotted paths allowed).
            Use this for IEBC's livestream once its format is published.

Checks: votes cast above registered voters; candidate votes + rejected not equal to votes cast;
IEBC row without a form image; independent source disagreeing with IEBC; stations not yet reported.

Outputs:
  - a summary JSON (default data/results_live.json) for the dashboard
  - if SUPABASE_URL and SUPABASE_SERVICE_KEY are set: upserts rows into results_station and the
    summary into results_summary, which the live dashboard reads

Usage:
  python3 scripts/ingest_results.py [--config scripts/results/adapters.json] [--out data/results_live.json]
                                    [--watch SECONDS] [--simulated]
"""
import argparse, csv, io, json, os, sys, time
from collections import defaultdict
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
SOURCES = ("iebc_stream", "iebc_portal", "peoples_iebc", "citizen_photo", "observer")
MAX_FLAGGED = 400


def read_text(loc):
    if loc.startswith(("http://", "https://")):
        import requests
        r = requests.get(loc, timeout=60, headers={"User-Agent": "Theluthi-results/1.0 (+https://theluthi.org; powered by LindaKura)"})
        r.raise_for_status()
        return r.text
    return open(os.path.join(ROOT, loc) if not os.path.isabs(loc) else loc).read()


def to_int(v):
    try:
        return int(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def dig(obj, path):
    for k in path.split("."):
        if not isinstance(obj, dict):
            return None
        obj = obj.get(k)
    return obj


def adapter_csv(cfg):
    rows = []
    for r in csv.DictReader(io.StringIO(read_text(cfg["location"]))):
        votes = {k[2:]: to_int(v) for k, v in r.items() if k and k.startswith("c_") and to_int(v) is not None}
        rows.append(dict(station_code=r.get("station_code", "").strip(), source=cfg["source"],
                         registered=to_int(r.get("registered")), rejected=to_int(r.get("rejected")),
                         total_cast=to_int(r.get("total_cast")), votes=votes,
                         image_url=(r.get("image_url") or "").strip() or None, received_at=r.get("received_at") or None))
    return rows


def adapter_json(cfg):
    data = json.loads(read_text(cfg["location"]))
    items = dig(data, cfg["list_key"]) if cfg.get("list_key") else data
    f = cfg["fields"]
    rows = []
    for it in items or []:
        votes_raw = dig(it, f["votes"]) if f.get("votes") else {}
        if isinstance(votes_raw, list):  # e.g. [{"candidate": "A", "votes": 12}, ...]
            votes = {str(dig(v, f.get("vote_candidate", "candidate"))): to_int(dig(v, f.get("vote_count", "votes"))) for v in votes_raw}
        else:
            votes = {str(k): to_int(v) for k, v in (votes_raw or {}).items()}
        rows.append(dict(station_code=str(dig(it, f["station_code"]) or "").strip(), source=cfg["source"],
                         registered=to_int(dig(it, f["registered"])) if f.get("registered") else None,
                         rejected=to_int(dig(it, f["rejected"])) if f.get("rejected") else None,
                         total_cast=to_int(dig(it, f["total_cast"])) if f.get("total_cast") else None,
                         votes={k: v for k, v in votes.items() if v is not None},
                         image_url=dig(it, f["image_url"]) if f.get("image_url") else None,
                         received_at=dig(it, f["received_at"]) if f.get("received_at") else None))
    return rows


ADAPTERS = {"csv": adapter_csv, "json": adapter_json}


def load_reference():
    """Expected stations and registered voters: gazetted 2027 list if present, else 2022."""
    path = os.path.join(DATA, "polling_stations_2027.csv")
    label = "gazetted 2027"
    if not os.path.exists(path) or os.path.getsize(path) < 100:
        path, label = os.path.join(DATA, "polling_stations_2022.csv"), "2022 (2027 list not yet gazetted)"
    ref = {}
    for r in csv.DictReader(open(path)):
        ref[r["code"]] = to_int(r["voters"])
    return ref, label


def check(rows, ref):
    """Return per-station flags and cross-source mismatches."""
    by_station = defaultdict(dict)
    flags = []
    unknown = 0
    for r in rows:
        code = r["station_code"]
        if code not in ref:
            unknown += 1
            flags.append(dict(station=code, source=r["source"], reason="unknown_station"))
            continue
        if r["registered"] is None:
            r["registered"] = ref[code]
        by_station[code][r["source"]] = r
        vs = sum(r["votes"].values())
        if r["total_cast"] is not None and r["registered"] is not None and r["total_cast"] > r["registered"]:
            flags.append(dict(station=code, source=r["source"], reason="over_registered",
                              detail=f"{r['total_cast']} cast, {r['registered']} registered"))
        if r["total_cast"] is not None and vs + (r["rejected"] or 0) != r["total_cast"]:
            flags.append(dict(station=code, source=r["source"], reason="sum_mismatch",
                              detail=f"candidates {vs} + rejected {r['rejected'] or 0} ≠ cast {r['total_cast']}"))
        if r["source"] in ("iebc_stream", "iebc_portal") and not r["image_url"]:
            flags.append(dict(station=code, source=r["source"], reason="missing_image"))
    for code, srcs in by_station.items():
        base = srcs.get("iebc_stream") or srcs.get("iebc_portal")
        if not base:
            continue
        for s, r in srcs.items():
            if s in ("iebc_stream", "iebc_portal"):
                continue
            diff = {c: (base["votes"].get(c), r["votes"].get(c)) for c in set(base["votes"]) | set(r["votes"])
                    if base["votes"].get(c) is not None and r["votes"].get(c) is not None and base["votes"].get(c) != r["votes"].get(c)}
            if diff:
                flags.append(dict(station=code, source=s, reason="source_mismatch",
                                  detail="; ".join(f"{c}: IEBC {a} vs {b}" for c, (a, b) in sorted(diff.items()))))
    return by_station, flags, unknown


def summarise(by_station, flags, ref, ref_label, source_status, simulated):
    county = defaultdict(lambda: dict(expected=0, reported={s: 0 for s in SOURCES}, flags=0, cast=0, registered=0))
    for code, v in ref.items():
        c = county[code[:3]]
        c["expected"] += 1
        c["registered"] += v or 0
    totals = defaultdict(int)
    counted = 0
    for code, srcs in by_station.items():
        c = county[code[:3]]
        for s in srcs:
            c["reported"][s] += 1
        base = srcs.get("iebc_stream") or srcs.get("iebc_portal")
        if base:
            counted += 1
            c["cast"] += base["total_cast"] or 0
            for k, n in base["votes"].items():
                totals[k] += n
    for f in flags:
        county[f["station"][:3]]["flags"] += 1
    reasons = defaultdict(int)
    for f in flags:
        reasons[f["reason"]] += 1
    return dict(
        updated=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        simulated=simulated,
        reference=ref_label,
        expected_stations=len(ref),
        iebc_reported=counted,
        stations_any_source=len(by_station),
        candidate_totals=dict(sorted(totals.items())),
        flag_counts=dict(reasons),
        flagged_stations=len({f["station"] for f in flags}),
        counties=county,
        flagged=sorted(flags, key=lambda f: (f["reason"] != "over_registered", f["reason"] != "source_mismatch", f["station"]))[:MAX_FLAGGED],
        sources=source_status,
    )


def push_supabase(rows, summary, election):
    url, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_SERVICE_KEY")
    if not (url and key):
        return "skipped (SUPABASE_URL / SUPABASE_SERVICE_KEY not set)"
    import requests
    h = {"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json",
         "Prefer": "resolution=merge-duplicates,return=minimal"}
    body = [dict(election=election, station_code=r["station_code"], source=r["source"], registered=r["registered"],
                 rejected=r["rejected"], total_cast=r["total_cast"], votes=r["votes"], image_url=r["image_url"],
                 received_at=r["received_at"]) for r in rows if len(r["station_code"]) == 15 and r["station_code"].isdigit()]
    for i in range(0, len(body), 1000):
        r = requests.post(f"{url}/rest/v1/results_station?on_conflict=election,station_code,source", headers=h,
                          data=json.dumps(body[i:i + 1000]), timeout=120)
        r.raise_for_status()
    r = requests.post(f"{url}/rest/v1/results_summary?on_conflict=election", headers=h,
                      data=json.dumps([dict(election=election, summary=summary, updated_at=summary["updated"])]), timeout=60)
    r.raise_for_status()
    return f"upserted {len(body)} rows and summary"


def run_once(args):
    cfg = json.load(open(os.path.join(ROOT, args.config)))
    ref, ref_label = load_reference()
    rows, status = [], []
    for a in cfg["adapters"]:
        if not a.get("enabled", True):
            continue
        try:
            got = ADAPTERS[a["kind"]](a)
            rows += got
            status.append(dict(name=a["name"], source=a["source"], ok=True, rows=len(got)))
        except Exception as e:
            status.append(dict(name=a["name"], source=a["source"], ok=False, error=f"{type(e).__name__}: {e}"[:200]))
    by_station, flags, unknown = check(rows, ref)
    summary = summarise(by_station, flags, ref, ref_label, status, args.simulated)
    out = os.path.join(ROOT, args.out)
    json.dump(summary, open(out, "w"), separators=(",", ":"))
    sb = push_supabase(rows, summary, cfg.get("election", "2027-presidential")) if not args.simulated else "skipped (simulated)"
    print(f"{summary['updated']}: {len(rows)} rows, IEBC {summary['iebc_reported']}/{summary['expected_stations']} stations, "
          f"flags {dict(summary['flag_counts'])}, unknown codes {unknown}. Supabase: {sb}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--config", default="scripts/results/adapters.json")
    p.add_argument("--out", default="data/results_live.json")
    p.add_argument("--watch", type=int, default=0, help="repeat every N seconds")
    p.add_argument("--simulated", action="store_true")
    args = p.parse_args()
    while True:
        try:
            run_once(args)
        except Exception as e:  # keep the loop alive on election night
            print(f"run failed: {type(e).__name__}: {e}", file=sys.stderr)
            if not args.watch:
                raise
        if not args.watch:
            break
        time.sleep(args.watch)


if __name__ == "__main__":
    main()
