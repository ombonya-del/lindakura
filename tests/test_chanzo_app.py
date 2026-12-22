"""Chanzo? public app (chanzo.theluthi.org): routing, public data only, offline shell, privacy."""
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "chanzo"


def test_app_files_and_csp():
    html = (APP / "index.html").read_text()
    assert "script-src 'self'" in html and "unsafe-inline" not in html
    assert 'src="/chanzo/app.js"' in html and 'href="/chanzo/app.webmanifest"' in html
    js = (APP / "app.js").read_text()
    assert 'style="' not in js                      # the CSP blocks inline styles
    assert "chanzo_public_episodes" in js and "chanzo_episodes?" not in js
    assert "service_role" not in js and "autoplay" not in js
    for h in ("@ChanzoKE", "@chanzoke", "@Chanzo_KE"):
        assert h in js
    man = json.loads((APP / "app.webmanifest").read_text())
    assert man["start_url"] == "/" and man["short_name"] == "Chanzo?"


def test_privacy_page_names_controller():
    p = (APP / "privacy.html").read_text()
    assert "Community Media Trust" in p and "P.O. Box 9190" in p and "Data Protection Act 2019" in p
    assert "/privacy" in (APP / "app.js").read_text()


def test_public_views_carry_public_columns_only():
    sql = (ROOT / "supabase/migrations/20261222200000_chanzo_public.sql").read_text()
    view = sql.split("create or replace view public.chanzo_public_episodes")[1].split(";")[0]
    for private in ("script_en", "script_sw", "approved_by", "error", "voice_setup"):
        assert private not in view, private
    assert "status = 'published'" in view
    assert "grant select on public.chanzo_public_episodes, public.chanzo_public_desk to anon" in sql
    assert "to anon" in sql and "e.status = 'published'" in sql


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_middleware_routes_chanzo_host():
    src = (ROOT / "middleware.js").read_text()
    src = src.replace("import { next, rewrite } from '@vercel/functions';",
                      "const next = () => ({ next: true }); const rewrite = u => ({ rewrite: u.pathname });")
    d = Path(tempfile.mkdtemp())
    (d / "mw.mjs").write_text(src)
    (d / "run.mjs").write_text("""
import mw from './mw.mjs';
const out = {};
for (const p of ['/', '/1', '/12/', '/privacy', '/chanzo/app.js', '/chanzo-sw.js', '/icons/icon-192.png', '/config.json',
                 '/index.html', '/admin/app.js', '/data/baseline.json', '/1/2']) {
  const r = await mw(new Request('https://chanzo.theluthi.org' + p));
  out[p] = r.next ? 'next' : r.rewrite ? 'rewrite ' + r.rewrite : r.status + ' ' + r.headers.get('location');
}
console.log(JSON.stringify(out));
""")
    res = json.loads(subprocess.run(["node", str(d / "run.mjs")], capture_output=True, text=True, check=True).stdout)
    assert res["/"] == res["/1"] == res["/12/"] == "rewrite /chanzo/index.html"
    assert res["/privacy"] == "rewrite /chanzo/privacy.html"
    for f in ("/chanzo/app.js", "/chanzo-sw.js", "/icons/icon-192.png", "/config.json"):
        assert res[f] == "next", f
    for gated in ("/index.html", "/admin/app.js", "/data/baseline.json", "/1/2"):   # nothing else of the·lu·thi on this host
        assert res[gated].startswith("302 https://chanzo.theluthi.org/"), gated


def test_service_worker_skips_supabase_and_privacy():
    sw = (ROOT / "chanzo-sw.js").read_text()
    assert "u.origin !== location.origin" in sw and '"/privacy"' in sw
    assert re.search(r'const V = "chanzo-v\d+"', sw)


def test_public_media_rule_uses_the_view():
    sql = (ROOT / "supabase/migrations/20261222210000_chanzo_public_media_fix.sql").read_text()
    assert "to anon" in sql and "public.chanzo_public_episodes" in sql


def test_chanzo_and_kuramaisha_point_to_each_other():
    html = (APP / "index.html").read_text()
    js = (APP / "app.js").read_text()
    assert "kuramaisha.theluthi.org/?from=chanzo#kuramaisha/chanzo/ask" in html and "ASK_URL" in js and "askCard()" in js
    page = (ROOT / "index.html").read_text()
    assert 'cn==="ask"' in page and 'id="z-ask"' in page and "Open the Chanzo? app" in page


def test_back_and_forth_between_the_apps():
    js = (APP / "app.js").read_text()
    assert "from=chanzo" in js and "km_go" in js
    html = (APP / "index.html").read_text()
    assert '<nav class="apps"' in html and 'aria-current="page">Chanzo?</a>' in html and 'target="_blank"' not in html.split('<nav class="apps"')[1].split("</nav>")[0]
    page = (ROOT / "index.html").read_text()
    assert "CHZ_APP_KM" in page and "KM_FROM_CHANZO" in page and "z_back_chz" in page and "z_onair_fri" in page
    assert "'/kuramaisha/icons/'" in (ROOT / "middleware.js").read_text()


def test_whole_episode_shares_as_a_video_file():
    js = (APP / "app.js").read_text()
    assert "data-shareepv" in js and 'type: "video/mp4"' in js and "shareEpVideo" in js
    page = (ROOT / "index.html").read_text()
    assert "data-zepv" in page and "chzShareEpVideo" in page
