import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import chanzo_episode as ce  # noqa: E402

EID = "0b6f3f9e-1111-4222-8333-444455556666"
CLAIMS = [{"id": "c1", "claim": "IEBC will close registration early in Nairobi", "verdict": "FALSE", "evidence": "IEBC notice sets 11 Jan to 9 Feb"},
          {"id": "c2", "claim": "Ink can be washed off", "verdict": "MISLEADING", "evidence": "IEBC uses KIEMS kits, not ink alone"}]
DRAFT = """TITLE: Registration rumours
## INTRO
CHANZO: Karibu! Two claims this week.
## CLAIM 1
CHANZO: They say IEBC will close registration early. Chanzo?
[BUZZER]
FACTCHEKA: False. The notice says registration runs from 11 January to 9 February.
## CLAIM 2
CHANZO: Ink can be washed off. Chanzo?
[BUZZER]
FACTCHEKA: Misleading. Voters are checked on KIEMS kits too.
## OUTRO
CHANZO: Send us what you hear in KuraMaisha.
"""


class Fake:
    def __init__(self, mp3=b""):
        self.mp3, self.saved, self.uploads, self.tts = mp3, {}, {}, []

    def __call__(self, method, url, headers=None, data=None, timeout=120):
        if "/rest/v1/chanzo_episodes" in url and method == "GET":
            return json.dumps([{"id": EID, "claims": CLAIMS, "script_en": DRAFT, "script_sw": DRAFT}]).encode()
        if method == "PATCH":
            self.saved.update(json.loads(data))
            return b""
        if url.endswith("/chat/completions") and json.loads(data).get("response_format"):
            items = json.loads(json.loads(data)["messages"][1]["content"])["items"]
            return json.dumps({"choices": [{"message": {"content": json.dumps({"items": [{"n": x["n"], "claim": "SW " + x["claim"], "evidence": "SW " + x["evidence"]} for x in items]})}}]}).encode()
        if url.endswith("/chat/completions"):
            body = json.loads(data)
            assert "IEBC will close registration early" in body["messages"][0]["content"]
            return json.dumps({"choices": [{"message": {"content": "```\n" + DRAFT + "```"}}]}).encode()
        if "/text-to-speech/" in url:
            self.tts.append((url.split("/text-to-speech/")[1].split("?")[0], json.loads(data)["model_id"]))
            return self.mp3
        if "/storage/v1/object/chanzo-episodes/" in url:
            self.uploads[url.split("chanzo-episodes/")[1]] = len(data)
            return b"{}"
        raise AssertionError(url)


class EpisodeTest(unittest.TestCase):
    def test_parse_and_errors(self):
        p = ce.parse(DRAFT)
        self.assertEqual(p["title"], "Registration rumours")
        self.assertEqual([s["name"] for s in p["sections"]], ["INTRO", "CLAIM 1", "CLAIM 2", "OUTRO"])
        self.assertIn(("BUZZER", ""), p["sections"][1]["lines"])
        with self.assertRaises(ValueError):
            ce.parse("## INTRO\nNARRATOR: hello\n## CLAIM 1\nCHANZO: x")
        with self.assertRaises(ValueError):
            ce.parse("## INTRO\nCHANZO: no claims here")

    def test_disclosure_always_first(self):
        s = ce.ensure_disclosure(DRAFT, "sw")
        intro = ce.parse(s)["sections"][0]["lines"]
        self.assertEqual(intro[0], ("CHANZO", ce.DISCLOSURE["sw"]))
        self.assertEqual(ce.ensure_disclosure(s, "sw"), s)

    def test_draft(self):
        f = Fake()
        ce.Studio("https://sb", "svc", "oa", fetch=f).draft(EID)
        self.assertEqual(f.saved["status"], "ready")
        self.assertEqual(f.saved["title_en"], "Registration rumours")
        self.assertIn(ce.DISCLOSURE["en"], f.saved["script_en"])
        self.assertIn(ce.DISCLOSURE["sw"], f.saved["script_sw"])
        self.assertEqual(f.saved["claims"][0]["claim_sw"], "SW IEBC will close registration early in Nairobi")
        self.assertEqual(f.saved["claims"][1]["evidence_sw"], "SW IEBC uses KIEMS kits, not ink alone")
        self.assertEqual(f.saved["claims"][0]["verdict"], "FALSE")

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_voice(self):
        tmp = Path(tempfile.mkdtemp()) / "t.mp3"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:d=0.6", "-ar", "44100", "-ac", "1", str(tmp)], check=True)
        f = Fake(tmp.read_bytes())
        st = ce.Studio("https://sb", "svc", "", "xi", fetch=f)
        st.voice(EID)
        self.assertEqual(f.saved["status"], "voiced")
        self.assertEqual(f.saved["audio_en"], f"{EID}/episode-en.mp3")
        self.assertEqual(len(f.saved["clips"]), 4)
        self.assertEqual({c["claim_id"] for c in f.saved["clips"]}, {"c1", "c2"})
        self.assertGreater(f.saved["duration_en"], 3)
        self.assertIn(f"{EID}/clip-2-sw.mp3", f.uploads)
        voices = {v for v, _ in f.tts}
        self.assertEqual(voices, {ce.VOICES["CHANZO"], ce.VOICES["FACTCHEKA"]})
        self.assertIn(("v9jveNHRvJGBWJrgURbD", "eleven_v3"), f.tts)


if __name__ == "__main__":
    unittest.main()
