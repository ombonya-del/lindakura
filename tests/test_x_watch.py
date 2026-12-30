import json
import sys
import unittest
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import x_auth  # noqa: E402
import x_watch  # noqa: E402

ENV = {"SUPABASE_URL": "https://sb.example", "SUPABASE_SERVICE_KEY": "svc", "OPENAI_API_KEY": "oa",
       "X_CLIENT_ID": "cid", "X_CLIENT_SECRET": "csecret"}

# Post ids from late December 2026; the first two are already known.
STORED, SKIPPED_BEFORE = "2137476107033006211", "2136347009606959528"
NEW_BIG, NEW_SMALL, NEW_BOT, NEW_COPY, NEW_GONE = ("2137849878973759909", "2137624640617083354",
                                                  "2125638537722617860", "2137553052798210440", "2137000000000000001")


class Fake:
    """Stands in for X, Supabase and OpenAI."""

    def __init__(self, pages=None, refresh="r1"):
        self.pages = pages or [[NEW_BIG, NEW_SMALL, NEW_BOT, NEW_COPY, NEW_GONE, STORED, SKIPPED_BEFORE]]
        self.refresh, self.calls, self.inserted, self.seen, self.tokens, self.beats = refresh, [], [], [], [], []

    def __call__(self, method, url, headers=None, data=None, timeout=60):
        self.calls.append((method, url))
        p = urllib.parse.urlparse(url)
        q = urllib.parse.parse_qs(p.query)
        if url.startswith("https://sb.example/rest/v1/x_api_tokens") and method == "GET":
            return json.dumps([{"refresh_token": self.refresh, "pending_verifier": "v" * 50, "pending_state": "st"}]).encode()
        if url.startswith("https://sb.example/rest/v1/x_api_tokens") and method == "POST":
            self.tokens.append(json.loads(data)[0])
            return b""
        if p.path == "/2/oauth2/token":
            form = urllib.parse.parse_qs(data.decode())
            assert headers["Authorization"].startswith("Basic ")
            if form["grant_type"] == ["refresh_token"]:
                assert form["refresh_token"] == [self.refresh]
            return json.dumps({"access_token": "acc", "refresh_token": "r2"}).encode()
        if p.path == "/2/users/me":
            return json.dumps({"data": {"id": "42", "username": "vombonya"}}).encode()
        if p.path.startswith("/2/users/42/bookmarks/folders/"):
            n = int(q.get("pagination_token", ["0"])[0])
            meta = {"next_token": str(n + 1)} if n + 1 < len(self.pages) else {}
            return json.dumps({"data": [{"id": i} for i in self.pages[n]], "meta": meta}).encode()
        if p.path == "/2/tweets":
            ids = q["ids"][0].split(",")
            data_ = []
            texts = {NEW_BIG: ("a1", "Video shows the MP telling supporters they must win by any means even if it takes war", 33152, False),
                     NEW_SMALL: ("a2", "Why is the platform banning every post about the candidate? How illegal is that?", 201, False),
                     NEW_BOT: ("a3", "Not quite. He also flags register issues.", 900, True),
                     NEW_COPY: ("a1", "Polls about presidential candidates were taken down and most of the senator's posts vanish within minutes", 30026, False)}
            for i in ids:
                if i in texts:
                    a, t, v, reply = texts[i]
                    data_.append({"id": i, "text": t, "author_id": a, "public_metrics": {"impression_count": v},
                                  "referenced_tweets": [{"type": "replied_to", "id": "1"}] if reply else []})
            users = [{"id": "a1", "username": "BigAccount", "name": "Big", "description": "", "public_metrics": {"followers_count": 9000}},
                     {"id": "a2", "username": "small_one", "name": "Small", "description": "", "public_metrics": {"followers_count": 40}},
                     {"id": "a3", "username": "grok", "name": "Grok", "description": "AI", "verified": True}]
            return json.dumps({"data": data_, "includes": {"users": users}}).encode()
        if url.startswith("https://sb.example/rest/v1/x_watch_items?select=id"):
            return json.dumps([{"id": STORED}] if STORED in url else []).encode()
        if url.startswith("https://sb.example/rest/v1/x_watch_seen?select=id"):
            return json.dumps([{"id": SKIPPED_BEFORE}] if SKIPPED_BEFORE in url else []).encode()
        if url.startswith("https://api.openai.com/"):
            body = json.loads(data)
            assert "Rulebook" in body["messages"][0]["content"] and "Keep" in body["messages"][0]["content"]
            user = body["messages"][1]["content"]
            assert "views: " in user and "reply: " in user
            items = [{"n": 1, "keep": True, "section": "violence", "label": "Threat", "summary": "Reports a video of an MP urging supporters to win at any cost, including war.", "prominent": False},
                     {"n": 2, "keep": True, "section": "disinfo", "label": "Unverified claim", "summary": "Asks why posts about a candidate are being removed, calling it illegal.", "prominent": False},
                     {"n": 3, "keep": False, "skip_reason": "bot reply"},
                     {"n": 4, "keep": True, "section": "disinfo", "label": "Unverified allegation", "summary": "Says polls about presidential candidates were taken down and most of the senator's posts vanish."}]
            return json.dumps({"choices": [{"message": {"content": json.dumps({"items": items})}}]}).encode()
        if url.startswith("https://sb.example/rest/v1/x_watch_items?on_conflict"):
            self.inserted += json.loads(data)
            return b""
        if url.startswith("https://sb.example/rest/v1/x_watch_seen?on_conflict"):
            self.seen += json.loads(data)
            return b""
        if url.endswith("/rpc/job_heartbeat"):
            self.beats.append(json.loads(data))
            return b""
        raise AssertionError(f"unexpected call {method} {url}")


