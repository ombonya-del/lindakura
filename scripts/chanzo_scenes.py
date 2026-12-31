"""Scenes for the Chanzo? episode video (16:9): one card per spoken line, so the screen moves with the conversation.

Each card shows who is speaking. A long line is not printed (31 Dec 2026): what happened in it comes up one thing at a
time, centre stage, as the host says it, a big icon above a big bold word, each replacing the last: people ("Girl"),
events ("Shot", "Hurt", "4 vehicles"), amounts ("Sh14.3B", "60,000"), dates, places ("Bumula"), countries, companies and
bodies written out in full ("Public Procurement Administrative Review Board", "Miru Systems"), courts and who disputes it.
Sources (news outlets, pollsters, statistics offices) never appear, and nothing comes back within a segment. Before the
first of them, the line's picture stands in the middle. A short line (12 words or fewer) is shown whole in bold, its key
words lighting up as they are said. The verdict card shows the verdict and the claim, and the facts FACTCHEKA gives
come up on it the same way, one at a time.
On the right, one visual picked from the line itself:
  - a big number, when the line quotes a figure ("55%", "1.2 million", "asilimia 40");
  - a map of Kenya with the counties or regions it names lit up;
  - a calendar page for a date to remember (two pages for a range, the year under them);
  - the registration hurdles a line names (distance, fares, office hours, not knowing when) side by side;
  - an icon for what the line is about (young people, ID card, register, office, ATI request, distance, fare, ballot box,
    chart, phone, protest, calendar, question). No picture comes back within four cards, and no icon more than three times.
Every segment of the script gets its own colours, so the episode does not sit on one background.
The map is geoBoundaries KEN ADM1 (CC BY 4.0), simplified in assets/maps/kenya_counties.json.
"""
import json
import math
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw

import chanzo_video as V

ROOT = Path(__file__).resolve().parents[1]
W, H = V.LW, V.LH

# One palette per script segment, in turn: background, a lighter band, the accent, text on the accent.
PALETTES = [
    ("#0F2A1E", "#163A2A", "#E8A317", "#1C1B17"),   # ink green, amber
    ("#10283C", "#183A55", "#4FB3D9", "#0B1A26"),   # night blue, sky
    ("#3A1018", "#4E1822", "#F28C8C", "#2A0A10"),   # deep red, coral
    ("#1D2327", "#2A3238", "#7CC6A4", "#10181A"),   # charcoal, mint
    ("#2B1E3A", "#3B2A50", "#C9A2F2", "#1A1226"),   # aubergine, lilac
    ("#3A2A10", "#4E3A18", "#F2C14E", "#241A08"),   # earth, gold
]
# Themes: "dark" is the first version; the light ones keep the colour in the text, icons and maps instead.
THEMES = {
    "dark": {"pals": PALETTES, "text": "#F4EFE6", "sub": "#B9C4BE", "rule": "#FFFFFF40", "quiet": None},
    "paper": {"pals": [("#FFFFFF", "#F3F4F2", "#0F7A4A", "#FFFFFF"), ("#FFFFFF", "#F1F4F7", "#1D5FA8", "#FFFFFF"),
                       ("#FFFFFF", "#F7F2F2", "#B3122E", "#FFFFFF"), ("#FFFFFF", "#F2F4F3", "#0E7C86", "#FFFFFF"),
                       ("#FFFFFF", "#F4F2F7", "#6B3FA0", "#FFFFFF"), ("#FFFFFF", "#F7F4EE", "#B0660B", "#FFFFFF")],
              "text": "#1C1B17", "sub": "#6B6A64", "rule": "#1C1B1720", "quiet": "#DADDD8"},
    "cream": {"pals": [("#F7F2E8", "#EFE7D6", "#0F2A1E", "#F7F2E8"), ("#F7F2E8", "#EFE7D6", "#C8102E", "#F7F2E8"),
                       ("#F7F2E8", "#EFE7D6", "#00663C", "#F7F2E8"), ("#F7F2E8", "#EFE7D6", "#B77A0C", "#F7F2E8"),
                       ("#F7F2E8", "#EFE7D6", "#2E4C6D", "#F7F2E8"), ("#F7F2E8", "#EFE7D6", "#7A2E46", "#F7F2E8")],
              "text": "#22201A", "sub": "#7A7262", "rule": "#22201A22", "quiet": "#DED4C0"},
    "tint": {"pals": [("#EEF6F1", "#E2EFE7", "#0F7A4A", "#FFFFFF"), ("#EEF3F9", "#E1EAF4", "#1D5FA8", "#FFFFFF"),
                      ("#FBEFEF", "#F5E2E2", "#B3122E", "#FFFFFF"), ("#EDF6F6", "#DFEEEF", "#0E7C86", "#FFFFFF"),
                      ("#F3EFF8", "#E8E0F2", "#6B3FA0", "#FFFFFF"), ("#FBF4EA", "#F4E8D6", "#B0660B", "#FFFFFF")],
             "text": "#1C1B17", "sub": "#6B6A64", "rule": "#1C1B1720", "quiet": None},
}
THEME = THEMES["paper"]          # chosen 23 Dec 2026: white backgrounds, the colour in the text and pictures


def use_theme(name):
    global THEME
    THEME = THEMES.get(name, THEMES["paper"])


SPEAKER = {"CHANZO": ("#C8102E", "CHANZO"), "FACTCHEKA": ("#00663C", "FACTCHEKA")}

# ---------- what a line is about ----------
NUM = re.compile(r"(?i)(?:asilimia\s+(\d+(?:[.,]\d+)?)|(\d+(?:[.,]\d+)?)\s?(%|per ?cent|million|milioni|billion|bilioni)|"
                 r"\b(\d+|one|two|three|four|five|moja|mbili|tatu|nne|tano)\s+(?:in|kati ya)\s+(\d+|five|ten|tano|kumi)\b)")
WORDNUM = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "ten": "10", "moja": "1", "mbili": "2", "tatu": "3",
           "nne": "4", "tano": "5", "kumi": "10"}
ICONS = [   # the most specific first; the ballot box only for voting itself
    ("ati", r"(?i)Access to Information|\bATI\b|not public|hadharani|Upatikanaji wa Habari"),
    ("fare", r"(?i)\bfares?\b|\bnauli\b|\bmatatus?\b"),
    ("distance", r"(?i)distance|far away|kilomet|\bkm\b|umbali"),
    ("youth", r"(?i)young (?:people|voters|Kenyans)|youth|Gen ?Z|vijana|eighteen to|first-time|wasee"),
    ("id", r"(?i)\bIDs?\b|kitambulisho|vitambulisho|identity card|huduma"),
    ("register", r"(?i)regist|kujiandikisha|kusajili|usajili|wajisajili|voter's card|kadi ya mpiga kura"),
    ("office", r"(?i)\boffices?\b|ofisi|\bchief|chifu|State Department|Idara ya"),
    ("ballot", r"(?i)\bvot(?:e|es|ing)\b|ballot|polling|kupiga kura|uchaguzi|election day"),
    ("chart", r"(?i)survey|\bdata\b|KNBS|statistic|takwimu|utafiti|figures|idadi"),
    ("phone", r"(?i)WhatsApp|TikTok|\bX\b|social media|online|mtandao|Facebook|Instagram|video|post"),
    ("protest", r"(?i)protest|maandamano|pledge|ahadi|streets|mitaa"),
    ("calendar", r"(?i)deadline|\bdate\b|Friday|Ijumaa|\bweek|wiki|month|mwezi"),
]
REGIONS = {
    r"(?i)mt\.? kenya|mount kenya|mlima kenya": ["Nyeri", "Kirinyaga", "Murang'a", "Kiambu", "Nyandarua", "Laikipia", "Meru", "Tharaka", "Embu"],
    r"(?i)\bwestern\b|magharibi": ["Kakamega", "Bungoma", "Busia", "Vihiga"],
    r"(?i)nyanza": ["Kisumu", "Siaya", "Homa Bay", "Migori", "Kisii", "Nyamira"],
    r"(?i)ukambani": ["Machakos", "Makueni", "Kitui"],
    r"(?i)rift valley|bonde la ufa": ["Nakuru", "Uasin Gishu", "Nandi", "Elgeyo-Marakwet", "Baringo", "Kericho", "Bomet", "West Pokot",
                                      "Trans Nzoia", "Narok", "Kajiado", "Samburu", "Turkana"],
    r"(?i)north(?:ern|[- ]eastern)|kaskazini": ["Garissa", "Wajir", "Mandera", "Marsabit", "Isiolo"],
    r"(?i)\bcoast\b|pwani": ["Mombasa", "Kilifi", "Kwale", "Lamu", "Taita Taveta", "Tana River"],
}
ALIAS = {"Muranga": "Murang'a", "Murang’a": "Murang'a", "Elgeyo Marakwet": "Elgeyo-Marakwet", "Tharaka Nithi": "Tharaka",
         "Tharaka-Nithi": "Tharaka", "Homabay": "Homa Bay", "Taita-Taveta": "Taita Taveta"}


@lru_cache(maxsize=1)
def counties():
    return json.loads((ROOT / "assets" / "maps" / "kenya_counties.json").read_text())["counties"]


def places(text):
    """Counties a line names, directly or through a region."""
    found = []
    for name in list(counties()) + list(ALIAS):
        if re.search(r"(?<![A-Za-z])" + re.escape(name) + r"(?![A-Za-z])", text):
            found.append(ALIAS.get(name, name))
    for pat, names in REGIONS.items():
        if re.search(pat, text):
            found += names
    if re.search(r"(?<![A-Za-z])Kenya(?![A-Za-z])", text) and re.search(r"(?i)mt\.? kenya|mount kenya|mlima kenya", text):
        pass
    return list(dict.fromkeys(found))


UNITS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
         "nineteen": 19}
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
SPELLED = re.compile(r"(?i)\b((?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[- ](?:one|two|three|four|five|six|seven|eight|nine))?|"
                     r"one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen)"
                     r"\s+(?:in|out of)\s+(?:every\s+)?(hundred|100|ten|five)\b")


SPOKEN_N = r"(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[- ](?:one|two|three|four|five|six|seven|eight|nine))?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen"
SPOKEN_BIG = re.compile(r"(?i)\b(" + SPOKEN_N + r")(?:\s+point\s+(one|two|three|four|five|six|seven|eight|nine|zero))?\s+(million|billion)\b")
SPOKEN_PCT = re.compile(r"(?i)\b(" + SPOKEN_N + r")\s+(?:percent|per cent)\b")
# Kiswahili numbers in words: "asilimia hamsini na saba", "milioni ishirini na tano nukta nne", "mmoja kati ya watano"
SW_UNITS = {"moja": 1, "mmoja": 1, "mbili": 2, "wawili": 2, "tatu": 3, "watatu": 3, "nne": 4, "wanne": 4, "tano": 5, "watano": 5,
            "sita": 6, "saba": 7, "nane": 8, "tisa": 9, "miwili": 2, "mitatu": 3, "minne": 4, "mitano": 5, "wanane": 8, "minane": 8}
SW_TENS = {"kumi": 10, "ishirini": 20, "thelathini": 30, "arobaini": 40, "hamsini": 50, "sitini": 60, "sabini": 70, "themanini": 80, "tisini": 90}
SW_N = r"(?:kumi|ishirini|thelathini|arobaini|hamsini|sitini|sabini|themanini|tisini)(?:\s+na\s+(?:moja|mbili|tatu|nne|tano|sita|saba|nane|tisa))?|moja|mbili|tatu|nne|tano|sita|saba|nane|tisa"
SW_PCT = re.compile(r"(?i)\basilimia\s+(" + SW_N + r")\b")
SW_BIG = re.compile(r"(?i)\bmilioni\s+(" + SW_N + r")(?:\s+nukta\s+(moja|mbili|tatu|nne|tano|sita|saba|nane|tisa))?\b")
SW_FRAC = re.compile(r"(?i)\b(mmoja|wawili|watatu|wanne|watano)\s+kati\s+ya\s+(?:kila\s+)?(wawili|watatu|wanne|watano|kumi)\b")


def sw_int(w):
    return sum(SW_TENS.get(x, SW_UNITS.get(x, 0)) for x in w.lower().split() if x != "na")


HALF = re.compile(r"(?i)\b(?:almost |nearly |about |over )?half\b|\bnusu\b")


def context(text, end):
    """A few words after the figure, stopping at the end of the sentence."""
    rest = re.split(r"(?<=[.!?])\s", text[end:].strip(" ,:;"), maxsplit=1)[0]
    return " ".join(rest.split()[:7]).rstrip(",.;:!?")


def words_to_int(w):
    w = w.lower().replace("-", " ").split()
    return sum(TENS.get(x, UNITS.get(x, 0)) for x in w)


def number(text):
    """The figure a line quotes, with a few words of context, or None."""
    big_m = SPOKEN_BIG.search(text)
    if big_m:
        n = str(words_to_int(big_m.group(1))) + (f".{UNITS[big_m.group(2).lower()]}" if big_m.group(2) else "")
        return f"{n} {big_m.group(3).lower()}", context(text, big_m.end())
    for rx, fmt in ((SW_PCT, lambda m: f"{sw_int(m.group(1))}%"),
                    (SW_BIG, lambda m: f"{sw_int(m.group(1))}{'.' + str(SW_UNITS[m.group(2).lower()]) if m.group(2) else ''} milioni"),
                    (SW_FRAC, lambda m: f"{sw_int(m.group(1))} kati ya {SW_UNITS.get(m.group(2).lower(), 10)}")):
        m = rx.search(text)
        if m:
            return fmt(m), context(text, m.end())
    pct = SPOKEN_PCT.search(text)
    if pct:
        return f"{words_to_int(pct.group(1))}%", context(text, pct.end())
    sp = SPELLED.search(text)
    if sp:
        n, base = words_to_int(sp.group(1)), sp.group(2).lower()
        big = f"{n}%" if base in ("hundred", "100") else f"{n} in {WORDNUM.get(base, base)}"
        return big, context(text, sp.end())
    m = NUM.search(text)
    if not m:
        h = HALF.search(text)
        if h:
            return ("Nusu" if h.group(0).lower() == "nusu" else "Half"), context(text, h.end())
        return None
    if m.group(1):
        big = m.group(1) + "%"
    elif m.group(2):
        unit = m.group(3).lower()
        big = m.group(2) + ("%" if unit in ("%", "per cent", "percent") else {"million": "M", "milioni": "M", "billion": "B", "bilioni": "B"}.get(unit, ""))
        if big.endswith("M") or big.endswith("B"):
            big = m.group(2) + (" million" if big.endswith("M") else " billion")
    else:
        big = f"{WORDNUM.get(m.group(4).lower(), m.group(4))} in {WORDNUM.get(m.group(5).lower(), m.group(5))}"
    return big, context(text, m.end())



