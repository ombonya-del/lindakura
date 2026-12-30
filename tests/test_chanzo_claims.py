import datetime as dt
import json
import sys
import unittest
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import chanzo_claims as cc  # noqa: E402

NOW = dt.datetime(2026, 12, 30, 4, 0, tzinfo=dt.timezone.utc)
ENV = {"SUPABASE_URL": "https://sb.example", "SUPABASE_SERVICE_KEY": "svc", "OPENAI_API_KEY": "oa"}
RECENT = "2026-12-29T08:00:00+00:00"

X_ROWS = [{"id": "111", "url": "https://x.com/BigAccount/status/111", "views": 120000, "section": "registration",
           "label": "Unverified claim", "summary": "Claims IEBC will close registration in January.", "added_at": RECENT}]
NEWS = [{"id": "n1", "url": "https://nation.example/a", "title": "MP says IEBC will close voter registration in January",
         "source": "Nation", "category": "registration", "published_at": RECENT},
        {"id": "n2", "url": "https://star.example/b", "title": "Registration to close early, senator claims", "source": "The Star",
         "category": "registration", "published_at": RECENT},
        {"id": "n3", "url": "https://kbc.example/c", "title": "IEBC opens new offices in Nakuru", "source": "KBC",
         "category": "iebc", "published_at": RECENT}]
DESK = [{"id": "d1", "url": "https://www.youtube.com/watch?v=v1", "source": "NTV Kenya", "title": "Gachagua alleges 2 million dead voters on the register",
         "description": "Interview.", "created_at": RECENT}]


class Fake:
    def __init__(self, pool=(), seen=()):
        self.pool, self.seen = list(pool), set(seen)
        self.saved_pool, self.subs, self.marked, self.patches, self.ai_calls = [], [], [], [], []

    def __call__(self, method, url, headers=None, data=None, timeout=60):
        p = urllib.parse.urlparse(url)
        if "/rest/v1/x_watch_items?" in url:
            assert "label=in." in url and "hidden=is.false" in url
            return json.dumps(X_ROWS).encode()
        if "/rest/v1/radar_items?" in url:
            return json.dumps(NEWS).encode()
        if "/rest/v1/chanzo_desk?" in url:
            return json.dumps(DESK).encode()
        if "/rest/v1/chanzo_claim_seen?select" in url:
            q = urllib.parse.unquote(url)
            return json.dumps([{"source_key": k} for k in self.seen if f'"{k}"' in q]).encode()
        if "/rest/v1/chanzo_claim_pool?select" in url:
            return json.dumps(self.pool).encode()
        if "/rest/v1/chanzo_claim_pool?on_conflict" in url:
            self.saved_pool += json.loads(data)
            return b""
        if "/rest/v1/chanzo_submissions?on_conflict=source_id" in url:
            self.subs += json.loads(data)
            return b""
        if method == "PATCH" and "/rest/v1/chanzo_submissions?" in url:
            self.patches.append((url, json.loads(data)))
            return b""
        if "/rest/v1/chanzo_claim_seen?on_conflict" in url:
            self.marked += json.loads(data)
            return b""
        if p.netloc == "api.openai.com":
            body = json.loads(data)
            system, user = body["messages"][0]["content"], body["messages"][1]["content"]
            self.ai_calls.append(system[:30])
            if system.startswith("You find checkable claims"):
                items = []
                for line in user.splitlines():
                    n = int(line.split(".")[0])
                    if "close registration" in line or "close voter registration" in line or "close early" in line:
                        items.append({"n": n, "claims": [{"claim": "Politicians say IEBC will close voter registration in January 2027",
                                                          "heading": "registration", "checkable": 9, "about": ["UDA"]}]})
                    elif "dead voters" in line:
                        items.append({"n": n, "claims": [{"claim": "Rigathi Gachagua says 2 million dead voters are on the register",
                                                          "heading": "registration", "checkable": 8, "about": ["DCP"]}]})
                    elif "Nakuru" in line:
                        items.append({"n": n, "claims": []})
                    else:
                        items.append({"n": n, "claims": [{"claim": "Someone says something vague", "heading": "politics", "checkable": 2}]})
                return json.dumps({"choices": [{"message": {"content": json.dumps({"items": items})}}]}).encode()
            if system.startswith("Below are claims"):
                new = [l for l in user.split("NEW:\n")[1].splitlines() if l.strip()]
                reg = [int(l.split(".")[0]) for l in new if "close voter registration" in l]
                rest = [int(l.split(".")[0]) for l in new if "close voter registration" not in l]
                existing = "cOLD" if "cOLD:" in user and "dead voters" in user.split("NEW:")[0] else None
                groups = [{"existing": None, "new": reg}] + [{"existing": existing if "dead" in new[i - 1] else None, "new": [i]} for i in rest]
                return json.dumps({"choices": [{"message": {"content": json.dumps({"groups": groups})}}]}).encode()
        raise AssertionError(f"unexpected {method} {url}")


