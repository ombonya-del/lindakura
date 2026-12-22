import datetime as dt, json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import fact_checks as fc

LISTING = """<div><a href="/fact-checks/meta-programme-fact-checks/no-kenyas-kalonzo-musyoka-has-not-dropped-out-2027">No, Kenya’s Kalonzo Musyoka has not dropped out of 2027 race</a>
<a href="/fact-checks/meta-programme-fact-checks/viral-clip-gordons-bay"><span>Viral clip allegedly showing waves crashing into Gordon’s Bay is fake</span></a>
<a href="/fact-checks">Fact-checks</a></div>"""
RSS = """<?xml version="1.0"?><rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>
<item><title>ALTERED: This Daily Nation cover on Edwin Sifuna’s running mate shortlist is doctored</title><link>https://pesacheck.org/altered-x?source=rss</link>
<pubDate>Sat, 12 Dec 2026 08:00:00 GMT</pubDate><category>kenya</category><content:encoded><![CDATA[<p>%s</p>]]></content:encoded></item>
</channel></rss>""" % ("PesaCheck visited Nation's e-paper database. " * 20)
ARTICLE = '<html><meta property="article:published_time" content="2026-12-21T10:00:00Z"><script>x()</script><p>IN SHORT: A memo claims ...</p></html>'


def make(ai_answers):
    calls = {"saved": [], "ai": 0}
    def fetch(method, url, headers=None, data=None, timeout=60):
        if url.startswith("https://africacheck.org/fact-checks?page=1"): raise OSError("down")
        if url == "https://africacheck.org/fact-checks": return LISTING.encode()
        if url == "https://pesacheck.org/feed": return RSS.encode()
        if url.startswith("https://africacheck.org/fact-checks/"): return ARTICLE.encode()
        if "/rest/v1/fact_checks?select=id" in url: return b"[]"
        if "/rest/v1/fact_checks?on_conflict" in url: calls["saved"] += json.loads(data); return b""
        if "openai.com" in url:
            calls["ai"] += 1
            return json.dumps({"choices": [{"message": {"content": json.dumps(ai_answers.pop(0))}}]}).encode()
        raise AssertionError(url)
    return fc.Feed("https://sb.test", "k", "o", fetch=fetch, today=dt.date(2026, 12, 21)), calls


def good(**kw):
    a = {"kenya_election": True, "verdict": "FALSE", "claim": "Kalonzo quit the race.", "debunk": "Wiper denied the memo.", "where": "Facebook",
         "alert_t": "No, Kalonzo has not quit", "alert_d": "The memo is fake.", "claim_sw": "Kalonzo amejiondoa.", "debunk_sw": "Wiper ilikana.",
         "alert_t_sw": "Hapana", "alert_d_sw": "Ni bandia.", "published": ""}
    a.update(kw); return a


def test_listing_and_rss_parsing():
    feed, _ = make([])
    items, failed = feed.collect()
    assert failed == 0 and len(items) == 3
    assert feed.routes == {"Africa Check": ["listing:2"], "PesaCheck": ["rss:1"]}
    p = [i for i in items if i["source"] == "PesaCheck"][0]
    assert p["url"] == "https://pesacheck.org/altered-x" and p["published"] == "2026-12-12" and len(p["text"]) > 300


def test_run_triage_write_and_skip():
    # headlines: 1 Kalonzo, 2 Gordon's Bay, 3 Daily Nation cover
    feed, calls = make([{"keep": [1, 3]}, good(), good(verdict="altered", published="2026-12-12")])
    stats = feed.run()
    assert stats == {"listed": 3, "new": 3, "sources_failed": 0, "published": 2, "skipped": 1, "errors": 0}
    rows = {r["title"][:8]: r for r in calls["saved"]}
    assert rows["Viral cl"]["status"] == "skipped"
    k = rows["No, Keny"]
    assert k["status"] == "published" and k["published_on"] == "2026-12-21" and k["claim_sw"]
    assert rows["ALTERED:"]["verdict"] == "FALSE"   # unknown verdict words fall back to FALSE


def test_old_or_off_topic_is_skipped():
    feed, calls = make([{"keep": [1, 3]}, good(kenya_election=False), good(claim_sw="")])
    assert feed.run()["published"] == 0
    feed, calls = make([{"keep": [1, 3]}, good(), good()])
    feed.today = dt.date(2027, 9, 1)   # both fact-checks are now more than 180 days old
    assert feed.run()["published"] == 0


BING = """<?xml version="1.0"?><rss><channel>
<item><title>No, Kenya's Kalonzo Musyoka has not dropped out of 2027 race - Africa Check</title>
<link>https://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;url=https%3a%2f%2fafricacheck.org%2ffact-checks%2fmeta-programme-fact-checks%2fno-kalonzo&amp;c=1</link>
<pubDate>Mon, 21 Dec 2026 10:00:00 GMT</pubDate></item>
<item><title>Something from another site entirely</title><link>https://www.bing.com/news/apiclick.aspx?url=https%3a%2f%2fexample.com%2fx</link></item>
</channel></rss>"""


def test_fallback_routes_and_headline_only():
    import urllib.error
    saved, prompts = [], []
    def fetch(method, url, headers=None, data=None, timeout=60):
        if url.startswith("https://africacheck.org/") or url.startswith("https://pesacheck.org/"):
            raise urllib.error.HTTPError(url, 403, "Forbidden", {}, None)
        if url.startswith("https://www.bing.com/news/search") and "africacheck" in urllib.parse.unquote(url): return BING.encode()
        if url == "https://medium.com/feed/pesacheck": return RSS.encode()
        if "/rest/v1/fact_checks?select=id" in url: return b"[]"
        if "/rest/v1/fact_checks?on_conflict" in url: saved.extend(json.loads(data)); return b""
        if "openai.com" in url:
            body = json.loads(data); prompts.append(body["messages"][1]["content"])
            return json.dumps({"choices": [{"message": {"content": json.dumps({"keep": [1, 2]} if "numbered" in body["messages"][0]["content"] else good())}}]}).encode()
        raise AssertionError(url)
    import urllib.parse
    feed = fc.Feed("https://sb.test", "k", "o", fetch=fetch, today=dt.date(2026, 12, 21))
    stats = feed.run()
    assert feed.routes["Africa Check"] == ["listing:HTTP 403", "search:1"]
    assert feed.routes["PesaCheck"] == ["rss:HTTP 403", "rss:1"]
    assert stats["published"] == 2 and stats["sources_failed"] == 0
    ac = [r for r in saved if r["source"] == "Africa Check"][0]
    assert ac["url"] == "https://africacheck.org/fact-checks/meta-programme-fact-checks/no-kalonzo" and ac["title"].endswith("2027 race")
    assert any("ONLY THE HEADLINE IS AVAILABLE" in p for p in prompts)    # the article page refused us
