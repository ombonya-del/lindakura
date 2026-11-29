import json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import archive_evidence as E


def test_x_token_matches_the_embed_widget():
    # values computed with the widget's own JavaScript expression in Node
    assert E.x_token("2126717153566974344") == "55la1kd73kx"
    assert E.x_token("1936114648077537641") == "4oyheoqk66d"


def test_capture_page_unwraps_google_news(monkeypatch):
    pages = {
        "https://news.google.com/rss/articles/abc": (200, "https://news.google.com/rss/articles/abc", {"Content-Type": "text/html"},
                                                     b'<c-wiz data-n-au="https://nation.africa/story-1"></c-wiz>'),
        "https://nation.africa/story-1": (200, "https://nation.africa/story-1", {"Content-Type": "text/html; charset=utf-8"}, b"<html>story</html>"),
    }
    monkeypatch.setattr(E, "http", lambda url, *a, **k: pages[url])
    cap, meta = E.capture_page("https://news.google.com/rss/articles/abc")
    assert cap == (b"<html>story</html>", "text/html", "http-fetch")
    assert meta["final_url"] == "https://nation.africa/story-1" and meta["via"] == "google-news"


def test_capture_x_keeps_both_records(monkeypatch):
    def fake(url, *a, **k):
        if "oembed" in url:
            return 200, url, {}, json.dumps({"author_url": "https://twitter.com/someone", "html": "<blockquote>..</blockquote>"}).encode()
        return 200, url, {}, json.dumps({"user": {"screen_name": "someone"}, "created_at": "2026-11-28T10:00:00.000Z", "favorite_count": 5}).encode()
    monkeypatch.setattr(E, "http", fake)
    cap, meta = E.capture_x("2126717153566974344", "https://x.com/someone/status/2126717153566974344")
    rec = json.loads(cap[0])
    assert rec["oembed"]["status"] == 200 and rec["syndication"]["body"]["favorite_count"] == 5
    assert meta["author"] == "someone" and meta["posted_at"].startswith("2026-11-28")


def test_capture_x_deleted_post_reports_failure(monkeypatch):
    monkeypatch.setattr(E, "http", lambda url, *a, **k: (404, url, {}, b""))
    cap, meta = E.capture_x("1", "https://x.com/i/status/1")
    assert cap is None and meta == {"oembed": 404, "syndication": 404}


def test_collect_sources_finds_baseline_and_library(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data/baseline.json").write_text('{"areas":[{"then":[{"k":"Deaths 2022","u":"https://a.example/r"}]}]}')
    (tmp_path / "index.html").write_text('<script>\nconst LIB=[\n {t:"Toolkit",org:"X",k:"protect",u:"https://b.example/t.pdf",d:"d"},\n];\n</script>')
    got = {x["url"]: (x["origin"], x["title"]) for x in E.collect_sources(str(tmp_path))}
    assert got == {"https://a.example/r": ("baseline", "Deaths 2022"), "https://b.example/t.pdf": ("library", "Toolkit")}
