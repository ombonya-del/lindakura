#!/usr/bin/env python3
"""the·lu·thi weekly bulletin: a one-page visual status report, plus a social card.

For partners and the public. It shows the week's trends against the previous eight weeks, what is
concerning and why, and what each actor can do about it.

    python3 scripts/build_bulletin.py                 # last full ISO week (Monday to Sunday)
    python3 scripts/build_bulletin.py --week 2026-W48

Writes reports/bulletin-<week>.html (the bulletin), reports/bulletin-<week>.png (a 1080x1350 card for
WhatsApp, X, Facebook and LinkedIn), data/reports/bulletin-<week>.json, and lists it in
data/reports/index.json. With SUPABASE_URL and SUPABASE_SERVICE_KEY it also reads flagged X posts and
the evidence archive.
"""
import argparse, html, json, os, re, sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_reports as R  # noqa: E402

ROOT = R.ROOT
FONT_DIR = os.path.join(ROOT, "assets", "fonts")
TYPES = R.TYPES
COLOR = {"intimidation": "#C8102E", "bribery": "#B97800", "disinfo": "#7A1E48", "registration": "#2B6C8F", "station": "#0F2A1E", "results": "#00663C"}
# Why each issue matters, and what each actor can do about a rise. Plain, non-partisan, actionable.
PLAYBOOK = {
    "intimidation": ("Violence and intimidation push women and young aspirants out of the race before nominations, and keep voters at home.",
                     [("NCIC and police", "Act on referred threats and incitement; investigate and say publicly what was done."),
                      ("Parties", "Condemn attacks by name, including by their own supporters."),
                      ("Partners", "Alert the rapid-referral network for aspirants in the counties named."),
                      ("Public", "Report threats through KuraMaisha; don't share violent clips.")]),
    "bribery": ("Vote buying turns the vote into a transaction and shuts out candidates without money, most often women and young people.",
                [("Police and EACC", "Investigate reported handouts and prosecute under the Election Offences Act."),
                 ("IEBC", "Remind aspirants and parties of the offence and the penalties."),
                 ("Public", "Your vote is not for sale: report offers, don't hand over ID cards.")]),
    "disinfo": ("False claims about IEBC, the register or results erode trust in the vote and are used to justify rejecting outcomes.",
                [("IEBC", "Rebut false claims within a day on its official channels."),
                 ("Platforms", "Label or remove posts already debunked by fact-checkers."),
                 ("Media and community radio", "Pre-bunk: explain the process before the rumour arrives."),
                 ("Public", "Check on KuraMaisha before you forward.")]),
    "registration": ("Gaps in the register decide who can vote at all. Women and young people are under-registered.",
                     [("IEBC", "Publish registration figures by sex and age, ward by ward."),
                      ("Registration of Persons", "Clear the backlog of uncollected ID cards."),
                      ("Partners", "Target drives at the wards with the widest gaps.")]),
    "station": ("Polling-station changes can disenfranchise voters, especially if they are moved far from home without notice.",
                [("IEBC", "Gazette stations early and notify affected voters."),
                 ("Public", "Check your station; report unexpected transfers.")]),
    "results": ("Disputes over results transmission and tallying are where trust breaks down after the vote.",
                [("IEBC", "Publish the results-transmission rules and Form 34A images in full."),
                 ("Parliament", "Keep the legal duty to stream results from polling stations."),
                 ("Observers and media", "Report from forms, not from party claims.")]),
}
e = html.escape


def week_bounds(wid):
    m = re.fullmatch(r"(\d{4})-W(\d{2})", wid)
    if not m:
        raise SystemExit("week must look like 2026-W48")
    a = date.fromisocalendar(int(m[1]), int(m[2]), 1)
    return a, a + timedelta(days=7)


def last_week(today):
    y, w, _ = (today - timedelta(days=7)).isocalendar()
    return f"{y}-W{w:02d}"


