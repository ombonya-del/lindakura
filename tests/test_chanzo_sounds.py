import json, sys, pathlib, urllib.error
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import chanzo_sounds as cs


def run(names, refuse=()):
    calls = {"music": [], "sfx": [], "uploads": [], "rows": []}
    def fetch(method, url, headers=None, data=None, timeout=300):
        if "/v1/user/subscription" in url:
            return json.dumps({"tier": "creator", "character_count": 10, "character_limit": 100}).encode()
        if "chanzo_sounds?select=take" in url:
            return json.dumps([{"take": 2}] if "reveal" in url else []).encode()
        if "/v1/music" in url:
            b = json.loads(data); calls["music"].append(b)
            if "music" in refuse: raise urllib.error.HTTPError(url, 402, "x", {}, None)
            return b"MP3"
        if "/v1/sound-generation" in url:
            calls["sfx"].append(json.loads(data)); return b"MP3"
        if "/storage/v1/object/chanzo-episodes/_kit/" in url:
            calls["uploads"].append(url.rsplit("/", 1)[1]); return b"{}"
        if url.endswith("/rest/v1/chanzo_sounds"):
            calls["rows"].append(json.loads(data)); return b""
        raise AssertionError(url)
    out = cs.Kit("https://sb", "k", "xi", fetch=fetch).run(names)
    return out, calls


def test_two_takes_each_numbered_after_existing():
    (made, failed), c = run(["theme_intro", "reveal"])
    assert made == 4 and not failed
    assert c["uploads"] == ["theme_intro-1.mp3", "theme_intro-2.mp3", "reveal-3.mp3", "reveal-4.mp3"]
    assert c["music"][0]["force_instrumental"] is True and c["music"][0]["music_length_ms"] == 15000
    assert c["sfx"][0]["duration_seconds"] == 1.5


def test_music_refused_is_reported():
    (made, failed), c = run(["theme_outro", "verdict_true"], refuse=("music",))
    assert failed == ["theme_outro (402: no explanation given)"] and made == 2
