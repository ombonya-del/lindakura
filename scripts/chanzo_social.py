#!/usr/bin/env python3
"""Pack a published Chanzo? episode for social media.

    python3 scripts/chanzo_social.py release <episode id> <out dir>

Downloads the episode's clip videos (made at voicing by chanzo_episode.py) and writes social.json and posts.md beside
them. chanzo-social.yml then publishes the folder as the GitHub release chanzo-episode-<number>, which the scheduled
posting run reads. Only published episodes are packed. The log prints counts only.
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import chanzo_video  # noqa: E402

PLATFORMS = ("youtube", "tiktok", "instagram", "x")
LANG_ORDER = {"en": 0, "sw": 1, "sheng": 2}


def http(method, url, headers=None, data=None, timeout=120):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


class Packer:
    def __init__(self, sb_url, sb_key, fetch=http):
        self.sb, self.key, self.fetch = sb_url.rstrip("/"), sb_key, fetch

    def _h(self):
        return {"apikey": self.key, "Authorization": "Bearer " + self.key}

    def episode(self, eid):
        rows = json.loads(self.fetch("GET", f"{self.sb}/rest/v1/chanzo_episodes?id=eq.{urllib.parse.quote(eid)}&select=*", self._h()))
        if not rows:
            raise SystemExit("episode not found")
        return rows[0]

    def release(self, eid, out):
        ep = self.episode(eid)
        if ep["status"] != "published":
            raise SystemExit("only published episodes are packed")
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        no = ep.get("number")
        items = []
        clips = sorted([c for c in ep.get("clips") or [] if c.get("video")], key=lambda c: (c["n"], LANG_ORDER.get(c["lang"], 9)))
        for c in clips:
            name = f"chanzo-ep{no}-claim{c['n']}-{c['lang']}.mp4"
            blob = self.fetch("GET", f"{self.sb}/storage/v1/object/chanzo-episodes/{urllib.parse.quote(c['video'])}", self._h(), timeout=300)
            (out / name).write_bytes(blob)
            claim = (ep.get("claims") or [])[c["n"] - 1] if c["n"] - 1 < len(ep.get("claims") or []) else {}
            items.append({"item": f"clip-{c['n']}-{c['lang']}", "file": name, "n": c["n"], "lang": c["lang"],
                          "verdict": claim.get("verdict"), "bytes": len(blob), "post": c.get("post") or {}})
        # The whole episode (16:9) goes to YouTube as a long video. It is too big for the release, so the posting run
        # fetches it from storage inside YouTube Studio. Only the path and the texts travel here.
        full = [{"item": f"episode-{l}", "lang": l, "path": ep.get(f"video_{l}"), "youtube": chanzo_video.episode_youtube(ep, l)}
                for l in ("en", "sw") if ep.get(f"video_{l}")]
        pack = {"episode": eid, "episode_videos": full, "storage": {"bucket": "chanzo-episodes", "url": self.sb}, "number": no, "kind": ep.get("kind") or "episode", "published_at": ep.get("published_at"),
                "title": {"en": ep.get("title_en"), "sw": ep.get("title_sw")}, "platforms": list(PLATFORMS),
                "accounts": {"youtube": "https://www.youtube.com/@ChanzoKE", "instagram": "https://www.instagram.com/chanzoke/",
                             "tiktok": "https://www.tiktok.com/@chanzoke", "x": "https://x.com/Chanzo_KE"},
                "items": items}
        (out / "social.json").write_text(json.dumps(pack, ensure_ascii=False, indent=1))
        (out / "posts.md").write_text(posts_md(pack))
        print(f"Packed episode {no}: {len(items)} videos")
        return pack


def posts_md(pack):
    lines = [f"# Chanzo? Episode {pack['number']}: posting kit", "",
             "Post each video to every platform below. Turn the AI label on every time.", ""]
    for it in pack["items"]:
        p = it["post"]
        lines += [f"## {it['file']}", ""]
        if p.get("youtube"):
            lines += [f"**YouTube Shorts title:** {p['youtube']['title']}", "", "**YouTube description:**", "", p["youtube"]["description"], "",
                      f"_Settings: {p['youtube']['settings']}_", ""]
        for k, label in (("tiktok", "TikTok"), ("instagram", "Instagram Reel")):
            if p.get(k):
                lines += [f"**{label} caption:**", "", p[k]["caption"], "", f"_Settings: {p[k]['settings']}_", ""]
        if p.get("x"):
            lines += ["**X post:**", "", p["x"]["text"], ""]
    for v in pack.get("episode_videos", []):
        y = v["youtube"]
        lines += [f"## Whole episode, {v['lang']} (YouTube, long form): {v['path']}", "", "TITLE", y["title"], "", "DESCRIPTION",
                  y["description"], "", "SETTINGS", y["settings"], ""]
    return "\n".join(lines)


def main(argv):
    if len(argv) != 4 or argv[1] != "release":
        raise SystemExit(__doc__)
    Packer(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"]).release(argv[2], argv[3])


if __name__ == "__main__":
    main(sys.argv)
