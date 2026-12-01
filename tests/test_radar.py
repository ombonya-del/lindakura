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
              "Activate Campaign takes Gender-Based Violence Fight Beyond Nairobi"]:
        assert not R.relevant(t), t
    assert R.relevant("ODM reveals number of MPs, governors it wants to win in 2027")
    assert R.relevant("Kenya: Editors Raise Concerns Ahead of 2027 Elections")
    assert R.classify("Musician Bahati Joins DCP as he eyes Mathare Parliamentary seat") == "nominations"
    assert R.relevant("Musician Bahati announces party to contest Mathare MP seat")
