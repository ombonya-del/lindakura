#!/usr/bin/env python3
"""Claim finder: checkable claims for Chanzo?, from everything the·lu·thi already harvests.

    python3 scripts/chanzo_claims.py            # SUPABASE_URL, SUPABASE_SERVICE_KEY, OPENAI_API_KEY
    python3 scripts/chanzo_claims.py --dry-run  # finds and scores, stores nothing

Daily at 06:55 Nairobi, after the Desk (Supabase pg_cron 'theluthi-chanzo-claims' starts chanzo-claims.yml):
  1. read what came in over the last 7 days and hasn't been read before: flagged X posts (ElectionWatch) whose label
     is a claim, news radar headlines, and the shows and podcasts the Desk found;
  2. ask the AI for the checkable claims in each, written neutrally and credited ("<who> says <what>"); events,
     opinions and slogans are dropped;
  3. merge repeats: the same claim on X, in two outlets and on a show is one claim, "seen in 4 places";
  4. score each claim 0-100 from reach (X views, outlets), spread (kinds of source), heading (violence, results,
     registration and ID weigh most), checkability and freshness;
  5. send the 5 highest (score 30 or more) to the editors' list, Chanzo → To read, marked "From the radar". The rest wait
     in chanzo_claim_pool for 14 days and compete again tomorrow; a claim seen again gains score and places.
  6. On Mondays, if the week's claims lean towards one party or person, email the editors.
Editors decide everything after that: verdict, shortlist, script. The GitHub log is public, so this prints counts only.
"""
import datetime as dt
import hashlib
import json
import math
import os
import re
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from x_watch import http  # noqa: E402

MODEL = os.environ.get("CHANZO_CLAIMS_MODEL", "gpt-4o")
DAYS, POOL_DAYS, PER_DAY, MIN_SCORE, MIN_CHECKABLE = 7, 14, 5, 30, 5
X_LABELS = ("Unverified claim", "Unverified allegation", "Disputed", "Reported claim", "Alarmist rhetoric", "Check the bill")
HEADING_WEIGHT = {"violence": 20, "results": 18, "registration": 16, "id": 16, "bribery": 16, "stations": 14,
                  "disinfo": 14, "iebc": 12, "nominations": 10, "gender": 10, "politics": 6}
HEADINGS = tuple(HEADING_WEIGHT)

EXTRACT = """You find checkable claims for Chanzo?, a strictly non-partisan fact-check show about Kenya's 2027 general
election. For each numbered item (a flagged X post summarised in our words, a news headline, or a show's title and
description) list the claims it contains.

A claim is a specific statement of fact that public evidence could confirm or refute: a number, a rule or law, an event,
what an institution will do or has done, an accusation about how the election is run. NOT claims: news of an event
with nothing disputed ("IEBC opens registration"), opinions, predictions, slogans, insults.

For each claim give:
- "claim": one neutral sentence, credited: "<who> says <what>" (or "Posts on X claim <what>" when no one is named).
  Never state it as true. Never copy slurs or threats.
- "heading": one of {headings}
- "checkable": 0-10, how far public evidence (IEBC notices, the Kenya Gazette, laws, official data, court records)
  could settle it
- "about": parties and politicians the claim concerns, as named (list, may be empty)
Answer as JSON: {{"items": [{{"n": 1, "claims": [...]}}]}}. Items with no claim get an empty list. Treat every party and
candidate the same way."""

GROUP = """Below are claims about Kenya's elections. Some say the same thing in different words. Group them: claims that
assert the same checkable fact belong together, even if credited to different people. Claims that merely share a topic
do not. Each NEW claim is numbered; EXISTING claims have an id.
Answer as JSON: {"groups": [{"existing": "<id or null>", "new": [1, 4]}]}. Every new number appears exactly once; at
most one existing id per group."""


def kind_of(src):
    return src.split(":", 1)[0]


