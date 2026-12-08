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


def test_blocked_site_falls_back_to_wayback_copy(monkeypatch):
    snap = "https://web.archive.org/web/20261129120000/https://news.example/a"
    monkeypatch.setattr(E, "wayback_existing", lambda url, since=None: snap)
    seen = {}

    def fake(url, *a, **k):
        seen["url"] = url
        return 200, url, {"Content-Type": "text/html; charset=utf-8"}, b"<html>archived</html>"
    monkeypatch.setattr(E, "http", fake)
    cap, meta = E.via_wayback("https://news.example/a", {"status": 403})
    assert seen["url"] == "https://web.archive.org/web/20261129120000id_/https://news.example/a"
    assert cap == (b"<html>archived</html>", "text/html", "wayback-copy")
    assert meta == {"via": "wayback", "wayback_url": snap, "direct_fetch": {"status": 403}}


def test_no_snapshot_yet_requests_one(monkeypatch):
    asked = []
    monkeypatch.setattr(E, "wayback_existing", lambda url, since=None: None)
    monkeypatch.setattr(E, "wayback_submit", lambda url: asked.append(url))
    cap, meta = E.via_wayback("https://news.example/b", {"status": 403})
    assert cap is None and asked == ["https://news.example/b"] and meta["wayback"].startswith("save requested")


class FakeSB:
    def __init__(self): self.uploads, self.rows = [], []
    def get(self, path): return []
    def upload(self, path, data, ctype): self.uploads.append(path)
    def post(self, path, obj, prefer=None): self.rows.append(obj); return [{**obj, "seq": 1}]


def test_new_files_go_to_backblaze_and_fall_back_to_supabase(monkeypatch):
    for works in (True, False):
        sb = FakeSB()
        monkeypatch.setattr(E, "save_to_b2", lambda *a: works)
        E.store(sb, "x", "1", "https://x.com/a/status/1", (b"data", "application/json", "x-oembed"), {"a": 1}, False)
        assert bool(sb.uploads) is not works
        assert (sb.rows[0]["meta"].get("stored") == "backblaze") is works
