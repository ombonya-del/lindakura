#!/usr/bin/env python3
"""Chanzo? episodes: draft a script from checked claims, then voice it with the AI cast.

    python3 scripts/chanzo_episode.py draft <episode id>
    python3 scripts/chanzo_episode.py voice <episode id>     # reuses lines already recorded
    python3 scripts/chanzo_episode.py revoice <episode id>   # records every line again

Needs SUPABASE_URL, SUPABASE_SERVICE_KEY, OPENAI_API_KEY (draft) and ELEVENLABS_API_KEY (voice).
Started from the admin app through chanzo-episode.yml. The log is public: it prints counts and
timings only, never script text.

Script format (what editors see and edit in the admin app):

    TITLE: Is the register rigged?
    ## INTRO
    CHANZO: Karibu kwa Chanzo? ...
    FACTCHEKA: ...
    ## CLAIM 1
    CHANZO: ...
    [BUZZER]
    FACTCHEKA: ...
    ## DEBATE
    ## OUTRO

CLAIM n matches the n-th claim in the episode; each CLAIM section also becomes a 60-90 second clip.
"""
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import chanzo_video  # noqa: E402  (clip videos; voicing goes on without them)
    import chanzo_scenes  # noqa: E402  (the episode video's cards)
except ImportError:
    chanzo_video = chanzo_scenes = None

# Voices are set up exactly like the Imaarisha podcast's final builds; see supabase/functions/_shared/chanzo_voice.json
# (shared with the chanzo-voice-sample Edge Function, so samples sound like the episode).
VOICE_CFG = json.loads((Path(__file__).resolve().parent.parent / "supabase" / "functions" / "_shared" / "chanzo_voice.json").read_text())
VOICES = VOICE_CFG["voices"]                                   # ElevenLabs voice IDs (not secret)
VOICE_FALLBACK = VOICE_CFG["fallback_model"]


def setup_of(name):
    """'podcast' or 'inuka' (see chanzo_voice.json); anything else means the default."""
    return VOICE_CFG["setups"].get(name or "", VOICE_CFG["setups"][VOICE_CFG["default_setup"]])
TAG_RE = re.compile(r"\[[^\]]*\]\s*")


def say_as(text, lang, speaker=""):
    """The podcast's pronunciation tweaks (imaarisha_dialogue.say_as): "SPEAKER::word" entries apply to that speaker
    and win over plain ones; the longest match wins; a key starting with "=" matches the whole word only."""
    tweaks = VOICE_CFG["say_as"].get(lang, {})
    whole = {k.split("::", 1)[-1][1:] for k in tweaks if k.split("::", 1)[-1].startswith("=")}
    scoped = {k.split("::", 1)[1]: v for k, v in tweaks.items() if "::" in k and k.split("::", 1)[0] == speaker}
    general = {k: v for k, v in tweaks.items() if "::" not in k and k not in scoped}
    for table in (scoped, general):
        if table:
            table = {k.lstrip("="): v for k, v in table.items()}
            keys = sorted(table, key=len, reverse=True)
            pat = re.compile("|".join((r"(?<![\w'-])" + re.escape(k) + r"(?![\w'-])") if k in whole else re.escape(k) for k in keys))
            text = pat.sub(lambda m: table[m.group(0)], text)
    return text


def voiced_line(speaker, text, lang, setup=None):
    """What the voice hears: pronunciation tweaks (not in English for the InukaPamoja setup), then the character's
    delivery cue (podcast) or the accent direction (InukaPamoja). Very short lines get neither: it can be read aloud."""
    st = setup or setup_of("")
    t = text if lang == "en" and not st["respell_en"] else say_as(text, lang, speaker)
    tag = VOICE_CFG["tags"].get(lang, {}).get(speaker) if st["cues"] else st["direction"]
    return f"{tag} {t}" if tag and len(TAG_RE.sub("", t).split()) >= VOICE_CFG["min_tag_words"] else t


