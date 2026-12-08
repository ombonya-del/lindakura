#!/usr/bin/env python3
"""Evidence archive for Electoral Watch content.

Captures what the watch has flagged, before it can be deleted, into the private Supabase
archive (tables evidence_items / evidence_mirrors, bucket "evidence"):

  x        flagged X posts (x_watch_items): X's public oEmbed and syndication records
  radar    every news item on the radar (all categories): the page itself
  source   the reports and articles behind the baseline indices (data/baseline.json) and the
           resource library: re-checked monthly, and stored again if they change
  gazette  IEBC and gazette notices found by the gazette watch: the PDF
  manual   any URL given with --url (e.g. a TikTok or Facebook link someone reports)

Each capture is stored byte for byte, fingerprinted with SHA-256, and chained in the database
(see supabase/migrations/20261130000000_evidence_archive.sql). Each URL is also sent to the
Internet Archive's Wayback Machine, so an independent copy exists.

    SUPABASE_URL=... SUPABASE_SERVICE_KEY=... python3 scripts/archive_evidence.py
    ... python3 scripts/archive_evidence.py --url https://www.tiktok.com/@x/video/1 --label "TikTok clip"
    ... python3 scripts/archive_evidence.py --anchor data/evidence_head.json   # also write the chain head
    python3 scripts/archive_evidence.py --dry-run                               # list what it would capture

Optional: ARCHIVE_ORG_ACCESS / ARCHIVE_ORG_SECRET (free archive.org S3 keys) use the
authenticated Save Page Now API, which has higher limits than anonymous saves.
"""
import argparse, gzip, hashlib, json, math, os, re, sys, time
import urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
import functools

print = functools.partial(print, flush=True)  # noqa: A001  (show progress live in the Actions log)

UA = "Mozilla/5.0 (compatible; theluthi-evidence/1.0; +https://theluthi.org)"
MAX_X, MAX_RADAR, MAX_GAZETTE, MAX_SOURCES, MAX_WAYBACK = 60, 80, 10, 25, 20
RADAR_DAYS = 30          # radar keeps 30 days of headlines
SOURCE_RECHECK_DAYS = 30  # re-capture baseline and library sources monthly; a changed page is stored as a new version
MAX_BYTES = 30 * 1024 * 1024
BUDGET_S = int(os.environ.get("ARCHIVE_BUDGET_S", "1080"))  # stop starting new work after 18 min
START = time.monotonic()


def time_left():
    return BUDGET_S - (time.monotonic() - START)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def now_utc():
    return datetime.now(timezone.utc)


def sha256(b):
    return hashlib.sha256(b).hexdigest()


# ---------- HTTP ----------
def http(url, method="GET", headers=None, data=None, timeout=60, limit=MAX_BYTES):
    """Returns (status, final_url, headers, body). Never raises for HTTP errors.
    `timeout` caps the whole request, not just each socket read."""
    h = {"User-Agent": UA}
    h.update(headers or {})
    req = urllib.request.Request(url, method=method, headers=h, data=data)
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=min(timeout, 60)) as r:
            chunks, size = [], 0
            while size <= limit:
                if time.monotonic() - t0 > timeout:
                    return 0, url, {}, b"timed out while downloading"
                c = r.read(65536)
                if not c:
                    break
                chunks.append(c)
                size += len(c)
            body = b"".join(chunks)
            if r.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
            return r.status, r.geturl(), dict(r.headers), body[:limit]
    except urllib.error.HTTPError as e:
        return e.code, url, dict(e.headers or {}), e.read(65536) if e.fp else b""
    except Exception as e:  # noqa: BLE001
        return 0, url, {}, str(e).encode()