# ---------- dates ----------
MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
MONTHS_SW = ["Januari", "Februari", "Machi", "Aprili", "Mei", "Juni", "Julai", "Agosti", "Septemba", "Oktoba", "Novemba", "Desemba"]
ABBR = {"en": ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"],
        "sw": ["JAN", "FEB", "MAC", "APR", "MEI", "JUN", "JUL", "AGO", "SEP", "OKT", "NOV", "DES"]}
ORD_UNITS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9,
             "tenth": 10, "eleventh": 11, "twelfth": 12, "thirteenth": 13, "fourteenth": 14, "fifteenth": 15, "sixteenth": 16,
             "seventeenth": 17, "eighteenth": 18, "nineteenth": 19, "twentieth": 20, "thirtieth": 30}
ORD = r"(?:(?:twenty|thirty)[- ])?(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)|tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|eighteenth|nineteenth|twentieth|thirtieth|\d{1,2}(?:st|nd|rd|th)?"
MON_EN = "|".join(MONTHS_EN)
MON_SW = "|".join(MONTHS_SW)
YEAR_EN = r"(?:,?\s+(twenty (?:twenty|nineteen)(?:[- ](?:one|two|three|four|five|six|seven|eight|nine))?|20\d\d))?"
YEAR_SW = r"(?:,?\s+(?:mwaka\s+)?(elfu mbili(?: na)? (?:ishirini)(?: na (?:moja|mbili|tatu|nne|tano|sita|saba|nane|tisa))?|20\d\d))?"
DATE_EN = re.compile(r"(?i)\b(?:(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),?\s+)?(?:the\s+)?(" + ORD + r")\s+of\s+(" + MON_EN + r")" + YEAR_EN)
DATE_SW = re.compile(r"(?i)\b(?:(Jumatatu|Jumanne|Jumatano|Alhamisi|Ijumaa|Jumamosi|Jumapili),?\s+)?tarehe\s+(" + SW_N + r"|\d{1,2})\s+(" + MON_SW + r")" + YEAR_SW)
MONTH_YEAR = re.compile(r"(?i)\b(?:in\s+|mwezi\s+)?(" + MON_EN + "|" + MON_SW + r")\s+(20\d\d)\b")
DAYS_SW = {"jumatatu": "JUMATATU", "jumanne": "JUMANNE", "jumatano": "JUMATANO", "alhamisi": "ALHAMISI", "ijumaa": "IJUMAA",
           "jumamosi": "JUMAMOSI", "jumapili": "JUMAPILI"}


def ord_int(w):
    w = w.lower().replace("-", " ")
    m = re.match(r"(\d+)", w)
    if m:
        return int(m.group(1))
    parts = w.split()
    return sum(TENS.get(p, ORD_UNITS.get(p, 0)) for p in parts)


def year_int(w):
    if not w:
        return None
    w = w.lower()
    if w.isdigit():
        return int(w)
    if w.startswith("elfu"):
        return 2000 + sw_int(w.replace("elfu mbili", "").replace(" na ", " ", 1))
    p = w.replace("-", " ").split()     # "twenty twenty seven"
    return 2000 + sum(TENS.get(x, UNITS.get(x, 0)) for x in p[1:]) if p[0] == "twenty" else None


def dates(text):
    """Dates a line says, in order: [(day, month 1-12, year or None, weekday or None)]."""
    out = []
    for m in DATE_EN.finditer(text):
        out.append((m.start(), ord_int(m.group(2)), MONTHS_EN.index(m.group(3).capitalize()) + 1, year_int(m.group(4)), m.group(1)))
    for m in DATE_SW.finditer(text):
        d = int(m.group(2)) if m.group(2).isdigit() else sw_int(m.group(2))
        out.append((m.start(), d, MONTHS_SW.index(m.group(3).capitalize()) + 1, year_int(m.group(4)), m.group(1)))
    out.sort()
    return [o[1:] for o in out if 1 <= o[1] <= 31]


def date_visual(text):
    """("date", {...}) for a line that names a day, or a range of days; the year carries across a range."""
    ds = dates(text)
    if not ds:
        m = MONTH_YEAR.search(text)
        if m:
            mon = m.group(1).capitalize()
            n = (MONTHS_EN.index(mon) if mon in MONTHS_EN else MONTHS_SW.index(mon)) + 1
            return {"from": (None, n), "to": None, "year": int(m.group(2)), "weekday": None}
        return None
    year = next((d[2] for d in ds if d[2]), None)
    first = ds[0]
    to = ds[1] if len(ds) > 1 and re.search(r"(?i)\b(to|until|hadi|mpaka)\b", text) else None
    return {"from": (first[0], first[1]), "to": (to[0], to[1]) if to else None, "year": year, "weekday": first[3]}


# ---------- big counts said in words ----------
EN_BIG = re.compile(r"(?i)\b((?:(?:" + SPOKEN_N + r"|hundred|thousand|and)[\s,-]+)*(?:" + SPOKEN_N + r")?\s*(?:hundred|thousand)(?:[\s,-]+(?:and\s+)?(?:" + SPOKEN_N + r"|hundred|thousand))*)\b")


def en_count(phrase):
    """'five hundred and fifty-seven thousand, nine hundred and thirty' -> 557930."""
    total, cur = 0, 0
    for w in re.split(r"[\s,-]+", phrase.lower()):
        if w in UNITS:
            cur += UNITS[w]
        elif w in TENS:
            cur += TENS[w]
        elif w == "hundred":
            cur = (cur or 1) * 100
        elif w == "thousand":
            total += (cur or 1) * 1000
            cur = 0
    return total + cur


SW_BIGWORDS = re.compile(r"(?i)\b((?:(?:laki|elfu|mia|na|" + "|".join(list(SW_TENS) + list(SW_UNITS)) + r")[\s,]+)*(?:laki|elfu)(?:[\s,]+(?:laki|elfu|mia|na|" + "|".join(list(SW_TENS) + list(SW_UNITS)) + r"))*)\b")
SW_MULT = {"laki": 100_000, "elfu": 1000, "mia": 100}


def sw_count(phrase):
    """'laki tano hamsini na saba elfu, mia tisa thelathini' -> 557930 (prefix and suffix multipliers)."""
    total, cur, pending, last = 0, 0, None, None
    for w in re.split(r"[\s,]+", phrase.lower()):
        if w == "na" or not w:
            continue
        if w in SW_MULT:
            if pending is None and cur:          # suffix use: "hamsini na saba elfu"
                total += cur * SW_MULT[w]
                cur = 0
            else:
                if pending is not None:
                    total += cur * pending
                    cur = 0
                pending = SW_MULT[w]
            last = "m"
            continue
        v = SW_TENS.get(w, SW_UNITS.get(w))
        if v is None:
            continue
        if pending is not None and last == "u" and w in SW_TENS:   # a ten after a unit starts a new group
            total += cur * pending
            cur, pending = 0, None
        cur += v
        last = "t" if w in SW_TENS else "u"
    return total + cur * (pending or 1)


def big_count(text):
    """A large count said in words (thousands), as digits with commas, plus context."""
    text = re.sub(r"(?i)(?:mwaka\s+)?elfu mbili(?: na)? ishirini(?: na (?:moja|mbili|tatu|nne|tano|sita|saba|nane|tisa))?", "", text)
    for rx, fn in ((EN_BIG, en_count), (SW_BIGWORDS, sw_count)):
        for m in rx.finditer(text):
            n = fn(m.group(1))
            if n >= 1000:
                lead = re.search(r"(?i)(nearly|almost|about|over|more than|fewer than|karibu|zaidi ya)\s*$", text[:m.start()])
                big = f"{n:,}"
                return (("~" if lead else "") + big), context(text, m.end())
    return None


EVERY = re.compile(r"(?i)\b(" + SPOKEN_N + r")\s+in\s+every\s+(" + SPOKEN_N + r"|hundred)\b")
UNIT_N = re.compile(r"(?i)\b(\d+|" + SPOKEN_N + r")\s+(days|siku|km|kilomet(?:re|er)s|shillings|shilingi|years|miaka)\b")


# ---------- the problems people face getting registered ----------
CHALLENGES = [
    ("distance", r"(?i)distance|far away|kilomet|\bkm\b|umbali|mbali"),
    ("fare", r"(?i)\bfares?\b|\bnauli\b|\bmatatus?\b"),
    ("clock", r"(?i)close before|office hours|work ends|saa za kazi|zinafungwa"),
    ("info", r"(?i)not knowing|don't know when|hawajui|kutojua"),
]
CH_LABEL = {"en": {"distance": "Distance", "fare": "Fares", "clock": "Office hours", "info": "Not knowing when"},
            "sw": {"distance": "Umbali", "fare": "Nauli", "clock": "Saa za ofisi", "info": "Kutojua lini"}}


def challenges(text):
    return [k for k, pat in CHALLENGES if re.search(pat, text)]


def visuals(text):
    """Every visual that fits a line, best first: ("date", {...}) / ("challenges", [...]) / ("number", (big, context)) /
    ("map", [counties]) / ("icon", name). A date in 2027 or a range of days comes first: those are the dates to remember."""
    out = []
    dv = date_visual(text)
    if dv and (dv["to"] or (dv["year"] or 0) >= 2027):
        out.append(("date", dv))
    ch = challenges(text)
    if len(ch) >= 2:
        out.append(("challenges", ch))
    n = big_count(text) or number(text) or every(text) or unit_number(text)
    if n:
        out.append(("number", n))
    p = places(text)
    if p:
        out.append(("map", p))
    if dv and ("date", dv) not in out:
        out.append(("date", dv))
    out += [("icon", name) for name, pat in ICONS if re.search(pat, text)]
    if "?" in text:
        out.append(("icon", "question"))
    return out


def every(text):
    m = EVERY.search(text)
    if not m:
        return None
    a, b = words_to_int(m.group(1)), 100 if m.group(2).lower() == "hundred" else words_to_int(m.group(2))
    return (f"{a}%" if b == 100 else f"{a} in {b}"), context(text, m.end())


def unit_number(text):
    m = UNIT_N.search(text)
    if not m:
        return None
    n = m.group(1) if m.group(1).isdigit() else str(words_to_int(m.group(1)))
    unit = m.group(2).lower()
    unit = {"kilometres": "km", "kilometers": "km", "shillings": "KSh", "shilingi": "KSh"}.get(unit, unit)
    big = f"KSh {n}" if unit == "KSh" else f"{n} {unit}"
    return big, context(text, m.end())


def visual(text):
    """The best visual for a line, or (None, None)."""
    v = visuals(text)
    return v[0] if v else (None, None)


# ---------- the words that matter: shown big, with an icon, at the moment they are said ----------
# A long line is not printed whole any more (asked for 31 Dec 2026: "nobody wants to read it"). Its figures, dates, ages,
# places, countries, organisations and who is answering come up one by one as the host says them, big and bold.
SW_U_ALL = "|".join(sorted(SW_UNITS, key=len, reverse=True))
SWW = r"(?:kumi|ishirini|thelathini|arobaini|hamsini|sitini|sabini|themanini|tisini)(?:\s+na\s+(?:" + SW_U_ALL + r"))?|" + SW_U_ALL
ENW = SPOKEN_N + r"|\d{1,3}"
SW_YEAR = r"(?:mwaka\s+)?elfu mbili(?: na)? ishirini(?: na (?:" + SW_U_ALL + r"))?"
EN_YEAR = r"twenty (?:twenty|nineteen)(?:[- ](?:one|two|three|four|five|six|seven|eight|nine))?"
SHORT_LINE = 12          # words: a line this short is shown whole, its key words lighting up
LEAD = 0.12              # seconds: a word comes up a moment before it is heard


def n_of(w):
    w = w.strip().lower()
    if w.isdigit():
        return int(w)
    return words_to_int(w) or sw_int(w)


def _month(name):
    name = name.capitalize()
    return MONTHS_EN.index(name) if name in MONTHS_EN else MONTHS_SW.index(name)


def _date_en(m):
    yr = year_int(m.group(4))
    return " ".join(x for x in (m.group(1), str(ord_int(m.group(2))), m.group(3).capitalize(), str(yr) if yr else "") if x)


def _date_sw(m):
    day = int(m.group(2)) if m.group(2).isdigit() else sw_int(m.group(2))
    yr = year_int(m.group(4))
    return " ".join(x for x in (m.group(1), str(day), m.group(3).capitalize(), str(yr) if yr else "") if x)


def _range(m):
    a, b = n_of(m.group(1)), n_of(m.group(2))
    return f"{a}–{b}" if 10 <= a < b <= 99 else None


def _big_en(m):
    return f"{words_to_int(m.group(1))}{'.' + str(UNITS[m.group(2).lower()]) if m.group(2) else ''} {m.group(3).lower()}"


def _big_sw(m):
    return f"{sw_int(m.group(1))}{'.' + str(SW_UNITS[m.group(2).lower()]) if m.group(2) else ''} milioni"


def _count(fn, text):
    def f(m):
        n = fn(m.group(1))
        if n < 1000:
            return None
        lead = re.search(r"(?i)(nearly|almost|about|over|more than|fewer than|karibu|zaidi ya)\s*$", text[:m.start()])
        return ("~" if lead else "") + f"{n:,}"
    return f