SCRIPT_MODEL = os.environ.get("CHANZO_SCRIPT_MODEL", "gpt-4o")
DISCLOSURE = {
    "en": "Before we start: Chanzo? uses AI voices. Every verdict is checked and approved by our editors at the·lu·thi.",
    "sw": "Kabla hatujaanza: Chanzo? hutumia sauti za AI. Kila uamuzi huhakikiwa na kuidhinishwa na wahariri wetu wa the·lu·thi.",
}
CLIP_TAG = {
    "en": "That was Chanzo?, with AI voices, checked by the·lu·thi editors. Heard something? Send it to us in KuraMaisha.",
    "sw": "Hiyo ilikuwa Chanzo?, kwa sauti za AI, zilizohakikiwa na wahariri wa the·lu·thi. Umesikia jambo? Tutumie kupitia KuraMaisha.",
    "sheng": "Hiyo ni Chanzo?, na sauti za AI, imechekiwa na ma-editor wa the·lu·thi. Umeskia kitu? Tutumie kwa KuraMaisha.",
}
# Sheng: the Kiswahili-based everyday speech of young Nairobians, with English mixed in. Adapted from UkweliSRHR.
SHENG_RULES = """Write in SHENG, not English. Sheng here means the everyday Kiswahili-based way young people in Nairobi
talk, with English words mixed in where they naturally are (e.g. "Kama umeskia hii story, usiforward tu, check kwanza
kama ni ya ukweli."). Kiswahili grammar and connecting words (kama, lakini, kwa sababu, ndio, sahii, aje, poa) must
carry the sentences; do NOT write English sentences with a few Sheng words added. Keep it respectful and clear, no crude
slang, and never mock anyone. Keep election terms precise (IEBC, KIEMS, Form 34A, register, polling station, verdict
words) and explain them simply. Translate everything into Sheng even though the claims are given in English."""
SHENG_PROMPT = """You write short clips for "Chanzo?" ("Source?"), a strictly non-partisan Kenyan election fact-check show,
for young people to share on WhatsApp and TikTok. Two AI characters speak:
- CHANZO, the host: young, warm, quick. Reads the claim, then challenges it: "Chanzo?"
- FACTCHEKA (Miss FactCheka), the fact-checker: calm, precise. Gives the verdict and the evidence.

{rules}

Write ONE clip per claim below, about 130 words each (60 to 90 seconds), each making sense on its own.
Use ONLY the claims, verdicts and evidence given. Do not add facts, figures, dates or names. Rate claims, never people. Say the year with every date from 2027 on ("Monday, the eleventh of January 2027"; Kiswahili "tarehe kumi na moja Januari 2027"), so a listener never has to guess which year.
Never say or imply which party or candidate to support. Do not mention that the voices are AI; that line is added.

Format, exactly, one spoken line per line:
## CLAIM 1
CHANZO: <the claim, then "Chanzo?">
[BUZZER]
FACTCHEKA: <the verdict first, then the evidence, then what to do>
... one ## CLAIM section per claim, numbered in the order given. Nothing else.

CLAIMS:
{claims}
"""
VERDICT_WORDS = {"FALSE": "false", "MISLEADING": "misleading", "TRUE": "true", "UNVERIFIED": "not yet verified"}
WORDS_TARGET = 1150  # about 8 minutes of speech
BULLETIN_WORDS = 380  # election week's daily bulletin: about 3 minutes
BULLETIN_NOTE = """
THIS IS A SHORT DAILY BULLETIN for election week, not a full episode. These limits replace the lengths above:
about {words} words in total (about 3 minutes); INTRO under 40 words; each CLAIM about 110 words (it must still work as
a clip on its own); no DEBATE section; OUTRO under 30 words, reminding listeners to send claims and to rely only on
IEBC's official results. If there are more than three claims, keep each one shorter. Calm, clear, no hype."""
DESK = Path(__file__).resolve().parent.parent / "data" / "chanzo" / "episodes.json"

PROMPT = """You write scripts for "Chanzo?" ("Source?"), a weekly, strictly non-partisan Kenyan election fact-check show.
Two AI characters speak:
- CHANZO, the host: young, warm, quick, sounds like a Nairobi radio host. Reads each claim, then challenges it: "Chanzo?"
- FACTCHEKA (Miss FactCheka), the fact-checker: calm, precise, a little dry. Gives the verdict and the evidence.

Write the episode in {language}. {lang_note}
Length: about {words} words of speech in total (about 8 minutes).

Use ONLY the claims, verdicts and evidence given below. Do not add facts, figures, dates or names that are not given. Say the year with every date from 2027 on ("Monday, the eleventh of January 2027"; Kiswahili "tarehe kumi na moja Januari 2027"), so a listener never has to guess which year.
Never say or imply which party or candidate to support. Rate claims, never people. Do not name private individuals.
Name the organisation behind each finding where the evidence names it (for example "Africa Check found..."). A closing
line crediting today's sources is added automatically; do not write one.
Do not mention that the voices are AI; that line is added automatically.

Structure, using exactly these headings and line prefixes, one spoken line per line:
TITLE: <a short, catchy episode title>
## INTRO
(CHANZO welcomes listeners{intro_number} and previews the claims; under 120 words)
## CLAIM 1
(CHANZO reads the claim and asks "Chanzo?"; then a line with only [BUZZER];
 FACTCHEKA gives the verdict in the first sentence, explains the evidence simply, and says what listeners can do;
 about 200 words; it must make sense on its own as a 60-90 second clip)
... one section per claim, numbered in the order given ...
## DEBATE
(only if debate points are given: present the question fairly, with the points different sides make; no verdict)
## OUTRO
(CHANZO invites listeners to send claims through the Chanzo? tab in KuraMaisha, as a voice note or in writing; under 80 words)

Every spoken line starts with "CHANZO: " or "FACTCHEKA: ". Short sentences that sound natural aloud. No stage directions.

CLAIMS:
{claims}

DEBATE POINTS:
{debate}
"""
LANG = {
    "en": ("English", "Plain Kenyan English. A few Kiswahili greetings are fine."),
    "sw": ("Kiswahili", "Natural spoken Kiswahili, as heard on Kenyan radio, not a word-for-word translation. "
                        "Keep IEBC, KuraMaisha, Chanzo? and FactCheka as they are."),
}


def http(method, url, headers=None, data=None, timeout=120):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