class Supa:
    def __init__(self, base, key):
        self.base, self.key = base.rstrip("/"), key

    def _h(self, extra=None):
        h = {"apikey": self.key, "Authorization": f"Bearer {self.key}", "Content-Type": "application/json"}
        h.update(extra or {})
        return h

    def get(self, path):
        st, _, _, body = http(f"{self.base}/rest/v1/{path}", headers=self._h())
        if st != 200:
            raise RuntimeError(f"GET {path[:60]}: {st} {body[:200]!r}")
        return json.loads(body)

    def post(self, path, obj, prefer="return=representation"):
        st, _, _, body = http(f"{self.base}/rest/v1/{path}", "POST", self._h({"Prefer": prefer}), json.dumps(obj).encode())
        if st not in (200, 201, 204):
            raise RuntimeError(f"POST {path[:60]}: {st} {body[:300]!r}")
        return json.loads(body) if body else None

    def upload(self, path, data, ctype):
        st, _, _, body = http(f"{self.base}/storage/v1/object/evidence/{urllib.parse.quote(path)}", "POST",
                              {"apikey": self.key, "Authorization": f"Bearer {self.key}", "Content-Type": ctype,
                               "x-upsert": "false"}, data)
        if st not in (200, 201):
            raise RuntimeError(f"upload {path}: {st} {body[:200]!r}")


# ---------- captures ----------
def js_radix36(value):
    """Number.prototype.toString(36) as V8 computes it (shortest digits that round-trip)."""
    chars = "0123456789abcdefghijklmnopqrstuvwxyz"
    integer, fraction = math.floor(value), value - math.floor(value)
    delta = max(0.5 * (math.nextafter(value, math.inf) - value), math.nextafter(0.0, 1.0))
    frac = []
    if fraction >= delta:
        while True:
            fraction *= 36
            delta *= 36
            digit = int(fraction)
            frac.append(digit)
            fraction -= digit
            if fraction > 0.5 or (fraction == 0.5 and (digit & 1)):
                if fraction + delta > 1:
                    while True:  # round up, carrying into the integer part if needed
                        if not frac:
                            integer += 1
                            break
                        frac[-1] += 1
                        if frac[-1] < 36:
                            break
                        frac.pop()
                    break
            if fraction < delta:
                break
    ip, out = int(integer), ""
    while True:
        ip, r = divmod(ip, 36)
        out = chars[r] + out
        if not ip:
            break
    return out + ("." + "".join(chars[d] for d in frac) if frac else "")


def x_token(post_id):
    """Token the X embed widget sends to the syndication endpoint: ((id / 1e15) * pi) in base 36."""
    return re.sub(r"(0+|\.)", "", js_radix36((int(post_id) / 1e15) * math.pi))


def capture_x(post_id, url):
    canon = f"https://twitter.com/i/status/{post_id}"
    st1, _, _, b1 = http("https://publish.twitter.com/oembed?" + urllib.parse.urlencode(
        {"url": canon, "omit_script": "true", "dnt": "true"}), timeout=30)
    st2, _, _, b2 = http("https://cdn.syndication.twimg.com/tweet-result?" + urllib.parse.urlencode(
        {"id": post_id, "lang": "en", "token": x_token(post_id)}), timeout=30)
    rec = {"post_id": post_id, "url": url, "retrieved_utc": now_utc().isoformat(),
           "oembed": {"status": st1}, "syndication": {"status": st2}}
    for k, st, b in (("oembed", st1, b1), ("syndication", st2, b2)):
        if st == 200:
            try:
                rec[k]["body"] = json.loads(b)
            except ValueError:
                rec[k]["raw"] = b.decode("utf-8", "replace")[:20000]
    if "body" not in rec["oembed"] and "body" not in rec["syndication"]:
        return None, {"oembed": st1, "syndication": st2}
    syn = rec["syndication"].get("body") or {}
    oe = rec["oembed"].get("body") or {}
    meta = {"oembed_status": st1, "syndication_status": st2,
            "author": (syn.get("user") or {}).get("screen_name") or (oe.get("author_url") or "").rsplit("/", 1)[-1] or None,
            "posted_at": syn.get("created_at"), "favorites": syn.get("favorite_count"), "text": (syn.get("text") or "")[:600] or None,
            "media": [m.get("media_url_https") for m in syn.get("mediaDetails", []) if m.get("media_url_https")]}
    data = json.dumps(rec, ensure_ascii=False, sort_keys=True, indent=1).encode()
    return (data, "application/json", "x-oembed+syndication"), meta