# (pattern, label maker, icon). A label maker returning None drops the match.
FIGURES = [
    (DATE_EN, _date_en, "calendar"),
    (DATE_SW, _date_sw, "calendar"),
    (re.compile(r"\b(\d{1,2})\s+(" + MON_EN + "|" + MON_SW + r")(?:,?\s+(20\d\d))?\b"),
     lambda m: " ".join(x for x in (m.group(1), m.group(2).capitalize(), m.group(3)) if x), "calendar"),
    (MONTH_YEAR, lambda m: f"{m.group(1).capitalize()} {m.group(2)}", "calendar"),
    (re.compile(r"(?i)\b(\d[\d,]*)\s+(of|out of|kati ya)\s+(?:over |more than |zaidi ya )?(\d[\d,]*)\b"),
     lambda m: f"{m.group(1)} {'kati ya' if m.group(2).lower() == 'kati ya' else 'of'} {m.group(3)}", "chart"),
    (re.compile(r"(?i)\b(?:between|kati ya)\s+(20\d\d)\s+(?:and|na)\s+(20\d\d)\b"), lambda m: f"{m.group(1)}–{m.group(2)}", "calendar"),
    (re.compile(r"\b(?:[Ii]n|[Oo]f|wa|[Mm]wezi|'s)\s+(" + "|".join(m for m in MONTHS_EN + MONTHS_SW if m != "May") + r")\b(?!,?\s+20\d\d)"),
     lambda m: m.group(1), "calendar"),
    (re.compile(r"(?i)\b(?:in\s+|mwaka\s+)?(20\d\d)\b"), lambda m: m.group(1), "calendar"),
    (re.compile(r"(?i)\b" + SW_YEAR + r"\b"), lambda m: str(year_int(re.sub(r"(?i)^mwaka\s+", "", m.group(0)))), "calendar"),
    (re.compile(r"(?i)\b" + EN_YEAR + r"\b"), lambda m: str(year_int(m.group(0))), "calendar"),
    # ages: "eighteen to thirty-five", "miaka kumi na minane hadi ishirini na minne", "45 and over"
    (re.compile(r"(?i)\b(" + ENW + r")\s*(?:to|-|–)\s*(" + ENW + r")(?=[- ]year|\b)"), _range, "youth"),
    (re.compile(r"(?i)\b(?:miaka\s+)?(" + SWW + r")\s+hadi\s+(" + SWW + r")\b"), _range, "youth"),
    (re.compile(r"(?i)\b(?:miaka\s+)?(" + SWW + r")\s+na\s+zaidi\b"), lambda m: f"{n_of(m.group(1))}+", "youth"),
    (re.compile(r"(?i)\b(" + ENW + r")\s+and\s+(?:over|older|above)\b"), lambda m: f"{n_of(m.group(1))}+", "youth"),
    # shares
    (SPOKEN_PCT, lambda m: f"{words_to_int(m.group(1))}%", "chart"),
    (SW_PCT, lambda m: f"{sw_int(m.group(1))}%", "chart"),
    (re.compile(r"(\d+(?:[.,]\d+)?)\s?(?:%|per ?cent)"), lambda m: f"{m.group(1)}%", "chart"),
    (re.compile(r"(?i)\b(" + SPOKEN_N + r")\s+in\s+every\s+hundred\b"), lambda m: f"{words_to_int(m.group(1))}%", "chart"),
    (re.compile(r"(?i)\b(" + SWW + r")(?:\s+tu)?\s+kati\s+ya\s+(?:kila\s+)?mia(?:\s+moja)?\b"), lambda m: f"{sw_int(m.group(1))}%", "chart"),
    (re.compile(r"(?i)\b(one|two|three|four|five)\s+in\s+(?:every\s+)?(two|three|four|five|ten)\b"),
     lambda m: f"{words_to_int(m.group(1))} in {words_to_int(m.group(2))}", "chart"),
    (re.compile(r"(?i)\b(mmoja|wawili|watatu|wanne|watano)(?:\s+tu)?\s+kati\s+ya\s+(?:kila\s+)?(wawili|watatu|wanne|watano|kumi)\b"),
     lambda m: f"{sw_int(m.group(1))} kati ya {SW_UNITS.get(m.group(2).lower(), 10)}", "chart"),
    (HALF, lambda m: "Nusu" if m.group(0).lower().endswith("nusu") else "Half", "chart"),
    # counts
    (SPOKEN_BIG, _big_en, "chart"),
    (SW_BIG, _big_sw, "chart"),
    (re.compile(r"(?i)\b(\d+(?:\.\d+)?)\s+(million|milioni|billion|bilioni)\b"), lambda m: f"{m.group(1)} {m.group(2).lower()}", "chart"),
    (re.compile(r"(?i)\b(" + ENW + r")\s+days\b"), lambda m: f"{n_of(m.group(1))} days", "clock"),
    (re.compile(r"(?i)\bsiku\s+(" + SWW + r"|\d+)\b"), lambda m: f"siku {n_of(m.group(1))}", "clock"),
]
# Sources (news outlets, pollsters, statistics offices, the electoral body itself) are never put on screen: they are who
# says so, not what happened (asked 31 Dec 2026). Organisations that are part of the story still are.
ORGS = [   # (pattern, label or None for the words as said, icon); case matters
    (r"Finance Bill", None, "protest"), (r"Mswada wa Fedha", None, "protest"),
    (r"Access to Information Act|\bATI Act\b", "ATI Act", "ati"), (r"Sheria ya Kupata Habari", "Sheria ya ATI", "ati"),
    (r"Gen Z", None, "youth"), (r"Supreme Court", None, "gavel"), (r"High Court", None, "gavel"),
    (r"Mahakama ya Juu", None, "gavel"), (r"Mahakama Kuu", None, "gavel"), (r"Parliament", None, "office"), (r"Bunge\b(?! la)", "Bunge", "office"),
    (r"(?:the )?African Union", "African Union", "globe"), (r"(?:the )?United Nations", "United Nations", "globe"),
    (r"\b[A-Z][a-z]+(?: [A-Z][a-z]+)? (?:Systems|Technologies|Technology|Limited|Ltd|Corporation|Holdings|Inc)\b", None, "company"),
    (r"\b(?:Smartmatic|Safaricom|IDEMIA|OT-Morpho|Huawei|Laxton)\b", None, "company"),
    (r"\bMiru\b(?! Systems)", "Miru", "company"),
    (r"IEBC", None, "ballot"),
    (r"State Department for Immigration(?: and Citizen Services)?|State Department\b", "State Department for Immigration", "office"),
    (r"Idara ya Uhamiaji", None, "office"), (r"Huduma (?:Centres?|Namba|Kenya)|\bHuduma\b(?! ya| za| wa| la| hii| hiyo)", None, "id"),
    (r"\b(?:ODPC|NCIC|EACC|DCI|ELOG)\b", None, "office"), (r"Auditor[- ]General", "Auditor-General", "office"),
    (r"Communications Authority", None, "office"), (r"EU Election Observation Mission|\bEU EOM\b", "EU Election Observation Mission", "globe"),
    (r"\bYouTube\b", None, "phone"),
    # political parties and movements, by acronym or full name; every party named gets the same treatment
    (r"\bUDA\b|United Democratic Alliance", None, "office"), (r"\bODM\b|Orange Democratic Movement", None, "office"),
    (r"\bDCP\b|Democracy for Citizens Party", None, "office"), (r"\bLMM\b|Linda Mwananchi(?: Movement)?", None, "office"),
    (r"\bJubilee(?: Party)?\b", None, "office"), (r"\bWiper(?: Democratic Movement| Patriotic Front)?\b", None, "office"),
    (r"\b(?:FORD[- ]Kenya|ANC|KANU|Roots Party|Safina|Kenya Kwanza|Azimio(?: la Umoja)?|United Opposition)\b", None, "office"),
    (r"\bCAJ\b|Commission on Administrative Justice|\bOmbudsman\b", None, "ati"),
    (r"\bKenya Police\b|National Police Service", None, "police"),
    (r"\bPPA?RB\b|\bPPRA\b", None, "gavel"),
    (r"Court of Appeal", None, "gavel"), (r"Mahakama ya Rufaa", None, "gavel"),                       # the electoral body as part of the story (a tender, a register)
    # a named body, written out in full: "Public Procurement Administrative Review Board", "Electoral Commission"
    (r"\b(?:[A-Z][a-z]+ ){1,5}(?:Board|Tribunal)\b", None, "gavel"),
    (r"\b(?:[A-Z][a-z]+ ){1,5}(?:Commission|Authority|Council|Committee|Agency|Coalition|Alliance|Movement|Center|Centre|Foundation|Institute)\b", None, "office"),
    (r"Kenya News Agency|\bKNA\b", "KNA", "news"),
]
NAMED = {"company", "pin", "county", "globe", "calendar", "chart", "money", "news", "phone", "office"}     # names and figures: two in a row is fine
SOURCE_IN = re.compile(r"Eastleigh Voice|Nation Media Group|Kenya Times|Business Today|Under The Acacia|Streamline|TV47|Nairobi Law Monthly|The Star\b|The Standard|Daily Nation|Tech-?ish|254 News|Dawan Africa|Africa Uncensored|"
                       r"Citizen TV|Citizen Digital|Kenyans\.co\.ke|Africa Check|TIFA Research|Capital FM|People Daily|Business Daily")
# who reported it: never on screen, even when a pattern above would match it
SOURCES = re.compile(r"(?i)^(?:the )?(?:Nairobi Law Monthly|Star|Standard|Nation|Daily Nation|Tech-?ish|254 News|Dawan Africa|"
                     r"Africa Uncensored|Citizen(?: TV| Digital)?|KTN|NTV|Kenyans\.co\.ke|Tuko|BBC|Reuters|AFP|Africa Check|"
                     r"TIFA(?: Research)?|Infotrak|KNBS|Capital FM|People Daily|Business Daily|The Elephant)$")
# What happened, said in words: (pattern, icon). The words come up as they are said ("Girl", "Shot", "4 vehicles").
EN_COUNT = r"(?:(one|two|three|four|five|six|seven|eight|nine|ten|several|many|\d+)\s+)?"
SW_MA = {"mawili": 2, "matatu": 3, "manne": 4, "matano": 5, "sita": 6, "saba": 7, "nane": 8, "tisa": 9, "kumi": 10}
EVENTS = [
    (r"(?i)\b(?:girls?|boys?|wom[ae]n|young people|m[ae]n|child(?:ren)?|students?|mothers?|fathers?|pupils?|msichana|wasichana|mvulana|wavulana|"
     r"mwanamke|wanawake|mwanaume|wanaume|mtoto|watoto|mwanafunzi|wanafunzi)\b", "person"),
    (r"(?i)\b(?:shot|shooting|shootings|gunfire|gunshots?|bullets?|alipigwa risasi|walipigwa risasi|risasi)\b", "target"),
    (r"(?i)\b(?:hurt|injured|wounded|injuries|hospitali[sz]ed|walijeruhiwa|alijeruhiwa|kujeruhiwa|majeraha|hospitali)\b", "medical"),
    (r"(?i)\b" + EN_COUNT + r"(?:vehicles?|cars?|matatus?|buses)\b", "car"),
    (r"(?i)\b(?:magari|gari)(?:\s+(?:" + "|".join(SW_MA) + r"))?\b", "car"),
    (r"(?i)\b(?:killed|died|dead|deaths|waliuawa|aliuawa|walikufa|vifo)\b", "alert"),
    (r"(?i)\b(?:clash(?:es)?|violence|violent|chaos|riots?|fighting|vurugu|ghasia|makabiliano|mapigano|taharuki|fujo)\b", "alert"),
    (r"(?i)\b(?:police|officers|polisi|askari)\b", "police"),
    (r"(?i)\bbodi ya (?:mapitio|kusikiliza malalamiko)(?: ya ununuzi(?: wa umma| ya kenya)?)?\b", "gavel"),
    (r"(?i)\b(?:(?:procurement )?review board|courts?|judges?|ruling|tribunal|mahakama|jaji|uamuzi)\b", "gavel"),
    (r"(?i)\b(?:cleared|approved|allowed|ruhusa|imeidhinisha|kibali)\b", "check"),
    (r"(?i)\b(?:tenders?|contracts?|deal|procurement|zabuni|mkataba|ununuzi)\b", "contract"),
    (r"(?i)\b(?:Sh|KSh)\s?\d+(?:[.,]\d+)?(?:\s?(?:billion|bilioni|million|milioni))?|\b(?:shillings|shilingi)\b", "money"),
    (r"\b\d{1,3}(?:,\d{3})+\b", "chart"),
    (r"(?i)\b(?:claims?|madai|dai|rumou?rs?|uvumi)\b", "magnify"),
    (r"(?i)\b(?:youth|vijana)\b", "youth"),
    (r"(?i)\b(?:confrontations?|clash(?:es)?|mzozo|mizozo)\b", "alert"),
    (r"(?i)\b(?:technology|technologies|teknolojia|kits?|KIEMS|machines|devices|mashine|vifaa|software|servers?)\b", "chip"),
    (r"(?i)\b(?:failed|failure|failures|collapsed|broke down|glitch(?:es)?|imeshindwa|ilishindwa|zilifeli|hitilafu)\b", "broken"),
    (r"(?i)\b(?:fake|doctored|fabricated|bandia|feki)\b", "fake"),
    (r"(?i)\b(?:burn(?:ed|t)|torched|fire|moto|kuchomwa|walichoma)\b", "fire"),
    (r"\b(?:Facebook|WhatsApp|TikTok|Instagram)\b", "phone"),
    (r"(?i)\b(?:protests?|maandamano|demonstrations?)\b", "protest"),
    (r"(?i)\b(?:ballots?|polling stations?|vituo vya kupigia kura|kura)\b", "ballot"),
    (r"(?i)\bvoting or counting(?: machines)?\b", "ballot"),
    (r"(?i)\bqualifying to voting\b", "ballot"),
    (r"(?i)\b(?:fired|alifyatua|aliyefyatua)\b", "target"),
    (r"(?i)\bno court\b", "gavel"),
    (r"(?i)\b(?:instructed|ordered|directed|iliagiza)\b", "gavel"),
    (r"(?i)\b(?:legal challenges?|petitions?|kesi|ombi la mahakama)\b", "gavel"),
    (r"(?i)\b(?:procurement rules|sheria za ununuzi)\b", "contract"),
    (r"(?i)\b(?:signed contract|not signed|no contract|haijasainiwa)\b", "contract"),
    (r"(?i)\bstatus\b", "clock"),
    (r"(?i)\b(?:voter registration|usajili wa wapiga kura)\b", "register"),
    (r"(?i)\b(?:identifying voters|voter identification|kutambua wapiga kura)\b", "id"),
    (r"(?i)\b(?:sending results|transmission|kutuma matokeo)\b", "upload"),
    (r"(?i)\b(?:unemployment|jobless|ukosefu wa ajira)\b", "briefcase"),
    (r"(?i)\b(?:distrust|mistrust|trust|kutoaminiana|imani)\b", "handshake"),
    (r"(?i)\b(?:barriers?|vikwazo)\b", "barrier"),
    (r"(?i)\b(?:perceptions?|mtazamo)\b", "eye"),
    (r"(?i)\b(?:political institutions|governance|utawala|taasisi za kisiasa)\b", "office"),
    (r"(?i)\b(?:disconnected|kutengwa)\b", "unplug"),
    (r"(?i)\b(?:growing interest|rising|increase|ongezeko)\b", "up"),
    (r"(?i)\b(?:civic education|elimu ya uraia)\b", "register"),
]
CUE_PLACE = re.compile(r"(?:\b(?:in|at|katika|huko|kwenye)\s+(?!Eneo |Kaunti |Wadi )|Eneo Bunge la\s+|kaunti ya\s+|wadi ya\s+)([A-Z][a-z]{2,}(?: [A-Z][a-z]{2,})?)")
NOT_PLACE = {"English", "Kiswahili", "Swahili", "Sheng", "Kura", "KuraMaisha", "Eneo", "Kaunti", "Wadi", "County", "Constituency", "The", "June", "July", "May", "Kenya", "Facebook", "WhatsApp", "TikTok", "Instagram", "Chanzo", "IEBC", "Rais"}
RESPONDERS = [   # who answers a claim
    (r"(?i)\b(?:the\s+)?government\b", "Government"), (r"(?i)\bserikali\b", "Serikali"),
    (r"(?i)\bruling party\b", "Ruling party"), (r"(?i)\bchama tawala\b", "Chama tawala"),
    (r"(?i)\bopposition leaders\b", "Opposition leaders"), (r"(?i)\bopposition\b", "Opposition"),
    (r"(?i)\bcivil society(?: groups)?\b", "Civil society"), (r"(?i)\bmakundi ya kijamii\b", "Makundi ya kijamii"), (r"(?i)\b(?:viongozi wa )?upinzani\b", "Upinzani"),
    (r"(?i)\bthe President\b", "The President"), (r"(?<![.!?]\s)\bRais\b", "Rais"),
]
COUNTRIES = {"DRC": "DRC", "DR Congo": "DR Congo", "Democratic Republic of the Congo": "DR Congo", "Congo": "Congo",
             "Uganda": None, "Tanzania": None, "Rwanda": None, "Burundi": None, "Ethiopia": None, "Somalia": None,
             "South Sudan": None, "Sudan Kusini": None, "Sudan": None, "Nigeria": None, "Ghana": None, "Zambia": None,
             "Malawi": None, "Zimbabwe": None, "Mozambique": None, "Msumbiji": None, "South Africa": None,
             "Afrika Kusini": None, "Senegal": None, "Ivory Coast": None, "Côte d'Ivoire": None, "Cameroon": None,
             "Egypt": None, "Misri": None, "Iraq": None, "Philippines": None, "Ufilipino": None, "India": None,
             "Brazil": None, "Indonesia": None, "Mexico": None, "United States": None, "USA": None, "Marekani": None,
             "United Kingdom": None, "Uingereza": None, "Britain": None, "Germany": None, "Ujerumani": None,
             "France": None, "Ufaransa": None, "China": None, "Uchina": None, "Estonia": None, "Namibia": None,
             "Botswana": None, "Liberia": None, "Sierra Leone": None, "Gambia": None, "Madagascar": None,
             "Tunisia": None, "Morocco": None, "Venezuela": None, "Bolivia": None, "Peru": None, "Argentina": None,
             "South Korea": None, "South Korean": "South Korea", "Korea Kusini": None, "Korea": None, "Japan": None, "Japani": None}
