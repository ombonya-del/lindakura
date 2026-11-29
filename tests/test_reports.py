import json, re, sys, pathlib
from datetime import date
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_reports as R


def test_periods():
    assert R.period_bounds("2026-Q3", date(2026, 11, 29))[:2] == (date(2026, 7, 1), date(2026, 10, 1))
    a, b, label, partial = R.period_bounds("2026-Q4", date(2026, 11, 29))
    assert (a, b, partial) == (date(2026, 10, 1), date(2026, 11, 30), True) and label.endswith("(to date)")
    assert R.period_bounds("2026-02", date(2026, 11, 29))[:2] == (date(2026, 2, 1), date(2026, 3, 1))
    assert R.previous("2027-Q1") == "2026-Q4" and R.previous("2027-01") == "2026-12" and R.last_quarter(date(2027, 2, 3)) == "2026-Q4"


def test_narratives_file_matches_the_hub():
    s = (ROOT / "index.html").read_text(encoding="utf-8")
    hub = re.findall(r'\{id:"(N-[\w-]+)",verdict', s[s.index("const NARRATIVES=["):s.index("\n];", s.index("const NARRATIVES=["))])
    data = [n["id"] for n in json.loads((ROOT / "data/narratives.json").read_text())["items"]]
    assert hub == data


def test_restricted_reports_group_by_institution_and_carry_fingerprints():
    posts = [{"id": "1", "url": "https://x.com/a/status/1", "handle": "a", "views": 5000, "section": "violence", "label": "Threat",
              "summary": "Threatens rivals.", "date": "2026-11-02"}]
    news = [{"id": "n1", "d": "2026-11-03", "type": "registration", "county": None, "title": "IEBC register audit", "src": "Nation", "url": "https://n/1"}]
    ev = [{"seq": 7, "kind": "x", "ref": "1", "url": "https://x.com/a/status/1", "content_sha256": "ab" * 32, "captured_at": "2026-11-02T10:00:00Z", "meta": {}}]
    ref = R.restricted_html("2026-11", "November 2026", "referrals", ev, posts, news, {7: "https://web.archive.org/web/1/x"}, {"items": 1, "broken": []})
    assert "RESTRICTED" in ref and "NCIC and the National Police Service" in ref and "IEBC" in ref and "abababababababab" in ref and "Wayback" in ref
    dos = R.restricted_html("2026-11", "November 2026", "dossier", ev, posts, news, {}, {"items": 1, "broken": []})
    assert "all archived items verified" in dos and ">7<" in dos
