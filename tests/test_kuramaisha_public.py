"""Public KuraMaisha (kuramaisha.theluthi.org): routing, the invite gate, and claims without an account."""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def run_mw(script):
    src = (ROOT / "middleware.js").read_text().replace(
        "import { next, rewrite } from '@vercel/functions';",
        "const next = () => ({ next: true }); const rewrite = u => ({ rewrite: u.pathname });")
    d = Path(tempfile.mkdtemp())
    (d / "mw.mjs").write_text(src)
    (d / "run.mjs").write_text(script)
    return json.loads(subprocess.run(["node", str(d / "run.mjs")], capture_output=True, text=True, check=True).stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_kuramaisha_host_serves_the_app_only():
    res = run_mw("""
import mw from './mw.mjs';
const out = {};
for (const p of ['/', '/index.html', '/config.json', '/kuramaisha/app.webmanifest', '/data/narratives.json', '/icons/icon-192.png',
                 '/admin/', '/admin/app.js', '/chanzo/index.html', '/reports/x.pdf', '/middleware.js']) {
  const r = await mw(new Request('https://kuramaisha.theluthi.org' + p));
  out[p] = r.next ? 'next' : r.status + ' ' + r.headers.get('location');
}
console.log(JSON.stringify(out));
""")
    for p in ("/", "/index.html", "/config.json", "/kuramaisha/app.webmanifest", "/data/narratives.json", "/icons/icon-192.png"):
        assert res[p] == "next", p
    for p in ("/admin/", "/admin/app.js", "/chanzo/index.html", "/reports/x.pdf", "/middleware.js"):
        assert res[p] == "302 https://kuramaisha.theluthi.org/", p


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_anonymous_sessions_do_not_pass_the_invite_gate():
    res = run_mw("""
import { hasSession } from './mw.mjs';
const req = new Request('https://theluthi.org/', { headers: { cookie: 'tl_at=abc' } });
const fake = body => async () => new Response(JSON.stringify(body), { status: 200 });
console.log(JSON.stringify({
  invited: await hasSession(req, fake({ id: 'u', email: 'a@b.org', is_anonymous: false })),
  anonymous: await hasSession(req, fake({ id: 'u', is_anonymous: true })),
}));
""")
    assert res == {"invited": True, "anonymous": False}


def test_public_claims_go_through_turnstile_and_limits():
    fn = (ROOT / "supabase/functions/chanzo-submit/index.ts").read_text()
    assert "siteverify" in fn and "TURNSTILE_SECRET" in fn
    assert 'if (!TURNSTILE_SECRET) return json({ error: "closed" }, 503)' in fn      # fails closed
    assert "ip_hash" in fn and "console.log(text" not in fn
    assert 'j.action === ACTION' in fn and 'HOSTS = ["kuramaisha.theluthi.org"]' in fn and "localhost" not in fn.split("HOSTS =")[1].split("\n")[0].replace("never localhost", "")
    assert "token.length > 2048" in fn and "AbortSignal.timeout" in fn and '"23505"' in fn
    page = (ROOT / "index.html").read_text()
    assert 'action:"chanzo_claim"' in page and "turnstile.reset" in page
    sql = (ROOT / "supabase/migrations/20261222220000_kuramaisha_public.sql").read_text()
    assert ">= 5 then" in sql and ">= 300 then" in sql and ">= 10 then" in sql
    assert "channel = 'signed_in' and ip_hash is null" in sql
    assert "chanzo_forget_ips" in sql


def test_page_has_public_mode():
    page = (ROOT / "index.html").read_text()
    assert 'location.hostname==="kuramaisha.theluthi.org"' in page
    assert "/kuramaisha/app.webmanifest" in page and "chanzo-submit" in page
    assert "chanzo_public_episodes" in page and "rp_soon_t" in page
    man = json.loads((ROOT / "kuramaisha/app.webmanifest").read_text())
    assert man["short_name"] == "KuraMaisha" and man["start_url"] == "/"
    assert json.loads((ROOT / "config.json").read_text())["turnstileSiteKey"].startswith("0x4")


def test_public_pages_never_send_people_to_the_gated_site():
    page = (ROOT / "index.html").read_text()
    assert '.km .switch a[data-view="theluthi"],.km .switch a[data-view="watch"]' in page
    app = (ROOT / "chanzo/app.js").read_text()
    import re
    gated = [u for u in re.findall(r'https://theluthi\.org[^"\s`]*', app)]
    assert not gated, gated
    sys_path = str(ROOT / "scripts")
    import sys
    sys.path.insert(0, sys_path)
    import chanzo_video
    y = chanzo_video.episode_youtube({"number": 1, "title_en": "T", "claims": []}, "en")
    assert "https://theluthi.org" not in y["description"] and "Altered or synthetic content: Yes" in y["settings"]


def test_public_claims_are_transcribed_at_once():
    fn = (ROOT / "supabase/functions/chanzo-submit/index.ts").read_text()
    assert "functions/v1/chanzo-transcribe" in fn and "EdgeRuntime.waitUntil" in fn
    tr = (ROOT / "supabase/functions/chanzo-transcribe/index.ts").read_text()
    assert "jwt === SERVICE" in tr and "c.user_id === null" in tr