NEIGHBOURHOODS = ["Mathare", "Kibera", "Kawangware", "Eastleigh", "Mukuru", "Korogocho", "Kayole", "Githurai", "Rongai"]
REGION_LABEL = [(r"(?i)\bmt\.? kenya\b|\bmount kenya\b", "Mt Kenya"), (r"(?i)\bmlima kenya\b", "Mlima Kenya"),
                (r"(?i)\brift valley\b", "Rift Valley"), (r"(?i)\bbonde la ufa\b", "Bonde la Ufa"),
                (r"\bWestern\b", "Western"), (r"(?i)\bmagharibi\b", "Magharibi"), (r"(?i)\bnyanza\b", "Nyanza"),
                (r"(?i)\bukambani\b", "Ukambani"), (r"(?i)\bnorth[- ]eastern\b", "North Eastern"),
                (r"(?i)\bkaskazini\b", "Kaskazini"), (r"(?i)\bthe north\b", "The north"), (r"\bCoast\b", "Coast"),
                (r"(?i)\bpwani\b", "Pwani")]


def event_label(m):
    """'four vehicles' -> '4 vehicles', 'magari manne' -> 'Magari 4', 'shot' -> 'Shot', 'Sh14.3 billion' -> 'Sh14.3B'."""
    t = re.sub(r"\s+", " ", m.group(0)).strip()
    money = re.match(r"(?i)(?:K?Sh)\s?(\d+(?:[.,]\d+)?)\s?(billion|bilioni|million|milioni)?$", t)
    if money:
        unit = {"b": "B", "m": "M"}.get((money.group(2) or " ")[0].lower(), "")
        return f"Sh{money.group(1)}{unit}"
    words = t.split()
    if len(words) > 1 and words[0].lower() in UNITS:
        t = f"{UNITS[words[0].lower()]} {' '.join(words[1:])}"
    elif len(words) > 1 and words[-1].lower() in SW_MA:
        t = f"{' '.join(words[:-1])} {SW_MA[words[-1].lower()]}"
    return t[:1].upper() + t[1:]


def highlights(text, most=14, claim=False):
    """The words that matter in a line, in the order they are said: [(label, start, end, icon)].
    claim: the line puts a claim; whoever it says made the claim is shown too ("Dawan Africa reports..."), since
    "who says so?" is the question. Elsewhere sources are never shown."""
    found = []

    def add(m, label, ic, prio):
        if label:
            found.append((m.start(), m.end(), label, ic, prio))
    for rx, fn, ic in FIGURES:
        for m in rx.finditer(text):
            add(m, fn(m), ic, 0)
    for fn, rx in ((_count(en_count, text), EN_BIG), (_count(sw_count, text), SW_BIGWORDS)):
        for m in rx.finditer(text):
            add(m, fn(m), "chart", 1)
    for pat, label, ic in ORGS:
        for m in re.finditer(pat, text):
            add(m, label or re.sub(r"^(?:the|The) ", "", m.group(0)), ic, 0)
    for pat, ic in EVENTS:
        for m in re.finditer(pat, text):
            add(m, event_label(m), ic, 1)
    for m in CUE_PLACE.finditer(text):
        name = re.sub(r" (?:Constituency|County|Ward)$", "", m.group(1))
        if name.split()[0] not in NOT_PLACE and name not in COUNTRIES:
            found.append((m.start(1), m.end(1), name, "pin", 2))
    for pat, label in RESPONDERS:
        for m in re.finditer(pat, text):
            add(m, label, "speech", 2)
    for name, label in COUNTRIES.items():
        for m in re.finditer(r"(?<![A-Za-z])" + re.escape(name) + r"(?![A-Za-z])", text):
            add(m, label or name, "globe", 0)
    for name in list(counties()) + list(ALIAS) + NEIGHBOURHOODS:
        for m in re.finditer(r"(?<![A-Za-z])" + re.escape(name) + r"(?![A-Za-z])", text):
            add(m, ALIAS.get(name, name), "pin" if name in NEIGHBOURHOODS else "county", 1)
    for pat, label in REGION_LABEL:
        for m in re.finditer(pat, text):
            add(m, label, "pin", 0)
    quiet = [(m.start(), m.end()) for m in SOURCE_IN.finditer(text)]       # words inside a source's name
    found = [f for f in found if not SOURCES.match(f[2].strip()) and not any(f[0] < e and f[1] > s for s, e in quiet)]
    if claim:
        found += [(m.start(), m.end(), m.group(0), "news", 0) for m in SOURCE_IN.finditer(text)]
    found = [(a, b, "KNA" if lab == "Kenya News Agency" else lab, ic, pr) for a, b, lab, ic, pr in found]
    found.sort(key=lambda f: (f[0], -(f[1] - f[0]), f[4]))
    out, end, seen = [], -1, set()
    for s, e, label, ic, prio in found:
        low = label.lower()
        if s < end or low in seen or any(low in x for x in seen):
            continue
        if out and prio == 1 and ic == out[-1][3] and ic not in NAMED:   # "Ruling" right after "High Court": one gavel is enough
            continue
        if out and logo_for(label, ic) is not None and logo_for(label, ic) is logo_for(out[-1][0], out[-1][3]) \
                and ic != "chip":         # "(PPARB)" right after the board's full name: the same logo twice
            continue
        out.append((label, s, e, ic))
        end = e
        seen.add(low)
    return out[:most]


def words_of(text):
    return len(text.split())