GN_ORIG = re.compile(r'data-n-au="(https?://[^"]+)"')


def capture_page(url):
    st, final, hdr, body = http(url, timeout=45)
    if st != 200 or not body:
        return None, {"status": st}
    meta = {"status": st, "final_url": final, "content_type": hdr.get("Content-Type", "")}
    if "news.google." in urllib.parse.urlparse(final).netloc:
        m = GN_ORIG.search(body.decode("utf-8", "replace"))
        if m:
            st2, final2, hdr2, body2 = http(m.group(1), timeout=45)
            if st2 == 200 and body2:
                st, final, hdr, body = st2, final2, hdr2, body2
                meta.update({"status": st, "final_url": final, "content_type": hdr.get("Content-Type", ""), "via": "google-news"})
    ctype = (hdr.get("Content-Type") or "application/octet-stream").split(";")[0].strip()
    return (body, ctype, "http-fetch"), meta


EXT = {"application/json": "json", "text/html": "html", "application/pdf": "pdf", "text/plain": "txt"}


def save_to_b2(path, data, digest, ctype):
    """Save to Backblaze B2, read it back, check the fingerprint and lock it. True only when all of that worked."""
    if not os.environ.get("B2_KEY_ID"):
        return False
    try:
        import offsite_copy as off
        s3, bucket = off.b2(), os.environ["B2_BUCKET"].strip()
        s3.put_object(Bucket=bucket, Key=path, Body=data, ContentType=ctype, Metadata={"sha256": digest})
        if sha256(s3.get_object(Bucket=bucket, Key=path)["Body"].read()) != digest:
            print("  ! Backblaze copy did not match; keeping the file in Supabase")
            return False
        why = off.lock_one(s3, bucket, path)
        if why:
            print(f"  ! Backblaze: {why}; keeping the file in Supabase")
        return not why
    except Exception as e:  # noqa: BLE001
        print(f"  ! Backblaze unavailable ({type(e).__name__}); keeping the file in Supabase")
        return False


def store(sb, kind, ref, url, cap, meta, dry):
    data, ctype, method = cap
    digest = sha256(data)
    path = f"{kind}/{now_utc():%Y/%m/%d}/{re.sub(r'[^A-Za-z0-9_.-]', '_', ref)[:80]}-{digest[:12]}.{EXT.get(ctype, 'bin')}"
    if dry:
        print(f"  would store {path} ({len(data)} bytes)")
        return None
    if sb.get(f"evidence_items?select=seq&kind=eq.{kind}&ref=eq.{urllib.parse.quote(ref)}&content_sha256=eq.{digest}"):
        return None  # same bytes already archived
    if save_to_b2(path, data, digest, ctype):
        meta = {**meta, "stored": "backblaze"}
    else:  # never lose a capture: the next offsite run copies it across
        sb.upload(path, data, ctype)
    row = sb.post("evidence_items?on_conflict=kind,ref,content_sha256",
                  {"kind": kind, "ref": ref, "url": url, "method": method, "content_sha256": digest,
                   "bytes": len(data), "storage_path": path, "meta": meta},
                  "resolution=ignore-duplicates,return=representation")
    return row[0] if row else None


# ---------- Wayback ----------
def wayback_existing(url, since=None):
    """The most recent Wayback snapshot of url, if it was taken at or after `since` (datetime).
    With since=None, any snapshot, however old."""
    st, _, _, b = http("https://archive.org/wayback/available?" + urllib.parse.urlencode(
        {"url": url, "timestamp": now_utc().strftime("%Y%m%d%H%M%S")}), timeout=40, limit=65536)
    try:
        snap = json.loads(b)["archived_snapshots"]["closest"]
    except (ValueError, KeyError, TypeError):
        return None
    if snap.get("available") and (since is None or snap.get("timestamp", "") >= since.strftime("%Y%m%d%H%M%S")):
        return snap["url"].replace("http://", "https://", 1)
    return None


SPN_ERRORS = []


