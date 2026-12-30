import datetime as dt, json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import chanzo_desk as cd

YT_PAGE = '<html>..."channelId":"UCabcdefghijklmnopqrstuv"...</html>'
YT_FEED = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom" xmlns:media="http://search.yahoo.com/mrss/">
<entry><title>Under The Acacia S2E5: Women aspirants and the cost of running</title><link rel="alternate" href="https://www.youtube.com/watch?v=AAA"/>
<published>2026-12-20T09:00:00+00:00</published><media:group><media:description>Young women aspirants on party nomination fees.</media:description></media:group></entry>
<entry><title>Old episode</title><link rel="alternate" href="https://www.youtube.com/watch?v=OLD"/><published>2026-09-01T09:00:00+00:00</published></entry>
</feed>"""
POD_FEED = """<?xml version="1.0"?><rss xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel>
<item><title>EP 70 | Who registers in Mathare?</title><link>https://engine.afripods.africa/ep70</link><pubDate>Mon, 21 Dec 2026 06:00:00 +0300</pubDate><description>&lt;p&gt;Registration and young voters.&lt;/p&gt;</description></item>
<item><title>EP 69 | Why X must win</title><link>https://engine.afripods.africa/ep69</link><pubDate>Tue, 15 Dec 2026 06:00:00 +0300</pubDate><description>A guest backs one candidate.</description></item>
</channel></rss>"""


def make(answers, fail=()):
    saved = []
    def fetch(method, url, headers=None, data=None, timeout=60):
        if any(f in url for f in fail): raise OSError("down")
        if url.startswith("https://www.youtube.com/watch?v=qlJp"): return YT_PAGE.encode()
        if url.startswith("https://www.youtube.com/@"): raise OSError("blocked")
        if "videos.xml?channel_id=UClgPEuknSxU03bqBnH10nPg" in url: return YT_FEED.encode()     # Under The Acacia
        if "videos.xml?channel_id=" in url: raise OSError("down")
        if "itunes.apple.com/lookup" in url: return json.dumps({"results": [{"feedUrl": "https://pod.test/feed"}]}).encode()
        if "itunes.apple.com/search" in url: return json.dumps({"results": []}).encode()
        if url == "https://pod.test/feed": return POD_FEED.encode()
        if "/rest/v1/chanzo_desk?select=id" in url: return b"[]"
        if "/rest/v1/chanzo_desk?on_conflict" in url: saved.extend(json.loads(data)); return b""
        if "openai.com" in url:
            return json.dumps({"choices": [{"message": {"content": json.dumps({"items": answers})}}]}).encode()
        raise AssertionError(url)
    return cd.Desk("https://sb.test", "k", "o", fetch=fetch, today=dt.date(2026, 12, 22)), saved


def test_collect_sources():
    d, _ = make([])
    items, failed = d.collect()
    assert sorted(i["title"][:6] for i in items) == ["EP 69 ", "EP 70 ", "Under "]      # the old video is too old
    assert set(failed) == {"Africa Uncensored Podcasts", "NTV Kenya", "Citizen TV Kenya", "KTN News Kenya"}
    ep70 = [i for i in items if i["title"].startswith("EP 70")][0]
    assert ep70["description"] == "Registration and young voters." and ep70["published"] == dt.date(2026, 12, 21)


def test_scores_decide_suggested_or_skipped():
    q = lambda n, s, one=False: {"n": n, "score": s, "one_sided": one, "question_en": "Q?", "question_sw": "Swali?", "why_en": "Why", "why_sw": "Kwa nini"}
    d, saved = make([q(1, 9), q(2, 8), q(3, 3, True)])
    stats = d.run()
    assert stats["suggested"] == 2 and stats["skipped"] == 1
    assert [r["status"] for r in saved].count("skipped") == 1
    assert all(r["question_sw"] == "Swali?" for r in saved if r["status"] == "suggested")


def test_youtube_sources_use_fixed_channel_ids():
    src = json.loads((pathlib.Path(__file__).resolve().parents[1] / "data/chanzo/desk_sources.json").read_text())["sources"]
    yt = {s["name"]: s for s in src if s["type"].startswith("youtube")}
    assert all(s["type"] == "youtube_channel" and s["id"].startswith("UC") and len(s["id"]) == 24 for s in yt.values())
    assert yt["Under The Acacia"]["id"] == "UClgPEuknSxU03bqBnH10nPg"


def make_api(answers):
    """The YouTube Data API path: every YouTube source answers; one handle source resolves through forHandle."""
    saved, claims, calls = [], [], []
    def fetch(method, url, headers=None, data=None, timeout=60):
        calls.append(url)
        if url.startswith(cd.YT_API + "/playlistItems"):
            assert "key=ytk" in url and "playlistId=UU" in url
            vid = "VID" + url.split("playlistId=UU")[1][:4]
            return json.dumps({"items": [{"snippet": {"title": "Gachagua says IEBC will close registration early", "description": "News.",
                                                      "publishedAt": "2026-12-21T10:00:00Z", "resourceId": {"videoId": vid}}},
                                         {"snippet": {"title": "Private video", "resourceId": {"videoId": "x"}}}]}).encode()
        if "itunes.apple.com" in url: return json.dumps({"results": []}).encode()
        if "/rest/v1/chanzo_desk?select=id" in url: return b"[]"
        if "/rest/v1/chanzo_desk?on_conflict" in url: saved.extend(json.loads(data)); return b""
        if "/rest/v1/chanzo_submissions?on_conflict=source_id" in url: claims.extend(json.loads(data)); return b""
        if "openai.com" in url:
            assert '"claims"' in json.loads(data)["messages"][0]["content"]
            return json.dumps({"choices": [{"message": {"content": json.dumps({"items": answers})}}]}).encode()
        raise AssertionError(url)
    return cd.Desk("https://sb.test", "k", "o", fetch=fetch, today=dt.date(2026, 12, 22), yt_key="ytk"), saved, claims, calls


def test_youtube_through_the_api_and_desk_claims():
    a = lambda n, s, cl: {"n": n, "score": s, "question_en": "Q?", "question_sw": "S?", "why_en": "W", "why_sw": "K", "claims": cl}
    claim = [{"claim_en": "A former Deputy President says IEBC will close voter registration early", "said_by": "former DP"}]
    d, saved, claims, calls = make_api([a(1, 9, claim), a(2, 4, claim), a(3, 7, [{"claim_en": "short"}]), a(4, 7, [])])
    stats = d.run()
    assert stats["sources_failed"] == ["Politikali Konekted", "Africa Uncensored Podcasts"]   # podcasts: empty lookups in this fake
    assert not any("videos.xml" in c for c in calls)                                          # no public feeds
    assert stats["found"] == 4 and stats["claims"] == 1                                       # low score and too-short claims dropped
    c = claims[0]
    assert c["channel"] == "desk" and c["status"] == "transcribed" and c["kind"] == "text" and c["consent"] is True
    assert c["source_url"].startswith("https://www.youtube.com/watch?v=") and c["source_id"].startswith("desk:")
