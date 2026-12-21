#!/usr/bin/env python3
"""Periodic reports from the theluthi ecosystem (monthly or quarterly).

One run builds three reports for a period, each for a different reader:

  1. Public brief            reports/<id>.html + data/reports/<id>.json   (published on the hub)
     For the public, media, partners and funders. Aggregates only: what was reported, where,
     what changed since the last period, which false claims were fact-checked, how much evidence
     was preserved. No handles of small accounts, no raw posts.
  2. Referral annex          evidence/reports/<id>/referrals.html          (private, editors only)
     For duty-bearers: items grouped by the institution that can act (NCIC, IEBC, police,
     platforms), each with its evidence number, capture time, fingerprint and Wayback copy.
  3. Evidence dossier        evidence/reports/<id>/dossier.html            (private, editors only)
     For counsel and petitions: every item preserved in the period, with its chain hash and the
     result of the integrity check, ready to attach to an Evidence Act s.106B certificate.

    python3 scripts/build_reports.py                    # the last full quarter
    python3 scripts/build_reports.py --period 2026-Q4   # a quarter (to date if it is still running)
    python3 scripts/build_reports.py --period 2026-11   # a month
    python3 scripts/build_reports.py --offline          # public brief only, from the files in data/

With SUPABASE_URL and SUPABASE_SERVICE_KEY set, it also reads the flagged X posts and the evidence
archive, and uploads the two private reports.
"""
import argparse, html, json, os, re, sys, urllib.parse, urllib.request
from collections import Counter
from datetime import date, datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TYPES = {"intimidation": "Violence and intimidation", "bribery": "Vote buying", "disinfo": "Disinformation",
         "registration": "Register and ID cards", "station": "Polling stations", "results": "Results"}
REFER = [  # who can act on what
    ("NCIC and the National Police Service", "Threats, incitement and violence",
     lambda x: x.get("kind") == "x" and x.get("label") in ("Threat", "Ethnic incitement", "Ethnic mobilisation", "Abusive language")
     or x.get("type") == "intimidation"),
    ("IEBC", "Register, ID cards, polling stations, results and claims about the commission",
     lambda x: x.get("type") in ("registration", "station", "results") or x.get("section") in ("registration", "id", "stations", "results")),
    ("ORPP and political parties", "Nominations and party conduct", lambda x: x.get("section") == "nominations"),
    ("Platforms (X, Meta, TikTok)", "Flagged posts to review for takedown or labelling",
     lambda x: x.get("kind") == "x" and x.get("label") in ("Threat", "Ethnic incitement", "Unverified claim", "Unverified allegation", "Alarmist rhetoric")),
    ("Ethics and Anti-Corruption Commission, police", "Vote buying", lambda x: x.get("type") == "bribery"),
]
MON = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}


def period_bounds(pid, today):
    m = re.fullmatch(r"(\d{4})-Q([1-4])", pid)
    if m:
        y, q = int(m[1]), int(m[2])
        a = date(y, 3 * q - 2, 1)
        b = date(y + 1, 1, 1) if q == 4 else date(y, 3 * q + 1, 1)
        label = f"{['January–March', 'April–June', 'July–September', 'October–December'][q - 1]} {y}"
    else:
        m = re.fullmatch(r"(\d{4})-(\d{2})", pid)
        if not m:
            raise SystemExit("period must look like 2026-Q4 or 2026-11")
        y, mo = int(m[1]), int(m[2])
        a = date(y, mo, 1)
        b = date(y + 1, 1, 1) if mo == 12 else date(y, mo + 1, 1)
        label = a.strftime("%B %Y")
    partial = b > today
    return a, min(b, today + timedelta(days=1)), label + (" (to date)" if partial else ""), partial


def previous(pid):
    m = re.fullmatch(r"(\d{4})-Q([1-4])", pid)
    if m:
        y, q = int(m[1]), int(m[2])
        return f"{y - 1}-Q4" if q == 1 else f"{y}-Q{q - 1}"
    y, mo = map(int, pid.split("-"))
    return f"{y - 1}-12" if mo == 1 else f"{y}-{mo - 1:02d}"


