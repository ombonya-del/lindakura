import datetime as dt
import json
import sys
import unittest
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import chanzo_post  # noqa: E402

chanzo_post.START = dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc)   # the fixtures predate the real start

NOW = dt.datetime(2026, 12, 30, 6, 0, tzinfo=dt.timezone.utc)
ENV = {"SUPABASE_URL": "https://sb.example", "SUPABASE_SERVICE_KEY": "svc", "X_CLIENT_ID": "cid", "X_CLIENT_SECRET": "sec",
       "IG_ACCESS_TOKEN": "igseed"}


def clip(n, lang, video=True):
    return {"n": n, "lang": lang, "video": f"ep1/video-{n}-{lang}.mp4" if video else None,
            "post": {"x": {"text": f"FALSE: claim {n} {lang} https://chanzo.theluthi.org"},
                     "instagram": {"caption": f"FALSE: claim {n} {lang} caption"}}}


class Fake:
    def __init__(self, done=(), x_token=True, ig_row=None, x_fail=False, ig_status="FINISHED"):
        self.done, self.x_token, self.ig_row, self.x_fail, self.ig_status = set(done), x_token, ig_row, x_fail, ig_status
        self.calls, self.recorded, self.tokens, self.beats, self.tweets, self.appends = [], [], [], [], [], 0

    def __call__(self, method, url, headers=None, data=None, timeout=60):
        self.calls.append((method, url))
        p = urllib.parse.urlparse(url)
        if "/rest/v1/chanzo_episodes" in url:
            return json.dumps([{"id": "e1", "number": 1, "published_at": "2026-12-26T04:00:00Z",
                                "clips": [clip(1, "sheng"), clip(1, "en"), clip(2, "sw"), clip(3, "en", video=False)]}]).encode()
        if "/rest/v1/chanzo_social_posts?select" in url:
            return json.dumps([{"episode": "e1", "item": i, "platform": pl} for i, pl in self.done]).encode()
        if "/rest/v1/chanzo_social_posts?on_conflict" in url:
            self.recorded += json.loads(data)
            return b""
        if "/rest/v1/x_api_tokens?select" in url:
            if "name=eq.chanzo_instagram" in url:
                return json.dumps([self.ig_row] if self.ig_row else []).encode()
            return json.dumps([{"refresh_token": "xr1"}] if self.x_token else []).encode()
        if "/rest/v1/x_api_tokens?on_conflict" in url:
            self.tokens += json.loads(data)
            return b""
        if "/storage/v1/object/chanzo-episodes/" in url:
            return b"\x00" * (5 * 1024 * 1024)          # two chunks
        if "/storage/v1/object/sign/" in url:
            return json.dumps({"signedURL": "/object/sign/chanzo-episodes/ep1/v.mp4?token=t"}).encode()
        if p.path == "/2/oauth2/token":
            return json.dumps({"access_token": "xa", "refresh_token": "xr2"}).encode()
        if p.path == "/2/media/upload/initialize":
            assert json.loads(data)["media_category"] == "tweet_video"
            return json.dumps({"data": {"id": "777"}}).encode()
        if p.path.endswith("/append"):
            assert b'name="segment_index"' in data and b'name="media"' in data
            self.appends += 1
            return b"{}"
        if p.path.endswith("/finalize"):
            return json.dumps({"data": {"processing_info": {"state": "pending", "check_after_secs": 1}}}).encode()
        if p.path == "/2/media/upload":
            return json.dumps({"data": {"processing_info": {"state": "succeeded"}}}).encode()
        if p.path == "/2/tweets":
            if self.x_fail:
                raise chanzo_post.XError("POST /2/tweets answered 402")
            body = json.loads(data)
            assert body["media"]["media_ids"] == ["777"]
            self.tweets.append(body["text"])
            return json.dumps({"data": {"id": str(9000 + len(self.tweets))}}).encode()
        if url.startswith("https://graph.instagram.com/refresh_access_token"):
            return json.dumps({"access_token": "ig2"}).encode()
        if url.startswith(chanzo_post.IG):
            if p.path.endswith("/me"):
                return json.dumps({"user_id": "555", "username": "chanzoke"}).encode()
            if p.path.endswith("/555/media"):
                body = json.loads(data)
                assert body["media_type"] == "REELS" and body["video_url"].startswith("https://sb.example/storage/v1/object/sign/")
                return json.dumps({"id": "c1"}).encode()
            if "fields=status_code" in url:
                return json.dumps({"status_code": self.ig_status}).encode()
            if p.path.endswith("/555/media_publish"):
                return json.dumps({"id": "m1"}).encode()
            if "fields=permalink" in url:
                return json.dumps({"permalink": "https://www.instagram.com/reel/abc/"}).encode()
        if url.endswith("/rpc/job_heartbeat"):
            self.beats.append(json.loads(data))
            return b""
        raise AssertionError(f"unexpected {method} {url}")


