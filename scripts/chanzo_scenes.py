"""Scenes for the Chanzo? episode video (16:9): one card per spoken line, so the screen moves with the conversation.

Each card shows who is speaking, the words being said, and one visual picked from the line itself:
  - a big number, when the line quotes a figure ("55%", "1.2 million", "asilimia 40");
  - a map of Kenya with the counties or regions it names lit up;
  - an icon for what the line is about (ID card, ballot box, chart, phone, protest, calendar, question).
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
ICONS = [
    ("id", r"(?i)\bIDs?\b|kitambulisho|vitambulisho|identity card|huduma"),
    ("ballot", r"(?i)regist|\bvot|IEBC|\bkura\b|kujiandikisha|kupiga kura|ballot|polling|uchaguzi|election"),
    ("chart", r"(?i)survey|\bdata\b|KNBS|statistic|takwimu|utafiti|figures|numbers|idadi"),
    ("phone", r"(?i)WhatsApp|TikTok|\bX\b|social media|online|mtandao|Facebook|Instagram|video|post"),
    ("protest", r"(?i)protest|maandamano|Gen ?Z|pledge|ahadi|streets|mitaa"),
    ("calendar", r"(?i)deadline|\bdate\b|tarehe|Friday|Ijumaa|\bweek|wiki|month|mwezi|2027"),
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
            "sita": 6, "saba": 7, "nane": 8, "tisa": 9}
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


def visuals(text):
    """Every visual that fits a line, best first: ("map", [counties]) / ("number", (big, context)) / ("icon", name)."""
    out = []
    p = places(text)
    if p:
        out.append(("map", p))
    n = number(text)
    if n:
        out.append(("number", n))
    out += [("icon", name) for name, pat in ICONS if re.search(pat, text)]
    if "?" in text:
        out.append(("icon", "question"))
    return out


def visual(text):
    """The best visual for a line, or (None, None)."""
    v = visuals(text)
    return v[0] if v else (None, None)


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


def scene_line(path, speaker, text, section, pal, lang, label, step=0, vis=None):
    """One spoken line: speaker, words, and the visual picked from the line."""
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
    f, lines = V.fit(d, text, tx1 - 48, 8, 40, 24, serif=True)
    y = 190
    for ln in lines:
        d.text((48, y), ln, font=f, fill=THEME["text"])
        y += int(f.size * 1.22)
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
    elif kind == "icon":
        icon(d, data, 990, 330, 140, accent, on_accent if THEME is not THEMES["dark"] else bg)
    d.rectangle([48, 590, W - 48, 591], fill=THEME["rule"])
    im.save(path)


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


def scene_verdict(path, claim, verdict, evidence, lang, label):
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
    sym = {"FALSE": "✕", "MISLEADING": "!", "TRUE": "✓"}.get(verdict, "?")
    d.ellipse([W - 300, 330, W - 80, 550], fill=v["colour"])
    d.text((W - 190, 442), sym, font=V.font(150, bold=True), fill="#1C1B17" if verdict == "MISLEADING" else "#FFFFFF", anchor="mm")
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


def build(timeline, title, kicker, lang, label, claims, work):
    """timeline: time-ordered events (seconds, kind, data):
         (t, "intro", None) · (t, "section", (name, index)) · (t, "line", (speaker, text, section, index))
         (t, "verdict", claim index) · (t, "outro", None)
    Returns [(start seconds, card path)] for render_scenes()."""
    work = Path(work)
    out, last = [], None
    for i, (t, kind, data) in enumerate(timeline):
        p = work / f"sc-{lang}-{i:03d}.png"
        if kind == "line":
            sp, text, sec, idx = data
            options = visuals(text)
            vis = next((v for v in options if v != last), None)        # never the same picture twice in a row
            if vis is None:
                vis = ("icon", "mic") if last != ("icon", "mic") else (None, None)
            last = vis
            scene_line(p, sp, text, sec, palette(idx), lang, label, step=i, vis=vis)
        elif kind == "section":
            name, idx = data
            scene_section(p, name, palette(idx), label)
        elif kind == "verdict":
            c = claims[data] if data is not None and data < len(claims) else {}
            pick = lambda k: (c.get(k + "_sw") if lang == "sw" and c.get(k + "_sw") else c.get(k, "")) or ""
            if THEME is THEMES["dark"]:
                V.land_verdict(p, c.get("verdict"), pick("evidence"), lang, label)
            else:
                scene_verdict(p, pick("claim"), c.get("verdict"), pick("evidence"), lang, label)
        elif kind == "outro":
            (V.land_end if THEME is THEMES["dark"] else scene_end)(p, lang, label)
        else:
            if THEME is THEMES["dark"]:
                V.land_title(p, title, kicker, lang, label)
            else:
                scene_title(p, title, kicker, lang, label)
        if out and abs(t - out[-1][0]) < 0.4:      # two events at the same moment: keep the later card
            out[-1] = (out[-1][0], p)
        else:
            out.append((max(0.0, t), p))
    if out:
        out[0] = (0.0, out[0][1])
    return out
