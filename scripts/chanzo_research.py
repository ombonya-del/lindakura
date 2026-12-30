#!/usr/bin/env python3
"""Claude researches Chanzo? claims: a complete, sourced fact-check with a proposed verdict, ready for an editor to approve.

    python3 scripts/chanzo_research.py              # every claim in To read without research yet (at most 8 a run)
    python3 scripts/chanzo_research.py <claim id>   # one claim (Research again, from the admin app)
    Uses SUPABASE_URL, SUPABASE_SERVICE_KEY, ANTHROPIC_API_KEY.

Started by Supabase (pg_cron 'theluthi-chanzo-research', hourly 07:00-22:00 Nairobi, only when a claim is waiting) and by
the admin app's "Ask Claude to dig further". For each claim Claude searches the web (IEBC, the Kenya Gazette, Kenya Law,
official data, court records, credible news, fact-checkers), reads what it relies on and writes:
  proposed verdict + confidence, the fact-check in plain words, every source linked, what couldn't be confirmed,
  whether a named public figure should be offered a right of reply, and warnings that call for a closer look.
Sources Claude cites must be pages it actually retrieved in this run; any other link is dropped. The result is stored in
chanzo_submissions.research. Nothing reaches an episode until an editor approves it in the admin app.
The GitHub log is public, so this prints counts only.
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from x_watch import XError, http  # noqa: E402

API = "https://api.anthropic.com/v1/messages"
MODEL = os.environ.get("CHANZO_RESEARCH_MODEL", "claude-sonnet-5-6")
PER_RUN = 8
WHERE = {"public": "a member of the public, through KuraMaisha", "signed_in": "a member of the public, through KuraMaisha",
         "editor": "an editor heard it and added it"}
VERSION = 2              # raise when the instructions change: claims researched under an older version are redone
VERDICTS = ("FALSE", "MISLEADING", "TRUE", "UNVERIFIED")
TOOLS = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 8},
         {"type": "web_fetch_20250910", "name": "web_fetch", "max_uses": 6}]
BETA = "web-fetch-2025-09-10"

SYSTEM = """You are the researcher for Chanzo?, a strictly non-partisan fact-check show about Kenya's general election of
August 2027, run by the·lu·thi. Today is {today}. Research the claim you are given and write a complete fact-check.

How to research:
- Search the web and read the pages you rely on. Prefer primary sources: IEBC notices and statements (iebc.or.ke), the
  Kenya Gazette, Kenya Law (laws, bills, judgments), the Office of the Registrar of Political Parties, KNBS, Parliament
  (Hansard, bills), court records. Then credible Kenyan and international media, and independent fact-checkers
  (Africa Check, PesaCheck).
- Check dates carefully: 2022 is not 2027. A rule, number or event from a past election does not settle a claim about
  the next one unless a source says it still applies.
- If the evidence cannot settle the claim, the verdict is UNVERIFIED. Never guess.

What to rate: the substance of the claim, not whether someone said it. "X says IEBC will close registration in
January" is checked by asking whether IEBC will close registration in January, not whether X said so. That X said it is
only where the claim comes from. If the claim is a prediction or opinion that no evidence can settle yet, say so and use
UNVERIFIED.

Verdicts: FALSE (the evidence shows it is wrong); MISLEADING (partly true, missing context, or true facts used to give a
wrong impression); TRUE (the evidence shows it is right); UNVERIFIED (no reliable evidence either way yet).
Rate the claim, never the person. Never say or imply which party or candidate to support. Do not name private people.

