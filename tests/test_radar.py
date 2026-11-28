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
    items = R.parse(RSS, "registration", now=NOW)
    titles = [x["title"] for x in items]
    assert titles == ["IEBC flags doctored notice on voter registration", "Teargas as rival aspirants clash in Kisumu"]
    assert items[0]["category"] == "disinfo" and items[0]["source"] == "Nation"
    assert items[1]["category"] == "violence"
    assert len({x["id"] for x in items}) == 2

def test_classify_falls_back_to_query_category():
    assert R.classify("IEBC names new chief executive", "iebc") == "iebc"
    assert R.classify("Maisha Namba rollout slows in Mandera", "registration") == "id"