def analyse(news, a, posts):
    weeks = [(a - timedelta(days=7 * i), a - timedelta(days=7 * (i - 1))) for i in range(8, -1, -1)]  # 8 previous + this
    series = {t: [sum(1 for x in news if x["type"] == t and R.in_range(x["d"], wa, wb)) for wa, wb in weeks] for t in TYPES}
    this = {t: s[-1] for t, s in series.items()}
    avg = {t: sum(s[:-1]) / 8 for t, s in series.items()}
    last = {t: s[-2] for t, s in series.items()}
    concerns = []
    for t in TYPES:
        if this[t] >= 3 and this[t] >= 1.5 * max(avg[t], 1):
            concerns.append((t, f"{this[t]} reports this week, against an average of {avg[t]:.1f} over the previous eight weeks."))
    threats = [p for p in posts if p.get("label") in ("Threat", "Ethnic incitement", "Ethnic mobilisation")]
    if len(threats) >= 2 and "intimidation" not in [c[0] for c in concerns]:
        concerns.append(("intimidation", f"{len(threats)} flagged posts this week carry threats, incitement or ethnic mobilisation."))
    concerns.sort(key=lambda c: -this[c[0]])
    return weeks, series, this, avg, last, concerns


def spark(vals, color, w=150, h=36):
    mx = max(vals) or 1
    pts = " ".join(f"{i * w / (len(vals) - 1):.1f},{h - 3 - v / mx * (h - 8):.1f}" for i, v in enumerate(vals))
    lx, ly = w, h - 3 - vals[-1] / mx * (h - 8)
    return (f'<svg viewBox="0 0 {w + 6} {h}" width="{w + 6}" height="{h}" aria-hidden="true"><polyline fill="none" stroke="{color}" stroke-width="2.5" '
            f'stroke-linejoin="round" points="{pts}"/><circle cx="{lx}" cy="{ly:.1f}" r="4" fill="{color}"/></svg>')


CSS = """*{box-sizing:border-box}body{font:15px/1.5 "DM Sans",system-ui,sans-serif;color:#0F2A1E;background:#FAF7F0;margin:0}
.wrap{max-width:980px;margin:0 auto;padding:28px 20px 50px}.top{background:#0F2A1E;color:#fff;border-radius:16px;padding:26px 28px;position:relative;overflow:hidden}
.top:after{content:"";position:absolute;left:0;right:0;bottom:0;height:6px;background:linear-gradient(90deg,#000 0 33.3%,#fff 33.3% 34.3%,#C8102E 34.3% 65.7%,#fff 65.7% 66.7%,#00663C 66.7%)}
.wm{font-family:"DM Serif Display",Georgia,serif;font-size:22px}.k{font-size:12px;letter-spacing:.12em;text-transform:uppercase;font-weight:700;opacity:.75}
h1{font-family:"DM Serif Display",Georgia,serif;font-weight:400;font-size:40px;line-height:1.08;margin:8px 0 4px}h2{font-family:"DM Serif Display",Georgia,serif;font-weight:400;font-size:26px;margin:30px 0 10px}
.big{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-top:18px}.big div{background:rgba(255,255,255,.08);border-radius:12px;padding:12px 14px}.big b{display:block;font-size:34px;line-height:1.1}
.big span{font-size:12.5px;opacity:.85}.tiles{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.tile{background:#fff;border:1px solid #E3DCCB;border-radius:12px;padding:14px 16px;border-top:5px solid var(--c)}.tile .n{font-size:30px;font-weight:800;line-height:1}
.tile .lab{font-weight:700;margin-bottom:6px}.ch{font-size:12.5px;font-weight:700}.up{color:#C8102E}.dn{color:#00663C}.eq{color:#5B6B62}.mut{color:#5B6B62;font-size:12.5px}
.concern{background:#fff;border:1px solid #E3DCCB;border-left:6px solid var(--c);border-radius:12px;padding:16px 18px;margin:12px 0}
.concern h3{margin:0 0 4px;font-size:18px}.why{margin:8px 0}.do{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin-top:8px}
.do div{background:#F3EEE3;border-radius:8px;padding:8px 10px;font-size:13.5px}.do b{display:block;font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:#5B6B62}
.calm{background:#E7F2EC;border-radius:12px;padding:14px 16px}.two{display:grid;grid-template-columns:1.2fr 1fr;gap:16px}
.list{background:#fff;border:1px solid #E3DCCB;border-radius:12px;padding:6px 16px}.list li{margin:10px 0}.list a{color:#0F2A1E;font-weight:700;text-decoration:none}
.bar{display:grid;grid-template-columns:120px 1fr 30px;gap:8px;align-items:center;margin:7px 0;font-size:14px}.bar i{display:block;height:12px;border-radius:6px;background:#00663C}
.foot{margin-top:30px;font-size:12.5px;color:#5B6B62;border-top:1px solid #E3DCCB;padding-top:12px}a{color:#00663C}
@media (max-width:720px){.big,.tiles,.do,.two{grid-template-columns:1fr 1fr}.two{grid-template-columns:1fr}h1{font-size:30px}}
@media print{body{background:#fff}.wrap{padding:0}.concern,.tile{break-inside:avoid}}"""


