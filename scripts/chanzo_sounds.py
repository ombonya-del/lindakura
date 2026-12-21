#!/usr/bin/env python3
"""Chanzo? sound kit: make takes of the signature tune and sound effects for editors to choose from.

    python3 scripts/chanzo_sounds.py                    # every sound in data/chanzo/sound_kit.json
    python3 scripts/chanzo_sounds.py reveal,verdict_true

Uses SUPABASE_URL, SUPABASE_SERVICE_KEY and ELEVENLABS_API_KEY. Started from the admin app (Chanzo → Episodes →
Sound kit) through chanzo-sounds.yml. Each run adds new takes (it never deletes old ones) to the private
chanzo-episodes bucket under _kit/ and to the chanzo_sounds table. Uses ElevenLabs credits: music costs more than
sound effects. The log prints names and counts only.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent / "data" / "chanzo" / "sound_kit.json"


def http(method, url, headers=None, data=None, timeout=300):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def reason(e):
    """ElevenLabs' own explanation (e.g. a missing permission on the API key), read once. Never contains the key."""
    if getattr(e, "_why", None) is None:
        try:
            raw = (e.read() or b"").decode("utf-8", "replace")
        except Exception:
            raw = ""
        why = raw
        try:
            d = json.loads(raw).get("detail")
            why = (d.get("message") or d.get("status")) if isinstance(d, dict) else (d or raw)
        except Exception:
            pass
        e._why = " ".join(str(why or "no explanation given").split())[:300]
    return e._why


class Kit:
    def __init__(self, sb_url, sb_key, eleven_key, fetch=http):
        self.sb, self.key, self.xi, self.fetch = sb_url.rstrip("/"), sb_key, eleven_key, fetch
        self.cfg = json.loads(KIT.read_text())

    def _sbh(self, extra=None):
        h = {"apikey": self.key, "Authorization": "Bearer " + self.key}
        h.update(extra or {})
        return h

    def plan(self):
        """The key's plan, to tell 'no permission' from 'plan has no music'. Needs the key's User read permission."""
        try:
            sub = json.loads(self.fetch("GET", "https://api.elevenlabs.io/v1/user/subscription", {"xi-api-key": self.xi}))
            return f"{sub.get('tier')}, {sub.get('character_count')} of {sub.get('character_limit')} credits used this period"
        except urllib.error.HTTPError as e:
            return f"couldn't read it ({e.code}: {reason(e)})"
        except Exception:
            return "couldn't read it"

    def next_take(self, name):
        rows = json.loads(self.fetch("GET", f"{self.sb}/rest/v1/chanzo_sounds?select=take&name=eq.{urllib.parse.quote(name)}&order=take.desc&limit=1",
                                     self._sbh()) or b"[]")
        return (rows[0]["take"] if rows else 0) + 1

    def make(self, s):
        xi = {"xi-api-key": self.xi, "Content-Type": "application/json", "Accept": "audio/mpeg"}
        if s["kind"] == "music":
            body = {"prompt": s["prompt"], "music_length_ms": int(s["seconds"] * 1000), "force_instrumental": True}
            return self.fetch("POST", "https://api.elevenlabs.io/v1/music?output_format=mp3_44100_128", xi, json.dumps(body).encode())
        body = {"text": s["prompt"], "duration_seconds": s["seconds"], "prompt_influence": 0.5}
        return self.fetch("POST", "https://api.elevenlabs.io/v1/sound-generation?output_format=mp3_44100_128", xi, json.dumps(body).encode())

    def run(self, names=None):
        sounds = self.cfg["sounds"]
        todo = [n for n in (names or list(sounds)) if n in sounds]
        made, failed = 0, []
        if any(sounds[n]["kind"] == "music" for n in todo):
            print("ElevenLabs plan: " + self.plan())
        for name in todo:
            s = sounds[name]
            start = self.next_take(name)
            for take in range(start, start + int(self.cfg.get("takes", 2))):
                try:
                    audio = self.make(s)
                except urllib.error.HTTPError as e:
                    failed.append(f"{name} ({e.code}{': ' + reason(e) if reason(e) else ''})")
                    break
                path = f"_kit/{name}-{take}.mp3"
                self.fetch("POST", f"{self.sb}/storage/v1/object/chanzo-episodes/{path}",
                           self._sbh({"Content-Type": "audio/mpeg", "x-upsert": "true"}), audio)
                self.fetch("POST", f"{self.sb}/rest/v1/chanzo_sounds", self._sbh({"Content-Type": "application/json", "Prefer": "return=minimal"}),
                           json.dumps({"name": name, "take": take, "path": path, "prompt": s["prompt"], "seconds": s["seconds"]}).encode())
                made += 1
                print(f"Made {name} take {take}")
        return made, failed


def main(argv):
    for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "ELEVENLABS_API_KEY"):
        if not os.environ.get(k):
            sys.exit(f"{k} is not set")
    names = [n.strip() for n in (argv[1] if len(argv) > 1 else "").split(",") if n.strip()] or None
    made, failed = Kit(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"], os.environ["ELEVENLABS_API_KEY"]).run(names)
    print(f"Takes made: {made}")
    if failed:
        sys.exit("ElevenLabs refused: " + "; ".join(failed) + ". A 401 usually means the API key lacks that permission "
                 "(ElevenLabs → Developers → API keys → edit the key → turn on Music / Sound Effects). Music also needs a paid plan.")


if __name__ == "__main__":
    main(sys.argv)