# ---------- the script format ----------
def parse(script):
    """Text -> {"title", "sections": [{"name", "lines": [(speaker, text)]}]}. Raises ValueError on a bad line."""
    title, sections = "", []
    for n, raw in enumerate(script.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if line.upper().startswith("TITLE:"):
            title = line.split(":", 1)[1].strip()
        elif line.startswith("## "):
            sections.append({"name": line[3:].strip().upper(), "lines": []})
        elif line.upper() == "[BUZZER]":
            if not sections:
                raise ValueError(f"line {n}: [BUZZER] before the first ## heading")
            sections[-1]["lines"].append(("BUZZER", ""))
        else:
            m = re.match(r"^(CHANZO|FACTCHEKA)\s*:\s*(.+)$", line, re.I)
            if not m:
                raise ValueError(f"line {n}: start it with CHANZO: or FACTCHEKA:")
            if not sections:
                raise ValueError(f"line {n}: put it under a ## heading")
            sections[-1]["lines"].append((m.group(1).upper(), m.group(2).strip()))
    if not any(s["name"].startswith("CLAIM") for s in sections):
        raise ValueError("the script has no ## CLAIM section")
    return {"title": title, "sections": sections}


def ensure_disclosure(script, lang):
    """The AI-voices line always opens the episode, whatever the draft or the editor wrote."""
    if DISCLOSURE[lang] in script:
        return script
    lines = script.splitlines()
    for i, line in enumerate(lines):
        if line.strip().upper() == "## INTRO":
            lines.insert(i + 1, "CHANZO: " + DISCLOSURE[lang])
            return "\n".join(lines)
    return f"## INTRO\nCHANZO: {DISCLOSURE[lang]}\n" + script


CREDITS_FILE = Path(__file__).resolve().parent.parent / "data" / "credits.json"
CREDIT_LINE = {
    "en": "Today's sources: {names}. Thank you to them. The links are in KuraMaisha.",
    "sw": "Vyanzo vya leo: {names}. Asanteni. Viungo viko KuraMaisha.",
}
AND = {"en": "and", "sw": "na"}


def claim_brief(i, c):
    """One claim for the script prompt: verdict and evidence, plus the full fact-check where Claude researched it (who
    found what, and what couldn't be confirmed), so the script can name its sources and stay honest about the gaps."""
    out = (f"{i}. Claim: {c['claim']}\n   Verdict: {VERDICT_WORDS.get(c.get('verdict'), c.get('verdict'))}\n"
           f"   Evidence: {c.get('evidence') or '(none given)'}")
    src = [s for s in (c.get("sources") or []) if isinstance(s, dict)][:5]
    if src:
        out += "\n   Sources: " + "; ".join(" - ".join(x for x in (s.get("publisher"), s.get("title"), s.get("date")) if x) for s in src)
    elif c.get("source_name"):
        out += f"\n   Fact-checked by: {c['source_name']}"
    if c.get("unconfirmed"):
        out += f"\n   Not yet confirmed (say so, don't fill the gap): {c['unconfirmed']}"
    return out


def eleven_refusal(e):
    """A plain reason, for the admin app, when ElevenLabs refuses the key."""
    try:
        d = json.loads(e.read() or b"{}").get("detail") or {}
    except Exception:  # noqa: BLE001
        d = {}
    status = (d.get("status") if isinstance(d, dict) else "") or ""
    reasons = {
        "quota_exceeded": "the ElevenLabs account has run out of credits. Top it up (or wait for the monthly reset), then press Voice it again",
        "invalid_api_key": "ElevenLabs doesn't recognise the key in GitHub (ELEVENLABS_API_KEY): it may have been deleted or mistyped",
        "missing_permissions": "the ElevenLabs key isn't allowed to make speech. In ElevenLabs, give the key the Text to Speech permission (and Voices: read)",
        "detected_unusual_activity": "ElevenLabs has paused the free tier for this account; a paid plan is needed",
    }
    why = reasons.get(status) or (f"ElevenLabs refused the key ({e.code}{', ' + status if status else ''})")
    return why


def short_name(name):
    """'Kenya National Bureau of Statistics (KNBS)' -> 'KNBS'; 'Politikali Konekted (hosted by ...)' -> 'Politikali Konekted'."""
    m = re.search(r"\(([A-Z][A-Za-z-]{1,10})\)$", name)
    return m.group(1) if m else re.sub(r"\s*\(.*\)$", "", name)


def source_names(claims, debate, credits=None):
    """The organisations behind an episode's evidence and debate point, from data/credits.json, in order of first use."""
    try:
        credits = credits or json.loads(CREDITS_FILE.read_text())
    except Exception:
        return []
    by_domain = {d: i["name"] for g in credits["groups"] for i in g["items"] for d in i["domains"]}
    names = [i["name"] for g in credits["groups"] for i in g["items"]]
    out = []
    for c in claims:
        for u in [c.get("evidence_url")] + [x.get("url") for x in (c.get("sources") or []) if isinstance(x, dict)]:
            host = re.sub(r"^www\.", "", re.sub(r"^https?://([^/]+).*$", r"\1", u or ""))
            hit = next((n for d, n in by_domain.items() if host and (host == d or host.endswith("." + d))), None)
            if hit and hit not in out:
                out.append(hit)
    for d in debate:
        src = (d.get("source") or "").lower()
        hit = next((n for n in names if src and (src in n.lower() or n.lower().startswith(src))), None)
        if hit and hit not in out:
            out.append(hit)
    return [short_name(n) for n in out]


def add_credits(script, names, lang):
    """Open the OUTRO with a line crediting today's sources (once). No names, no line."""
    if not names or CREDIT_LINE[lang].split(":")[0] in script:
        return script
    joined = names[0] if len(names) == 1 else ", ".join(names[:-1]) + f" {AND[lang]} " + names[-1]
    line = "CHANZO: " + CREDIT_LINE[lang].format(names=joined)
    lines = script.splitlines()
    for i, l in enumerate(lines):
        if l.strip().upper() == "## OUTRO":
            lines.insert(i + 1, line)
            return "\n".join(lines)
    return script.rstrip() + "\n## OUTRO\n" + line


def words(script):
    return sum(len(t.split()) for s in parse(script)["sections"] for _, t in s["lines"])


class Studio:
    def __init__(self, sb_url, sb_key, openai_key="", eleven_key="", fetch=http):
        self.sb, self.key, self.oa, self.xi, self.fetch = sb_url.rstrip("/"), sb_key, openai_key, eleven_key, fetch
        self.tts_calls = 0
        self.setup = setup_of("")
        self.fresh = False   # True: record every line again (Re-record voices); False: reuse lines already recorded
        self.reused = 0

    # ---------- Supabase ----------
    def _h(self, extra=None):
        h = {"apikey": self.key, "Authorization": "Bearer " + self.key}
        h.update(extra or {})
        return h

    def episode(self, eid):
        rows = json.loads(self.fetch("GET", f"{self.sb}/rest/v1/chanzo_episodes?id=eq.{urllib.parse.quote(eid)}&select=*", self._h()))
        if not rows:
            raise SystemExit("Episode not found")
        return rows[0]

    def save(self, eid, values):
        self.fetch("PATCH", f"{self.sb}/rest/v1/chanzo_episodes?id=eq.{urllib.parse.quote(eid)}",
                   self._h({"Content-Type": "application/json", "Prefer": "return=minimal"}), json.dumps(values).encode())

    def upload(self, path, blob, mime="audio/mpeg"):
        self.fetch("POST", f"{self.sb}/storage/v1/object/chanzo-episodes/{urllib.parse.quote(path)}",
                   self._h({"Content-Type": mime, "x-upsert": "true"}), blob, timeout=300)

    # ---------- drafting ----------
    def write(self, lang, claims, debate, kind="episode", number=None):
        lines = [claim_brief(i, c) for i, c in enumerate(claims, 1)]
        deb = "\n".join(f"- {d['title'].get(lang) or d['title']['en']} (from: {d['source']}). Context: {d['why'].get(lang) or d['why']['en']}"
                        for d in debate) or "(none)"
        name, note = LANG[lang]
        bulletin = kind == "bulletin"
        intro_number = ""
        if number and not bulletin:          # the hosts name the episode, as the titles, cards and captions do
            intro_number = (f' to Episode {number} ("Welcome to Chanzo?, episode {number}")' if lang == "en" else
                            f' to kipindi namba {number}, said in Kiswahili words (for example "Karibu Chanzo?, kipindi cha pili" '
                            f'for 2, "kipindi cha tatu" for 3)')
        prompt = PROMPT.format(intro_number=intro_number, language=name, lang_note=note, words=BULLETIN_WORDS if bulletin else WORDS_TARGET,
                               claims="\n".join(lines), debate="(none)" if bulletin else deb)
        if bulletin:
            prompt += BULLETIN_NOTE.format(words=BULLETIN_WORDS)
        body = {"model": SCRIPT_MODEL, "temperature": 0.6, "messages": [{"role": "user", "content": prompt}]}
        out = self.fetch("POST", "https://api.openai.com/v1/chat/completions",
                         {"Authorization": "Bearer " + self.oa, "Content-Type": "application/json"}, json.dumps(body).encode(), timeout=240)
        text = json.loads(out)["choices"][0]["message"]["content"].strip()
        text = re.sub(r"^```\w*\n|\n```$", "", text)
        script = add_credits(ensure_disclosure(text, lang), source_names(claims, debate), lang)
        parsed = parse(script)
        n = sum(1 for s in parsed["sections"] if s["name"].startswith("CLAIM"))
        if n != len(claims):
            raise ValueError(f"the {name} draft has {n} claim sections for {len(claims)} claims")
        return parsed["title"], script

    def write_sheng(self, claims):
        lines = [f"{i}. Claim: {c['claim']}\n   Verdict: {VERDICT_WORDS.get(c.get('verdict'), c.get('verdict'))}\n"
                 f"   Evidence: {c.get('evidence') or '(none given)'}" for i, c in enumerate(claims, 1)]
        body = {"model": SCRIPT_MODEL, "temperature": 0.6, "messages": [{"role": "user", "content":
                SHENG_PROMPT.format(rules=SHENG_RULES, claims="\n".join(lines))}]}
        out = self.fetch("POST", "https://api.openai.com/v1/chat/completions",
                         {"Authorization": "Bearer " + self.oa, "Content-Type": "application/json"}, json.dumps(body).encode(), timeout=240)
        text = re.sub(r"^```\w*\n|\n```$", "", json.loads(out)["choices"][0]["message"]["content"].strip())
        n = sum(1 for sec in parse(text)["sections"] if sec["name"].startswith("CLAIM"))
        if n != len(claims):
            raise ValueError(f"the Sheng draft has {n} clips for {len(claims)} claims")
        return text

    def cards_sw(self, claims):
        """Kiswahili text for the claim cards in KuraMaisha. Editors can correct it in the admin app."""
        items = [{"n": i, "claim": c["claim"], "evidence": c.get("evidence") or ""} for i, c in enumerate(claims)]
        body = {"model": SCRIPT_MODEL, "temperature": 0.2, "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content":
                              "Translate each item's claim and evidence into natural, plain Kiswahili as used in Kenyan news. "
                              "Keep names, numbers, dates and IEBC exactly. Add nothing. Reply as JSON: "
                              '{"items":[{"n":0,"claim":"...","evidence":"..."}]}'},
                             {"role": "user", "content": json.dumps({"items": items}, ensure_ascii=False)}]}
        out = self.fetch("POST", "https://api.openai.com/v1/chat/completions",
                         {"Authorization": "Bearer " + self.oa, "Content-Type": "application/json"}, json.dumps(body).encode(), timeout=120)
        got = {x["n"]: x for x in json.loads(json.loads(out)["choices"][0]["message"]["content"]).get("items", [])}
        result = []
        for i, c in enumerate(claims):
            t = got.get(i, {})
            result.append({**c, "claim_sw": (t.get("claim") or "").strip()[:300] or None,
                           "evidence_sw": (t.get("evidence") or "").strip()[:1000] or None})
        return result

    def desk_item(self):
        """The debate points: up to two desk items editors put on the desk, oldest first (content watcher → admin app →
        Desk). Falls back to data/chanzo/episodes.json before the desk table exists."""
        try:
            rows = json.loads(self.fetch("GET", f"{self.sb}/rest/v1/chanzo_desk?select=id,url,source,title,published_on,question_en,question_sw,why_en,why_sw"
                                                "&status=eq.picked&order=picked_at.asc&limit=2", self._h()) or b"[]")
            return [{"id": r["id"], "url": r["url"], "source": r["source"], "date": r.get("published_on"),
                     "title": {"en": r["question_en"] or r["title"], "sw": r["question_sw"] or r["question_en"] or r["title"]},
                     "why": {"en": r.get("why_en") or "", "sw": r.get("why_sw") or r.get("why_en") or ""}} for r in rows]
        except Exception:
            try:
                return json.loads(DESK.read_text())["desk"][:1]
            except Exception:
                return []

    def draft(self, eid):
        ep = self.episode(eid)
        claims = ep["claims"]
        debate = self.desk_item()
        kind = ep.get("kind") or "episode"
        if kind == "bulletin":
            debate = []
        values = {"status": "ready", "error": None, "debate": debate}
        for lang in ("en", "sw"):
            title, script = self.write(lang, claims, debate, kind, ep.get("number"))
            values[f"title_{lang}"], values[f"script_{lang}"] = title, script
            print(f"Drafted {lang}: {words(script)} words, {len(claims)} claims")
        values["script_sheng"] = self.write_sheng(claims)
        print(f"Drafted Sheng clips: {len(claims)}")
        values["claims"] = self.cards_sw(claims)
        self.save(eid, values)

    # ---------- voicing ----------
    def kept(self, request, make):
        """Every recorded request is kept in the private bucket under _lines/, named by what was sent (voices, text,
        cue, model, setup). Voicing again reuses it, so a new sound kit or a re-mix costs no voice credits and keeps
        the same delivery. Re-record voices (self.fresh) records afresh and replaces it."""
        path = "_lines/" + hashlib.sha256(json.dumps(request, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:40] + ".mp3"
        if not self.fresh:
            try:
                audio = self.fetch("GET", f"{self.sb}/storage/v1/object/chanzo-episodes/{path}", self._h(), timeout=120)
                if audio and len(audio) > 1000:
                    self.reused += 1
                    return audio
            except Exception:
                pass   # not recorded yet
        audio = make()
        try:
            self.upload(path, audio)
        except Exception:
            pass       # keeping it is a saving, not a requirement
        return audio

    def dialogue(self, lines, lang):
        """Voice consecutive lines. Podcast setup: together (Text to Dialogue, tight pacing), so the characters react
        to each other. InukaPamoja setup: one line at a time (Text to Speech). Returns one or more MP3 parts."""
        st = self.setup
        if st["method"] == "speech":
            out = []
            for sp, t in lines:
                text = voiced_line(sp, t, lang, st)
                out.append(self.kept({"m": "speech", "model": st["model"], "voice": VOICES[sp], "text": text, "sim": st["similarity"].get(lang)},
                                     lambda sp=sp, text=text: self._speech(sp, text, lang)))
            self._groups = [[ln] for ln in lines]           # which script lines each part holds (for the episode video)
            return out
        inputs = [{"text": voiced_line(sp, t, lang, st), "voice_id": VOICES[sp]} for sp, t in lines]
        chunks, cur, n, groups, g = [], [], 0, [], []
        for i, ln in zip(inputs, lines):
            if cur and n + len(i["text"]) > VOICE_CFG["max_chars"]:
                chunks.append(cur)
                groups.append(g)
                cur, n, g = [], 0, []
            cur.append(i)
            g.append(ln)
            n += len(i["text"])
        if cur:
            chunks.append(cur)
            groups.append(g)
        self._groups = groups
        return [self.kept({"m": "dialogue", "model": st["model"], "inputs": c}, lambda c=c: self._dialogue(c)) for c in chunks]

    def _speech(self, speaker, text, lang):
        body = {"text": text}
        sim = self.setup["similarity"].get(lang)
        if sim is not None:
            body["voice_settings"] = {"similarity_boost": sim}   # otherwise the voice's own saved settings
        for m in dict.fromkeys([os.environ.get("CHANZO_VOICE_MODEL") or self.setup["model"], VOICE_FALLBACK]):
            try:
                self.tts_calls += 1
                return self.fetch("POST", f"https://api.elevenlabs.io/v1/text-to-speech/{VOICES[speaker]}?output_format=mp3_44100_128",
                                  {"xi-api-key": self.xi, "Content-Type": "application/json", "Accept": "audio/mpeg"},
                                  json.dumps({**body, "model_id": m}).encode(), timeout=180)
            except urllib.error.HTTPError as e:
                if e.code in (401, 402, 403):
                    raise RuntimeError(eleven_refusal(e)) from None
                if e.code in (400, 404, 422) and m != VOICE_FALLBACK:
                    print(f"  {m} refused a line ({e.code}); trying {VOICE_FALLBACK}", file=sys.stderr)
                    continue
                raise
        raise RuntimeError("no voice model worked")

    def _dialogue(self, inputs):
        for m in dict.fromkeys([os.environ.get("CHANZO_VOICE_MODEL") or self.setup["model"], VOICE_FALLBACK]):
            try:
                self.tts_calls += 1
                return self.fetch("POST", "https://api.elevenlabs.io/v1/text-to-dialogue?output_format=mp3_44100_128",
                                  {"xi-api-key": self.xi, "Content-Type": "application/json", "Accept": "audio/mpeg"},
                                  json.dumps({"inputs": inputs, "model_id": m}).encode(), timeout=240)
            except urllib.error.HTTPError as e:
                if e.code in (401, 402, 403):
                    raise RuntimeError(eleven_refusal(e)) from None
                if e.code in (400, 404, 422) and m != VOICE_FALLBACK:
                    print(f"  {m} refused a request ({e.code}); trying {VOICE_FALLBACK}", file=sys.stderr)
                    continue
                raise
        raise RuntimeError("no voice model worked")

    def section_audio(self, lines, lang, work, buzzer=None):
        """Files for one script section: each run of spoken lines voiced together, the verdict sound between runs."""
        files, run = [], []

        def flush():
            if run:
                k = hashlib.sha256(json.dumps([lang, self.setup["method"], run]).encode()).hexdigest()[:16]
                parts = self.dialogue(run, lang)
                groups = getattr(self, "_groups", None)
                for i, part in enumerate(parts):
                    f = work / f"{k}-{i}.mp3"
                    f.write_bytes(part)
                    files.append(f)
                    if groups and len(groups) == len(parts):
                        self.__dict__.setdefault("file_lines", {})[f] = groups[i]
                run.clear()
        for speaker, text in lines:
            if speaker == "BUZZER":
                flush()
                files.append(buzzer or work / "buzzer.mp3")
            else:
                run.append((speaker, text))
        flush()
        return files

    def tag_audio(self, lang, work):
        tag = work / f"tag-{lang}.mp3"
        if not tag.exists():
            tag.write_bytes(b"".join(self.dialogue([("FACTCHEKA", CLIP_TAG[lang])], lang)))
        return tag

    def load_kit(self, work):
        """The chosen sound-kit takes (admin app → Sound kit), evened out for mixing. Bumpers are cut from the opening
        tune. An empty kit means no music and the plain buzzer, as before."""
        try:
            rows = json.loads(self.fetch("GET", f"{self.sb}/rest/v1/chanzo_sounds?select=name,path&chosen=is.true", self._h()) or b"[]")
        except Exception:
            rows = []   # before the sound-kit migration
        kit = {}
        for r in rows:
            raw = work / f"kit-raw-{r['name']}.mp3"
            raw.write_bytes(self.fetch("GET", f"{self.sb}/storage/v1/object/chanzo-episodes/{r['path']}", self._h(), timeout=120))
            out = work / f"kit-{r['name']}.mp3"
            level = "-20" if r["name"].startswith("theme") else "-18"   # music sits a little under the voices
            self._ff("-i", str(raw), "-af", f"loudnorm=I={level}:TP=-2", "-ar", "44100", "-ac", "1", "-b:a", "128k", str(out))
            kit[r["name"]] = out
        if "theme_intro" in kit:
            self._ff("-i", str(kit["theme_intro"]), "-t", "3.5", "-af", "afade=t=out:st=2.7:d=0.8", "-ar", "44100", "-ac", "1", "-b:a", "128k", str(work / "kit-bumper.mp3"))
            kit["bumper"] = work / "kit-bumper.mp3"
        if kit:
            print(f"Sound kit: {', '.join(sorted(kit))}")
        return kit

    @staticmethod
    def _ff(*args):
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], check=True)

    @staticmethod
    def seconds(path):
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                             capture_output=True, text=True, check=True).stdout.strip()
        return round(float(out or 0), 1)

    def clip_video(self, eid, ep, audio, parts, buzzer, claim, lang, n, work):
        """The 9:16 video and the social post texts for one clip. A failure here never stops the voicing."""
        if chanzo_video is None or not chanzo_video.have_ffmpeg():
            return {}
        try:
            idx = parts.index(buzzer) if buzzer in parts else max(1, len(parts) // 2)
            reveal = sum(self.seconds(p) for p in parts[:idx]) + 0.35 * idx      # join() puts a 0.35 s gap between parts
            sw = lang in ("sw", "sheng")
            text = (claim.get("claim_sw") if sw else None) or claim.get("claim") or ""
            evidence = (claim.get("evidence_sw") if sw else None) or claim.get("evidence") or ""
            no = ep.get("number")
            label = {"en": f"Episode {no} · English", "sw": f"Kipindi {no} · Kiswahili", "sheng": f"Kipindi {no} · Sheng"}[lang]
            if ep.get("kind") == "bulletin":
                label = {"en": "Election bulletin", "sw": "Taarifa ya uchaguzi", "sheng": "Taarifa ya uchaguzi"}[lang]
            mp4 = work / f"video-{n}-{lang}.mp4"
            chanzo_video.render_clip(audio, mp4, text, claim.get("verdict") or "UNVERIFIED", evidence, lang, reveal, label, work,
                                     facts=self.clip_facts(parts, idx))
            path = f"{eid}/video-{n}-{lang}.mp4"
            self.upload(path, mp4.read_bytes(), "video/mp4")
            names = source_names([claim], [])
            src = ("Source: " if lang == "en" else "Chanzo: ") + ", ".join(names) if names else ""
            return {"video": path, "post": chanzo_video.post_texts(text, claim.get("verdict"), evidence, claim.get("evidence_url"),
                                                                    lang, no, src)}
        except Exception as e:      # counts and error types only in this public log
            print(f"Video {n}-{lang} failed: {type(e).__name__}", file=sys.stderr)
            return {}

    def clip_facts(self, parts, after):
        """The facts said in a clip, before and after the buzzer, with when: [(seconds, label, icon)], each label once.
        None when the lines of the parts are not known (the verdict card then shows the evidence as text)."""
        lines_of = getattr(self, "file_lines", {})
        if chanzo_scenes is None or not any(p in lines_of for p in parts):
            return None
        out, seen, at = [], set(), 0.0
        for j, p in enumerate(parts):            # join() puts a 0.35 s gap between parts
            secs = self.seconds(p)
            if j != after and p in lines_of:     # the claim as said before the buzzer, the facts after it
                group = lines_of[p]
                total = sum(len(t) for _, t in group) or 1
                t0 = at
                for _, text in group:
                    dur = secs * len(text) / total
                    hl = chanzo_scenes.highlights(text, claim=j < after)
                    for when, (label, _, _, ic) in zip(chanzo_scenes.said_at(hl, text, t0, t0 + dur), hl):
                        if label.lower() not in seen:
                            seen.add(label.lower())
                            out.append((when, label, ic))
                    t0 += dur
            at += secs + 0.35
        return out

    def scene_timeline(self, whole, starts, secs, marks):
        """Events for the episode video: a card per spoken line (time shared out by length within each voiced part),
        the segment's name over the music before it, the verdict at the buzzer, the title first and the end card last."""
        lines_of = getattr(self, "file_lines", {})
        sec_of = getattr(self, "file_section", {})
        verdict_at = {k: n for k, kind, n in marks if kind == "verdict"}
        tl, last_sec = [(0.0, "intro", None)], None
        for j, f in enumerate(whole):
            t0 = starts[j]
            if j in verdict_at:
                tl.append((t0, "verdict", verdict_at[j]))
                continue
            if f in lines_of:
                name, idx = sec_of.get(f, ("", 0))
                last_sec = idx
                group = lines_of[f]
                total = sum(len(t) for _, t in group) or 1
                for sp, text in group:
                    tl.append((t0, "line", (sp, text, name, idx)))
                    t0 += secs[f] * len(text) / total
                continue
            nxt = next((sec_of.get(g) for g in whole[j + 1:] if g in lines_of), None)
            if j and nxt and nxt[1] != last_sec:           # music before a new segment: show its name
                tl.append((t0, "section", nxt))
            elif j and not nxt:                             # closing music: the end card
                tl.append((t0, "outro", None))
        return self.hold_verdicts(tl)

    VERDICT_HOLD = 7.0      # seconds the verdict card stays up: the buzzer alone is about one second, too quick to read

    def hold_verdicts(self, tl, hold=None):
        """Keep each verdict card on screen while FACTCHEKA says the verdict: lines spoken within the hold become "vline"
        events, whose facts come up on the verdict card itself, and the line being spoken when the hold ends comes in
        then as its own card (carrying when it started, so its facts keep their timing). A new segment or the end card
        still comes in on time."""
        hold = self.VERDICT_HOLD if hold is None else hold
        out, until, waiting = [], None, None
        for ev in tl:
            t, kind, n = ev
            if until is not None and t >= until:
                if waiting:
                    out.append((until, "line", waiting))
                until, waiting = None, None
            if until is not None:
                if kind == "line":
                    out.append((t, "vline", n))
                    waiting = (*n[:4], t)
                    continue
                until, waiting = None, None          # a segment card, the end card or another verdict ends the hold
            out.append(ev)
            if kind == "verdict":
                until = t + hold
        if until is not None and waiting:
            out.append((until, "line", waiting))
        return out

    def episode_video(self, eid, ep, audio, whole, marks, lang, work):
        """The whole episode as a 16:9 video, cards timed to the script. A failure here never stops the voicing."""
        if chanzo_video is None or not chanzo_video.have_ffmpeg():
            return {}
        try:
            secs, at, starts = {}, 0.0, []
            for j, f in enumerate(whole):           # join() puts a 0.35 s gap between parts
                starts.append(at)
                secs[f] = secs.get(f) or self.seconds(f)
                at += secs[f] + 0.35
            timed = [(starts[k] if k < len(starts) else at, kind, n) for k, kind, n in marks]
            timeline = self.scene_timeline(whole, starts, secs, marks)
            no = ep.get("number")
            bulletin = ep.get("kind") == "bulletin"
            t = chanzo_video.EP_TXT[lang]
            kicker = t["bul"] if bulletin else f"{t['ep']} {no}"
            label = {"en": f"Episode {no} · English", "sw": f"Kipindi {no} · Kiswahili"}[lang]
            title = ep.get(f"title_{lang}") or ep.get("title_en") or "Chanzo?"
            mp4 = work / f"episode-{lang}.mp4"
            if chanzo_scenes and timeline:
                scenes = chanzo_scenes.build(timeline, title, kicker, lang, label, ep.get("claims") or [], work)
                chanzo_video.render_scenes(audio, mp4, scenes, work, chanzo_scenes.wave_colour())
            else:
                chanzo_video.render_episode(audio, mp4, title, kicker, lang, label, timed, ep.get("claims") or [], work)
            path = f"{eid}/episode-{lang}.mp4"
            self.upload(path, mp4.read_bytes(), "video/mp4")
            print(f"Episode video {lang}: {mp4.stat().st_size // 1_000_000} MB")
            return {f"video_{lang}": path}
        except Exception as e:      # error type only in this public log
            print(f"Episode video {lang} failed: {type(e).__name__}", file=sys.stderr)
            return {}

    def join(self, parts, out, work):
        """Join line files with short pauses, even out loudness, write one MP3."""
        lst = work / (out.stem + ".txt")
        gap = work / "gap.mp3"
        items = []
        for i, p in enumerate(parts):
            if i:
                items.append(gap)
            items.append(p)
        lst.write_text("".join(f"file '{p}'\n" for p in items))
        self._ff("-f", "concat", "-safe", "0", "-i", str(lst), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
                 "-ar", "44100", "-ac", "1", "-b:a", "96k", str(out))

    def voice(self, eid, videos_only=False):
        ep = self.episode(eid)
        self.setup = setup_of(ep.get("voice_setup"))
        print(f"Voice setup: {self.setup['label']}")
        if not shutil.which("ffmpeg"):
            raise SystemExit("ffmpeg is missing")
        work = Path(tempfile.mkdtemp(prefix="chanzo-"))
        self._ff("-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "0.35", "-b:a", "128k", str(work / "gap.mp3"))
        # The buzzer: two short falling tones, like a quiz-show "wrong answer".
        self._ff("-f", "lavfi", "-i", "sine=f=220:d=0.28", "-f", "lavfi", "-i", "sine=f=165:d=0.42",
                 "-filter_complex", "[0][1]concat=n=2:v=0:a=1,volume=0.5", "-ar", "44100", "-ac", "1", "-b:a", "128k", str(work / "buzzer.mp3"))
        values, clips = ({"error": None} if videos_only else {"status": "voiced", "error": None}), []
        kit = self.load_kit(work)
        bulletin = ep.get("kind") == "bulletin"

        def verdict_sound(n):
            c = ep["claims"][n] if n < len(ep["claims"]) else {}
            return kit.get("verdict_" + str(c.get("verdict") or "").lower())
        opener = [kit["bumper"] if bulletin else kit["theme_intro"]] if ("bumper" if bulletin else "theme_intro") in kit else []
        clip_open = [kit["bumper"]] if "bumper" in kit else []
        for lang in ("en", "sw"):
            script = ensure_disclosure(ep[f"script_{lang}"] or "", lang)
            whole, claim_no = list(opener), 0
            marks = [(0, "intro", None)]          # (position in whole, card, claim) for the episode video
            for i, sec in enumerate(parse(script)["sections"]):
                is_claim = sec["name"].startswith("CLAIM")
                if i and is_claim and ("reveal" in kit or "bumper" in kit):
                    whole.append(kit.get("reveal") or kit["bumper"])
                elif i and "bumper" in kit and sec["name"] != "OUTRO":
                    whole.append(kit["bumper"])
                bz = (verdict_sound(claim_no) or work / "buzzer.mp3") if is_claim else None
                files = self.section_audio(sec["lines"], lang, work, verdict_sound(claim_no) if is_claim else None)
                for f in files:
                    self.__dict__.setdefault("file_section", {})[f] = (sec["name"], i)
                if is_claim:
                    marks.append((len(whole), "claim", claim_no))
                    if bz in files:
                        marks.append((len(whole) + files.index(bz), "verdict", claim_no))
                elif sec["name"] == "OUTRO":
                    marks.append((len(whole), "outro", None))
                elif i:
                    marks.append((len(whole), "intro", None))
                whole += files
                if is_claim and files:
                    claim = ep["claims"][claim_no] if claim_no < len(ep["claims"]) else {}
                    claim_no += 1
                    out = work / f"clip-{claim_no}-{lang}.mp3"
                    self.join(clip_open + files + [self.tag_audio(lang, work)], out, work)
                    path = f"{eid}/clip-{claim_no}-{lang}.mp3"
                    self.upload(path, out.read_bytes())
                    bz = verdict_sound(claim_no - 1) or work / "buzzer.mp3"
                    clips.append({"claim_id": claim.get("id"), "n": claim_no, "lang": lang, "path": path, "seconds": self.seconds(out),
                                  **self.clip_video(eid, ep, out, clip_open + files, bz, claim, lang, claim_no, work)})
            if "theme_outro" in kit and not bulletin:
                whole.append(kit["theme_outro"])
            elif bulletin and "bumper" in kit:
                whole.append(kit["bumper"])
            out = work / f"episode-{lang}.mp3"
            self.join(whole, out, work)
            path = f"{eid}/episode-{lang}.mp3"
            self.upload(path, out.read_bytes())
            values[f"audio_{lang}"], values[f"duration_{lang}"] = path, self.seconds(out)
            values.update(self.episode_video(eid, ep, out, whole, marks, lang, work))
            print(f"Voiced {lang}: {values[f'duration_{lang}']} s, {claim_no} clips")
        # Sheng: clips only, one per claim, from the approved Sheng script.
        if (ep.get("script_sheng") or "").strip():
            claim_no = 0
            for sec in parse(ep["script_sheng"])["sections"]:
                if not sec["name"].startswith("CLAIM"):
                    continue
                files = self.section_audio(sec["lines"], "sheng", work, verdict_sound(claim_no))
                claim = ep["claims"][claim_no] if claim_no < len(ep["claims"]) else {}
                claim_no += 1
                out = work / f"clip-{claim_no}-sheng.mp3"
                self.join(clip_open + files + [self.tag_audio("sheng", work)], out, work)
                path = f"{eid}/clip-{claim_no}-sheng.mp3"
                self.upload(path, out.read_bytes())
                bz = verdict_sound(claim_no - 1) or work / "buzzer.mp3"
                clips.append({"claim_id": claim.get("id"), "n": claim_no, "lang": "sheng", "path": path, "seconds": self.seconds(out),
                              **self.clip_video(eid, ep, out, clip_open + files, bz, claim, "sheng", claim_no, work)})
            print(f"Voiced Sheng: {claim_no} clips")
        values["clips"] = clips
        if videos_only:     # the clips and the videos only; the published episode audio stays as it is
            values = {"clips": clips, "error": None, **{k: v for k, v in values.items() if k.startswith("video_")}}
        self.save(eid, values)
        made = sum(1 for c in clips if c.get("video"))
        print(f"Clip videos: {made} of {len(clips)}")
        out = os.environ.get("GITHUB_OUTPUT")
        if out:
            with open(out, "a") as f:
                f.write(f"published={'true' if ep.get('status') == 'published' else 'false'}\n")
        print(f"Voice requests: {self.tts_calls} recorded, {self.reused} reused")


def main(argv):
    if len(argv) != 3 or argv[1] not in ("draft", "voice", "revoice", "videos") or not re.fullmatch(r"[0-9a-f-]{36}", argv[2]):
        raise SystemExit(__doc__)
    action, eid = argv[1], argv[2]
    st = Studio(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"],
                os.environ.get("OPENAI_API_KEY", ""), os.environ.get("ELEVENLABS_API_KEY", ""))
    videos_only = action == "videos"
    if action == "revoice":
        st.fresh, action = True, "voice"
    elif videos_only:
        action = "voice"
    need = "OPENAI_API_KEY" if action == "draft" else "ELEVENLABS_API_KEY"
    try:
        if not os.environ.get(need):
            raise RuntimeError(f"{need} is not set in GitHub secrets")
        st.draft(eid) if action == "draft" else st.voice(eid, videos_only)
    except Exception as e:
        # Editors see this message in the admin app; keep it plain and free of script text.
        msg = f"{'Drafting' if action == 'draft' else 'Voicing'} failed: {type(e).__name__}"
        if isinstance(e, (ValueError, RuntimeError)):
            msg += f": {e}"
        elif isinstance(e, urllib.error.HTTPError):
            msg += f" {e.code} from {urllib.parse.urlparse(e.url).hostname}"
        st.save(eid, {"error": msg[:300]} if videos_only else {"status": "failed" if action == "draft" else "approved", "error": msg[:300]})
        print(msg, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv)