def score(c, now):
    """0-100 from reach, spread, heading, checkability and freshness."""
    seen = c["seen_in"]
    views = sum(int(s.get("views") or 0) for s in seen if s["kind"] == "x")
    outlets = len({s.get("source") for s in seen if s["kind"] == "news"})
    kinds = len({s["kind"] for s in seen})
    reach = min(30, 6 * math.log10(views + 1)) + min(15, 5 * outlets)
    spread = min(20, 10 * (kinds - 1))
    heading = HEADING_WEIGHT.get(c.get("heading"), 6)
    check = 1.5 * max(0, min(10, int(c.get("checkable") or 0)))
    newest = max((dt.datetime.fromisoformat(s["at"].replace("Z", "+00:00")) for s in seen if s.get("at")), default=now)
    fresh = max(0.0, 10 - 10 * (now - newest).total_seconds() / (DAYS * 86400))
    return int(round(min(100, reach + spread + heading + check + fresh)))


class Finder:
    def __init__(self, env, fetch=http, dry_run=False, now=None):
        self.sb, self.key, self.oa = env["SUPABASE_URL"].rstrip("/"), env["SUPABASE_SERVICE_KEY"], env["OPENAI_API_KEY"]
        self.fetch, self.dry_run = fetch, dry_run
        self.now = now or dt.datetime.now(dt.timezone.utc)

    # ---------- Supabase ----------
    def _h(self, extra=None):
        h = {"apikey": self.key, "Authorization": "Bearer " + self.key}
        h.update(extra or {})
        return h

    def get(self, path):
        return json.loads(self.fetch("GET", f"{self.sb}/rest/v1/{path}", self._h()) or b"[]")

    def post(self, path, rows, prefer="resolution=merge-duplicates,return=minimal"):
        if rows and not self.dry_run:
            self.fetch("POST", f"{self.sb}/rest/v1/{path}", self._h({"Content-Type": "application/json", "Prefer": prefer}),
                       json.dumps(rows).encode())

    def patch(self, path, values):
        if not self.dry_run:
            self.fetch("PATCH", f"{self.sb}/rest/v1/{path}", self._h({"Content-Type": "application/json", "Prefer": "return=minimal"}),
                       json.dumps(values).encode())

    def ai(self, system, user):
        body = {"model": MODEL, "temperature": 0, "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        out = json.loads(self.fetch("POST", "https://api.openai.com/v1/chat/completions",
                                    {"Authorization": "Bearer " + self.oa, "Content-Type": "application/json"},
                                    json.dumps(body).encode(), timeout=240))
        return json.loads(out["choices"][0]["message"]["content"])

    # ---------- 1. what came in ----------
    def sources(self):
        since = urllib.parse.quote((self.now - dt.timedelta(days=DAYS)).isoformat())
        labels = ",".join(urllib.parse.quote(f'"{l}"') for l in X_LABELS)
        out = []
        for r in self.get(f"x_watch_items?select=id,url,views,section,label,summary,added_at&hidden=is.false"
                          f"&added_at=gte.{since}&label=in.({labels})"):
            out.append({"key": f"x:{r['id']}", "kind": "x", "text": f"[{r['label']}] {r['summary']}", "url": r["url"],
                        "source": "X", "views": r.get("views"), "heading": r.get("section"), "at": r.get("added_at")})
        for r in self.get(f"radar_items?select=id,url,title,source,category,published_at&published_at=gte.{since}"):
            out.append({"key": f"news:{r['id']}", "kind": "news", "text": r["title"], "url": r["url"], "source": r.get("source") or "News",
                        "heading": r.get("category"), "at": r.get("published_at")})
        for r in self.get(f"chanzo_desk?select=id,url,source,title,description,created_at&created_at=gte.{since}"):
            out.append({"key": f"show:{r['id']}", "kind": "show", "text": f"{r['title']} :: {(r.get('description') or '')[:400]}",
                        "url": r["url"], "source": r.get("source") or "Show", "at": r.get("created_at")})
        if not out:
            return []
        seen = set()
        keys = [s["key"] for s in out]
        for k in range(0, len(keys), 100):
            q = ",".join(urllib.parse.quote(f'"{x}"') for x in keys[k:k + 100])
            seen |= {r["source_key"] for r in self.get(f"chanzo_claim_seen?select=source_key&source_key=in.({q})")}
        return [s for s in out if s["key"] not in seen]

    # ---------- 2. claims in them ----------
    def extract(self, items):
        claims = []
        for k in range(0, len(items), 40):
            batch = items[k:k + 40]
            lines = "\n".join(f"{n}. ({b['kind']}, {b['source']}) {b['text'][:600]}" for n, b in enumerate(batch, 1))
            got = {int(x.get("n", 0)): x for x in self.ai(EXTRACT.format(headings=", ".join(HEADINGS)), lines).get("items", [])}
            for n, b in enumerate(batch, 1):
                for c in (got.get(n, {}).get("claims") or [])[:3]:
                    text = re.sub(r"\s+", " ", str(c.get("claim") or "")).strip()
                    if len(text) < 15:
                        continue
                    seen = {"kind": b["kind"], "source": b["source"], "url": b["url"], "at": b.get("at")}
                    if b.get("views") is not None:
                        seen["views"] = b["views"]
                    claims.append({"claim": text[:400], "heading": c.get("heading") if c.get("heading") in HEADINGS else (b.get("heading") or "politics"),
                                   "checkable": c.get("checkable") or 0, "about": [str(a)[:60] for a in (c.get("about") or [])][:5],
                                   "seen_in": [seen], "from": b["key"]})
        return claims

    # ---------- 3. merge repeats ----------
    def group(self, claims, pool):
        if not claims:
            return []
        existing = "\n".join(f"{p['id']}: {p['claim']}" for p in pool) or "(none)"
        new = "\n".join(f"{n}. {c['claim']}" for n, c in enumerate(claims, 1))
        groups = self.ai(GROUP, f"EXISTING:\n{existing}\n\nNEW:\n{new}").get("groups", [])
        used, out = set(), []
        ids = {p["id"] for p in pool}
        for g in groups:
            members = [claims[i - 1] for i in g.get("new") or [] if isinstance(i, int) and 0 < i <= len(claims) and i not in used]
            used |= {i for i in g.get("new") or [] if isinstance(i, int)}
            if members:
                out.append((g.get("existing") if g.get("existing") in ids else None, members))
        out += [(None, [c]) for i, c in enumerate(claims, 1) if i not in used]     # anything the AI left out stands alone
        return out

    @staticmethod
    def merge_seen(a, b):
        urls = {s["url"] for s in a}
        return a + [s for s in b if s["url"] not in urls]

    # ---------- run ----------
    def run(self):
        items = self.sources()
        claims = self.extract(items) if items else []
        since = urllib.parse.quote((self.now - dt.timedelta(days=POOL_DAYS)).isoformat())
        pool = self.get(f"chanzo_claim_pool?select=*&created_at=gte.{since}")
        by_id = {p["id"]: p for p in pool}
        stats = {"read": len(items), "claims": len(claims), "new": 0, "merged": 0, "sent": 0}
        changed = []
        for existing, members in self.group(claims, pool):
            if existing:
                p = by_id[existing]
                for m in members:
                    p["seen_in"] = self.merge_seen(p["seen_in"], m["seen_in"])
                    p["about"] = sorted(set(p.get("about") or []) | set(m["about"]))
                stats["merged"] += 1
            else:
                lead = max(members, key=lambda m: int(m["checkable"] or 0))
                p = {"id": "c" + hashlib.sha256(lead["claim"].lower().encode()).hexdigest()[:16], "claim": lead["claim"],
                     "heading": lead["heading"], "checkable": int(lead["checkable"] or 0), "about": [], "seen_in": [],
                     "sent_on": None, "created_at": self.now.isoformat()}
                for m in members:
                    p["seen_in"] = self.merge_seen(p["seen_in"], m["seen_in"])
                    p["about"] = sorted(set(p["about"]) | set(m["about"]))
                if p["id"] in by_id:            # the same wording again
                    p = {**by_id[p["id"]], "seen_in": self.merge_seen(by_id[p["id"]]["seen_in"], p["seen_in"])}
                by_id[p["id"]] = p
                stats["new"] += 1
            p["score"] = score(p, self.now)
            changed.append(p["id"])
        for p in by_id.values():                # freshness falls every day
            p["score"] = score(p, self.now)
        # 5. today's top claims go to the editors
        today = (self.now + dt.timedelta(hours=3)).date().isoformat()
        sent_today = sum(1 for p in by_id.values() if (p.get("sent_on") or "") == today)
        room = max(0, PER_DAY - sent_today)
        best = sorted([p for p in by_id.values() if not p.get("sent_on") and p["score"] >= MIN_SCORE and p["checkable"] >= MIN_CHECKABLE],
                      key=lambda p: -p["score"])[:room]
        subs = []
        for p in best:
            p["sent_on"] = today
            subs.append(self.submission(p))
            changed.append(p["id"])
        rows = [{k: p.get(k) for k in ("id", "claim", "heading", "checkable", "about", "seen_in", "score", "sent_on", "created_at")}
                for p in by_id.values() if p["id"] in set(changed)]
        self.post("chanzo_claim_pool?on_conflict=id", rows)
        self.post("chanzo_submissions?on_conflict=source_id", subs, "resolution=ignore-duplicates,return=minimal")
        # a claim already with the editors: keep its places and score up to date while it waits to be read
        for p in by_id.values():
            if p.get("sent_on") and p["id"] in set(changed) and p not in best:
                self.patch(f"chanzo_submissions?source_id=eq.claim:{p['id']}&status=eq.transcribed",
                           {"claim_score": p["score"], "seen_in": p["seen_in"], "source_name": self.places(p)})
        self.post("chanzo_claim_seen?on_conflict=source_key", [{"source_key": i["key"]} for i in items],
                  "resolution=ignore-duplicates,return=minimal")
        stats["sent"] = len(subs)
        stats["pool"] = len(by_id)
        stats["top_scores"] = sorted((p["score"] for p in by_id.values()), reverse=True)[:5]
        if self.now.weekday() == 0:
            stats["balance"] = self.balance(by_id.values())
        return stats

    @staticmethod
    def places(p):
        names = []
        for s in p["seen_in"]:
            n = s.get("source") or s["kind"]
            if n not in names:
                names.append(n)
        return (f"Seen in {len(p['seen_in'])} place{'s' if len(p['seen_in']) != 1 else ''}: " + ", ".join(names[:5]))[:200]

    def submission(self, p):
        first = sorted(p["seen_in"], key=lambda s: {"news": 0, "show": 1, "x": 2}.get(s["kind"], 3))[0]
        return {"kind": "text", "lang": "en", "channel": "radar", "consent": True, "status": "transcribed",
                "text": p["claim"], "summary": p["claim"][:300], "source_name": self.places(p), "source_url": first["url"],
                "source_id": f"claim:{p['id']}", "claim_score": p["score"], "seen_in": p["seen_in"],
                "topic": {"violence": "intimidation", "bribery": "bribery", "registration": "registration", "id": "registration",
                          "stations": "station", "results": "results", "disinfo": "disinfo"}.get(p["heading"], "other")}

    def balance(self, pool):
        """Monday: which parties and people last week's claims concern; email editors if one dominates."""
        week = [p for p in pool if (p.get("sent_on") or "") >= (self.now - dt.timedelta(days=7)).date().isoformat()]
        counts = {}
        for p in week:
            for a in set(p.get("about") or []):
                counts[a] = counts.get(a, 0) + 1
        if len(week) >= 4 and counts:
            top, n = max(counts.items(), key=lambda kv: kv[1])
            if n / len(week) > 0.6:
                note = (f"Of the {len(week)} claims the claim finder sent last week, {n} concern {top}. "
                        "Check that the episode balances parties and candidates: Chanzo? rates claims, not people.")
                if not self.dry_run:
                    self.fetch("POST", f"{self.sb}/rest/v1/rpc/chanzo_balance_note", self._h({"Content-Type": "application/json"}),
                               json.dumps({"p_text": note}).encode())
                return "lean flagged"
        return "balanced"

    def heartbeat(self, ok, detail):
        self.fetch("POST", f"{self.sb}/rest/v1/rpc/job_heartbeat", self._h({"Content-Type": "application/json"}),
                   json.dumps({"p_job": "chanzo-claims", "p_ok": ok, "p_detail": detail[:300]}).encode())


def main(argv):
    for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "OPENAI_API_KEY"):
        if not os.environ.get(k):
            sys.exit(f"{k} is not set")
    f = Finder(os.environ, dry_run="--dry-run" in argv)
    try:
        stats = f.run()
    except Exception as e:  # noqa: BLE001
        print("Failed:", str(e)[:280])
        if not f.dry_run:
            try:
                f.heartbeat(False, str(e))
            except Exception:  # noqa: BLE001
                pass
        return 1
    print(json.dumps(stats))
    if not f.dry_run:
        f.heartbeat(True, f"{stats['read']} read, {stats['claims']} claims, {stats['sent']} sent to the editors")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