# ---------- drawing ----------
def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def icon(d, kind, cx, cy, r, colour, bg):
    """Simple line icons drawn with Pillow, centred on (cx, cy) in a circle of radius r."""
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=colour)
    s, w = r * 0.55, max(4, int(r / 11))
    ink = bg
    if kind == "id":
        d.rounded_rectangle([cx - s, cy - s * 0.68, cx + s, cy + s * 0.68], radius=int(s * 0.15), outline=ink, width=w)
        d.ellipse([cx - s * 0.75, cy - s * 0.35, cx - s * 0.2, cy + s * 0.2], outline=ink, width=w)
        for i, yy in enumerate((-0.3, 0.0, 0.3)):
            d.line([cx + s * 0.05, cy + s * yy, cx + s * (0.75 if i < 2 else 0.5), cy + s * yy], fill=ink, width=w)
    elif kind == "ballot":
        d.rectangle([cx - s * 0.85, cy - s * 0.1, cx + s * 0.85, cy + s * 0.8], outline=ink, width=w)
        d.line([cx - s * 0.45, cy - s * 0.1, cx + s * 0.45, cy - s * 0.1], fill=colour, width=w + 2)
        d.polygon([(cx - s * 0.4, cy - s * 0.85), (cx + s * 0.35, cy - s * 0.85), (cx + s * 0.35, cy + s * 0.05), (cx - s * 0.4, cy + s * 0.05)], outline=ink, width=w)
        d.line([cx - s * 0.2, cy - s * 0.45, cx - s * 0.05, cy - s * 0.3, cx + s * 0.2, cy - s * 0.65], fill=ink, width=w)
    elif kind == "chart":
        for i, hgt in enumerate((0.5, 0.9, 0.65, 1.2)):
            x0 = cx - s * 0.85 + i * s * 0.45
            d.rectangle([x0, cy + s * 0.7 - s * hgt, x0 + s * 0.3, cy + s * 0.7], fill=ink)
        d.line([cx - s * 0.95, cy + s * 0.75, cx + s * 0.95, cy + s * 0.75], fill=ink, width=w)
    elif kind == "phone":
        d.rounded_rectangle([cx - s * 0.5, cy - s * 0.9, cx + s * 0.5, cy + s * 0.9], radius=int(s * 0.15), outline=ink, width=w)
        d.line([cx - s * 0.15, cy + s * 0.65, cx + s * 0.15, cy + s * 0.65], fill=ink, width=w)
        d.polygon([(cx - s * 0.12, cy - s * 0.3), (cx - s * 0.12, cy + s * 0.25), (cx + s * 0.28, cy)], fill=ink)
    elif kind == "protest":
        d.polygon([(cx - s * 0.9, cy - s * 0.2), (cx + s * 0.4, cy - s * 0.75), (cx + s * 0.4, cy + s * 0.55), (cx - s * 0.9, cy + s * 0.1)], outline=ink, width=w)
        d.rectangle([cx + s * 0.4, cy - s * 0.35, cx + s * 0.75, cy + s * 0.15], outline=ink, width=w)
        d.line([cx - s * 0.6, cy + s * 0.1, cx - s * 0.45, cy + s * 0.75], fill=ink, width=w)
    elif kind == "calendar":
        d.rounded_rectangle([cx - s * 0.85, cy - s * 0.7, cx + s * 0.85, cy + s * 0.85], radius=int(s * 0.12), outline=ink, width=w)
        d.line([cx - s * 0.85, cy - s * 0.3, cx + s * 0.85, cy - s * 0.3], fill=ink, width=w)
        for x in (-0.45, 0.45):
            d.line([cx + s * x, cy - s * 0.95, cx + s * x, cy - s * 0.55], fill=ink, width=w)
        for gx in (-0.45, 0, 0.45):
            for gy in (0.05, 0.45):
                d.rectangle([cx + s * gx - s * 0.12, cy + s * gy - s * 0.1, cx + s * gx + s * 0.12, cy + s * gy + s * 0.1], fill=ink)
    elif kind == "mic":
        d.rounded_rectangle([cx - s * 0.3, cy - s * 0.9, cx + s * 0.3, cy + s * 0.25], radius=int(s * 0.3), outline=ink, width=w)
        d.arc([cx - s * 0.6, cy - s * 0.5, cx + s * 0.6, cy + s * 0.55], 20, 160, fill=ink, width=w)
        d.line([cx, cy + s * 0.55, cx, cy + s * 0.9], fill=ink, width=w)
        d.line([cx - s * 0.35, cy + s * 0.9, cx + s * 0.35, cy + s * 0.9], fill=ink, width=w)
    elif kind == "youth":
        # three Gen Z friends as solid silhouettes: headphones, a backwards cap in front, a hair puff with a phone up
        e = max(3, int(r / 30))                                            # the gap that separates the shapes

        def bust(hx, hy, hr, bw):
            d.chord([hx - bw, hy + hr * 1.1, hx + bw, hy + hr * 1.1 + bw * 2], 180, 360, fill=ink, outline=colour, width=e)
            d.ellipse([hx - hr, hy - hr, hx + hr, hy + hr], fill=ink, outline=colour, width=e)

        lx, rx, sy, shr = cx - r * 0.47, cx + r * 0.47, cy + r * 0.06, r * 0.165
        bust(lx, sy, shr, r * 0.3)                                         # left: big headphones
        d.arc([lx - shr * 1.3, sy - shr * 1.45, lx + shr * 1.3, sy + shr * 1.1], 180, 360, fill=ink, width=e + 3)
        for sx in (-1, 1):
            d.rounded_rectangle([lx + sx * shr * 1.12 - shr * 0.3, sy - shr * 0.3, lx + sx * shr * 1.12 + shr * 0.3, sy + shr * 0.6],
                                radius=int(shr * 0.18), fill=ink, outline=colour, width=e)
        bust(rx, sy, shr, r * 0.3)                                         # right: hair puff, phone held up
        d.ellipse([rx - shr * 0.7, sy - shr * 1.95, rx + shr * 0.7, sy - shr * 0.55], fill=ink, outline=colour, width=e)
        px, py = rx + shr * 1.55, sy - shr * 0.6
        d.line([rx + shr * 1.1, sy + shr * 1.9, rx + shr * 1.8, sy + shr * 1.0, px, py + shr * 0.55], fill=ink, width=e * 3, joint="curve")
        d.rounded_rectangle([px - shr * 0.42, py - shr * 0.75, px + shr * 0.42, py + shr * 0.65], radius=int(shr * 0.14), fill=ink)
        d.ellipse([px - shr * 0.09, py + shr * 0.38, px + shr * 0.09, py + shr * 0.56], fill=colour)
        mx, my, mhr = cx, cy - r * 0.04, r * 0.21                          # middle, in front: a backwards cap
        bust(mx, my, mhr, r * 0.4)
        d.chord([mx - mhr * 1.08, my - mhr * 1.12, mx + mhr * 1.08, my + mhr * 0.5], 180, 360, fill=ink, outline=colour, width=e)
        d.rounded_rectangle([mx - mhr * 1.5, my - mhr * 0.42, mx - mhr * 0.75, my - mhr * 0.12], radius=int(mhr * 0.14), fill=ink, outline=colour, width=e)
    elif kind == "register":
        d.rounded_rectangle([cx - s * 0.65, cy - s * 0.75, cx + s * 0.65, cy + s * 0.9], radius=int(s * 0.1), outline=ink, width=w)
        d.rectangle([cx - s * 0.28, cy - s * 0.92, cx + s * 0.28, cy - s * 0.62], fill=ink)
        for yy in (-0.3, 0.1, 0.5):
            d.line([cx - s * 0.4, cy + s * yy, cx - s * 0.25, cy + s * (yy + 0.13), cx - s * 0.02, cy + s * (yy - 0.15)], fill=ink, width=w)
            d.line([cx + s * 0.1, cy + s * yy, cx + s * 0.45, cy + s * yy], fill=ink, width=w)
    elif kind == "office":
        d.polygon([(cx - s * 0.95, cy - s * 0.4), (cx, cy - s * 0.95), (cx + s * 0.95, cy - s * 0.4)], outline=ink, width=w)
        for x in (-0.6, -0.2, 0.2, 0.6):
            d.line([cx + s * x, cy - s * 0.3, cx + s * x, cy + s * 0.6], fill=ink, width=w + 2)
        d.line([cx - s * 0.95, cy + s * 0.75, cx + s * 0.95, cy + s * 0.75], fill=ink, width=w + 2)
    elif kind == "distance":
        d.line([cx - s * 0.9, cy + s * 0.75, cx - s * 0.2, cy - s * 0.05], fill=ink, width=w)
        d.line([cx + s * 0.9, cy + s * 0.75, cx + s * 0.2, cy - s * 0.05], fill=ink, width=w)
        for i in range(3):
            yy = cy + s * (0.65 - i * 0.28)
            d.line([cx, yy, cx, yy - s * 0.12], fill=ink, width=w)
        d.ellipse([cx - s * 0.3, cy - s * 0.95, cx + s * 0.3, cy - s * 0.35], outline=ink, width=w)
        d.polygon([(cx - s * 0.22, cy - s * 0.48), (cx + s * 0.22, cy - s * 0.48), (cx, cy - s * 0.15)], fill=ink)
        d.ellipse([cx - s * 0.1, cy - s * 0.75, cx + s * 0.1, cy - s * 0.55], fill=ink)
    elif kind == "fare":
        d.rounded_rectangle([cx - s * 0.95, cy - s * 0.55, cx + s * 0.75, cy + s * 0.35], radius=int(s * 0.2), outline=ink, width=w)
        for x in (-0.7, -0.3, 0.1):
            d.rectangle([cx + s * x, cy - s * 0.4, cx + s * (x + 0.3), cy - s * 0.1], outline=ink, width=max(3, w - 2))
        for x in (-0.55, 0.45):
            d.ellipse([cx + s * x - s * 0.17, cy + s * 0.25, cx + s * x + s * 0.17, cy + s * 0.59], fill=ink)
        d.ellipse([cx + s * 0.35, cy + s * 0.1, cx + s * 1.0, cy + s * 0.75], fill=ink)
        d.text((cx + s * 0.675, cy + s * 0.43), "KSh", font=V.font(max(12, int(s * 0.24)), bold=True), fill=colour, anchor="mm")
    elif kind == "clock":
        d.ellipse([cx - s * 0.85, cy - s * 0.85, cx + s * 0.85, cy + s * 0.85], outline=ink, width=w)
        d.line([cx, cy, cx, cy - s * 0.55], fill=ink, width=w)
        d.line([cx, cy, cx + s * 0.4, cy + s * 0.2], fill=ink, width=w)
    elif kind == "info":
        d.ellipse([cx - s * 0.85, cy - s * 0.85, cx + s * 0.85, cy + s * 0.85], outline=ink, width=w)
        d.text((cx, cy + s * 0.05), "?", font=V.font(int(s * 1.1), bold=True), fill=ink, anchor="mm")
    elif kind == "ati":
        d.polygon([(cx - s * 0.7, cy - s * 0.9), (cx + s * 0.3, cy - s * 0.9), (cx + s * 0.6, cy - s * 0.6), (cx + s * 0.6, cy + s * 0.5),
                   (cx - s * 0.7, cy + s * 0.5)], outline=ink, width=w)
        d.text((cx - s * 0.05, cy - s * 0.25), "ATI", font=V.font(int(s * 0.42), bold=True), fill=ink, anchor="mm")
        d.ellipse([cx + s * 0.05, cy + s * 0.05, cx + s * 0.65, cy + s * 0.65], fill=colour, outline=ink, width=w)
        d.line([cx + s * 0.58, cy + s * 0.58, cx + s * 0.95, cy + s * 0.95], fill=ink, width=w + 3)
    elif kind == "pin":
        d.ellipse([cx - s * 0.55, cy - s * 0.95, cx + s * 0.55, cy + s * 0.15], outline=ink, width=w)
        d.polygon([(cx - s * 0.42, cy - s * 0.1), (cx + s * 0.42, cy - s * 0.1), (cx, cy + s * 0.9)], fill=ink)
        d.ellipse([cx - s * 0.2, cy - s * 0.6, cx + s * 0.2, cy - s * 0.2], fill=ink)
    elif kind == "globe":
        d.ellipse([cx - s * 0.9, cy - s * 0.9, cx + s * 0.9, cy + s * 0.9], outline=ink, width=w)
        d.ellipse([cx - s * 0.4, cy - s * 0.9, cx + s * 0.4, cy + s * 0.9], outline=ink, width=w)
        d.line([cx - s * 0.9, cy, cx + s * 0.9, cy], fill=ink, width=w)
        d.line([cx - s * 0.75, cy - s * 0.48, cx + s * 0.75, cy - s * 0.48], fill=ink, width=max(3, w - 1))
        d.line([cx - s * 0.75, cy + s * 0.48, cx + s * 0.75, cy + s * 0.48], fill=ink, width=max(3, w - 1))
    elif kind == "speech":
        d.rounded_rectangle([cx - s * 0.9, cy - s * 0.75, cx + s * 0.9, cy + s * 0.4], radius=int(s * 0.3), outline=ink, width=w)
        d.polygon([(cx - s * 0.45, cy + s * 0.35), (cx - s * 0.05, cy + s * 0.35), (cx - s * 0.55, cy + s * 0.9)], fill=ink)
        for x in (-0.4, 0, 0.4):
            d.ellipse([cx + s * x - s * 0.1, cy - s * 0.27, cx + s * x + s * 0.1, cy - s * 0.07], fill=ink)
    elif kind == "news":
        d.rounded_rectangle([cx - s * 0.85, cy - s * 0.75, cx + s * 0.85, cy + s * 0.75], radius=int(s * 0.1), outline=ink, width=w)
        d.rectangle([cx - s * 0.6, cy - s * 0.5, cx - s * 0.05, cy + s * 0.05], fill=ink)
        for yy in (-0.45, -0.2, 0.05):
            d.line([cx + s * 0.1, cy + s * yy, cx + s * 0.6, cy + s * yy], fill=ink, width=max(3, w - 1))
        for yy in (0.3, 0.52):
            d.line([cx - s * 0.6, cy + s * yy, cx + s * 0.6, cy + s * yy], fill=ink, width=max(3, w - 1))
    elif kind == "person":
        d.ellipse([cx - s * 0.32, cy - s * 0.95, cx + s * 0.32, cy - s * 0.31], fill=ink)
        d.chord([cx - s * 0.72, cy - s * 0.2, cx + s * 0.72, cy + s * 1.25], 180, 360, fill=ink)
    elif kind == "target":
        for k in (0.9, 0.55):
            d.ellipse([cx - s * k, cy - s * k, cx + s * k, cy + s * k], outline=ink, width=w)
        d.ellipse([cx - s * 0.16, cy - s * 0.16, cx + s * 0.16, cy + s * 0.16], fill=ink)
        for a, b in (((0, -1.1), (0, -0.35)), ((0, 1.1), (0, 0.35)), ((-1.1, 0), (-0.35, 0)), ((1.1, 0), (0.35, 0))):
            d.line([cx + s * a[0], cy + s * a[1], cx + s * b[0], cy + s * b[1]], fill=ink, width=w)
    elif kind == "medical":
        a, b = s * 0.28, s * 0.85
        d.rounded_rectangle([cx - a, cy - b, cx + a, cy + b], radius=int(a * 0.4), fill=ink)
        d.rounded_rectangle([cx - b, cy - a, cx + b, cy + a], radius=int(a * 0.4), fill=ink)
    elif kind == "car":
        d.rounded_rectangle([cx - s * 0.95, cy - s * 0.1, cx + s * 0.95, cy + s * 0.5], radius=int(s * 0.15), fill=ink)
        d.polygon([(cx - s * 0.6, cy - s * 0.1), (cx - s * 0.35, cy - s * 0.6), (cx + s * 0.35, cy - s * 0.6), (cx + s * 0.6, cy - s * 0.1)], fill=ink)
        for x in (-0.55, 0.55):
            d.ellipse([cx + s * x - s * 0.25, cy + s * 0.3, cx + s * x + s * 0.25, cy + s * 0.8], fill=colour, outline=ink, width=w)
        d.rectangle([cx - s * 0.3, cy - s * 0.48, cx + s * 0.3, cy - s * 0.18], fill=colour)
    elif kind == "alert":
        d.polygon([(cx, cy - s * 0.95), (cx + s, cy + s * 0.75), (cx - s, cy + s * 0.75)], fill=ink)
        d.rounded_rectangle([cx - s * 0.09, cy - s * 0.4, cx + s * 0.09, cy + s * 0.25], radius=int(s * 0.08), fill=colour)
        d.ellipse([cx - s * 0.11, cy + s * 0.38, cx + s * 0.11, cy + s * 0.6], fill=colour)
    elif kind == "police":
        d.polygon([(cx, cy - s * 0.95), (cx + s * 0.8, cy - s * 0.6), (cx + s * 0.7, cy + s * 0.3), (cx, cy + s * 0.95),
                   (cx - s * 0.7, cy + s * 0.3), (cx - s * 0.8, cy - s * 0.6)], fill=ink)
        pts = [(cx + s * 0.38 * math.cos(math.radians(-90 + 72 * i)) * (1 if i % 2 == 0 else 1), cy + s * 0.38 * math.sin(math.radians(-90 + 72 * i))) for i in range(5)]
        d.polygon([pts[i] for i in (0, 2, 4, 1, 3)], fill=colour)
    elif kind == "gavel":
        d.polygon([(cx - s * 0.85, cy - s * 0.35), (cx - s * 0.35, cy - s * 0.85), (cx + s * 0.05, cy - s * 0.45), (cx - s * 0.45, cy + s * 0.05)], fill=ink)
        d.line([cx - s * 0.2, cy - s * 0.2, cx + s * 0.75, cy + s * 0.75], fill=ink, width=w + 4)
        d.rounded_rectangle([cx - s * 0.95, cy + s * 0.65, cx + s * 0.1, cy + s * 0.92], radius=int(s * 0.08), fill=ink)
    elif kind == "check":
        d.line([cx - s * 0.75, cy, cx - s * 0.2, cy + s * 0.55, cx + s * 0.8, cy - s * 0.6], fill=ink, width=w + 6, joint="curve")
    elif kind == "contract":
        d.rounded_rectangle([cx - s * 0.65, cy - s * 0.95, cx + s * 0.65, cy + s * 0.95], radius=int(s * 0.1), outline=ink, width=w)
        for yy in (-0.6, -0.3, 0.0):
            d.line([cx - s * 0.4, cy + s * yy, cx + s * 0.4, cy + s * yy], fill=ink, width=max(3, w - 1))
        d.line([cx - s * 0.4, cy + s * 0.55, cx - s * 0.2, cy + s * 0.35, cx, cy + s * 0.6, cx + s * 0.2, cy + s * 0.38, cx + s * 0.4, cy + s * 0.55],
               fill=ink, width=max(3, w - 1), joint="curve")
    elif kind == "money":
        d.rounded_rectangle([cx - s * 0.95, cy - s * 0.55, cx + s * 0.95, cy + s * 0.55], radius=int(s * 0.12), outline=ink, width=w)
        d.ellipse([cx - s * 0.32, cy - s * 0.32, cx + s * 0.32, cy + s * 0.32], outline=ink, width=w)
        d.text((cx, cy + s * 0.02), "Sh", font=V.font(max(12, int(s * 0.34)), bold=True), fill=ink, anchor="mm")
        for x in (-0.68, 0.68):
            d.ellipse([cx + s * x - s * 0.08, cy - s * 0.08, cx + s * x + s * 0.08, cy + s * 0.08], fill=ink)
    elif kind == "chip":
        d.rounded_rectangle([cx - s * 0.55, cy - s * 0.55, cx + s * 0.55, cy + s * 0.55], radius=int(s * 0.1), outline=ink, width=w)
        d.rectangle([cx - s * 0.25, cy - s * 0.25, cx + s * 0.25, cy + s * 0.25], fill=ink)
        for k in (-0.3, 0.0, 0.3):
            for a, b, c2, e2 in ((k, -0.55, k, -0.9), (k, 0.55, k, 0.9), (-0.55, k, -0.9, k), (0.55, k, 0.9, k)):
                d.line([cx + s * a, cy + s * b, cx + s * c2, cy + s * e2], fill=ink, width=max(3, w - 1))
    elif kind == "broken":
        d.rounded_rectangle([cx - s * 0.85, cy - s * 0.6, cx + s * 0.85, cy + s * 0.45], radius=int(s * 0.1), outline=ink, width=w)
        d.line([cx - s * 0.1, cy - s * 0.6, cx + s * 0.15, cy - s * 0.2, cx - s * 0.12, cy + s * 0.05, cx + s * 0.1, cy + s * 0.45], fill=ink, width=w)
        d.line([cx - s * 0.35, cy + s * 0.85, cx + s * 0.35, cy + s * 0.85], fill=ink, width=w)
        d.line([cx, cy + s * 0.45, cx, cy + s * 0.85], fill=ink, width=w)
    elif kind == "fake":
        d.ellipse([cx - s * 0.9, cy - s * 0.9, cx + s * 0.9, cy + s * 0.9], outline=ink, width=w)
        d.line([cx - s * 0.45, cy - s * 0.45, cx + s * 0.45, cy + s * 0.45], fill=ink, width=w + 4)
        d.line([cx + s * 0.45, cy - s * 0.45, cx - s * 0.45, cy + s * 0.45], fill=ink, width=w + 4)
    elif kind == "fire":
        d.polygon([(cx, cy - s * 0.95), (cx + s * 0.55, cy - s * 0.1), (cx + s * 0.6, cy + s * 0.45), (cx + s * 0.3, cy + s * 0.9),
                   (cx - s * 0.3, cy + s * 0.9), (cx - s * 0.6, cy + s * 0.45), (cx - s * 0.45, cy - s * 0.15), (cx - s * 0.15, cy + s * 0.1)], fill=ink)
        d.polygon([(cx, cy + s * 0.1), (cx + s * 0.25, cy + s * 0.5), (cx + s * 0.12, cy + s * 0.85), (cx - s * 0.12, cy + s * 0.85), (cx - s * 0.25, cy + s * 0.5)], fill=colour)
    elif kind == "magnify":
        d.rounded_rectangle([cx - s * 0.85, cy - s * 0.85, cx + s * 0.25, cy + s * 0.55], radius=int(s * 0.18), outline=ink, width=max(3, w - 1))
        d.polygon([(cx - s * 0.6, cy + s * 0.5), (cx - s * 0.3, cy + s * 0.5), (cx - s * 0.65, cy + s * 0.85)], fill=ink)
        d.ellipse([cx - s * 0.2, cy - s * 0.4, cx + s * 0.6, cy + s * 0.4], fill=colour, outline=ink, width=w)
        d.line([cx + s * 0.48, cy + s * 0.3, cx + s * 0.95, cy + s * 0.8], fill=ink, width=w + 4)
        d.text((cx + s * 0.2, cy + s * 0.02), "?", font=V.font(max(12, int(s * 0.55)), bold=True), fill=ink, anchor="mm")
    elif kind == "briefcase":
        d.rounded_rectangle([cx - s * 0.9, cy - s * 0.45, cx + s * 0.9, cy + s * 0.75], radius=int(s * 0.12), fill=ink)
        d.rounded_rectangle([cx - s * 0.35, cy - s * 0.8, cx + s * 0.35, cy - s * 0.4], radius=int(s * 0.1), outline=ink, width=w)
        d.line([cx - s * 0.9, cy + s * 0.1, cx + s * 0.9, cy + s * 0.1], fill=colour, width=max(3, w - 2))
    elif kind == "handshake":
        d.polygon([(cx - s * 0.95, cy - s * 0.2), (cx - s * 0.4, cy - s * 0.5), (cx + s * 0.1, cy - s * 0.15), (cx - s * 0.3, cy + s * 0.5),
                   (cx - s * 0.95, cy + s * 0.15)], fill=ink)
        d.polygon([(cx + s * 0.95, cy - s * 0.2), (cx + s * 0.4, cy - s * 0.5), (cx - s * 0.2, cy - s * 0.2), (cx + s * 0.25, cy + s * 0.55),
                   (cx + s * 0.95, cy + s * 0.15)], fill=ink, outline=colour, width=max(2, w // 2))
    elif kind == "barrier":
        d.rectangle([cx - s * 0.95, cy - s * 0.35, cx + s * 0.95, cy + s * 0.1], fill=ink)
        for x in (-0.6, 0.0, 0.6):
            d.polygon([(cx + s * (x - 0.12), cy - s * 0.35), (cx + s * (x + 0.12), cy - s * 0.35), (cx + s * (x - 0.05), cy + s * 0.1),
                       (cx + s * (x - 0.29), cy + s * 0.1)], fill=colour)
        for x in (-0.7, 0.7):
            d.rectangle([cx + s * x - s * 0.08, cy + s * 0.1, cx + s * x + s * 0.08, cy + s * 0.9], fill=ink)
    elif kind == "eye":
        d.chord([cx - s * 0.95, cy - s * 0.75, cx + s * 0.95, cy + s * 0.75], 200, 340, fill=ink)
        d.chord([cx - s * 0.95, cy - s * 0.75, cx + s * 0.95, cy + s * 0.75], 20, 160, fill=ink)
        d.polygon([(cx - s * 0.95, cy), (cx - s * 0.6, cy - s * 0.42), (cx + s * 0.6, cy - s * 0.42), (cx + s * 0.95, cy),
                   (cx + s * 0.6, cy + s * 0.42), (cx - s * 0.6, cy + s * 0.42)], fill=ink)
        d.ellipse([cx - s * 0.33, cy - s * 0.33, cx + s * 0.33, cy + s * 0.33], fill=colour)
        d.ellipse([cx - s * 0.14, cy - s * 0.14, cx + s * 0.14, cy + s * 0.14], fill=ink)
    elif kind == "up":
        d.line([cx - s * 0.85, cy + s * 0.6, cx - s * 0.3, cy + s * 0.05, cx + s * 0.1, cy + s * 0.35, cx + s * 0.75, cy - s * 0.4],
               fill=ink, width=w + 3, joint="curve")
        d.polygon([(cx + s * 0.95, cy - s * 0.65), (cx + s * 0.45, cy - s * 0.55), (cx + s * 0.85, cy - s * 0.15)], fill=ink)
    elif kind == "unplug":
        d.rounded_rectangle([cx - s * 0.95, cy - s * 0.3, cx - s * 0.25, cy + s * 0.3], radius=int(s * 0.1), fill=ink)
        for y in (-0.15, 0.15):
            d.line([cx - s * 0.25, cy + s * y, cx - s * 0.05, cy + s * y], fill=ink, width=max(3, w - 1))
        d.rounded_rectangle([cx + s * 0.25, cy - s * 0.3, cx + s * 0.95, cy + s * 0.3], radius=int(s * 0.1), outline=ink, width=w)
        for (a, b) in (((-0.1, -0.75), (0.05, -0.45)), ((0.1, 0.45), (-0.05, 0.75))):
            d.line([cx + s * a[0], cy + s * a[1], cx + s * b[0], cy + s * b[1]], fill=ink, width=max(3, w - 1))
    elif kind == "upload":
        d.rounded_rectangle([cx - s * 0.5, cy - s * 0.9, cx + s * 0.5, cy + s * 0.9], radius=int(s * 0.15), outline=ink, width=w)
        d.line([cx, cy + s * 0.45, cx, cy - s * 0.4], fill=ink, width=w + 2)
        d.polygon([(cx - s * 0.3, cy - s * 0.15), (cx + s * 0.3, cy - s * 0.15), (cx, cy - s * 0.55)], fill=ink)
    elif kind == "company":
        d.rectangle([cx - s * 0.6, cy - s * 0.9, cx + s * 0.25, cy + s * 0.85], outline=ink, width=w)
        d.rectangle([cx + s * 0.25, cy - s * 0.3, cx + s * 0.8, cy + s * 0.85], outline=ink, width=w)
        for gx in (-0.38, -0.08):
            for gy in (-0.6, -0.3, 0.0, 0.3):
                d.rectangle([cx + s * gx - s * 0.08, cy + s * gy - s * 0.08, cx + s * gx + s * 0.08, cy + s * gy + s * 0.08], fill=ink)
        d.rectangle([cx - s * 0.3, cy + s * 0.55, cx - s * 0.05, cy + s * 0.85], fill=ink)
    else:  # question
        f = V.font(int(r * 1.3), bold=True)
        d.text((cx, cy + r * 0.05), "?", font=f, fill=ink, anchor="mm")


def kenya(d, box, lit, accent, muted):
    """Kenya's counties fitted into box (x0, y0, x1, y1); counties in `lit` filled with the accent."""
    shapes = counties()
    xs = [x for rings in shapes.values() for r in rings for x, _ in r]
    ys = [y for rings in shapes.values() for r in rings for _, y in r]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    x0, y0, x1, y1 = box
    k = min((x1 - x0) / (maxx - minx), (y1 - y0) / (maxy - miny))
    ox = x0 + ((x1 - x0) - (maxx - minx) * k) / 2
    oy = y0 + ((y1 - y0) - (maxy - miny) * k) / 2
    pt = lambda x, y: (ox + (x - minx) * k, oy + (maxy - y) * k)
    for name, rings in shapes.items():
        on = name in lit
        for r in rings:
            d.polygon([pt(x, y) for x, y in r], fill=accent if on else muted, outline=("#FFFFFF" if THEME is not THEMES["dark"] else "#0A0A0A") if on else None)
    pts = [pt(x, y) for name in lit if name in shapes for r in shapes[name] for x, y in r]
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)) if pts else None


