"""Parse IEBC polling-station schedules out of Kenya Gazette / IEBC notice PDFs.

The 2022 schedule layout (Gazette, "POLLING STATIONS FOR THE ... GENERAL ELECTION") has columns:
  County Code | County Name | Const. Code | Constituency Name | CAW Code | CAW Name |
  Registration Centre Code | Registration Centre Name | Polling Station Code | Polling Station Name | Registered Voters
Polling station codes appear either as the full 15-digit code or as a 2-digit stream number.

parse_pdf() tries table extraction first and falls back to line-by-line text matching.
Each returned row: code (15 digits), name, ward_code, centre_code (13 digits), voters (int or None).
"""
import re

CODE = {"county": r"\d{3}", "const": r"\d{3}", "caw": r"\d{4}", "centre": r"\d{3}"}
LINE = re.compile(
    r"^(?P<county>\d{3})\s+(?P<county_name>.+?)\s+(?P<const>\d{3})\s+(?P<const_name>.+?)\s+"
    r"(?P<caw>\d{4})\s+(?P<caw_name>.+?)\s+(?P<centre>\d{3})\s+(?P<centre_name>.+?)\s+"
    r"(?P<ps>\d{15}|\d{2})\s+(?P<ps_name>.+?)(?:\s+(?P<voters>[\d,]+))?$")


def _clean(s):
    return " ".join(str(s or "").split())


def _row(county, const, caw, centre, ps, name, voters):
    ps = re.sub(r"\D", "", ps)
    if len(ps) == 2:
        ps = f"{county}{const}{caw}{centre}{ps}"
    if len(ps) != 15:
        return None
    v = re.sub(r"\D", "", str(voters or ""))
    return {"code": ps, "name": _clean(name), "ward_code": caw, "centre_code": ps[:13], "voters": int(v) if v else None}


def _from_table_row(cells):
    c = [_clean(x) for x in cells]
    if len(c) < 10:
        return None
    if not (re.fullmatch(r"\d{3}", c[0]) and re.fullmatch(r"\d{3}", c[2]) and re.fullmatch(r"\d{4}", c[4])
            and re.fullmatch(r"\d{3}", c[6]) and re.fullmatch(r"\d{15}|\d{2}", c[8])):
        return None
    return _row(c[0], c[2], c[4], c[6], c[8], c[9], c[10] if len(c) > 10 else None)


def parse_text(text):
    out = []
    for line in text.splitlines():
        m = LINE.match(_clean(line))
        if m:
            r = _row(m["county"], m["const"], m["caw"], m["centre"], m["ps"], m["ps_name"], m["voters"])
            if r:
                out.append(r)
    return out


def parse_pdf(path):
    import pdfplumber
    rows, text = [], []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            for t in page.extract_tables() or []:
                for cells in t:
                    r = _from_table_row(cells)
                    if r:
                        rows.append(r)
            text.append(page.extract_text() or "")
    if not rows:
        rows = parse_text("\n".join(text))
    seen, uniq = set(), []
    for r in rows:
        if r["code"] not in seen:
            seen.add(r["code"]); uniq.append(r)
    return uniq, "\n".join(text)


def classify(text):
    """Rough label for a notice, from its first pages of text."""
    t = text[:20000].upper()
    if "POLLING STATIONS FOR THE" in t or ("POLLING STATION CODE" in t and "REGISTERED VOTERS" in t):
        return "polling_stations"
    if "REGISTRATION CENTRE" in t and "VOTER REGISTRATION" in t:
        return "registration_centres"
    if "REGISTER OF VOTERS" in t:
        return "register"
    if "TALLYING CENTRE" in t:
        return "tallying_centres"
    if "FORM 34" in t or "RESULTS" in t and "PRESIDENTIAL" in t:
        return "results"
    return "other"
