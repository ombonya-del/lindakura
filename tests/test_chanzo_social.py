"""Chanzo? social media: post texts, clip videos and the release pack."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import chanzo_social  # noqa: E402
import chanzo_video  # noqa: E402

CLAIM = "Young people don't care about voting: they protest online and in the streets, but won't register."
EVIDENCE = ("In TIFA's June 2026 survey, half of unregistered 18 to 24-year-olds said their main reason was having no ID "
            "or other documents; fewer than one in five said they had no interest. " * 4)


@pytest.mark.parametrize("lang", ["en", "sw", "sheng"])
def test_post_texts_fit_and_disclose_ai(lang):
    p = chanzo_video.post_texts(CLAIM, "MISLEADING", EVIDENCE, "https://www.tifaresearch.com/", lang, 1, "Source: TIFA Research")
    assert set(p) == {"youtube", "tiktok", "instagram", "x"}
    assert len(p["youtube"]["title"]) <= 100
    assert len(p["youtube"]["description"]) <= 5000
    assert len(p["tiktok"]["caption"]) <= 2200
    assert len(p["instagram"]["caption"]) <= 2200
    assert len(p["x"]["text"]) <= 280
    for k in ("youtube", "tiktok", "instagram"):
        assert p[k]["settings"], k                      # the AI-label reminder for whoever posts
    for text in (p["youtube"]["description"], p["tiktok"]["caption"], p["instagram"]["caption"], p["x"]["text"]):
        assert "AI" in text                             # every post says the voices are AI
        assert "theluthi.org" in text


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_clip_video_is_vertical_and_small(tmp_path):
    audio = tmp_path / "a.mp3"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=f=200:d=12", str(audio)], check=True)
    out = chanzo_video.render_clip(audio, tmp_path / "v.mp4", CLAIM, "MISLEADING", EVIDENCE, "en", 5.0, "Episode 1 · English", tmp_path)
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", str(out)], capture_output=True, text=True, check=True).stdout.strip()
    assert probe == "1080,1920"
    assert Path(out).stat().st_size <= chanzo_video.MAX_BYTES


class FakeSB:
    def __init__(self, ep):
        self.ep, self.calls = ep, []

    def __call__(self, method, url, headers=None, data=None, timeout=0):
        self.calls.append(url)
        if "/rest/v1/chanzo_episodes" in url:
            return json.dumps([self.ep]).encode()
        if "/storage/v1/object/chanzo-episodes/" in url:
            return b"\x00\x00\x00\x18ftypmp42"
        raise AssertionError(url)


def episode(status="published"):
    post = chanzo_video.post_texts(CLAIM, "MISLEADING", EVIDENCE, None, "en", 1, "")
    return {"id": "e1", "number": 1, "status": status, "kind": "episode", "title_en": "Why are young people not registering?",
            "claims": [{"claim": CLAIM, "verdict": "MISLEADING"}],
            "clips": [{"n": 1, "lang": "sw", "path": "e1/clip-1-sw.mp3", "video": "e1/video-1-sw.mp4", "post": post},
                      {"n": 1, "lang": "en", "path": "e1/clip-1-en.mp3", "video": "e1/video-1-en.mp4", "post": post},
                      {"n": 2, "lang": "en", "path": "e1/clip-2-en.mp3"}]}


def test_pack_published_episode(tmp_path):
    sb = FakeSB(episode())
    pack = chanzo_social.Packer("https://x.supabase.co", "k", fetch=sb).release("e1", tmp_path)
    assert [i["file"] for i in pack["items"]] == ["chanzo-ep1-claim1-en.mp4", "chanzo-ep1-claim1-sw.mp4"]   # no video, not packed
    assert pack["items"][0]["verdict"] == "MISLEADING"
    assert (tmp_path / "chanzo-ep1-claim1-en.mp4").exists()
    saved = json.loads((tmp_path / "social.json").read_text())
    assert saved["accounts"]["x"] == "https://x.com/Chanzo_KE"
    md = (tmp_path / "posts.md").read_text()
    assert "AI label" in md and "chanzo-ep1-claim1-sw.mp4" in md


def test_unpublished_episode_is_never_packed(tmp_path):
    with pytest.raises(SystemExit):
        chanzo_social.Packer("https://x.supabase.co", "k", fetch=FakeSB(episode("voiced"))).release("e1", tmp_path)
    assert not list(tmp_path.iterdir())


def test_workflow_and_migration():
    wf = (ROOT / ".github/workflows/chanzo-social.yml").read_text()
    assert "contents: write" in wf and "chanzo_social.py release" in wf
    assert "SUPABASE_SERVICE_KEY" in wf and "echo $SUPABASE" not in wf
    mig = (ROOT / "supabase/migrations/20261222160000_chanzo_social.sql").read_text()
    assert "'video/mp4'" in mig and "chanzo-social.yml" in mig and "is_editor()" in mig
    assert "new.status = 'published'" in mig


def test_videos_action_and_public_sharing():
    src = (ROOT / "scripts/chanzo_episode.py").read_text()
    assert '"videos")' in src and "videos_only" in src
    mig = (ROOT / "supabase/migrations/20261222190000_chanzo_videos.sql").read_text()
    assert "p_action = 'videos'" in mig and "status in ('voiced', 'published')" in mig
    page = (ROOT / "index.html").read_text()
    for hook in ("data-zvid", "data-zsv", "data-zep", "https://chanzo.theluthi.org"):
        assert hook in page, hook
    assert "<video controls playsinline" in page and "<video controls autoplay" not in page


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_episode_video_is_16_9_and_follows_the_script(tmp_path):
    audio = tmp_path / "ep.mp3"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=f=200:d=20", str(audio)], check=True)
    claims = [{"claim": CLAIM, "verdict": "MISLEADING", "evidence": EVIDENCE}]
    marks = [(0, "intro", None), (4, "claim", 0), (9, "verdict", 0), (15, "outro", None)]
    out = chanzo_video.render_episode(audio, tmp_path / "ep.mp4", "Why are young people not registering?", "EPISODE 1",
                                      "en", "Episode 1 · English", marks, claims, tmp_path)
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", str(out)], capture_output=True, text=True, check=True).stdout.strip()
    assert probe == "1280,720"
    assert Path(out).stat().st_size <= chanzo_video.MAX_EPISODE_BYTES
    assert len(list(tmp_path.glob("ep-en-*.png"))) == 4


def test_listen_or_watch_in_both_apps():
    app = (ROOT / "chanzo/app.js").read_text()
    assert "data-watch" in app and "/object/sign/chanzo-episodes/" in app and "autoplay" not in app
    page = (ROOT / "index.html").read_text()
    assert "data-zwatch" in page and "video_en,video_sw" in page
    sql = (ROOT / "supabase/migrations/20261222230000_chanzo_episode_video.sql").read_text()
    assert "video_en, video_sw" in sql and "status = 'published'" in sql


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_episode_video_has_a_card_per_line(tmp_path):
    import chanzo_episode as CE
    import chanzo_scenes as S
    st = object.__new__(CE.Studio)
    mk = lambda name, d: (subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"sine=f=220:d={d}",
                                          str(tmp_path / name)], check=True), tmp_path / name)[1]
    music, a, buzz, b, close = mk("m.mp3", 3), mk("a.mp3", 8), mk("z.mp3", 1), mk("b.mp3", 6), mk("c.mp3", 3)
    st.file_lines = {a: [("CHANZO", "Is it true that IDs are delayed in Wajir and Garissa?"),
                         ("FACTCHEKA", "Only about fifty-five in every hundred young Kenyans are registered.")],
                     b: [("FACTCHEKA", "Register at the IEBC office before the deadline.")]}
    st.file_section = {a: ("CLAIM 1", 1), b: ("WHAT YOU CAN DO", 2)}
    whole = [music, a, buzz, b, close]
    secs = {f: CE.Studio.seconds(f) for f in whole}
    starts, at = [], 0.0
    for f in whole:
        starts.append(at)
        at += secs[f] + 0.35
    tl = st.scene_timeline(whole, starts, secs, [(2, "verdict", 0)])
    kinds = [k for _, k, _ in tl]
    assert kinds == ["intro", "line", "line", "verdict", "vline", "line", "outro"]  # the title over the opening music
    assert S.visual(tl[1][2][1])[0] == "map" and S.visual(tl[2][2][1]) == ("number", ("55%", "young Kenyans are registered"))
    audio = tmp_path / "ep.mp3"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"sine=f=200:d={at:.1f}", str(audio)], check=True)
    scenes = S.build(tl, "Title", "EPISODE 1", "en", "Episode 1 · English",
                     [{"claim": "c", "verdict": "FALSE", "evidence": "e"}], tmp_path)
    out = chanzo_video.render_scenes(audio, tmp_path / "ep.mp4", scenes, tmp_path)
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", str(out)], capture_output=True, text=True, check=True).stdout.strip()
    assert probe == "1280,720" and len(scenes) >= 6
    assert [t for t, _ in scenes] == sorted(t for t, _ in scenes)          # facts come up in order, never backwards


def test_paper_style_is_the_default():
    import chanzo_scenes as S
    assert S.THEME is S.THEMES["paper"] and S.palette(0)[0] == "#FFFFFF" and S.wave_colour() != "0xF4EFE6"


def test_verdict_card_stays_long_enough_to_read():
    import chanzo_episode as CE
    st = object.__new__(CE.Studio)
    tl = [(0.0, "intro", None), (10.0, "line", ("CHANZO", "a", "CLAIM 1", 1)), (20.0, "verdict", 0),
          (21.0, "line", ("FACTCHEKA", "That is misleading.", "CLAIM 1", 1)),
          (24.0, "line", ("FACTCHEKA", "The survey found...", "CLAIM 1", 1)),
          (30.0, "line", ("FACTCHEKA", "So check the source.", "CLAIM 1", 1)), (40.0, "outro", None)]
    out = st.hold_verdicts(tl)
    assert [(t, k) for t, k, _ in out] == [(0.0, "intro"), (10.0, "line"), (20.0, "verdict"), (21.0, "vline"), (24.0, "vline"),
                                           (27.0, "line"), (30.0, "line"), (40.0, "outro")]
    assert out[5][2][1] == "The survey found..." and out[5][2][4] == 24.0   # the line being spoken when the hold ends
    seg = st.hold_verdicts([(5.0, "verdict", 0), (6.0, "line", ("F", "x", "C", 1)), (8.0, "section", ("NEXT", 2))])
    assert [k for _, k, _ in seg] == ["verdict", "vline", "section"]  # a new segment still comes in on time


def test_dates_numbers_and_hurdles_get_their_own_pictures():
    import chanzo_scenes as S
    v = S.visuals("From Monday, the eleventh of January, to the ninth of February twenty twenty-seven, IEBC teams move ward to ward.")
    assert v[0] == ("date", {"from": (11, 1), "to": (9, 2), "year": 2027, "weekday": "Monday"})
    sw = S.visuals("Kuanzia Jumatatu, tarehe kumi na moja Januari, hadi tarehe tisa Februari elfu mbili ishirini na saba, timu za IEBC")
    assert sw[0][0] == "date" and sw[0][1]["to"] == (9, 2) and sw[0][1]["year"] == 2027
    assert not any(k == "number" for k, _ in sw)                                  # the year is not a count
    assert S.big_count("In November, five hundred and fifty-seven thousand, nine hundred and thirty IDs were waiting")[0] == "557,930"
    assert S.big_count("vitambulisho laki tano hamsini na saba elfu, mia tisa thelathini vilikuwa vinasubiri")[0] == "557,930"
    assert S.big_count("Nearly four hundred thousand of them had waited")[0] == "~400,000"
    assert S.visuals("about forty-two in every hundred adults")[0] == ("number", ("42%", "adults"))
    assert S.visuals("young people talk about distance, fares, offices that close before work ends")[0] == ("challenges", ["distance", "fare", "clock"])
    assert S.visuals("under the Access to Information Act")[0] == ("icon", "ati")
    assert ("icon", "ballot") not in S.visuals("IEBC registration teams move from ward to ward")   # registering is not voting
    assert ("icon", "youth") in S.visuals("why are young people not registering?")


def test_no_picture_comes_back_too_soon(tmp_path):
    import chanzo_scenes as S
    tl = [(0.0, "intro", None)] + [(float(i + 1), "line", ("CHANZO", "Register with IEBC before the deadline.", "INTRO", 0)) for i in range(8)]
    picks = []
    orig = S.scene_line
    S.scene_line = lambda p, sp, t, sec, pal, lang, label, step=0, vis=None, **k: picks.append(vis) if p.stem.endswith("-00") else None
    try:
        S.build(tl, "T", "EPISODE 1", "en", "Episode 1 · English", [], tmp_path)
    finally:
        S.scene_line = orig
    icons = [v[1] for v in picks if v and v[0] == "icon"]
    assert all(icons.count(k) <= 3 for k in set(icons)) and all(a != b for a, b in zip(picks, picks[1:]))


def test_long_lines_show_only_the_words_that_matter_with_icons():
    import chanzo_scenes as S
    h = lambda t: [(label, ic) for label, _, _, ic in S.highlights(t)]
    # what happened, not who reported it (31 Dec 2026): no outlets, pollsters or statistics offices on screen
    assert h("A Facebook post says a girl was shot, several people were hurt and four vehicles were damaged in a "
             "political confrontation in Bumula Constituency, Bungoma County.") == \
        [("Facebook", "phone"), ("Girl", "person"), ("Shot", "target"), ("Hurt", "medical"), ("4 vehicles", "car"),
         ("Confrontation", "alert"), ("Bumula", "pin"), ("Bungoma", "county")]
    assert h("According to reports from The Star, Nation, and others, the Public Procurement Administrative Review Board "
             "dismissed challenges by two losing bidders, Laxton and Smartmatic.") == \
        [("Public Procurement Administrative Review Board", "gavel"), ("Laxton", "company"), ("Smartmatic", "company")]
    assert h("Nairobi Law Monthly reports that IEBC has been cleared to go ahead with a Sh14 billion election technology "
             "deal with a South Korean company.") == \
        [("IEBC", "ballot"), ("Cleared", "check"), ("Sh14B", "money"), ("Technology", "chip"), ("Deal", "contract"),
         ("South Korea", "globe")]
    assert h("Msichana alipigwa risasi na magari manne yaliharibiwa katika Eneo Bunge la Bumula.") == \
        [("Msichana", "person"), ("Alipigwa risasi", "target"), ("Magari 4", "car"), ("Bumula", "pin")]
    assert h("In TIFA's June survey, fifty-seven percent of eighteen to twenty-four-year-olds said they were registered.") == \
        [("June", "calendar"), ("57%", "chart"), ("18–24", "youth")]
    assert h("Between 2022 and 2024, applications more than doubled in Wajir.") == [("2022–2024", "calendar"), ("Wajir", "county")]
    assert h("The nation is watching") == []
    # who makes the claim is shown in the claim itself ("who says so?"); outlets confirming it later are not
    c = "Dawan Africa reports that Kenya's procurement review board has cleared the way for Miru Systems."
    assert [x[0] for x in S.highlights(c, claim=True)][:2] == ["Dawan Africa", "Procurement review board"]
    assert "Dawan Africa" not in [x[0] for x in S.highlights(c)]
    assert [x[0] for x in S.highlights("In DR Congo's December 2023 election, problems hit 45% of stations, and the Carter "
                                       "Center noted issues at 24 of 109 stations.")] == \
        ["DR Congo", "December 2023", "45%", "Carter Center", "24 of 109"]
    got = [x[0] for x in S.highlights("The Kenya News Agency confirms 311 of over 90,000 machines were replaced on 28 December 2026.")]
    assert got[:3] == ["KNA", "311 of 90,000", "Machines"] and "28 December 2026" in got


def test_a_fact_shows_once_per_segment(tmp_path):
    import chanzo_scenes as S
    seen = set()
    assert [x[0] for x in S.fresh(S.highlights("IEBC has been cleared to sign the tender."), seen)] == ["IEBC", "Cleared", "Tender"]
    assert [x[0] for x in S.fresh(S.highlights("IEBC says the tender is for 60,000 devices."), seen)] == ["60,000", "Devices"]


def test_each_fact_comes_up_when_it_is_said(tmp_path):
    import chanzo_scenes as S
    text = "Observers in the DRC said so, and much later the Philippines and Ghana followed with their own reports on it."
    tl = [(0.0, "intro", None), (2.0, "line", ("FACTCHEKA", text, "CLAIM 1", 1)), (12.0, "outro", None)]
    scenes = S.build(tl, "T", "EPISODE 2", "en", "Episode 2 · English", [], tmp_path)
    times = [t for t, _ in scenes]
    pos = text.index("DRC") / len(text) * 10 + 2.0                  # where "DRC" falls in the line's ten seconds
    assert times[0] == 0.0 and times[1] == 2.0 and abs(times[2] - (pos - S.LEAD)) < 0.01
    assert len(scenes) == 2 + 3 * 2 + 1                             # each of three facts pops in, then settles


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_clip_verdict_card_shows_facts_as_they_are_said(tmp_path):
    audio = tmp_path / "c.mp3"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=f=220:d=20", str(audio)], check=True)
    facts = [(8.0, "TIFA", "chart"), (9.5, "57%", "chart"), (12.0, "Mathare", "pin")]
    out = chanzo_video.render_clip(audio, tmp_path / "v.mp4", CLAIM, "MISLEADING", EVIDENCE, "en", 5.0, "Episode 1 · English",
                                   tmp_path, facts=facts)
    assert out.stat().st_size <= chanzo_video.MAX_BYTES
    frames = (tmp_path / "clip-frames.txt").read_text()
    assert frames.count("card-verdict-") == 1 + 3 * 2 and "card-end.png" in frames   # each fact pops in, then settles


def test_editors_logos_replace_icons_however_the_body_is_named():
    import chanzo_scenes as S
    logo = lambda t: [(label, S.logo_for(label, ic) is not None) for label, _, _, ic in S.highlights(t)]
    assert logo("Kenya's procurement review board has cleared the way") == [("Procurement review board", True), ("Cleared", False)]
    assert logo("Bodi ya Mapitio ya Ununuzi wa Umma ilitupilia mbali malalamiko") == [("Bodi ya Mapitio ya Ununuzi wa Umma", True)]
    assert logo("the Public Procurement Administrative Review Board (PPARB) dismissed it") == \
        [("Public Procurement Administrative Review Board", True)]                    # the acronym does not repeat the logo
    assert logo("a High Court review request") == [("High Court", True)]
    assert logo("ombi katika Mahakama Kuu") == [("Mahakama Kuu", True)]
    assert logo("No court has ruled against Miru") == [("No court", False), ("Miru", True)]   # courts abroad keep the gavel
    assert S.logo_for("IEBC", "ballot") is not None and S.logo_for("Technology", "chip") is not None
    assert S.logo_for("Supreme Court", "gavel") is S.logo_image("supreme-court.png")            # each court its own emblem
    assert S.logo_for("Mahakama ya Juu", "gavel") is S.logo_image("supreme-court.png")
    assert S.logo_for("High Court", "gavel") is S.logo_image("high-court.png")


def test_countries_show_their_flag_and_new_logo_files_match_by_name():
    import chanzo_scenes as S
    assert all(S.flag_for(c) is not None for c in ("DR Congo", "Iraq", "Philippines", "South Korea", "Korea Kusini"))
    assert S.flag_for("Bungoma") is None
    assert S.LOGO_ALIASES["polisi"] == "police" and S.LOGO_ALIASES["kenya news agency"] == "kna"
    assert [x[0] for x in S.highlights("The State Department says IDs take ten days at Huduma Centres.")][::2] == \
        ["State Department for Immigration", "Huduma Centres"]


def test_new_logos_parties_and_bodies():
    import chanzo_scenes as S
    S.logo_files.cache_clear()
    logo = lambda t, **k: [(label, S.logo_for(label, ic) is not None) for label, _, _, ic in S.highlights(t, **k)]
    assert logo("The UDA and ODM disputed it; Wiper, Jubilee, DCP and Linda Mwananchi stayed quiet.") == \
        [("UDA", True), ("ODM", True), ("Wiper", True), ("Jubilee", True), ("DCP", True), ("Linda Mwananchi", True)]
    assert logo("Under the ATI Act, the State Department for Immigration must reply.") == \
        [("ATI Act", True), ("State Department for Immigration", True)]
    assert logo("Dawan Africa reports that 254 News said so.", claim=True) == [("Dawan Africa", True), ("254 News", True)]
    assert "Huduma" not in [x[0] for x in S.highlights("Huduma ya Infotrak ya kuhakiki kura ilionyesha kuwa ni bandia.")]