def pull_quote(text):
    """For a long line with nothing to highlight: its shortest sentence, if that is short, or its opening words."""
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    best = min(sents, key=words_of) if sents else text
    if words_of(best) <= SHORT_LINE:
        return best
    return " ".join(best.split()[:9]).rstrip(",;:") + "…"


def bold(size):
    return V.font(size, bold=True)


def words_lit(d, text, lit, x, y, width, height, accent):
    """A short line in big bold words; the words that matter turn to the accent colour once said."""
    spans = [(s, e) for _, s, e, _ in lit]
    toks = [(m.group(0), any(m.start() < e and m.end() > s for s, e in spans)) for m in re.finditer(r"\S+", text)]
    for size in range(60, 22, -4):
        f = bold(size)
        sp = d.textlength(" ", font=f)
        rows, cur, cw = [], [], 0
        for w, on in toks:
            tw = d.textlength(w, font=f)
            if cur and cw + sp + tw > width:
                rows.append(cur)
                cur, cw = [], 0
            cur.append((w, on, tw))
            cw += (sp if cw else 0) + tw
        if cur:
            rows.append(cur)
        if len(rows) * size * 1.2 <= height:
            break
    for row in rows:
        xx = x
        for w, on, tw in row:
            d.text((xx, y), w, font=f, fill=accent if on else THEME["text"])
            xx += tw + sp
        y += int(size * 1.2)


def chip(d, label, ic, x, y, size, accent, ink, newest, width, label_fill=None):
    """One fact: its icon in a disc, then the words; the newest sits on a filled bar."""
    f = bold(size)
    while d.textlength(label, font=f) > width - size * 1.9 and size > 28:
        size -= 4
        f = bold(size)
    h = int(size * 1.34)
    r = h // 2
    tw = d.textlength(label, font=f)
    if newest:
        d.rounded_rectangle([x, y, x + h + tw + size * 0.7, y + h], radius=r, fill=accent)
        icon(d, ic, x + r, y + r, r - 5, ink, accent)
        d.text((x + h + size * 0.25, y + r), label, font=f, fill=ink, anchor="lm")
    else:
        icon(d, ic, x + r, y + r, r - 5, accent, ink)
        d.text((x + h + size * 0.25, y + r), label, font=f, fill=label_fill or accent, anchor="lm")
    return h


# Editors' logos and pictures (assets/chanzo_logos), used in place of a drawn icon. By the fact's words (any case), and
# by kind of icon for the election-technology picture.
LOGO_DIR = ROOT / "assets" / "chanzo_logos"
LOGOS = {"iebc": "iebc.png", "laxton": "laxton.png", "smartmatic": "smartmatic.png", "miru systems": "miru.png", "miru": "miru.png",
         "carter center": "carter-center.png", "the carter center": "carter-center.png",
         "public procurement administrative review board": "ppra.png", "procurement review board": "ppra.png",
         "ppra": "ppra.png", "ppard": "ppra.png", "pparb": "ppra.png"}
KIND_LOGOS = {"chip": "election-technology.png"}
LOGO_PATTERNS = [   # however the body is named, in either language
    (r"(?i)review board|\bbodi ya mapitio|\bPPA?RB\b|\bPPRA\b|procurement (?:administrative )?(?:review )?board", "ppra.png"),
    (r"(?i)^(?:the )?supreme court$|^mahakama ya juu$", "supreme-court.png"),
    (r"(?i)^(?:the )?(?:high court|court of appeal)$|^mahakama (?:kuu|ya rufaa)$", "high-court.png"),
]


@lru_cache(maxsize=32)
def logo_image(name):
    try:
        return Image.open(LOGO_DIR / name).convert("RGBA")
    except Exception:
        return None


# Other names for a file in the logo folder: the words on screen -> the file's name as said.
LOGO_ALIASES = {"polisi": "police", "national police service": "police", "kenya police": "police", "kenya news agency": "kna",
                "idara ya uhamiaji": "immigration dept", "state department": "immigration dept",
                "state department for immigration": "immigration dept", "immigration department": "immigration dept",
                "ati act": "caj", "sheria ya ati": "caj", "commission on administrative justice": "caj", "ombudsman": "caj",
                "bunge": "parliament", "parliament of kenya": "parliament", "huduma centre": "huduma", "huduma centres": "huduma",
                "huduma namba": "huduma", "eu election observation mission": "eu eom", "office of the auditor general": "auditor general",
                "auditor general": "auditor general", "african union": "au", "united democratic alliance": "uda",
                "orange democratic movement": "odm", "democracy for citizens party": "dcp", "linda mwananchi": "lmm",
                "linda mwananchi movement": "lmm", "jubilee party": "jubilee", "wiper democratic movement": "wiper",
                "wiper patriotic front": "wiper", "the kenya news agency": "kna"}