def wayback_submit(url):
    """Ask the Wayback Machine to save url. Returns a snapshot link if it answers quickly; otherwise
    the save carries on at archive.org and a later run picks up the link via wayback_existing()."""
    acc, sec = os.environ.get("ARCHIVE_ORG_ACCESS"), os.environ.get("ARCHIVE_ORG_SECRET")
    if acc and sec:
        st, _, _, b = http("https://web.archive.org/save", "POST",
                           {"Authorization": f"LOW {acc}:{sec}", "Accept": "application/json",
                            "Content-Type": "application/x-www-form-urlencoded"},
                           urllib.parse.urlencode({"url": url, "skip_first_archive": "1"}).encode(), timeout=60, limit=65536)
        try:
            ok = st == 200 and "job_id" in json.loads(b)
        except ValueError:
            ok = False
        if not ok and len(SPN_ERRORS) < 3:
            SPN_ERRORS.append(f"{st} {b[:160]!r}")
        return None
    st, final, hdr, _ = http("https://web.archive.org/save/" + url, timeout=25, limit=1024)
    loc = hdr.get("Content-Location") or ""
    if loc.startswith("/web/"):
        return "https://web.archive.org" + loc
    if re.search(r"/web/\d{14}", final):
        return final
    return None


def via_wayback(url, meta):
    """When a site blocks us (or a post is already gone), take the Wayback Machine's copy instead.
    If there is none yet, ask for one; the item is retried on the next run."""
    if time_left() < 90:
        return None, meta
    link = wayback_existing(url)
    if not link:
        link = wayback_submit(url)
    if not link:
        meta["wayback"] = "save requested; retried next run"
        return None, meta
    raw = re.sub(r"/web/(\d{14})[a-z_]*/", r"/web/\1id_/", link, count=1)  # id_ = the page as archived, no Wayback toolbar
    st, final, hdr, body = http(raw, timeout=90)
    if st != 200 or not body:
        meta["wayback"] = f"snapshot unreadable ({st} {body[:80]!r}): {link}"
        return None, meta
    ctype = (hdr.get("Content-Type") or "application/octet-stream").split(";")[0].strip()
    return (body, ctype, "wayback-copy"), {"via": "wayback", "wayback_url": link, "direct_fetch": meta}


def record_mirror(sb, row, meta):
    if row and meta.get("via") == "wayback":
        sb.post("evidence_mirrors?on_conflict=evidence_seq,service,mirror_url",
                {"evidence_seq": row["seq"], "service": "wayback", "mirror_url": meta["wayback_url"]},
                "resolution=ignore-duplicates,return=minimal")


# ---------- main ----------
def already(sb, kind, refs):
    have = set()
    refs = list(refs)
    for i in range(0, len(refs), 80):
        chunk = ",".join('"%s"' % r.replace('"', "") for r in refs[i:i + 80])
        for r in sb.get(f"evidence_items?select=ref&kind=eq.{kind}&ref=in.({urllib.parse.quote(chunk)})"):
            have.add(r["ref"])
    return have


def latest(sb, kind, refs):
    """ref -> time of its most recent capture."""
    out = {}
    refs = list(refs)
    for i in range(0, len(refs), 80):
        chunk = ",".join('"%s"' % r.replace('"', "") for r in refs[i:i + 80])
        for r in sb.get(f"evidence_items?select=ref,captured_at&kind=eq.{kind}&ref=in.({urllib.parse.quote(chunk)})"):
            t = datetime.fromisoformat(r["captured_at"].replace("Z", "+00:00"))
            if r["ref"] not in out or t > out[r["ref"]]:
                out[r["ref"]] = t
    return out