def bulletin_html(wid, a, b, weeks, series, this, avg, last, concerns, news, posts, narr, preserved):
    total, ltotal = sum(this.values()), sum(last.values())
    counties = Counter(x["county"] for x in news if x["county"] and R.in_range(x["d"], a, b)).most_common(6)
    top = sorted((x for x in news if R.in_range(x["d"], a, b)), key=lambda x: x["d"], reverse=True)[:6]
    def ch(t):
        d = this[t] - last[t]
        return f'<span class="ch {"up" if d > 0 else "dn" if d < 0 else "eq"}">{"▲" if d > 0 else "▼" if d < 0 else "■"} {abs(d) if d else "no change"}{" on last week" if d else ""}</span>'
    tiles = "".join(f'<div class="tile" style="--c:{COLOR[t]}"><div class="lab">{e(TYPES[t])}</div><div style="display:flex;justify-content:space-between;align-items:end">'
                    f'<span class="n">{this[t]}</span>{spark(series[t], COLOR[t])}</div>{ch(t)}<div class="mut">8-week average {avg[t]:.1f}</div></div>' for t in TYPES)
    conc = "".join(f'<div class="concern" style="--c:{COLOR[t]}"><h3>{e(TYPES[t])}</h3><div class="mut">{e(why_n)}</div>'
                   f'<p class="why"><b>Why it matters.</b> {e(PLAYBOOK[t][0])}</p><b>What should happen</b><div class="do">'
                   + "".join(f'<div><b>{e(who)}</b>{e(what)}</div>' for who, what in PLAYBOOK[t][1]) + '</div></div>' for t, why_n in concerns)
    if not conc:
        conc = '<div class="calm"><b>No issue rose sharply this week.</b> Reports stayed within the range of the previous eight weeks. We keep watching.</div>'
    mx = counties[0][1] if counties else 1
    cbars = "".join(f'<div class="bar"><span>{e(c)}</span><i style="width:{n / mx * 100:.0f}%"></i><span>{n}</span></div>' for c, n in counties) or '<p class="mut">No county named in this week\'s headlines.</p>'
    stories = "".join(f'<li><span class="mut">{e(TYPES[x["type"]])} · {e(x["src"])}{" · " + e(x["county"]) if x["county"] else ""}</span><br><a href="{e(x["url"])}">{e(x["title"])}</a></li>' for x in top) or "<li class='mut'>No reports this week.</li>"
    labels = Counter(p["label"] for p in posts).most_common(5)
    fc = "".join(f'<li><a href="{e(n["url"])}">{e(n["claim"])}</a><br><span class="mut">{e(n["verdict"])} · {e(n["by"])}</span></li>' for n in narr)
    body = f"""<div class="wrap"><div class="top"><div class="wm">the·lu·thi</div><div class="k">Weekly status · Electoral Watch · {e(wid)}</div>
<h1>Week of {a:%d %B %Y}</h1><div style="opacity:.85">{a:%d %b} to {(b - timedelta(days=1)):%d %b %Y} · {(date(2027, 8, 10) - b).days} days to polling day</div>
<div class="big"><div><b>{total}</b><span>election news reports ({'+' if total >= ltotal else ''}{total - ltotal} on last week)</span></div><div><b>{len(concerns)}</b><span>issue{'s' if len(concerns) != 1 else ''} of concern</span></div>
<div><b>{len(posts)}</b><span>posts flagged on X</span></div><div><b>{preserved if preserved is not None else '—'}</b><span>items preserved as evidence</span></div></div></div>
<h2>What's concerning</h2>{conc}
<h2>The week in six issues</h2><div class="tiles">{tiles}</div><p class="mut">Each line shows the last nine weeks; the dot is this week.</p>
<div class="two"><div><h2>Top stories</h2><ul class="list">{stories}</ul></div><div><h2>Where</h2>{cbars}
{('<h2>Flagged on X</h2>' + ''.join(f'<div class="bar"><span>{e(l)}</span><i style="width:{n / labels[0][1] * 100:.0f}%;background:#E8B23A"></i><span>{n}</span></div>' for l, n in labels)) if labels else ''}
{('<h2>Fact-checked</h2><ul class="list">' + fc + '</ul>') if fc else ''}</div></div>
<div class="foot">News reports are published articles whose headline names the issue, not incidents we have verified. Flagged posts are labelled by editors with a published rulebook; labels are not findings of wrongdoing. Non-partisan: we measure institutions and processes, not candidates' politics. Full data: theluthi.org · admin@theluthi.org · An initiative of Community Media Trust (CoMeT).</div></div>"""
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>the·lu·thi weekly · {e(wid)}</title>'
            f'{R.FONTS.replace("wght@9..40,400;9..40,700", "wght@9..40,400;9..40,700;9..40,800")}<style>{CSS}</style></head><body>{body}</body></html>')