class ClaimsTest(unittest.TestCase):
    def test_finds_merges_scores_and_sends(self):
        f = Fake()
        stats = cc.Finder(ENV, fetch=f, now=NOW).run()
        self.assertEqual(stats["read"], 5)
        self.assertEqual(stats["claims"], 4)              # 3 sources of the registration claim + 1 desk claim; the Nakuru headline has none
        reg = next(p for p in f.saved_pool if "registration in January" in p["claim"])
        self.assertEqual(len(reg["seen_in"]), 3)          # X + Nation + The Star, merged into one claim
        self.assertEqual({s["kind"] for s in reg["seen_in"]}, {"x", "news"})
        dead = next(p for p in f.saved_pool if "dead voters" in p["claim"])
        self.assertGreater(reg["score"], dead["score"])  # more reach and spread
        self.assertEqual(stats["sent"], 2)
        top = f.subs[0]
        self.assertEqual(top["channel"], "radar")
        self.assertEqual(top["status"], "transcribed")
        self.assertTrue(top["source_name"].startswith("Seen in 3 places: X, Nation, The Star"))
        self.assertTrue(top["source_url"].startswith("https://nation.example"))     # news first, then shows, then X
        self.assertEqual(top["topic"], "registration")
        self.assertEqual(len(f.marked), 5)               # every source read once, so it isn't read again

    def test_already_read_sources_are_skipped(self):
        f = Fake(seen=["x:111", "news:n1", "news:n2", "news:n3", "show:d1"])
        stats = cc.Finder(ENV, fetch=f, now=NOW).run()
        self.assertEqual(stats["read"], 0)
        self.assertEqual(f.ai_calls, [])

    def test_daily_cap_and_minimums(self):
        pool = [{"id": f"c{i}", "claim": f"Claim {i}", "heading": "violence", "checkable": 9, "about": [], "score": 0, "sent_on": None,
                 "created_at": RECENT, "seen_in": [{"kind": "x", "source": "X", "url": f"https://x.com/i/web/status/{i}", "at": RECENT, "views": 50000}]}
                for i in range(8)]
        pool.append({"id": "cweak", "claim": "Hard to check", "heading": "violence", "checkable": 2, "about": [], "score": 0, "sent_on": None,
                     "created_at": RECENT, "seen_in": [{"kind": "x", "source": "X", "url": "https://x.com/i/web/status/9", "at": RECENT, "views": 900000}]})
        f = Fake(pool=pool, seen=["x:111", "news:n1", "news:n2", "news:n3", "show:d1"])
        stats = cc.Finder(ENV, fetch=f, now=NOW).run()
        self.assertEqual(stats["sent"], 5)
        self.assertNotIn("claim:cweak", {s["source_id"] for s in f.subs})

    def test_score_parts(self):
        c = {"heading": "violence", "checkable": 10, "seen_in": [
            {"kind": "x", "views": 99999, "url": "a", "at": NOW.isoformat()},
            {"kind": "news", "source": "Nation", "url": "b", "at": NOW.isoformat()},
            {"kind": "show", "source": "NTV", "url": "c", "at": NOW.isoformat()}]}
        self.assertEqual(cc.score(c, NOW), 100)          # 30 reach + 5 outlets + 20 spread + 20 heading + 15 check + 10 fresh, capped
        old = {"heading": "politics", "checkable": 0, "seen_in": [{"kind": "news", "source": "A", "url": "b", "at": "2026-12-20T00:00:00+00:00"}]}
        self.assertEqual(cc.score(old, NOW), 11)         # 5 outlet + 6 heading, nothing fresh

    def test_dry_run_stores_nothing(self):
        f = Fake()
        cc.Finder(ENV, fetch=f, now=NOW, dry_run=True).run()
        self.assertEqual((f.saved_pool, f.subs, f.marked), ([], [], []))


if __name__ == "__main__":
    unittest.main()