class WatchTest(unittest.TestCase):
    def run_watch(self, fake, dry=False):
        return x_watch.Watch(ENV, fetch=fake, dry_run=dry).run()

    def test_full_run(self):
        f = Fake()
        stats = self.run_watch(f)
        self.assertEqual(f.tokens[0]["refresh_token"], "r2")          # the new refresh token is saved
        token_save = next(n for n, c in enumerate(f.calls) if "x_api_tokens" in c[1] and c[0] == "POST")
        folder = next(n for n, c in enumerate(f.calls) if "/bookmarks/folders/" in c[1])
        self.assertLess(token_save, folder)                           # ... before anything else
        self.assertEqual(stats["new"], 5)
        self.assertEqual(stats["added"], 2)
        self.assertEqual(stats["skipped"], 1)
        self.assertEqual(stats["held"], 1)                            # the summary that copied the post
        self.assertEqual(stats["gone"], 1)
        rows = {r["id"]: r for r in f.inserted}
        big, small = rows[NEW_BIG], rows[NEW_SMALL]
        self.assertEqual(big["handle"], "BigAccount")
        self.assertEqual(big["url"], f"https://x.com/BigAccount/status/{NEW_BIG}")
        self.assertEqual(big["posted_on"], "2026-12-29")
        self.assertEqual(big["views"], 33152)
        self.assertEqual((big["source"], big["reviewed"]), ("auto", False))
        self.assertIsNone(small["handle"])                            # under 1,000 views, not prominent
        self.assertEqual(small["url"], f"https://x.com/i/web/status/{NEW_SMALL}")
        decided = {s["id"]: s["decision"] for s in f.seen}
        self.assertEqual(decided[NEW_BOT], "skipped: bot reply")
        self.assertEqual(decided[NEW_GONE], "gone")
        self.assertNotIn(NEW_COPY, decided)                           # held posts are tried again next run
        self.assertNotIn(STORED, {r["id"] for r in f.inserted})

    def test_dry_run_stores_nothing_but_keeps_the_sign_in(self):
        f = Fake()
        self.run_watch(f, dry=True)
        self.assertEqual(f.inserted, [])
        self.assertEqual(f.seen, [])
        self.assertEqual(f.tokens[0]["refresh_token"], "r2")

    def test_stops_paging_once_a_page_is_all_known(self):
        f = Fake(pages=[[NEW_BIG, STORED], [SKIPPED_BEFORE, STORED], [NEW_SMALL]])
        self.run_watch(f)
        folder_calls = [c for c in f.calls if "/bookmarks/folders/" in c[1]]
        self.assertEqual(len(folder_calls), 2)
        self.assertNotIn(NEW_SMALL, {r["id"] for r in f.inserted})

    def test_empty_folder_fails(self):
        with self.assertRaises(x_watch.XError):
            self.run_watch(Fake(pages=[[]]))

    def test_no_sign_in(self):
        with self.assertRaises(x_watch.XError) as e:
            self.run_watch(Fake(refresh=None))
        self.assertIn("X sign-in", str(e.exception))

    def test_main_reports_failure_to_health(self):
        f = Fake(pages=[[]])
        w = x_watch.Watch(ENV, fetch=f)
        try:
            w.run()
        except x_watch.XError as e:
            w.heartbeat(False, str(e))
        self.assertEqual(f.beats[-1]["p_ok"], False)
        self.assertEqual(f.beats[-1]["p_job"], "x_watch")

    def test_helpers(self):
        self.assertEqual(x_watch.nairobi_date("2137849878973759909"), "2026-12-29")
        self.assertTrue(x_watch.copies_post("he said they must win by any means even if it takes war today",
                                            "they must win by any means even if it takes war"))
        self.assertFalse(x_watch.copies_post("Reports a call to win at any cost", "they must win by any means even if it takes war"))
        rb = x_watch.rulebook()
        self.assertTrue(rb.startswith("## Rulebook"))
        self.assertIn("Section", rb)


class AuthTest(unittest.TestCase):
    def test_start_then_finish(self):
        f = Fake()
        url = x_auth.start(ENV, fetch=f)
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        self.assertEqual(q["code_challenge_method"], ["S256"])
        self.assertEqual(q["client_id"], ["cid"])
        self.assertNotIn("client_id=cid", url)       # written encoded, so GitHub cannot mask it
        self.assertIn("bookmark.read", q["scope"][0])
        self.assertIn("offline.access", q["scope"][0])
        self.assertTrue(f.tokens[0]["pending_verifier"])
        who = x_auth.finish(ENV, "https://admin.theluthi.org/admin/x-callback.html?state=st&code=abc", fetch=f)
        self.assertEqual(who, "vombonya")
        saved = f.tokens[-1]
        self.assertEqual(saved["refresh_token"], "r2")
        self.assertIsNone(saved["pending_verifier"])

    def test_finish_rejects_an_old_attempt(self):
        with self.assertRaises(SystemExit):
            x_auth.finish(ENV, "https://admin.theluthi.org/admin/x-callback.html?state=other&code=abc", fetch=Fake())


if __name__ == "__main__":
    unittest.main()