def collect_sources(root=ROOT):
    """Source links behind the baseline indices and the resource library: [{url, origin, title}]."""
    found = {}

    def walk(o, title=None):
        if isinstance(o, dict):
            t = o.get("k") or o.get("t") or o.get("title") or title
            for v in o.values():
                walk(v, t)
        elif isinstance(o, list):
            for v in o:
                walk(v, title)
        elif isinstance(o, str) and re.match(r"https?://", o):
            found.setdefault(o, {"url": o, "origin": "baseline", "title": title})

    try:
        walk(json.load(open(os.path.join(root, "data/baseline.json"), encoding="utf-8")))
    except (OSError, ValueError):
        pass
    try:
        html = open(os.path.join(root, "index.html"), encoding="utf-8").read()
        lib = html[html.index("const LIB=["):]
        lib = lib[:lib.index("\n];")]
        for m in re.finditer(r'\{t:"([^"]+)".*?\bu:"(https?://[^"]+)"', lib):
            found.setdefault(m.group(2), {"url": m.group(2), "origin": "library", "title": m.group(1)})
    except (OSError, ValueError):
        pass
    return list(found.values())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--url", help="capture one URL by hand (kind manual)")
    ap.add_argument("--label", help="short label for --url")
    ap.add_argument("--anchor", help="write the chain head (counts and hash only) to this JSON file")
    ap.add_argument("--no-wayback", action="store_true")
    a = ap.parse_args()

    base, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_SERVICE_KEY")
    if not base or not key:
        print("SUPABASE_URL and SUPABASE_SERVICE_KEY are needed", file=sys.stderr)
        return 2
    sb = Supa(base, key)
    new_rows, failed = [], []

    if a.url:
        ref = (a.label or "").strip()[:80] or hashlib.sha1(a.url.encode()).hexdigest()[:16]
        cap, meta = capture_page(a.url)
        if not cap and not a.no_wayback:
            cap, meta = via_wayback(a.url, meta)
        if cap:
            meta["label"] = a.label
            row = store(sb, "manual", ref, a.url, cap, meta, a.dry_run)
            if not a.dry_run:
                record_mirror(sb, row, meta)
            if row:
                new_rows.append(row)
        else:
            failed.append(("manual", a.url, meta))
    else:
        # X posts
        xs = sb.get("x_watch_items?select=id,url&order=added_at.desc&limit=400")
        done = already(sb, "x", [x["id"] for x in xs])
        todo = [x for x in xs if x["id"] not in done][:MAX_X]
        print(f"X: {len(todo)} to capture ({len(done)} already archived)")
        for x in todo:
            if time_left() < 300:
                print("  time budget reached; the rest wait for the next run")
                break
            cap, meta = capture_x(x["id"], x["url"])
            if not cap and not a.no_wayback:
                cap, meta = via_wayback(x["url"], meta)
            if not cap:
                failed.append(("x", x["url"], meta))
                continue
            row = store(sb, "x", x["id"], x["url"], cap, meta, a.dry_run)
            if not a.dry_run:
                record_mirror(sb, row, meta)
            if row:
                new_rows.append(row)
            time.sleep(1)

        # radar items
        since = (now_utc() - timedelta(days=RADAR_DAYS)).isoformat()
        rs = sb.get(f"radar_items?select=id,url,title,source,category"
                    f"&published_at=gte.{urllib.parse.quote(since)}&order=published_at.desc&limit=1000")
        done = already(sb, "radar", [r["id"] for r in rs])
        todo = [r for r in rs if r["id"] not in done][:MAX_RADAR]
        print(f"Radar: {len(todo)} to capture ({len(done)} already archived)")
        for r in todo:
            if time_left() < 240:
                print("  time budget reached; the rest wait for the next run")
                break
            cap, meta = capture_page(r["url"])
            if not cap and not a.no_wayback:
                cap, meta = via_wayback(r["url"], meta)
            if not cap:
                failed.append(("radar", r["url"], meta))
                continue
            meta.update({"title": r["title"], "outlet": r["source"], "category": r["category"]})
            row = store(sb, "radar", r["id"], r["url"], cap, meta, a.dry_run)
            if not a.dry_run:
                record_mirror(sb, row, meta)
            if row:
                new_rows.append(row)
            time.sleep(1)

        # gazette notices
        try:
            notices = json.load(open(os.path.join(ROOT, "data/watch/notices.json")))
        except (OSError, ValueError):
            notices = []
        refs = {hashlib.sha1(n["url"].encode()).hexdigest()[:20]: n for n in notices if n.get("url")}
        done = already(sb, "gazette", refs.keys())
        todo = [(k, n) for k, n in refs.items() if k not in done][:MAX_GAZETTE]
        print(f"Gazette: {len(todo)} to capture ({len(done)} already archived)")
        for k, n in todo:
            if time_left() < 200:
                print("  time budget reached; the rest wait for the next run")
                break
            cap, meta = capture_page(n["url"])
            if not cap and not a.no_wayback:
                cap, meta = via_wayback(n["url"], meta)
            if not cap:
                failed.append(("gazette", n["url"], meta))
                continue
            meta.update({"title": n.get("title"), "source": n.get("source"), "watch_sha256": n.get("sha256")})
            row = store(sb, "gazette", k, n["url"], cap, meta, a.dry_run)
            if not a.dry_run:
                record_mirror(sb, row, meta)
            if row:
                new_rows.append(row)

        # sources behind the baseline indices and the resource library
        srcs = {hashlib.sha1(x["url"].encode()).hexdigest()[:20]: x for x in collect_sources()}
        last = latest(sb, "source", srcs.keys())
        due = now_utc() - timedelta(days=SOURCE_RECHECK_DAYS)
        todo = [(k, x) for k, x in srcs.items() if k not in last or last[k] < due][:MAX_SOURCES]
        print(f"Sources: {len(todo)} to capture or re-check ({len(srcs)} linked from the baseline and library)")
        for k, x in todo:
            if time_left() < 150:
                print("  time budget reached; the rest wait for the next run")
                break
            cap, meta = capture_page(x["url"])
            if not cap and not a.no_wayback:
                cap, meta = via_wayback(x["url"], meta)
            if not cap:
                failed.append(("source", x["url"], meta))
                continue
            meta.update({"origin": x["origin"], "title": x["title"]})
            row = store(sb, "source", k, x["url"], cap, meta, a.dry_run)
            if not a.dry_run:
                record_mirror(sb, row, meta)
            if row:
                new_rows.append(row)

    print(f"Stored {len(new_rows)} new captures; {len(failed)} could not be fetched")
    for kind, url, meta in failed[:20]:
        print(f"  ! {kind} {url} {meta}")

    # Wayback copies: record snapshots that now exist, and ask for the missing ones
    if not a.dry_run and not a.no_wayback:
        mirrored = {m["evidence_seq"] for m in sb.get("evidence_mirrors?select=evidence_seq&service=eq.wayback&limit=5000")}
        recent = sb.get("evidence_items?select=seq,url,captured_at&order=seq.desc&limit=300")
        queue = [r for r in recent if r["seq"] not in mirrored]
        found = asked = 0
        for r in queue:
            if time_left() < 60 or asked >= MAX_WAYBACK:
                break
            since = datetime.fromisoformat(r["captured_at"].replace("Z", "+00:00")) - timedelta(days=1)
            link = wayback_existing(r["url"], since)
            if not link:
                link = wayback_submit(r["url"])
                asked += 1
                time.sleep(3)
            if link:
                sb.post("evidence_mirrors?on_conflict=evidence_seq,service,mirror_url",
                        {"evidence_seq": r["seq"], "service": "wayback", "mirror_url": link},
                        "resolution=ignore-duplicates,return=minimal")
                found += 1
        print(f"Wayback: {found} copies recorded, {asked} saves requested, {max(0, len(queue) - found)} still waiting")
        for e in SPN_ERRORS:
            print(f"  ! Wayback refused a save: {e}")

    if a.anchor and not a.dry_run:
        head = sb.get("evidence_head?select=*")[0]
        bad = [v for v in sb.post("rpc/evidence_verify", {}) if not v["ok"]]
        out = {"items": head["items"], "last_seq": head["last_seq"], "last_row_hash": head["last_row_hash"],
               "chain_ok": not bad, "broken_at": [v["seq"] for v in bad][:20],
               "checked_utc": now_utc().replace(microsecond=0).isoformat()}
        with open(a.anchor, "w") as f:
            json.dump(out, f, indent=1)
            f.write("\n")
        print(f"Anchor: {out['items']} items, head {str(out['last_row_hash'])[:12]}, chain ok: {out['chain_ok']}")
        if bad:
            return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
