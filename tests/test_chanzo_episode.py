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


SHENG = """## CLAIM 1
CHANZO: Wasee wanasema IEBC itafunga registration mapema. Chanzo?
[BUZZER]
FACTCHEKA: Hiyo si ukweli. Notice ya IEBC inasema registration ni 11 Jan mpaka 9 Feb.
## CLAIM 2
CHANZO: Eti ink inatoka na maji. Chanzo?
[BUZZER]
FACTCHEKA: Hiyo inapotosha. Voters wanacheckiwa pia kwa KIEMS.
"""


class Fake:
    def __init__(self, mp3=b"", setup=None):
        self.mp3, self.saved, self.uploads, self.tts, self.speech, self.setup = mp3, {}, {}, [], [], setup

    def __call__(self, method, url, headers=None, data=None, timeout=120):
        if "/rest/v1/chanzo_episodes" in url and method == "GET":
            return json.dumps([{"id": EID, "claims": CLAIMS, "script_en": DRAFT, "script_sw": DRAFT, "script_sheng": SHENG, "voice_setup": self.setup}]).encode()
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
            self.speech.append((url.split("/text-to-speech/")[1].split("?")[0], json.loads(data)))
            return self.mp3
        if "/text-to-dialogue" in url:
            body = json.loads(data)
            self.tts.append(body)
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
        self.assertIn("## CLAIM 2", f.saved["script_sheng"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_voice(self):
        tmp = Path(tempfile.mkdtemp()) / "t.mp3"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:d=0.6", "-ar", "44100", "-ac", "1", str(tmp)], check=True)
        f = Fake(tmp.read_bytes())
        st = ce.Studio("https://sb", "svc", "", "xi", fetch=f)
        st.voice(EID)
        self.assertEqual(f.saved["status"], "voiced")
        self.assertEqual(f.saved["audio_en"], f"{EID}/episode-en.mp3")
        self.assertEqual(len(f.saved["clips"]), 6)
        self.assertEqual(sorted(c["lang"] for c in f.saved["clips"] if c["n"] == 1), ["en", "sheng", "sw"])
        self.assertIn(f"{EID}/clip-2-sheng.mp3", f.uploads)
        self.assertEqual({c["claim_id"] for c in f.saved["clips"]}, {"c1", "c2"})
        self.assertGreater(f.saved["duration_en"], 3)
        self.assertIn(f"{EID}/clip-2-sw.mp3", f.uploads)
        voices = {i["voice_id"] for b in f.tts for i in b["inputs"]}
        self.assertEqual(voices, {"v9jveNHRvJGBWJrgURbD", "KK5Gx9EDWa7fLFEQYUn3"})
        self.assertEqual({b["model_id"] for b in f.tts}, {"eleven_v4"})
        texts = [i["text"] for b in f.tts for i in b["inputs"]]
        # the podcast's delivery cues per language, and its Sheng pronunciations
        self.assertTrue(any(t.startswith("[upbeat, playful, Nairobi accent] They say IEBC") for t in texts))
        self.assertTrue(any(t.startswith("[upbeat, playful, teasing, relaxed, Nairobi accent") for t in texts))
        self.assertTrue(any("Kura Maisha" in t for t in texts))


if __name__ == "__main__":
    unittest.main()


class VoiceSetupTest(unittest.TestCase):
    def test_say_as_and_cues(self):
        self.assertEqual(ce.say_as("Send it in KuraMaisha", "en"), "Send it in Kura Maisha")
        self.assertIn("Man-ze", ce.say_as("Manze", "sheng", "CHANZO"))
        self.assertEqual(ce.voiced_line("FACTCHEKA", "False.", "en"), "False.")   # too short for a cue
        self.assertTrue(ce.voiced_line("FACTCHEKA", "That poll is fake, check first.", "sw").startswith("[calm, confident"))


class InukaSetupTest(unittest.TestCase):
    def test_lines(self):
        st = ce.setup_of("inuka")
        self.assertEqual(ce.voiced_line("CHANZO", "Send it to us in KuraMaisha today.", "en", st), "[Kenyan accent] Send it to us in KuraMaisha today.")
        self.assertIn("Kura Maisha", ce.voiced_line("CHANZO", "Send it to us in KuraMaisha today.", "sw", st))
        self.assertIn("helth", ce.say_as("health", "sheng", "FACTCHEKA"))   # InukaPamoja's addition

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_voice_with_inuka(self):
        tmp = Path(tempfile.mkdtemp()) / "t.mp3"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:d=0.4", "-ar", "44100", "-ac", "1", str(tmp)], check=True)
        f = Fake(tmp.read_bytes(), setup="inuka")
        ce.Studio("https://sb", "svc", "", "xi", fetch=f).voice(EID)
        self.assertEqual(f.tts, [])                                   # no dialogue requests
        self.assertEqual({b["model_id"] for _, b in f.speech}, {"eleven_v4"})
        en = [b for _, b in f.speech if b["text"].startswith("[Kenyan accent] They say IEBC")]
        self.assertEqual(en[0]["voice_settings"], {"similarity_boost": 0.95})
        self.assertTrue(all("voice_settings" not in b for _, b in f.speech if "Wasee" in b["text"]))
        self.assertEqual(len(f.saved["clips"]), 6)


class BulletinTest(unittest.TestCase):
    def run_draft(self, kind):
        prompts = []

        def fetch(method, url, headers=None, data=None, timeout=120):
            if "/rest/v1/chanzo_episodes" in url and method == "GET":
                return json.dumps([{"id": EID, "kind": kind, "claims": CLAIMS}]).encode()
            if method == "PATCH":
                return b""
            body = json.loads(data)
            if body.get("response_format"):
                return json.dumps({"choices": [{"message": {"content": '{"items":[]}'}}]}).encode()
            prompts.append(body["messages"][0]["content"])
            return json.dumps({"choices": [{"message": {"content": DRAFT}}]}).encode()
        ce.Studio("https://sb.test", "k", "o", "e", fetch=fetch).draft(EID)
        return prompts

    def test_bulletin_is_short_and_has_no_debate(self):
        p = self.run_draft("bulletin")
        self.assertEqual(len(p), 3)
        self.assertIn("Write in SHENG", p[2])
        self.assertIn("SHORT DAILY BULLETIN", p[0])
        self.assertIn(f"about {ce.BULLETIN_WORDS} words", p[0])
        self.assertIn("DEBATE POINTS:\n(none)", p[0])

    def test_episode_keeps_full_length(self):
        p = self.run_draft("episode")
        self.assertNotIn("SHORT DAILY BULLETIN", p[0])
        self.assertIn(f"about {ce.WORDS_TARGET} words", p[0])


class SoundKitTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_kit_is_mixed_in(self):
        tmp = Path(tempfile.mkdtemp())
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:d=0.4", "-ar", "44100", "-ac", "1", str(tmp / "v.mp3")], check=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=f=660:d=5", "-ar", "44100", "-ac", "2", str(tmp / "m.mp3")], check=True)
        voice, music = (tmp / "v.mp3").read_bytes(), (tmp / "m.mp3").read_bytes()
        f = Fake(voice)
        base = f.__call__
        names = ["theme_intro", "theme_outro", "reveal", "verdict_false", "verdict_misleading"]

        def fetch(method, url, headers=None, data=None, timeout=120):
            if "/rest/v1/chanzo_sounds" in url:
                return json.dumps([{"name": n, "path": f"_kit/{n}-1.mp3"} for n in names]).encode()
            if "/storage/v1/object/chanzo-episodes/_kit/" in url and method == "GET":
                return music
            return base(method, url, headers, data, timeout)
        st = ce.Studio("https://sb", "svc", "", "xi", fetch=fetch)
        joined = {}
        real = st.join
        st.join = lambda parts, out, work: (joined.__setitem__(out.name, [Path(p).name for p in parts]), real(parts, out, work))
        st.voice(EID)
        ep = joined["episode-en.mp3"]
        self.assertEqual(ep[0], "kit-theme_intro.mp3")
        self.assertEqual(ep[-1], "kit-theme_outro.mp3")
        self.assertEqual(ep.count("kit-reveal.mp3"), 2)                       # before each claim
        self.assertIn("kit-verdict_false.mp3", ep)                            # claim 1 is FALSE
        self.assertIn("kit-verdict_misleading.mp3", ep)                       # claim 2 is MISLEADING
        self.assertNotIn("buzzer.mp3", ep)
        self.assertEqual(joined["clip-1-en.mp3"][0], "kit-bumper.mp3")
        self.assertIn("kit-verdict_false.mp3", joined["clip-1-sheng.mp3"])


class KeptLinesTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_voice_again_reuses_lines_and_revoice_records_afresh(self):
        tmp = Path(tempfile.mkdtemp()) / "t.mp3"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:d=0.4", "-ar", "44100", "-ac", "1", str(tmp)], check=True)
        f = Fake(tmp.read_bytes())
        store = {}
        base = f.__call__

        def fetch(method, url, headers=None, data=None, timeout=120):
            if "/storage/v1/object/chanzo-episodes/_lines/" in url:
                key = url.split("chanzo-episodes/")[1]
                if method == "GET":
                    if key not in store:
                        raise OSError("400 not found")
                    return store[key]
                store[key] = data
                return b"{}"
            return base(method, url, headers, data, timeout)

        def run(fresh=False):
            st = ce.Studio("https://sb", "svc", "", "xi", fetch=fetch)
            st.fresh = fresh
            before = len(f.tts)
            st.voice(EID)
            return len(f.tts) - before, st.reused
        made, reused = run()
        self.assertGreater(made, 0)
        self.assertEqual(reused, 0)
        self.assertEqual(len(store), made)
        again, reused2 = run()
        self.assertEqual(again, 0)                 # Voice again: no voice credits
        self.assertEqual(reused2, made)
        fresh, reused3 = run(fresh=True)
        self.assertEqual((fresh, reused3), (made, 0))   # Re-record voices: every line again
        self.assertEqual(f.saved["status"], "voiced")
