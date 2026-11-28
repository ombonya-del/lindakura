"""Watch IEBC and the Kenya Gazette for new election notices and fold them into LindaKura's data.

Run on a schedule (see .github/workflows/gazette-watch.yml). Each run:
  1. Scans the pages in scripts/watch/sources.json for PDF links not seen before.
  2. Downloads each new PDF, labels it (polling stations, registration centres, register, tallying centres, results, other).
  3. Parses polling-station schedules into data/polling_stations_2027.csv (merged by station code).
  4. Writes data/gazetted_2027_summary.json for the dashboard and data/watch/last_run.md for the reviewer.
Nothing here publishes anything: the workflow opens a pull request, and a person approves it.

Usage: python3 scripts/watch_gazette.py [--local-pdf file.pdf ...]   (local files are for testing)
"""
import csv, hashlib, json, os, re, sys, tempfile, time
from datetime import datetime, timezone
from urllib.parse import urljoin

sys.path.insert(0, os.path.dirname(__file__))
from gazette_parse import parse_pdf, classify  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
WATCH = os.path.join(DATA, "watch")
CFG = json.load(open(os.path.join(ROOT, "scripts", "watch", "sources.json")))
SEEN_F = os.path.join(WATCH, "seen.json")
NOTICES_F = os.path.join(WATCH, "notices.json")
ST27_F = os.path.join(DATA, "polling_stations_2027.csv")
SUMMARY_F = os.path.join(DATA, "gazetted_2027_summary.json")
UA = {"User-Agent": "Theluthi-gazette-watch/1.0 (+https://theluthi.org; non-partisan civic election monitoring, powered by LindaKura)"}


def load(path, default):
    try:
        return json.load(open(path))
    except (OSError, ValueError):
        return default


def attempts(v):
    """Failed attempts recorded for a URL: 'error:N' -> N, legacy 'error' -> 1, anything else -> 0."""
    v = str(v or "")
    if not v.startswith("error"):
        return 0
    tail = v.split(":")[-1]
    return int(tail) if tail.isdigit() else 1


def pdf_title(text):
    """First substantial line of the PDF, as a readable title for the report."""
    for line in text.splitlines()[:40]:
        t = " ".join(line.split())
        if len(t) >= 12 and sum(c.isalpha() for c in t) > len(t) * .6 and not t.lower().startswith(("page ", "www.", "http")):
            return t[:140]
    return ""


def find_links(html, base):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for a in soup.find_all("a", href=True):
        u = urljoin(base, a["href"].strip())
        if any(p in u.lower() for p in CFG["link_patterns"]):
            out.append((u, " ".join(a.get_text(" ").split())[:200]))
    return out


def fetch_pdf(session, url):
    r = session.get(url, headers=UA, timeout=(30, 300), stream=True)
    r.raise_for_status()
    cap = CFG["max_pdf_mb"] * 1024 * 1024
    f = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    n = 0
    for chunk in r.iter_content(1 << 16):
        n += len(chunk)
        if n > cap:
            f.close(); os.unlink(f.name)
            raise ValueError(f"larger than {CFG['max_pdf_mb']} MB")
        f.write(chunk)
    f.close()
    return f.name


def merge_stations(rows, source):
    cur = {}
    if os.path.exists(ST27_F):
        for r in csv.DictReader(open(ST27_F)):
            cur[r["code"]] = r
    added = changed = 0
    for r in rows:
        new = {"code": r["code"], "name": r["name"], "ward_code": r["ward_code"],
               "voters": "" if r["voters"] is None else str(r["voters"]), "source": source}
        old = cur.get(r["code"])
        if old is None:
            added += 1
        elif (old["name"], old["voters"]) != (new["name"], new["voters"]):
            changed += 1
        cur[r["code"]] = new
    with open(ST27_F, "w", newline="") as f:
        w = csv.DictWriter(f, ["code", "name", "ward_code", "voters", "source"], lineterminator="\n")
        w.writeheader()
        for k in sorted(cur):
            w.writerow(cur[k])
    return added, changed, len(cur)


