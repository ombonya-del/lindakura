import sys, pathlib
from datetime import datetime, timezone
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import radar_scan as R

NOW = datetime(2026, 11, 29, 9, 0, tzinfo=timezone.utc)
RSS = b"""<?xml version="1.0"?><rss><channel>
<item><title>IEBC flags doctored notice on voter registration - Nation</title><link>https://n.example/a</link>
<pubDate>Sun, 29 Nov 2026 07:00:00 GMT</pubDate><source url="https://nation.africa">Nation</source></item>
<item><title>Teargas as rival aspirants clash in Kisumu - The Star</title><link>https://s.example/b</link>
<pubDate>Sat, 28 Nov 2026 20:00:00 GMT</pubDate><source url="https://the-star.co.ke">The Star</source></item>
<item><title>Old IEBC story - Nation</title><link>https://n.example/c</link>
<pubDate>Mon, 16 Nov 2026 07:00:00 GMT</pubDate><source url="https://nation.africa">Nation</source></item>
<item><title>Football results - Nation</title><link>https://n.example/d</link>
<pubDate>Sun, 29 Nov 2026 07:00:00 GMT</pubDate><source url="https://nation.africa">Nation</source></item>
</channel></rss>"""

def test_parse_filters_and_classifies():
    items = R.parse(RSS, now=NOW)
    titles = [x["title"] for x in items]
    assert titles == ["IEBC flags doctored notice on voter registration", "Teargas as rival aspirants clash in Kisumu"]
    assert items[0]["category"] == "disinfo" and items[0]["source"] == "Nation"
    assert items[1]["category"] == "violence"
    assert len({x["id"] for x in items}) == 2

def test_classify_uses_headline_not_query():
    assert R.classify("IEBC names new chief executive") == "iebc"
    assert R.classify("Maisha Namba rollout slows in Mandera") == "id"
    # No specific area: general race news, not counted in any index
    assert R.classify("Francis Atwoli drums up support for Ruto's re-election bid") == "politics"
    assert R.classify("Babu Owino unveils Mwananchi Party officials as 2027 politics take shape") == "politics"
    assert R.classify('UDA MP dares Gachagua to prove IEBC rigging claims') == "disinfo"
    assert R.classify("Kioni quits Jubilee after 11 years to launch new party") == "nominations"
    assert R.classify("Gladys Wanga among women aspirants eyeing governor seats") == "gender"

def test_off_topic_headlines_are_dropped():
    for t in ["Ruto leads Kenyans in celebrating Njoki Ndung'u's election to ICC",
              "UGM Party & Green Belt Movement oppose proposed allocation of Malava Forest land",
              "Dancing crowds, thugs now define Nigeria's politics",
              "Governors seek 557 billion shillings in 2027/28 budget cycle",
              "Miss & Mrs. India Inc. Opens Miss Category with Miss Grand India 2027",
              "The UNESCO-Equatorial Guinea Fellowship Programme 2027 for Young Women Scientists in Africa.",
              "JAMB 2027 UTME: Key timetable dates and 6 vital steps before registration starts",
              "Activate Campaign takes Gender-Based Violence Fight Beyond Nairobi",
              "IIT Kharagpur Revises MBA Admission Rules For 2027, Cuts Weightage For Work Experience"]:
        assert not R.relevant(t), t
    assert R.relevant("ODM reveals number of MPs, governors it wants to win in 2027")
    assert R.relevant("Kenya: Editors Raise Concerns Ahead of 2027 Elections")
    assert R.classify("Musician Bahati Joins DCP as he eyes Mathare Parliamentary seat") == "nominations"
    assert R.relevant("Musician Bahati announces party to contest Mathare MP seat")


def _rows(*pairs):
    return [{"id": str(i), "published_at": t + ":00+00:00", "title": x} for i, (t, x) in enumerate(pairs)]

def test_dedupe_keeps_earliest_report_of_each_story():
    rows = _rows(
        ("2026-11-30T15:04", "Religious leaders call for transparency during engagement with IEBC"),
        ("2026-11-30T15:05", "Church leaders call for transparency during engagement with IEBC"),
        ("2026-11-29T15:20", "Maraga Pushes E-Voting for Diaspora Ahead of 2027"),
        ("2026-11-29T16:43", "Maraga pushes for electronic voting by diaspora Kenyans in 2027"),
        ("2026-11-30T14:39", "Gachagua alleges threats, intimidation over IEBC election kit procurement | Chagua | Know | Choose | Vote"),
        ("2026-11-30T18:09", "Gachagua alleges threats, intimidation over IEBC election kit procurement"),
        # different stories about the same people stay apart
        ("2026-11-30T18:18", "Gachagua accuses IEBC chief of rigging Kenya's 2027 vote"),
        ("2026-11-29T08:26", "Gachagua, IEBC chief clash over 2027 presidential poll eligibility"),
        ("2026-12-01T09:43", "Gachagua Accuses IEBC Bosses of Coercing Staff to Award KSh 14 Billion Election Kit Tender"),
        ("2026-12-01T16:39", "Court petition challenges Ethekon's IEBC staff transfers before 2027 polls"),
        ("2026-11-28T10:00", "Kalonzo urges opposition unity in Machakos"),
        ("2026-11-28T11:00", "Wetang'ula warns Western Kenya against gambling with the 2027 election"),
    )
    kept, dups = R.dedupe(rows)
    assert sorted(d["id"] for d in dups) == ["1", "3", "5"]
    assert len(kept) == 9

def test_dedupe_only_within_window():
    rows = _rows(("2026-11-20T10:00", "Church leaders call for transparency during engagement with IEBC"),
                 ("2026-11-28T10:00", "Church leaders call for transparency during engagement with IEBC"))
    assert len(R.dedupe(rows)[0]) == 2

def test_clean_title_drops_site_tagline():
    assert R.clean_title("Murkomen to Gachagua: I will not be scared | Chagua | Know | Choose | Vote") == "Murkomen to Gachagua: I will not be scared"
    assert R.clean_title("Dr Hesbon Owilla | Kenya's Politics Needs More Than a Change of Guard").startswith("Dr Hesbon")
