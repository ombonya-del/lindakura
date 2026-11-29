import sys, pathlib
from datetime import date
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import news_history as N

RSS = b"""<?xml version="1.0"?><rss><channel>
<item><title>Goons disrupt UDA rally in Eldoret, two injured - Nation</title><link>https://n.example/a</link>
<pubDate>Tue, 12 Jul 2022 07:00:00 GMT</pubDate><source url="https://nation.africa">Nation</source></item>
<item><title>IEBC flags fake results form circulating online - The Star</title><link>https://s.example/b</link>
<pubDate>Wed, 10 Aug 2022 20:00:00 GMT</pubDate><source url="https://the-star.co.ke">The Star</source></item>
<item><title>Voters bribed with cash in Taita Taveta by-election - Citizen</title><link>https://c.example/c</link>
<pubDate>Thu, 18 Jul 2022 20:00:00 GMT</pubDate><source url="https://citizen.digital">Citizen</source></item>
<item><title>Football: Gor Mahia win again - Nation</title><link>https://n.example/d</link>
<pubDate>Tue, 12 Jul 2022 07:00:00 GMT</pubDate><source url="https://nation.africa">Nation</source></item>
<item><title>Election violence flares in Nigeria rally - BBC</title><link>https://b.example/e</link>
<pubDate>Tue, 12 Jul 2022 07:00:00 GMT</pubDate><source url="https://bbc.com">BBC</source></item>
<item><title>Old IEBC story - Nation</title><link>https://n.example/f</link>
<pubDate>Mon, 16 May 2022 07:00:00 GMT</pubDate><source url="https://nation.africa">Nation</source></item>
</channel></rss>"""


def test_parse_types_counties_and_filters():
    got = {x["title"]: x for x in N.parse(RSS, "intimidation", date(2022, 7, 1), date(2022, 9, 1))}
    assert set(got) == {"Goons disrupt UDA rally in Eldoret, two injured", "IEBC flags fake results form circulating online",
                        "Voters bribed with cash in Taita Taveta by-election"}
    g = got["Goons disrupt UDA rally in Eldoret, two injured"]
    assert g["type"] == "intimidation" and g["county"] == "Uasin Gishu" and g["d"] == "2022-07-12" and g["src"] == "Nation"
    assert got["IEBC flags fake results form circulating online"]["type"] == "disinfo"
    b = got["Voters bribed with cash in Taita Taveta by-election"]
    assert b["type"] == "bribery" and b["county"] == "Taita-Taveta"


def test_county_names_and_places():
    assert N.county_of("Chaos in Murang'a as rivals clash") == "Murang'a"
    assert N.county_of("Tension in Elgeyo Marakwet") == "Elgeyo-Marakwet"
    assert N.county_of("Kibra MP attacked") == "Nairobi"
    assert N.county_of("IEBC opens registration nationwide") is None


def test_months_cover_range():
    ms = list(N.months(date(2022, 11, 1), date(2023, 2, 5)))
    assert ms[0] == (date(2022, 11, 1), date(2022, 12, 1)) and ms[-1] == (date(2023, 2, 1), date(2023, 3, 1)) and len(ms) == 4