def card_png(path, wid, a, this, last, concerns, posts):
    from PIL import Image, ImageDraw, ImageFont
    W, H = 1080, 1350
    im = Image.new("RGB", (W, H), "#0F2A1E")
    d = ImageDraw.Draw(im)
    serif = lambda s: ImageFont.truetype(os.path.join(FONT_DIR, "DMSerifDisplay-Regular.ttf"), s)
    def sans(s, w=400):
        f = ImageFont.truetype(os.path.join(FONT_DIR, "DMSans-Variable.ttf"), s)
        try:
            f.set_variation_by_axes([min(40, max(9, s // 3)), w])
        except Exception:  # noqa: BLE001
            pass
        return f
    for x0, x1, c in [(0, .333, "#000000"), (.333, .343, "#FFFFFF"), (.343, .657, "#C8102E"), (.657, .667, "#FFFFFF"), (.667, 1, "#00663C")]:
        d.rectangle([int(x0 * W), H - 18, int(x1 * W), H], fill=c)
    d.text((70, 70), "the·lu·thi", font=serif(52), fill="#FFFFFF")
    d.text((70, 140), f"WEEKLY STATUS · {wid}", font=sans(26, 700), fill="#E8B23A")
    d.text((70, 185), f"Week of {a:%d %B %Y}", font=serif(64), fill="#FFFFFF")
    total = sum(this.values())
    stats = [(str(total), "news reports"), (str(len(concerns)), "issues of concern"), (str(len(posts)), "posts flagged")]
    for i, (n, l) in enumerate(stats):
        x = 70 + i * 320
        d.rounded_rectangle([x, 300, x + 290, 470], 22, fill="#1F4D37")
        d.text((x + 24, 315), n, font=sans(84, 800), fill="#FFFFFF")
        d.text((x + 26, 425), l, font=sans(26, 500), fill="#E3DCCB")
    y = 520
    mx = max(max(this.values()), 1)
    for t in TYPES:
        dlt = this[t] - last[t]
        d.text((70, y), TYPES[t], font=sans(30, 600), fill="#FFFFFF")
        bw = int(320 * this[t] / mx)
        d.rounded_rectangle([520, y + 8, 520 + max(bw, 6), y + 34], 13, fill=COLOR[t] if COLOR[t] != "#0F2A1E" else "#8FB3A1")
        d.text((530 + max(bw, 6), y), str(this[t]), font=sans(30, 800), fill="#FFFFFF")
        col = "#FF6B5E" if dlt > 0 else "#7FD1A3" if dlt < 0 else "#9AA6B0"
        if dlt > 0:
            d.polygon([(948, y + 32), (968, y + 32), (958, y + 12)], fill=col)
        elif dlt < 0:
            d.polygon([(948, y + 12), (968, y + 12), (958, y + 32)], fill=col)
        else:
            d.rectangle([951, y + 16, 965, y + 28], fill=col)
        if dlt:
            d.text((976, y), str(abs(dlt)), font=sans(28, 700), fill=col)
        y += 62
    y += 20
    d.text((70, y), "WHAT'S CONCERNING", font=sans(26, 700), fill="#E8B23A")
    y += 46
    lines = [f"{TYPES[t]}: {PLAYBOOK[t][1][0][0]} — {PLAYBOOK[t][1][0][1]}" for t, _ in concerns[:2]] or ["Nothing rose sharply this week. We keep watching."]
    for ln in lines:
        words, cur = ln.split(), ""
        for w in words:
            if d.textlength(cur + " " + w, font=sans(30, 500)) > 940:
                d.text((70, y), cur.strip(), font=sans(30, 500), fill="#FFFFFF")
                y += 42
                cur = ""
            cur += " " + w
        d.text((70, y), cur.strip(), font=sans(30, 500), fill="#FFFFFF")
        y += 56
    d.text((70, H - 90), f"theluthi.org · {(date(2027, 8, 10) - a - timedelta(days=7)).days} days to polling day · non-partisan", font=sans(26, 500), fill="#E3DCCB")
    im.save(path, optimize=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", help="ISO week, e.g. 2026-W48 (default: last full week)")
    a_ = ap.parse_args()
    today = datetime.now(timezone.utc).date()
    wid = a_.week or last_week(today)
    a, b = week_bounds(wid)
    base, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_SERVICE_KEY")
    sb = R.Supa(base, key) if base and key else None
    news_all = R.load_json("data/incidents_history.json", {}).get("items", [])
    _, narr, posts, ev, _, _ = R.gather(a, b, sb)
    narr = [n for n in narr if R.narr_month(n) == a.isoformat()[:7] or R.narr_month(n) == (b - timedelta(days=1)).isoformat()[:7]]
    weeks, series, this, avg, last, concerns = analyse(news_all, a, posts)
    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "data", "reports"), exist_ok=True)
    rid = f"bulletin-{wid}"
    open(os.path.join(ROOT, "reports", f"{rid}.html"), "w", encoding="utf-8").write(
        bulletin_html(wid, a, b, weeks, series, this, avg, last, concerns, news_all, posts, narr, len(ev) if sb else None))
    card_png(os.path.join(ROOT, "reports", f"{rid}.png"), wid, a, this, last, concerns, posts)
    rec = {"id": rid, "label": f"Week of {a:%d %B %Y}", "kind": "weekly", "from": a.isoformat(), "to": b.isoformat(), "partial": b > today,
           "built": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
           "totals": {"news": sum(this.values()), "flagged_posts": len(posts), "fact_checks": len(narr), "preserved": len(ev)},
           "concerns": [{"type": t, "why": PLAYBOOK[t][0], "detail": dtl} for t, dtl in concerns],
           "url": f"reports/{rid}.html", "image": f"reports/{rid}.png"}
    json.dump(rec, open(os.path.join(ROOT, "data", "reports", f"{rid}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    idx = [r for r in R.load_json("data/reports/index.json", []) if r["id"] != rid] + [
        {k: rec[k] for k in ("id", "label", "kind", "from", "to", "partial", "built", "totals", "url", "image")}]
    json.dump(sorted(idx, key=lambda r: (r["from"], r["kind"] == "weekly"), reverse=True), open(os.path.join(ROOT, "data", "reports", "index.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"Bulletin {wid}: {sum(this.values())} reports, {len(concerns)} concerns ({', '.join(t for t, _ in concerns) or 'none'}), {len(posts)} flagged posts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