When you are done, end your answer with ONE JSON object in a ```json block, and nothing after it:
{{"verdict": "FALSE|MISLEADING|TRUE|UNVERIFIED",
  "confidence": "high|medium|low",
  "on_air": "the claim as it will be read on air: neutral, credited, at most 250 characters",
  "evidence": "the fact-check in plain words for young listeners: what the evidence shows and who says so, naming the
               organisation behind each finding; at most 900 characters; no links in this text",
  "sources": [{{"title": "...", "publisher": "...", "url": "https://...", "date": "YYYY-MM-DD or empty"}}],
  "unconfirmed": "what could not be confirmed, or empty",
  "right_of_reply": "if the verdict is FALSE or MISLEADING and the claim is credited to a named public figure or party:
                     who should be offered a right of reply; otherwise empty",
  "warnings": ["any of: low confidence, sources disagree, about violence or incitement, names a private person,
               relies on one source, old evidence"],
  "other_claims": "other checkable claims in the same note that this fact-check does not cover, or empty"}}
Every source must be a page you actually found or read in this research, most important first."""


def as_text(r):
    return "\n".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text")


def retrieved_urls(content):
    """Every URL the web tools returned in this conversation."""
    urls = set()
    for b in content:
        t = b.get("type", "")
        if t == "web_search_tool_result" and isinstance(b.get("content"), list):
            urls |= {x.get("url") for x in b["content"] if x.get("url")}
        elif t == "web_fetch_tool_result":
            c = b.get("content") or {}
            if c.get("url"):
                urls.add(c["url"])
        elif t == "text":
            urls |= {c.get("url") for c in b.get("citations") or [] if c.get("url")}
    return urls


def norm(u):
    p = urllib.parse.urlparse((u or "").strip())
    return (p.netloc.lower().removeprefix("www."), p.path.rstrip("/"))


def parse_result(text):
    m = re.findall(r"```json\s*(\{.*?\})\s*```", text, re.S)
    if not m:
        m = re.findall(r"(\{\s*\"verdict\".*\})", text, re.S)
    if not m:
        raise ValueError("no JSON in Claude's answer")
    return json.loads(m[-1])


class Researcher:
    def __init__(self, env, fetch=http, today=None):
        self.sb, self.key, self.ak = env["SUPABASE_URL"].rstrip("/"), env["SUPABASE_SERVICE_KEY"], env["ANTHROPIC_API_KEY"]
        self.fetch = fetch
        self.today = today or (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=3)).date()
        self.tools = list(TOOLS)

    def _h(self, extra=None):
        h = {"apikey": self.key, "Authorization": "Bearer " + self.key}
        h.update(extra or {})
        return h

    def get(self, path):
        return json.loads(self.fetch("GET", f"{self.sb}/rest/v1/{path}", self._h()) or b"[]")

    def patch(self, rid, values):
        self.fetch("PATCH", f"{self.sb}/rest/v1/chanzo_submissions?id=eq.{rid}",
                   self._h({"Content-Type": "application/json", "Prefer": "return=minimal"}), json.dumps(values).encode())

    def heartbeat(self, ok, detail):
        self.fetch("POST", f"{self.sb}/rest/v1/rpc/job_heartbeat", self._h({"Content-Type": "application/json"}),
                   json.dumps({"p_job": "chanzo-research", "p_ok": ok, "p_detail": detail[:300]}).encode())

    # ---------- which claims ----------
    def waiting(self, one=None):
        cols = "id,kind,channel,text,transcript,transcript_clean,summary,on_air,source_name,source_url,seen_in,research_note,research_status"
        if one:
            return self.get(f"chanzo_submissions?select={cols}&id=eq.{one}")
        return self.get(f"chanzo_submissions?select={cols}&status=eq.transcribed&channel=neq.factcheck"
                        f"&or=(research_status.is.null,research_status.in.(queued,researching),research->>version.is.null,research->>version.neq.{VERSION})&order=claim_score.desc.nullslast,created_at.asc"
                        f"&limit={PER_RUN}")

    # ---------- Claude ----------
    def ask(self, messages):
        h = {"x-api-key": self.ak, "anthropic-version": "2023-06-01", "content-type": "application/json"}
        if any(t["name"] == "web_fetch" for t in self.tools):
            h["anthropic-beta"] = BETA
        body = {"model": MODEL, "max_tokens": 6000, "system": SYSTEM.format(today=self.today.isoformat()),
                "tools": self.tools, "messages": messages}
        try:
            return json.loads(self.fetch("POST", API, h, json.dumps(body).encode(), timeout=600))
        except XError as e:
            if "web_fetch" in str(e) and any(t["name"] == "web_fetch" for t in self.tools):
                self.tools = [t for t in self.tools if t["name"] != "web_fetch"]   # this account can't fetch: search only
                return self.ask(messages)
            raise

    def research(self, r):
        said = r.get("transcript_clean") or r.get("transcript") or r.get("text") or ""
        prompt = (f"Claim to check: {r.get('on_air') or r.get('summary') or said}\n\n"
                  f"Where it comes from: {WHERE.get(r['channel']) or r.get('source_name') or 'the news radar'}\n")
        if said and said != (r.get("summary") or ""):
            prompt += f"\nThe full note, as sent:\n{said[:3000]}\n"
        if r.get("source_url") and not r.get("seen_in"):
            prompt += f"\nSeen at: {r['source_url']}"
        for s in (r.get("seen_in") or [])[:8]:
            prompt += f"\nSeen at: {s.get('source')} {s.get('url')}"
        if r.get("research_note"):
            prompt += f"\n\nThe editor asks you to dig further: {r['research_note']}"
        messages, content = [{"role": "user", "content": prompt}], []
        for _ in range(5):                       # server tools may pause a long turn; carry on where it stopped
            resp = self.ask(messages)
            content += resp.get("content", [])
            if resp.get("stop_reason") != "pause_turn":
                break
            messages = messages + [{"role": "assistant", "content": resp["content"]}]
        out = parse_result(as_text({"content": content}))
        return self.clean(out, retrieved_urls(content))

    @staticmethod
    def clean(out, urls):
        got = {norm(u) for u in urls}
        sources = [s for s in out.get("sources") or [] if str(s.get("url", "")).startswith("https://") and norm(s["url"]) in got][:8]
        dropped = len(out.get("sources") or []) - len(sources)
        verdict = out.get("verdict") if out.get("verdict") in VERDICTS else "UNVERIFIED"
        conf = out.get("confidence") if out.get("confidence") in ("high", "medium", "low") else "low"
        warnings = [str(w)[:80] for w in out.get("warnings") or []][:6]
        if not sources:
            verdict, conf = "UNVERIFIED", "low"
            warnings.append("no source could be confirmed")
        elif dropped:
            warnings.append(f"{dropped} cited link(s) dropped: not found in the research")
        if conf == "low" and "low confidence" not in warnings:
            warnings.append("low confidence")
        return {"verdict": verdict, "confidence": conf,
                "on_air": re.sub(r"\s+", " ", str(out.get("on_air") or "")).strip()[:300],
                "evidence": str(out.get("evidence") or "").strip()[:1000],
                "sources": [{"title": str(s.get("title") or "")[:200], "publisher": str(s.get("publisher") or "")[:80],
                             "url": s["url"], "date": str(s.get("date") or "")[:10]} for s in sources],
                "unconfirmed": str(out.get("unconfirmed") or "")[:600],
                "right_of_reply": str(out.get("right_of_reply") or "")[:300],
                "warnings": warnings, "other_claims": str(out.get("other_claims") or "")[:600]}

    def run(self, one=None):
        stats = {"researched": 0, "failed": 0, "verdicts": {}}
        for r in self.waiting(one):
            self.patch(r["id"], {"research_status": "researching"})
            try:
                res = self.research(r)
            except Exception as e:  # noqa: BLE001
                self.patch(r["id"], {"research_status": "failed", "research": {"error": str(e)[:300]}})
                stats["failed"] += 1
                continue
            res.update({"model": MODEL, "version": VERSION, "researched_at": dt.datetime.now(dt.timezone.utc).isoformat()})
            self.patch(r["id"], {"research_status": "done", "research": res, "research_note": None})
            stats["researched"] += 1
            stats["verdicts"][res["verdict"]] = stats["verdicts"].get(res["verdict"], 0) + 1
        return stats


def main(argv):
    for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "ANTHROPIC_API_KEY"):
        if not os.environ.get(k):
            sys.exit(f"{k} is not set")
    one = argv[0] if argv and re.fullmatch(r"[0-9a-f-]{36}", argv[0]) else None
    rs = Researcher(os.environ)
    try:
        stats = rs.run(one)
    except Exception as e:  # noqa: BLE001
        print("Failed:", str(e)[:280])
        try:
            rs.heartbeat(False, str(e))
        except Exception:  # noqa: BLE001
            pass
        return 1
    print(json.dumps(stats))
    rs.heartbeat(stats["failed"] == 0 or stats["researched"] > 0,
                 f"{stats['researched']} researched, {stats['failed']} failed")
    return 0 if stats["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