def last_quarter(today):
    q = (today.month - 1) // 3 + 1
    return f"{today.year - 1}-Q4" if q == 1 else f"{today.year}-Q{q - 1}"


# ---------- data ----------
def load_json(path, default):
    try:
        return json.load(open(os.path.join(ROOT, path), encoding="utf-8"))
    except (OSError, ValueError):
        return default


class Supa:
    def __init__(self, base, key):
        self.base, self.key = base.rstrip("/"), key

    def get(self, path):
        req = urllib.request.Request(f"{self.base}/rest/v1/{path}", headers={"apikey": self.key, "Authorization": f"Bearer {self.key}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())

    def rpc(self, fn):
        req = urllib.request.Request(f"{self.base}/rest/v1/rpc/{fn}", data=b"{}", method="POST",
                                     headers={"apikey": self.key, "Authorization": f"Bearer {self.key}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read())

    def upload(self, path, data, ctype="text/html; charset=utf-8"):
        req = urllib.request.Request(f"{self.base}/storage/v1/object/evidence/{urllib.parse.quote(path)}", data=data, method="POST",
                                     headers={"apikey": self.key, "Authorization": f"Bearer {self.key}", "Content-Type": ctype, "x-upsert": "true"})
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status


def in_range(d, a, b):
    return a.isoformat() <= d[:10] < b.isoformat()


def narr_month(n):
    m = re.fullmatch(r"([A-Z][a-z]{2}) (\d{4})", n.get("date", ""))
    return f"{m[2]}-{MON[m[1]]:02d}" if m else None


def live_fact_checks(sb, have):
    """Fact-checks brought in by the fact-check feed (scripts/fact_checks.py), in the same shape as narratives.json."""
    try:
        rows = sb.get("fact_checks?select=url,source,published_on,verdict,claim,debunk,where_seen&status=eq.published&published_on=not.is.null&limit=1000")
    except Exception:
        return []   # before the fact-check migration is applied
    out = []
    for r in rows:
        if r["url"] in have:
            continue
        d = date.fromisoformat(r["published_on"])
        out.append({"id": "FC-" + r["url"][-12:], "verdict": r["verdict"], "date": d.strftime("%b %Y"), "claim": r["claim"],
                    "debunk": r["debunk"], "by": r["source"], "url": r["url"], "where": r.get("where_seen") or ""})
    return out


def gather(a, b, sb):
    news = [x for x in load_json("data/incidents_history.json", {}).get("items", []) if in_range(x["d"], a, b)]
    m0, m1 = a.isoformat()[:7], (b - timedelta(days=1)).isoformat()[:7]
    narr = [n for n in load_json("data/narratives.json", {}).get("items", []) if narr_month(n) and m0 <= narr_month(n) <= m1]
    posts = []
    if sb:
        narr += [n for n in live_fact_checks(sb, {n["url"] for n in narr}) if m0 <= narr_month(n) <= m1]
        rows = sb.get("x_watch_items?select=id,url,handle,posted_on,views,section,label,summary,reviewed&hidden=is.false&order=posted_on.desc&limit=2000")
        posts = [dict(r, date=r["posted_on"]) for r in rows]
    else:
        posts = load_json("data/x_watch.json", {}).get("posts", [])
    posts = [p for p in posts if in_range(p["date"], a, b)]
    ev, mirrors, chain = [], {}, None
    if sb:
        ev = sb.get(f"evidence_items?select=seq,kind,ref,url,method,content_sha256,bytes,storage_path,meta,captured_at,row_hash"
                    f"&captured_at=gte.{a.isoformat()}&captured_at=lt.{b.isoformat()}&order=seq.asc&limit=20000")
        if ev:
            for m in sb.get(f"evidence_mirrors?select=evidence_seq,mirror_url&evidence_seq=gte.{ev[0]['seq']}&evidence_seq=lte.{ev[-1]['seq']}&limit=20000"):
                mirrors.setdefault(m["evidence_seq"], m["mirror_url"])
        v = sb.rpc("evidence_verify")
        chain = {"items": len(v), "broken": [r["seq"] for r in v if not r["ok"]]}
    return news, narr, posts, ev, mirrors, chain


# ---------- analysis ----------
def summarise(news, prev_news, narr, posts, ev, mirrors, chain, a, b):
    by_type, prev_type = Counter(x["type"] for x in news), Counter(x["type"] for x in prev_news)
    by_county = Counter(x["county"] for x in news if x["county"])
    months = Counter(x["d"][:7] for x in news)
    labels = Counter(p["label"] for p in posts)
    findings = []
    total, ptotal = len(news), len(prev_news)
    if total:
        top_t, top_n = by_type.most_common(1)[0]
        ch = f", {'up' if total > ptotal else 'down'} from {ptotal} in the previous period" if ptotal and total != ptotal else ""
        findings.append(f"{total} election news reports on our six issues{ch}. The most reported was {TYPES[top_t].lower()} ({top_n}).")
        rising = [(t, n - prev_type.get(t, 0)) for t, n in by_type.items() if n - prev_type.get(t, 0) >= 5]
        if rising:
            t, d = max(rising, key=lambda x: x[1])
            findings.append(f"{TYPES[t]} rose the most: {by_type[t]} reports, {d} more than the previous period.")
    if by_county:
        c, n = by_county.most_common(1)[0]
        findings.append(f"{c} was named most often ({n} reports); {len(by_county)} counties were named at least once.")
    if posts:
        threats = sum(labels.get(k, 0) for k in ("Threat", "Ethnic incitement", "Ethnic mobilisation"))
        findings.append(f"{len(posts)} posts were flagged from the ElectionWatch folder, {threats} of them for threats, incitement or ethnic mobilisation.")
    if narr:
        findings.append(f"{len(narr)} false claim{'s were' if len(narr) > 1 else ' was'} debunked by independent fact-checkers.")
    if ev:
        findings.append(f"{len(ev)} items were preserved in the evidence archive, {sum(1 for e in ev if e['seq'] in mirrors)} with an independent Wayback copy"
                        + (f"; the integrity check passed for all {chain['items']} archived items." if chain and not chain["broken"] else "."))
    return {"findings": findings, "by_type": dict(by_type), "prev_by_type": dict(prev_type), "by_county": by_county.most_common(15),
            "months": sorted(months.items()), "labels": labels.most_common(), "total": total, "prev_total": ptotal,
            "archive": {"items": len(ev), "mirrored": sum(1 for e in ev if e["seq"] in mirrors),
                        "by_kind": dict(Counter(e["kind"] for e in ev)), "chain_ok": None if chain is None else not chain["broken"]}}


# ---------- HTML ----------
CSS = """body{font:16px/1.55 "DM Sans",system-ui,sans-serif;color:#0F2A1E;background:#FAF7F0;margin:0}
main{max-width:860px;margin:0 auto;padding:32px 20px 60px}h1,h2{font-family:"DM Serif Display",Georgia,serif;font-weight:400}
h1{font-size:38px;line-height:1.1;margin:6px 0}h2{font-size:24px;margin:34px 0 8px;border-top:1px solid #E3DCCB;padding-top:20px}
.k{font-size:12px;letter-spacing:.1em;text-transform:uppercase;font-weight:700;color:#5B6B62}.wm{font-family:"DM Serif Display",Georgia,serif;font-size:20px}
.lead li{margin:6px 0}table{width:100%;border-collapse:collapse;font-size:14px;margin:8px 0}th,td{text-align:left;padding:7px 8px;border-bottom:1px solid #E3DCCB;vertical-align:top}
th{font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:#5B6B62}.num{text-align:right;font-variant-numeric:tabular-nums}
.note{font-size:13px;color:#5B6B62}.pill{display:inline-block;font-size:11px;font-weight:800;padding:2px 8px;border-radius:99px;background:#C8102E;color:#fff}
.up{color:#C8102E}.dn{color:#00663C}.mono{font-family:ui-monospace,Menlo,monospace;font-size:12px;word-break:break-all}a{color:#00663C}
.restricted{background:#C8102E;color:#fff;padding:8px 12px;border-radius:8px;font-weight:700;font-size:14px}
@media print{body{background:#fff}main{padding:0}h2{break-after:avoid}tr{break-inside:avoid}}"""
FONTS = '<link href="https://fonts.googleapis.com/css2?family=DM+Serif+Display&family=DM+Sans:opsz,wght@9..40,400;9..40,700&display=swap" rel="stylesheet">'
e = html.escape


def page(title, body):
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{e(title)}</title>{FONTS}<style>{CSS}</style></head><body><main>{body}</main></body></html>')


def bars(rows, width=520, color="#00663C"):
    if not rows:
        return '<p class="note">No data for this period.</p>'
    mx = max(v for _, v in rows) or 1
    h = 22 * len(rows)
    out = [f'<svg viewBox="0 0 {width + 230} {h}" width="100%" role="img" aria-label="Bar chart">']
    for i, (k, v) in enumerate(rows):
        w = round(v / mx * width)
        out.append(f'<text x="0" y="{i * 22 + 15}" font-size="13" fill="#0F2A1E">{e(str(k))}</text>'
                   f'<rect x="170" y="{i * 22 + 4}" width="{w}" height="14" rx="3" fill="{color}"/>'
                   f'<text x="{176 + w}" y="{i * 22 + 15}" font-size="12" fill="#5B6B62">{v}</text>')
    out.append("</svg>")
    return "".join(out)


def public_html(pid, label, s, news, narr, posts, base, partial):
    t = s["by_type"]
    rows = "".join(
        f'<tr><td>{e(TYPES[k])}</td><td class="num">{t.get(k, 0)}</td><td class="num">{s["prev_by_type"].get(k, 0)}</td>'
        f'<td class="num {"up" if t.get(k, 0) > s["prev_by_type"].get(k, 0) else "dn" if t.get(k, 0) < s["prev_by_type"].get(k, 0) else ""}">'
        f'{t.get(k, 0) - s["prev_by_type"].get(k, 0):+d}</td></tr>' for k in TYPES)
    top = sorted(news, key=lambda x: x["d"], reverse=True)
    picks, seen = [], set()
    for x in top:
        if x["type"] not in seen:
            picks.append(x)
            seen.add(x["type"])
    narr_html = "".join(f'<tr><td><span class="pill">{e(n["verdict"])}</span></td><td>{e(n["claim"])}<br><span class="note">{e(n["debunk"])}</span></td>'
                        f'<td><a href="{e(n["url"])}">{e(n["by"])}</a></td></tr>' for n in narr) or '<tr><td colspan="3" class="note">None in this period.</td></tr>'
    pub_posts = [p for p in posts if p.get("handle") and (p.get("views") or 0) >= 1000][:8]
    post_html = "".join(f'<tr><td>{e(p["label"])}</td><td>{e(p["summary"])}</td><td class="note">{e(p["date"])}</td></tr>' for p in pub_posts)
    idx = "".join(f'<tr><td>{e(a["title"])}</td><td class="num">{a["index"]["value"] if a.get("index") else "—"}</td><td class="note">{e((a.get("index") or {}).get("short", ""))}</td></tr>'
                  for a in base.get("areas", []))
    arc = s["archive"]
    body = f"""<div class="wm">the·lu·thi</div><div class="k">Electoral Watch · {'Quarterly' if 'Q' in pid else 'Monthly'} brief · {e(label)}</div>
<h1>Kenya's road to 2027: {e(label)}</h1>
<p class="note">Published {date.today():%d %B %Y} by Community Media Trust (CoMeT). Non-partisan: it measures institutions and processes, not candidates' politics.{' The period is still running; figures are to date.' if partial else ''}</p>
<h2>Key findings</h2><ul class="lead">{''.join(f'<li>{e(f)}</li>' for f in s['findings']) or '<li>No reports in this period.</li>'}</ul>
<h2>What was reported, and how it changed</h2>
<table><thead><tr><th>Issue</th><th class="num">This period</th><th class="num">Previous</th><th class="num">Change</th></tr></thead><tbody>{rows}</tbody></table>
<p class="note">News reports in Kenyan and international media whose headline names the issue. Reports, not verified incidents.</p>
<h2>Where</h2>{bars(s['by_county'][:12])}<p class="note">Counties named in headlines. Most reports name no county.</p>
<h2>When</h2>{bars([(datetime.strptime(m, '%Y-%m').strftime('%b %Y'), n) for m, n in s['months']], color='#C8102E')}
<h2>Examples from the period</h2><table><tbody>{''.join(f'<tr><td>{e(TYPES[x["type"]])}</td><td><a href="{e(x["url"])}">{e(x["title"])}</a><br><span class="note">{e(x["src"])} · {e(x["d"])}{" · " + e(x["county"]) if x["county"] else ""}</span></td></tr>' for x in picks)}</tbody></table>
<h2>False claims fact-checked</h2><table><tbody>{narr_html}</tbody></table>
<h2>Flagged posts</h2>{bars(s['labels'], color='#E8B23A')}
{('<table><tbody>' + post_html + '</tbody></table><p class="note">Our summaries of posts from accounts with 1,000+ views. Labels are provisional judgements, not findings of wrongdoing.</p>') if post_html else ''}
<h2>The pipeline indices</h2><table><thead><tr><th>Area</th><th class="num">Index</th><th>Basis</th></tr></thead><tbody>{idx}</tbody></table>
<h2>Evidence preserved</h2><p>{arc['items']} items were captured into the tamper-evident archive in this period ({', '.join(f'{v} {k}' for k, v in arc['by_kind'].items()) or 'none'}), {arc['mirrored']} with an independent Wayback Machine copy.{' The archive integrity check passed.' if arc['chain_ok'] else ''}</p>
<h2>Method and limits</h2><p class="note">News: Google News searched month by month; kept only when the headline names one of six issues; counties only where named. Coverage of older periods is thinner, so compare periods with care. Flagged posts: curated by editors into the ElectionWatch folder and labelled with a published rulebook. Fact-checks: Africa Check, AFP Fact Check, PesaCheck and partners. Evidence: captured within 30 minutes, fingerprinted (SHA-256), chained and mirrored. Contact: admin@theluthi.org.</p>"""
    return page(f"the·lu·thi · {label}", body)


def item_row(x, mirrors):
    w = mirrors.get(x.get("seq"))
    copy = f'<a href="{e(w)}">Wayback</a>' if w else "—"
    return (f'<tr><td class="num">{x.get("seq", "")}</td><td>{e(x.get("what", ""))}<br><a href="{e(x["url"])}" class="mono">{e(x["url"])}</a></td>'
            f'<td class="note">{e(str(x.get("captured_at", ""))[:19].replace("T", " "))}</td>'
            f'<td class="mono">{e(x.get("content_sha256", "")[:16])}…</td><td>{copy}</td></tr>')


def restricted_html(pid, label, kind, ev, posts, news, mirrors, chain):
    ev_by_ref = {}
    for x in ev:
        ev_by_ref.setdefault((x["kind"], x["ref"]), x)
    hdr = (f'<div class="restricted">RESTRICTED · editors and named recipients only · do not publish</div>'
           f'<div class="wm" style="margin-top:14px">the·lu·thi</div><div class="k">Electoral Watch · {e(label)}</div>')
    if kind == "dossier":
        rows = "".join(item_row(dict(x, what=f'{x["kind"]} · {(x.get("meta") or {}).get("title") or (x.get("meta") or {}).get("author") or x["ref"]}'), mirrors) for x in ev)
        ch = ("Integrity check: all archived items verified." if chain and not chain["broken"]
              else f"Integrity check FAILED at items {chain['broken'][:20]}." if chain else "Integrity check not run.")
        body = (hdr + f'<h1>Evidence dossier</h1><p>{len(ev)} items preserved in this period. {e(ch)} Each row can be produced with an '
                f'Evidence Act s.106B certificate (see docs/evidence.md, or the certificate button on the hub\'s Evidence archive page).</p>'
                f'<table><thead><tr><th class="num">No.</th><th>Item</th><th>Captured (UTC)</th><th>SHA-256</th><th>Copy</th></tr></thead><tbody>{rows}</tbody></table>')
        return page(f"Evidence dossier · {label}", body)
    items = [dict(p, kind="x", what=f'{p["label"]}: {p["summary"]} ({"@" + p["handle"] if p.get("handle") else "small account"}, {p.get("views") or 0:,} views)',
                  **{k: v for k, v in (ev_by_ref.get(("x", p["id"])) or {}).items() if k in ("seq", "captured_at", "content_sha256")}) for p in posts]
    items += [dict(x, what=f'{TYPES[x["type"]]}: {x["title"]} ({x["src"]})', **{k: v for k, v in (ev_by_ref.get(("radar", x["id"])) or {}).items()
               if k in ("seq", "captured_at", "content_sha256")}) for x in news]
    secs = []
    for who, what, test in REFER:
        sel = [x for x in items if test(x)]
        if sel:
            secs.append(f'<h2>{e(who)}</h2><p class="note">{e(what)} · {len(sel)} items</p><table><thead><tr><th class="num">No.</th><th>Item</th>'
                        f'<th>Captured (UTC)</th><th>SHA-256</th><th>Copy</th></tr></thead><tbody>{"".join(item_row(x, mirrors) for x in sel[:200])}</tbody></table>')
    body = (hdr + '<h1>Referral annex</h1><p>Items from this period grouped by the institution that can act on them. Numbers refer to the evidence archive; '
            'items without a number are news reports that the archive had not captured. Send each section only to the named institution, with a covering letter and, '
            'for formal complaints, a certificate for each item relied on.</p>' + "".join(secs))
    return page(f"Referral annex · {label}", body)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--period", help="2026-Q4 or 2026-11 (default: last full quarter)")
    ap.add_argument("--offline", action="store_true", help="public brief only, from local files")
    a = ap.parse_args()
    today = datetime.now(timezone.utc).date()
    pid = a.period or last_quarter(today)
    start, end, label, partial = period_bounds(pid, today)
    pstart, pend, _, _ = period_bounds(previous(pid), today)
    base, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_SERVICE_KEY")
    sb = Supa(base, key) if base and key and not a.offline else None
    news, narr, posts, ev, mirrors, chain = gather(start, end, sb)
    prev_news = [x for x in load_json("data/incidents_history.json", {}).get("items", []) if in_range(x["d"], pstart, pend)]
    s = summarise(news, prev_news, narr, posts, ev, mirrors, chain, start, end)
    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "data", "reports"), exist_ok=True)
    open(os.path.join(ROOT, "reports", f"{pid}.html"), "w", encoding="utf-8").write(
        public_html(pid, label, s, news, narr, posts, load_json("data/baseline.json", {}), partial))
    rec = {"id": pid, "label": label, "kind": "quarterly" if "Q" in pid else "monthly", "from": start.isoformat(), "to": end.isoformat(),
           "partial": partial, "built": datetime.now(timezone.utc).replace(microsecond=0).isoformat(), "findings": s["findings"],
           "totals": {"news": s["total"], "flagged_posts": len(posts), "fact_checks": len(narr), "preserved": s["archive"]["items"]},
           "by_type": s["by_type"], "url": f"reports/{pid}.html"}
    json.dump(rec, open(os.path.join(ROOT, "data", "reports", f"{pid}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    idx_path = os.path.join(ROOT, "data", "reports", "index.json")
    idx = [r for r in load_json("data/reports/index.json", []) if r["id"] != pid] + [
        {k: rec[k] for k in ("id", "label", "kind", "from", "to", "partial", "built", "totals", "url")}]
    json.dump(sorted(idx, key=lambda r: r["from"], reverse=True), open(idx_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"Public brief: reports/{pid}.html · {s['total']} news reports · {len(posts)} flagged posts · {len(narr)} fact-checks · {len(ev)} preserved")
    if sb:
        for kind in ("referrals", "dossier"):
            sb.upload(f"reports/{pid}/{kind}.html", restricted_html(pid, label, kind, ev, posts, news, mirrors, chain).encode("utf-8"))
        print(f"Private: evidence/reports/{pid}/referrals.html and dossier.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
