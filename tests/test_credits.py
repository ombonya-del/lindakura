"""Every source the site cites must be credited in data/credits.json (shown on the Credits and sources page)."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CREDITS = json.loads((ROOT / "data" / "credits.json").read_text())
# Hand-written content only; generated feeds (radar, news history, X watch) cite whatever the news carries and are
# credited through the newsroom and fact-checker entries.
SCANNED = ["index.html", "data/baseline.json", "data/narratives.json", "data/chanzo/desk_sources.json"] + \
    [str(p.relative_to(ROOT)) for p in sorted((ROOT / "supabase" / "seed").glob("*.sql"))]
NOT_SOURCES = {"theluthi.org", "admin.theluthi.org", "fonts.googleapis.com", "fonts.gstatic.com", "w3.org",
               "sb.test", "supabase.co", "challenges.cloudflare.com", "github.com", "youtube.com", "podcasts.apple.com", "x.com", "twitter.com"}


def credited_domains():
    return {d for g in CREDITS["groups"] for i in g["items"] for d in i["domains"]}


def cited_domains():
    out = {}
    for f in SCANNED:
        for d in re.findall(r"https?://(?:www\.)?([a-z0-9.-]+\.[a-z]{2,})", (ROOT / f).read_text(encoding="utf-8")):
            out.setdefault(d, f)
    return out


def covered(d, have):
    return d in NOT_SOURCES or any(d == h or d.endswith("." + h) for h in have) or d.endswith(".theluthi.org")


def test_every_cited_domain_is_credited():
    have = credited_domains()
    missing = {d: f for d, f in cited_domains().items() if not covered(d, have)}
    assert not missing, f"credit these sources in data/credits.json: {missing}"


def test_feed_and_desk_sources_are_credited():
    names = " ".join(i["name"].lower() for g in CREDITS["groups"] for i in g["items"])
    desk = json.loads((ROOT / "data" / "chanzo" / "desk_sources.json").read_text())["sources"]
    fc = re.findall(r'"name": "([^"]+)"', (ROOT / "scripts" / "fact_checks.py").read_text())
    want = [s["name"] for s in desk] + fc
    simple = lambda s: re.sub(r"\b(podcasts?|kenya|tv|news)\b", "", s.lower()).strip()
    missing = [n for n in want if simple(n) not in names]
    assert not missing, f"credit these in data/credits.json: {missing}"


def test_credits_are_well_formed():
    assert CREDITS["policy"]["en"] and len(CREDITS["policy"]["en"]) == len(CREDITS["policy"]["sw"])
    for g in CREDITS["groups"]:
        assert g["title"]["en"] and g["title"]["sw"]
        for i in g["items"]:
            assert i["name"] and i["uses"], i
            assert not i["url"] or i["url"].startswith("https://"), i["name"]


def test_episodes_credit_their_sources():
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import chanzo_episode as C
    names = C.source_names([{"evidence_url": "https://africacheck.org/a"}, {"evidence_url": "https://www.iebc.or.ke/b"},
                            {"evidence_url": "https://theluthi.org/c"}], [{"source": "Politikali Konekted"}])
    assert names == ["Africa Check", "IEBC", "Politikali Konekted"]
    s = C.add_credits("## INTRO\nCHANZO: Hi\n## CLAIM 1\nCHANZO: A\n## OUTRO\nCHANZO: Bye", names, "en")
    assert "CHANZO: Today's sources: Africa Check, IEBC and Politikali Konekted." in s
    assert C.add_credits(s, names, "en") == s            # added once
    assert C.add_credits("## OUTRO\nCHANZO: Bye", [], "en") == "## OUTRO\nCHANZO: Bye"