def poster(fake, **kw):
    return chanzo_post.Poster(ENV, fetch=fake, sleep=lambda s: None, now=NOW, **kw)


class PostTest(unittest.TestCase):
    def test_only_episodes_published_after_the_start(self):
        f = Fake()
        old = chanzo_post.START
        chanzo_post.START = dt.datetime(2026, 12, 30, 12, 0, tzinfo=dt.timezone.utc)
        try:
            poster(f, dry_run=True).todo()
        finally:
            chanzo_post.START = old
        q = next(c[1] for c in f.calls if "chanzo_episodes" in c[1])
        self.assertIn("published_at=gte.2026-12-30T12%3A00%3A00%2B00%3A00", q)

    def test_posts_to_both_in_language_order_and_records(self):
        f = Fake(done=[("clip-1-en", "instagram")])
        stats = poster(f).run()
        self.assertEqual(stats["posted"], {"x": 3, "instagram": 2})
        self.assertEqual(f.tweets[0], clip(1, "en")["post"]["x"]["text"])      # English first
        self.assertIn("sheng", f.tweets[-1])                                 # Sheng last
        self.assertEqual(f.appends, 6)                                       # two chunks per video
        self.assertEqual(f.tokens[0], {"name": "chanzo", "refresh_token": "xr2", "renewed_at": NOW.isoformat()})
        self.assertEqual(f.tokens[1]["name"], "chanzo_instagram")            # first use refreshes the seeded token
        rec = {(r["item"], r["platform"]): r["url"] for r in f.recorded}
        self.assertEqual(rec[("clip-1-en", "x")], "https://x.com/Chanzo_KE/status/9001")
        self.assertEqual(rec[("clip-2-sw", "instagram")], "https://www.instagram.com/reel/abc/")
        self.assertNotIn(("clip-1-en", "instagram"), rec)                    # already posted
        self.assertNotIn(("clip-3-en", "x"), rec)                            # no video

    def test_dry_run_posts_nothing(self):
        f = Fake()
        stats = poster(f, dry_run=True).run()
        self.assertEqual(len(stats["plan"]), 6)
        self.assertEqual(f.recorded, [])
        self.assertFalse(any("/2/" in c[1] for c in f.calls))

    def test_not_connected_is_reported_not_failed(self):
        f = Fake(x_token=False)
        env = dict(ENV, IG_ACCESS_TOKEN="")
        stats = chanzo_post.Poster(env, fetch=f, sleep=lambda s: None, now=NOW).run()
        self.assertEqual(sorted(stats["not_connected"]), ["instagram", "x"])
        self.assertEqual(stats["failed"], {})
        self.assertIn("not connected yet", chanzo_post.detail(stats))

    def test_a_failure_stops_that_platform_only(self):
        f = Fake(x_fail=True, ig_row={"refresh_token": "ig1", "renewed_at": "2026-12-29T00:00:00Z"})
        stats = poster(f).run()
        self.assertIn("x", stats["failed"])
        self.assertEqual(stats["posted"], {"instagram": 3})
        self.assertEqual(sum(1 for c in f.calls if c[1].endswith("/2/tweets")), 1)
        self.assertFalse(any(t["name"] == "chanzo_instagram" for t in f.tokens))   # fresh token: no refresh

    def test_reel_error(self):
        f = Fake(x_token=False, ig_row={"refresh_token": "ig1", "renewed_at": "2026-12-29T00:00:00Z"}, ig_status="ERROR")
        stats = poster(f).run()
        self.assertIn("instagram", stats["failed"])
        self.assertEqual(f.recorded, [])

    def test_per_run_cap(self):
        f = Fake()
        chanzo_post.PER_RUN, old = 1, chanzo_post.PER_RUN
        try:
            stats = poster(f).run()
        finally:
            chanzo_post.PER_RUN = old
        self.assertEqual(stats["posted"], {"x": 1, "instagram": 1})
        self.assertEqual(stats["left"], 4)


if __name__ == "__main__":
    unittest.main()