FLAG_DIR = ROOT / "assets" / "chanzo_flags"
FLAGS = {"dr congo": "cd", "drc": "cd", "democratic republic of the congo": "cd", "congo": "cg", "iraq": "iq", "philippines": "ph",
         "ufilipino": "ph", "south korea": "kr", "korea kusini": "kr", "korea": "kr", "uganda": "ug", "tanzania": "tz", "rwanda": "rw",
         "burundi": "bi", "ethiopia": "et", "somalia": "so", "south sudan": "ss", "sudan kusini": "ss", "sudan": "sd", "nigeria": "ng",
         "ghana": "gh", "zambia": "zm", "malawi": "mw", "zimbabwe": "zw", "mozambique": "mz", "msumbiji": "mz", "south africa": "za",
         "afrika kusini": "za", "senegal": "sn", "ivory coast": "ci", "côte d'ivoire": "ci", "cameroon": "cm", "egypt": "eg",
         "misri": "eg", "india": "in", "brazil": "br", "indonesia": "id", "mexico": "mx", "united states": "us", "usa": "us",
         "marekani": "us", "united kingdom": "gb", "uingereza": "gb", "britain": "gb", "germany": "de", "ujerumani": "de",
         "france": "fr", "ufaransa": "fr", "china": "cn", "uchina": "cn", "estonia": "ee", "namibia": "na", "botswana": "bw",
         "liberia": "lr", "sierra leone": "sl", "gambia": "gm", "madagascar": "mg", "tunisia": "tn", "morocco": "ma",
         "venezuela": "ve", "bolivia": "bo", "peru": "pe", "argentina": "ar", "japan": "jp", "japani": "jp"}


def flag_for(label):
    code = FLAGS.get(label.lower().strip())
    return logo_image_at(FLAG_DIR, code + ".png") if code else None


@lru_cache(maxsize=64)
def logo_image_at(folder, name):
    try:
        return Image.open(folder / name).convert("RGBA")
    except Exception:
        return None