def write_summary():
    """County-level counts of gazetted 2027 stations and centres, keyed by IEBC county code."""
    if not os.path.exists(ST27_F):
        return None
    by = {}
    for r in csv.DictReader(open(ST27_F)):
        c = by.setdefault(r["code"][:3], {"stations": 0, "centres": set(), "voters": 0})
        c["stations"] += 1; c["centres"].add(r["code"][:13])
        c["voters"] += int(r["voters"] or 0)
    out = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "counties": {k: {"stations": v["stations"], "centres": len(v["centres"]), "voters": v["voters"]} for k, v in by.items()}}
    out["total_stations"] = sum(v["stations"] for v in out["counties"].values())
    json.dump(out, open(SUMMARY_F, "w"), indent=1)
    return out


def main(argv):
    os.makedirs(WATCH, exist_ok=True)
    seen = load(SEEN_F, {})
    notices = load(NOTICES_F, [])
    report = [f"# Gazette watch: {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC", ""]
    failures, new_items = [], []

    local = [a for a in argv if a.endswith(".pdf")]
    if local:
        new_items = [(os.path.abspath(p), os.path.basename(p), "local test") for p in local]
    else:
        import requests
        s = requests.Session()
        for src in CFG["sources"]:
            try:
                r = s.get(src["url"], headers=UA, timeout=60)
                r.raise_for_status()
                for u, label in find_links(r.text, src["url"]):
                    st = seen.get(u)
                    done = st is not None and not str(st).startswith("error")
                    gave_up = str(st).startswith("error") and attempts(st) >= 3
                    if not done and not gave_up and u not in [x[0] for x in new_items]:
                        new_items.append((u, label, src["name"]))
            except Exception as e:  # report and carry on
                failures.append(f"{src['name']} ({src['url']}): {type(e).__name__}: {e}"[:300])
        new_items = new_items[: CFG["max_downloads_per_run"]]

    station_rows_total = 0
    for url, label, src in new_items:
        entry = {"url": url, "label": label, "source": src, "found": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        path = None
        try:
            if local:
                path = url
            else:
                import requests
                path = fetch_pdf(requests.Session(), url)
                time.sleep(1)
            entry["sha256"] = hashlib.sha256(open(path, "rb").read()).hexdigest()
            rows, text = parse_pdf(path)
            entry["type"] = classify(text) if not rows else "polling_stations"
            entry["title"] = pdf_title(text) or entry["label"]
            if rows:
                a, c, total = merge_stations(rows, url)
                entry.update(rows=len(rows), added=a, changed=c)
                station_rows_total += len(rows)
        except Exception as e:
            entry["error"] = f"{type(e).__name__}: {e}"[:300]
        finally:
            if path and not local and os.path.exists(path):
                os.unlink(path)
        if "sha256" in entry and "error" not in entry:
            seen[url] = entry["sha256"]
        else:
            n = attempts(seen.get(url)) + 1
            seen[url] = f"error:{n}"
            entry["attempt"] = n
        notices.append(entry)

    summary = write_summary()
    json.dump(seen, open(SEEN_F, "w"), indent=1, sort_keys=True)
    json.dump(notices[-500:], open(NOTICES_F, "w"), indent=1)

    relevant = [n for n in notices[-len(new_items):] if n.get("type") not in (None, "other")] if new_items else []
    report.append(f"New documents checked: {len(new_items)}. Election-related: {len(relevant)}. Polling-station rows parsed: {station_rows_total}.")
    report.append("")
    for n in (notices[-len(new_items):] if new_items else []):
        tag = n.get("type", "error")
        extra = f" — {n['rows']} stations ({n['added']} new, {n['changed']} changed)" if n.get("rows") else ""
        err = f" — ERROR: {n['error']}" if n.get("error") else ""
        name = n.get("title") or n.get("label") or n["url"]
        retry = f" (attempt {n['attempt']} of 3; will retry)" if n.get("error") and n.get("attempt", 3) < 3 else ""
        report.append(f"- **{tag}**: [{name}]({n['url']}){extra}{err}{retry}")
    if summary:
        report += ["", f"Gazetted 2027 stations on file: **{summary['total_stations']:,}** across {len(summary['counties'])} counties."]
    if failures:
        report += ["", "Sources that could not be read this run:"] + [f"- {f}" for f in failures]
    report += ["", "Check before merging: open each polling-station notice and spot-check a few rows against the PDF."]
    open(os.path.join(WATCH, "last_run.md"), "w").write("\n".join(report) + "\n")
    print("\n".join(report))


if __name__ == "__main__":
    main(sys.argv[1:])
