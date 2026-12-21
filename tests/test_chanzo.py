import datetime as dt
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import chanzo  # noqa: E402


class Fake:
    """Stands in for Supabase and OpenAI."""

    def __init__(self, rows, fail_audio=False):
        self.rows, self.fail_audio, self.calls, self.patches, self.deleted = rows, fail_audio, [], {}, []

    def __call__(self, method, url, headers=None, data=None, timeout=90):
        self.calls.append((method, url, headers, data))
        if "/rest/v1/chanzo_submissions?" in url and method == "GET":
            if "status=eq.new" in url:
                return json.dumps([r for r in self.rows if r.get("status", "new") == "new"]).encode()
            return json.dumps([r for r in self.rows if r.get("audio_path") and not r.get("audio_deleted_at")]).encode()
        if method == "PATCH":
            rid = url.split("id=eq.")[1]
            self.patches.setdefault(rid, {}).update(json.loads(data))
            return b""
        if "/storage/v1/object/chanzo/" in url and method == "GET":
            if self.fail_audio:
                raise OSError("boom")
            return b"OggS-fake-audio"
        if "/storage/v1/object/chanzo/" in url and method == "DELETE":
            self.deleted.append(url)
            return b"{}"
        if url.endswith("/audio/transcriptions"):
            assert b'name="model"' in data and b"OggS-fake-audio" in data
            assert headers["Content-Type"].startswith("multipart/form-data; boundary=")
            return json.dumps({"text": "Wanasema IEBC itafunga usajili mapema"}).encode()
        if url.endswith("/chat/completions"):
            body = json.loads(data)
            assert body["messages"][0]["role"] == "system"
            return json.dumps({"choices": [{"message": {"content": "  Claim that IEBC will close registration early.  "}}]}).encode()
        raise AssertionError("unexpected call " + method + " " + url)


class ChanzoTest(unittest.TestCase):
    def test_voice_and_text(self):
        f = Fake([{"id": "v1", "kind": "voice", "lang": "en", "spoken": "sw", "audio_path": "u1/v1.webm"},
                  {"id": "v2", "kind": "voice", "lang": "en", "spoken": "sheng", "audio_path": "u1/v2.webm"},
                  {"id": "t1", "kind": "text", "lang": "en", "text": "They say ink can be washed off easily"}])
        done, failed = chanzo.Desk("https://sb", "svc", "oa", fetch=f).process_new()
        self.assertEqual((done, failed), (3, 0))
        self.assertEqual(f.patches["v1"]["status"], "transcribed")
        self.assertEqual(f.patches["v1"]["transcript"], "Wanasema IEBC itafunga usajili mapema")
        self.assertEqual(f.patches["v1"]["summary"], "Claim that IEBC will close registration early.")
        self.assertNotIn("transcript", f.patches["t1"])
        stt = [c[3] for c in f.calls if c[1].endswith("/audio/transcriptions")]
        self.assertIn(b'name="language"\r\n\r\nsw', stt[0])
        self.assertNotIn(b'name="language"', stt[1])          # Sheng: no forced language
        self.assertIn(b"gpt-4o-transcribe", stt[0])
        self.assertIn(b"mbogi", stt[0])                        # the vocabulary hint is sent

    def test_failure_is_marked_not_fatal(self):
        f = Fake([{"id": "v1", "kind": "voice", "lang": "en", "audio_path": "u1/v1.webm"}], fail_audio=True)
        done, failed = chanzo.Desk("https://sb", "svc", "oa", fetch=f).process_new()
        self.assertEqual((done, failed), (0, 1))
        self.assertEqual(f.patches["v1"], {"status": "failed"})

    def test_clean_audio(self):
        f = Fake([{"id": "old", "audio_path": "u1/old.webm", "status": "transcribed"}])
        n = chanzo.Desk("https://sb", "svc", "oa", fetch=f).clean_audio(now=dt.datetime(2027, 2, 1, tzinfo=dt.timezone.utc))
        self.assertEqual(n, 1)
        self.assertTrue(f.deleted[0].endswith("/chanzo/u1/old.webm"))
        self.assertIn("audio_deleted_at", f.patches["old"])
        query = [c[1] for c in f.calls if c[0] == "GET"][0]
        self.assertIn("created_at=lt.2027-01-02", query)


if __name__ == "__main__":
    unittest.main()