@lru_cache(maxsize=1)
def logo_files():
    """Every picture in the logo folder by its name as said: "KNA.png" -> "kna", "national-police-service.png" ->
    "national police service". A file named like the words on screen is used with no code change."""
    try:
        return {re.sub(r"[-_]+", " ", f.stem).lower().strip(): f.name for f in LOGO_DIR.iterdir()
                if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")}
    except Exception:
        return {}


def logo_for(label, ic):
    key = re.sub(r"\s*-\s*", " ", label.lower().strip())
    name = LOGOS.get(key) or logo_files().get(key) or logo_files().get(LOGO_ALIASES.get(key, "")) or next((f for pat, f in LOGO_PATTERNS if re.search(pat, label)), None) \
        or KIND_LOGOS.get(ic)
    return logo_image(name) if name else None


def draw_logo(d, logo, cx, cy, rr):
    """A logo on a white rounded card about the size of an icon disc, centred on (cx, cy)."""
    w = h = int(rr * 2)
    if logo.width > logo.height * 1.2:              # wide logos get a wider card
        w = int(rr * 2.6)
    d.rounded_rectangle([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], radius=int(rr * 0.28), fill="#FFFFFF",
                        outline="#E3E5E2", width=2)
    pad = rr * 0.18
    im = logo.copy()
    im.thumbnail((int(w - 2 * pad), int(h - 2 * pad)), Image.LANCZOS)
    d._image.paste(im, (int(cx - im.width / 2), int(cy - im.height / 2)), im)


def beat(d, label, ic, cx, cy, accent, ink, word_fill, pop=False, size=104, r=118, width=900, row=False, left=None):
    """One fact, alone on screen: a big icon disc and the word, bold. pop: the moment it comes in, a touch bigger.
    row: icon on the left of the word (for tight spaces); otherwise the icon sits above the word."""
    k = 1.14 if pop else 1.0
    r, size = int(r * k), int(size * k)
    room = width - (2 * r + 30 if row else 0)
    start = size
    for size in range(start, 23, -4):  # one line if it fits big enough; else two lines, still big
        f = bold(size)
        if d.textlength(label, font=f) <= room:
            lines = [label]
            break
        lines = V.wrap(d, label, f, room)
        if len(lines) <= 2 and size <= start * 0.8 and all(d.textlength(x, font=f) <= room for x in lines):
            break
    lines = lines[:2]
    lh = int(size * 1.08)
    logo = logo_for(label, ic)
    flag = flag_for(label) if ic == "globe" and logo is None else None
    if flag is not None:              # a country: its flag, on a thin frame, in place of the globe
        def disc(xc, yc, rr, *_):
            fw, fh = int(rr * 2.3), int(rr * 2.3 * 0.75)
            im = flag.resize((fw, fh), Image.LANCZOS)
            d.rectangle([xc - fw / 2 - 3, yc - fh / 2 - 3, xc + fw / 2 + 2, yc + fh / 2 + 2], fill="#D9DCD8")
            d._image.paste(im, (int(xc - fw / 2), int(yc - fh / 2)), im)
    elif logo is not None:            # the editors' logo or picture, in place of the drawn icon
        def disc(xc, yc, rr, *_):
            draw_logo(d, logo, xc, yc, rr)
    elif ic == "county":              # a county: Kenya with that county lit, in place of the disc
        def disc(xc, yc, rr, *_):
            muted = "#2E5443" if word_fill.upper() in ("#F4EFE6", "#FFFFFF") else "#DADDD8"
            c = kenya(d, (xc - rr * 1.05, yc - rr * 1.15, xc + rr * 1.05, yc + rr * 0.95), {ALIAS.get(label, label)}, accent, muted)
            if c:                     # the county is small on a map of Kenya: ring it and pin it
                q = max(10, rr * 0.22)
                d.ellipse([c[0] - q, c[1] - q, c[0] + q, c[1] + q], outline=accent, width=max(3, int(rr / 18)))
                d.ellipse([c[0] - q * 0.35, c[1] - q * 0.35, c[0] + q * 0.35, c[1] + q * 0.35], fill=accent)
    else:
        def disc(xc, yc, rr, *_):
            icon(d, ic, xc, yc, rr, accent, ink)
    if row:
        tw = max(d.textlength(x, font=f) for x in lines)
        x0 = left if left is not None else cx - (2 * r + 30 + tw) / 2
        disc(x0 + r, cy, r)
        y0 = cy - lh * len(lines) / 2 + lh / 2
        for i, x in enumerate(lines):
            d.text((x0 + 2 * r + 30, y0 + i * lh), x, font=f, fill=word_fill, anchor="lm")
    else:
        disc(cx, cy - size * 0.55, r)
        for i, x in enumerate(lines):
            d.text((cx, cy + r * 0.62 + size * 0.1 + i * lh), x, font=f, fill=word_fill, anchor="mt")


def chip_stack(d, chips, x, y, width, height, accent, ink, pop=False):
    """The facts said so far in a line, one under another, the latest on its bar (a touch bigger as it comes in)."""
    if not chips:
        return
    shown = chips[-4:]
    size = {1: 76, 2: 72, 3: 64}.get(len(shown), 56)
    gap = int(size * 0.32)
    for i, (label, _, _, ic) in enumerate(shown):
        newest = i == len(shown) - 1
        s = int(size * 1.12) if newest and pop else size
        y += chip(d, label, ic, x, y, s, accent, ink, newest, width) + gap


def chip_flow(d, chips, x, y, width, bottom, size, accent, ink, pop=False):
    """Facts side by side, wrapping, for the verdict card; the oldest give way when they do not fit."""
    while chips:
        rows, cx, cy = [], x, y
        for i, (label, _, _, ic) in enumerate(chips):
            s = int(size * 1.1) if pop and i == len(chips) - 1 else size
            w = int(s * 1.34) + d.textlength(label, font=bold(s)) + s * 0.7
            if cx > x and cx + w > x + width:
                cx, cy = x, cy + int(size * 1.34) + 14
            rows.append((label, ic, cx, cy, s, i == len(chips) - 1))
            cx += w + 16
        if cy + size * 1.34 <= bottom:
            break
        chips = chips[1:]
    for label, ic, cx, cy, s, newest in rows if chips else []:
        chip(d, label, ic, cx, cy, s, accent, ink, newest, width, THEME["text"])


def scene_line(path, speaker, text, section, pal, lang, label, step=0, vis=None, hl=None, lit=None, pop=False):
    """One spoken line: speaker, the words that matter (lit as they are said, lit = how many so far) and a picture."""
    bg, band, accent, on_accent = pal
    im = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(im)
    # a soft diagonal band that moves a little from card to card, so cuts feel alive without motion
    off = (step % 5) * 40
    d.polygon([(760 + off, 0), (W, 0), (W, H), (520 + off, H)], fill=band)
    for i, c in enumerate(("#000000", "#C8102E", "#00663C")):      # the flag stripe
        d.rectangle([i * W // 3, 0, (i + 1) * W // 3, 7], fill=c)
    try:
        ic = Image.open(V.ICON).convert("RGBA").resize((56, 56))
        im.paste(ic, (48, 34), ic)
    except Exception:
        pass
    d.text((116, 36), "Chanzo?", font=V.font(32, serif=True), fill=THEME["text"])
    d.text((118, 74), label, font=V.font(17), fill=THEME["sub"])
    sec = nice(section) if section else ""
    if sec:
        fs = V.font(18, bold=True)
        tw = d.textlength(sec.upper(), font=fs)
        d.rounded_rectangle([W - 48 - tw - 32, 40, W - 48, 76], radius=18, fill=accent)
        d.text((W - 48 - tw - 16, 47), sec.upper(), font=fs, fill=on_accent)
    colour, name = SPEAKER.get(speaker, ("#5B6F7A", speaker))
    fs = V.font(20, bold=True)
    tw = d.textlength(name, font=fs)
    d.rounded_rectangle([48, 128, 48 + tw + 58, 166], radius=19, fill=colour)
    d.ellipse([58, 137, 78, 157], outline="#F4EFE6", width=3)        # a small mic head
    d.text((88, 134), name, font=fs, fill="#F4EFE6")

    kind, data = vis if vis is not None else visual(text)
    tx1 = 690 if kind else W - 48
    hl = highlights(text) if hl is None else hl
    lit = len(hl) if lit is None else lit
    ink = on_accent if THEME is not THEMES["dark"] else bg
    if words_of(text) > SHORT_LINE and hl:
        if lit:                                   # the latest fact said, alone, centre stage
            label_, _, _, ic = hl[lit - 1]
            beat(d, label_, ic, W // 2, 385, accent, ink, THEME["text"], pop, width=W - 160)
            d.rectangle([48, 590, W - 48, 591], fill=THEME["rule"])
            im.save(path)
            return
        if kind:                                  # before the first fact: the line's picture, centre stage
            pic = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            draw_visual(ImageDraw.Draw(pic), kind, data, lang, bg, accent, on_accent)
            layer = pic.crop((720, 110, 1260, 590))
            im.paste(layer, (W // 2 - 270, 110), layer)
        d.rectangle([48, 590, W - 48, 591], fill=THEME["rule"])
        im.save(path)
        return
    if words_of(text) <= SHORT_LINE or not hl:
        say = text if (words_of(text) <= SHORT_LINE or hl or section == "OUTRO") else pull_quote(text)   # the outro's credits, whole
        words_lit(d, say, [h for h in hl[:lit]] if say == text else [], 48, 190, tx1 - 48, 380, accent)
    draw_visual(d, kind, data, lang, bg, accent, on_accent)
    d.rectangle([48, 590, W - 48, 591], fill=THEME["rule"])
    im.save(path)


def draw_visual(d, kind, data, lang, bg, accent, on_accent):
    """The picture on the right of a line card: map, big number, calendar, hurdles or an icon."""
    if kind == "map":
        quiet = THEME["quiet"] or tuple(int(a * 0.72 + b * 0.28) for a, b in zip(hexrgb(bg), hexrgb(THEME["text"])))
        kenya(d, (760, 118, W - 60, 540), set(data), accent, quiet)
        names = ", ".join(data[:4]) + ("…" if len(data) > 4 else "")
        d.text((990, 556), names, font=V.font(20, bold=True), fill=accent, anchor="ma")
    elif kind == "number":
        big, ctx = data
        fb = V.font(120 if len(big) <= 5 else 84 if len(big) <= 9 else 64, bold=True)
        d.text((990, 290), big, font=fb, fill=accent, anchor="mm")
        if ctx:
            fc, cl = V.fit(d, ctx, 420, 3, 26, 20)
            yy = 380
            for ln in cl:
                d.text((990, yy), ln, font=fc, fill=THEME["text"], anchor="ma")
                yy += int(fc.size * 1.3)
    elif kind == "date":
        calendar_card(d, data, lang, accent, on_accent)
    elif kind == "challenges":
        ink = on_accent if THEME is not THEMES["dark"] else bg
        spots = [(870, 225), (1110, 225), (870, 445), (1110, 445)][:len(data)] if len(data) > 2 else [(870, 320), (1110, 320)]
        for (cx, cy), k in zip(spots, data):
            icon(d, k, cx, cy, 78, accent, ink)
            d.text((cx, cy + 92), CH_LABEL["sw" if lang == "sw" else "en"][k], font=V.font(22, bold=True), fill=THEME["text"], anchor="ma")
    elif kind == "icon":
        icon(d, data, 990, 330, 140, accent, on_accent if THEME is not THEMES["dark"] else bg)


def sheet(d, x, y, w, day, month, lang, accent, on_accent):
    """One tear-off calendar page: the month on a coloured band, the day big below it."""
    h = int(w * 1.1)
    d.rounded_rectangle([x + 6, y + 8, x + w + 6, y + h + 8], radius=int(w * 0.09), fill=THEME["rule"])
    d.rounded_rectangle([x, y, x + w, y + h], radius=int(w * 0.09), fill="#FFFFFF", outline=THEME["rule"], width=2)
    band = int(h * 0.27)
    d.rounded_rectangle([x, y, x + w, y + band], radius=int(w * 0.09), fill=accent)
    d.rectangle([x, y + band - int(w * 0.09), x + w, y + band], fill=accent)
    mon = ABBR["sw" if lang == "sw" else "en"][month - 1]
    d.text((x + w / 2, y + band / 2), mon, font=V.font(int(band * 0.55), bold=True), fill=on_accent, anchor="mm")
    big = str(day) if day else mon
    d.text((x + w / 2, y + band + (h - band) / 2), big, font=V.font(int((h - band) * (0.62 if day else 0.4)), bold=True),
           fill="#1A1A1A", anchor="mm")
    for rx in (0.3, 0.7):                                   # the two rings at the top
        d.rounded_rectangle([x + w * rx - 6, y - 14, x + w * rx + 6, y + 16], radius=6, fill=THEME["text"])
    return h


def calendar_card(d, dv, lang, accent, on_accent):
    """A date to remember beside the words: one page, or two with an arrow for a range, and the year under them."""
    (d1, m1), to, year = dv["from"], dv["to"], dv["year"]
    if dv.get("weekday") and not to:
        wd = dv["weekday"]
        d.text((990, 150), (DAYS_SW.get(wd.lower(), wd.upper())), font=V.font(24, bold=True), fill=accent, anchor="mm")
    if to:
        h = sheet(d, 790, 215, 170, d1, m1, lang, accent, on_accent)
        sheet(d, 1020, 215, 170, to[0], to[1], lang, accent, on_accent)
        d.text((990, 215 + h / 2 + 10), "→", font=V.font(54, bold=True), fill=accent, anchor="mm")
        y = 215 + h + 44
    else:
        h = sheet(d, 880, 180, 220, d1, m1, lang, accent, on_accent)
        y = 180 + h + 40
    if year:
        d.text((990, y), str(year), font=V.font(52, bold=True), fill=THEME["text"], anchor="mm")


def scene_section(path, section, pal, label):
    """Between segments: the segment's name, big, on its own colours."""
    bg, band, accent, _ = pal
    im = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(im)
    d.polygon([(0, H), (W, 300), (W, H)], fill=band)
    try:
        ic = Image.open(V.ICON).convert("RGBA").resize((56, 56))
        im.paste(ic, (48, 34), ic)
    except Exception:
        pass
    d.text((116, 36), "Chanzo?", font=V.font(32, serif=True), fill=THEME["text"])
    d.text((118, 74), label, font=V.font(17), fill=THEME["sub"])
    d.rectangle([48, 250, 140, 258], fill=accent)
    f, lines = V.fit(d, nice(section), W - 96, 2, 88, 56, serif=True)
    y = 280
    for ln in lines:
        d.text((48, y), ln, font=f, fill=THEME["text"])
        y += int(f.size * 1.1)
    im.save(path)


ACRONYMS = ["ID", "IDs", "IEBC", "KNBS", "TIFA", "ELOG", "Gen Z", "ODPC", "NCIC", "MP", "MCA", "TV"]


def nice(section):
    """'WHERE THE ID ROAD BREAKS' -> 'Where the ID road breaks'."""
    s = section.strip().capitalize()
    for a in ACRONYMS:
        s = re.sub(r"(?i)(?<![A-Za-z])" + re.escape(a) + r"(?![A-Za-z])", a, s)
    return s


def wave_colour():
    return "0xF4EFE6" if THEME is THEMES["dark"] else "0x5E6B66"


def palette(i):
    pals = THEME["pals"]
    return pals[i % len(pals)]


def header(im, d, label):
    for i, c in enumerate(("#000000", "#C8102E", "#00663C")):      # the flag stripe
        d.rectangle([i * W // 3, 0, (i + 1) * W // 3, 7], fill=c)
    try:
        ic = Image.open(V.ICON).convert("RGBA").resize((56, 56))
        im.paste(ic, (48, 34), ic)
    except Exception:
        pass
    d.text((116, 36), "Chanzo?", font=V.font(32, serif=True), fill=THEME["text"])
    d.text((118, 74), label, font=V.font(17), fill=THEME["sub"])


def scene_title(path, title, kicker, lang, label):
    bg, band, accent, _ = palette(0)
    im = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(im)
    d.polygon([(820, 0), (W, 0), (W, H), (600, H)], fill=band)
    header(im, d, label)
    try:
        big = Image.open(V.ICON).convert("RGBA").resize((300, 300))
        im.paste(big, (W - 380, 170), big)
    except Exception:
        pass
    d.text((48, 200), kicker, font=V.font(24, bold=True), fill="#C8102E")
    f, lines = V.fit(d, title, 700, 3, 64, 40, serif=True)
    y = 242
    for ln in lines:
        d.text((48, y), ln, font=f, fill=THEME["text"])
        y += int(f.size * 1.16)
    d.text((48, min(y + 26, 540)), V.TXT[lang]["ask"], font=V.font(30, bold=True), fill=accent)
    im.save(path)


def scene_verdict(path, claim, verdict, evidence, lang, label, hl=None, pop=False):
    """The verdict at the buzzer: the word, the claim, and, instead of a paragraph of evidence, the facts FACTCHEKA
    gives as they are said (hl: the ones said so far). With hl None the evidence is shown as text (the clip style)."""
    bg, band = "#FFFFFF", "#F5F5F3"
    v = V.VERDICT.get(verdict, V.VERDICT["UNVERIFIED"])
    word = v.get(lang) or v["en"]
    im = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 14, H], fill=v["colour"])
    header(im, d, label)
    f = V.font(56 if len(word) <= 10 else 44, bold=True)
    tw = d.textlength(word, font=f)
    d.rounded_rectangle([48, 128, 48 + tw + 56, 128 + f.size + 36], radius=20, fill=v["colour"])
    d.text((76, 144), word, font=f, fill="#1C1B17" if verdict == "MISLEADING" else "#FFFFFF")
    y = 128 + f.size + 66
    if claim:
        d.text((48, y), V.TXT[lang]["claim"], font=V.font(20, bold=True), fill=THEME["sub"])
        fc, cl = V.fit(d, f"“{claim}”", W - 96, 2, 32, 24, serif=True)
        y += 30
        for ln in cl:
            d.text((48, y), ln, font=fc, fill=THEME["text"])
            y += int(fc.size * 1.22)
        y += 18
    on = "#1C1B17" if verdict == "MISLEADING" else "#FFFFFF"
    if verdict in ("TRUE", "FALSE"):                 # drawn: the font has no tick or cross
        icon(d, "check" if verdict == "TRUE" else "fake", W - 190, 440, 110, v["colour"], on)
    else:
        d.ellipse([W - 300, 330, W - 80, 550], fill=v["colour"])
        d.text((W - 190, 442), "!" if verdict == "MISLEADING" else "?", font=V.font(150, bold=True), fill=on, anchor="mm")
    if hl is not None:
        if hl:
            d.text((48, y), V.TXT[lang]["evidence"], font=V.font(20, bold=True), fill=THEME["sub"])
            ink = "#1C1B17" if verdict == "MISLEADING" else "#FFFFFF"
            label_, _, _, ic = hl[-1]
            beat(d, label_, ic, 0, (y + 34 + 585) // 2, v["colour"], ink, THEME["text"], pop,
                 size=72, r=64, width=W - 48 - 340, row=True, left=48)
        im.save(path)
        return
    d.text((48, y), V.TXT[lang]["evidence"], font=V.font(20, bold=True), fill=THEME["sub"])
    fe, el = V.fit(d, evidence or "", W - 420, max(2, (570 - y - 30) // 40), 32, 22)
    y += 32
    for ln in el:
        d.text((48, y), ln, font=fe, fill=THEME["text"])
        y += int(fe.size * 1.35)
    im.save(path)


def scene_end(path, lang, label):
    bg, band, accent, _ = palette(0)
    im = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(im)
    d.polygon([(0, H), (W, 360), (W, H)], fill=band)
    header(im, d, label)
    t = V.TXT[lang]
    d.text((48, 180), t["end1"], font=V.font(58, serif=True), fill=THEME["text"])
    fe, lines = V.fit(d, t["end2"], W - 96, 2, 32, 24)
    y = 270
    for ln in lines:
        d.text((48, y), ln, font=fe, fill=THEME["text"])
        y += int(fe.size * 1.3)
    d.text((48, y + 18), V.SITE, font=V.font(50, bold=True), fill=accent)
    d.text((48, 545), t["ai"], font=V.font(20), fill=THEME["sub"])
    im.save(path)


POP = 0.17          # seconds a new fact shows a touch bigger before it settles
MIN_STEP = 0.25     # seconds between two facts coming up


def said_at(hl, text, start, end):
    """When each highlight is heard: its place in the line, shared out over the line's time (speech runs evenly enough)."""
    n = max(len(text), 1)
    return [max(start, start + (end - start) * s / n - LEAD) for _, s, _, _ in hl]


def fact_frames(t0, end, items, draw):
    """Frames for one card while its facts come up: [(t, path)]. items: [(said at, fact)] in order; draw(facts, pop) -> path.
    Facts already said by t0 are there from the start; each later one pops in, then settles."""
    done = [f for at, f in items if at <= t0 + 0.05]
    frames = [(t0, draw(list(done), False))]
    for at, f in items:
        if at <= t0 + 0.05:
            continue
        at = max(at, frames[-1][0] + MIN_STEP)
        if at >= end - 0.15:
            break
        done.append(f)
        frames.append((at, draw(list(done), True)))
        if at + POP < end - 0.1:
            frames.append((at + POP, draw(list(done), False)))
    frames.sort(key=lambda x: x[0])
    out = []
    for t, p in frames:                      # a settle frame overtaken by the next pop gives way
        if out and t - out[-1][0] < 0.08:
            out[-1] = (out[-1][0], p)
        else:
            out.append((t, p))
    return out


def fresh(hl, seen, keep=False):
    """The facts of a line not already shown in its segment (IEBC once, not in every line). keep: a line coming back
    after the verdict card, whose facts were counted when it was first said."""
    out = [h for h in hl if keep or h[0].lower() not in seen]
    seen.update(h[0].lower() for h in hl)
    return out


def build(timeline, title, kicker, lang, label, claims, work):
    """timeline: time-ordered events (seconds, kind, data):
         (t, "intro", None) · (t, "section", (name, index)) · (t, "line", (speaker, text, section, index[, said from]))
         (t, "verdict", claim index) · (t, "vline", line) for a line spoken while the verdict card is up · (t, "outro", None)
    Returns [(start seconds, card path)] for render_scenes(): one card per event, and a new frame each time a fact is said."""
    work = Path(work)
    out, recent, used, shown = [], [], {}, {}      # shown: labels already put up in each segment, so none comes back
    cur_sec, past_verdict = None, False
    ends = [timeline[i + 1][0] if i + 1 < len(timeline) else timeline[i][0] + 6.0 for i in range(len(timeline))]

    def spoken_end(j):          # when a line spoken under the verdict card really ends (its re-entry after the hold is no end)
        k = next((k for k in range(j + 1, len(timeline)) if not (timeline[k][1] == "line" and len(timeline[k][2]) > 4)), None)
        return timeline[k][0] if k is not None else timeline[j][0] + 6.0
    for i, (t, kind, data) in enumerate(timeline):
        p = work / f"sc-{lang}-{i:03d}.png"
        frames = None
        if kind == "vline":
            continue                              # drawn on the verdict card
        if kind == "line" and len(data) > 4 and ends[i] - t < 1.2:
            continue                              # the rest of a line said under the verdict card: too short to cut to
        if kind == "line":
            sp, text, sec, idx = data[:4]
            start = data[4] if len(data) > 4 else t
            if sec != cur_sec:
                cur_sec, past_verdict = sec, False
            hl = [] if sec == "OUTRO" else \
                fresh(highlights(text, claim=sec.startswith("CLAIM") and not past_verdict), shown.setdefault(idx, set()), keep=len(data) > 4)
            options = visuals(text)
            if any(ic == "chart" for *_, ic in hl) and words_of(text) > SHORT_LINE:
                options = [v for v in options if v[0] != "number"]     # the figure is already up, big, on the left
            key = lambda v: (v[0], json.dumps(v[1], sort_keys=True, default=str))
            seen = [key(v) for v in recent]
            # a picture shown in the last four cards waits its turn; an icon already used three times gives way too
            spent = lambda v: v[0] == "icon" and used.get(v[1], 0) >= 3
            vis = next((v for v in options if key(v) not in seen and not spent(v)), None) \
                or next((v for v in options if key(v) not in seen[-1:] and (v[0] != "icon" or not spent(v))), None)
            if vis is None:                       # nothing fresh left: the mic, or the words alone
                vis = ("icon", "mic") if ("icon", "mic") not in recent[-1:] and not spent(("icon", "mic")) else (None, None)
            recent = (recent + [vis])[-4:]
            if vis[0] == "icon":
                used[vis[1]] = used.get(vis[1], 0) + 1
            times = said_at(hl, text, start, ends[i])
            n = [0]

            def draw(done, pop, p=p, sp=sp, text=text, sec=sec, idx=idx, hl=hl, vis=vis, step=i):
                q = p.with_name(f"{p.stem}-{n[0]:02d}.png")
                n[0] += 1
                scene_line(q, sp, text, sec, palette(idx), lang, label, step=step, vis=vis, hl=hl, lit=len(done), pop=pop)
                return q
            frames = fact_frames(t, ends[i], list(zip(times, hl)), draw)
        elif kind == "section":
            name, idx = data
            scene_section(p, name, palette(idx), label)
        elif kind == "verdict":
            past_verdict = True
            c = claims[data] if data is not None and data < len(claims) else {}
            pick = lambda k: (c.get(k + "_sw") if lang == "sw" and c.get(k + "_sw") else c.get(k, "")) or ""
            if THEME is THEMES["dark"]:
                V.land_verdict(p, c.get("verdict"), pick("evidence"), lang, label)
            else:
                items, j = [], i + 1               # the facts of the lines said while the card is up
                while j < len(timeline) and timeline[j][1] == "vline":
                    vt, _, ln = timeline[j]
                    vh = fresh(highlights(ln[1]), shown.setdefault(ln[3], set()))
                    items += list(zip(said_at(vh, ln[1], vt, spoken_end(j)), vh))
                    j += 1
                end = timeline[j][0] if j < len(timeline) else t + 8.0
                n = [0]

                def draw(done, pop, p=p, c=c, pick=pick):
                    q = p.with_name(f"{p.stem}-{n[0]:02d}.png")
                    n[0] += 1
                    seen, uniq = set(), []
                    for f in done:
                        if f[0].lower() not in seen:
                            seen.add(f[0].lower())
                            uniq.append(f)
                    scene_verdict(q, pick("claim"), c.get("verdict"), pick("evidence"), lang, label, hl=uniq, pop=pop)
                    return q
                frames = fact_frames(t, end, items, draw)
        elif kind == "outro":
            (V.land_end if THEME is THEMES["dark"] else scene_end)(p, lang, label)
        else:
            if THEME is THEMES["dark"]:
                V.land_title(p, title, kicker, lang, label)
            else:
                scene_title(p, title, kicker, lang, label)
        frames = frames or [(t, p)]
        t0, p0 = frames[0]
        if out and abs(t0 - out[-1][0]) < 0.4:      # two events at the same moment: keep the later card
            out[-1] = (out[-1][0], p0)
        else:
            out.append((max(0.0, t0), p0))
        out += [(ft, fp) for ft, fp in frames[1:] if ft > out[-1][0]]
    if out:
        out[0] = (0.0, out[0][1])
    return out
