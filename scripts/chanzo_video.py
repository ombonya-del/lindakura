#!/usr/bin/env python3
"""Chanzo? clip videos and social post texts.

Each claim clip becomes a 1080x1920 (9:16) MP4 for TikTok, Instagram Reels, YouTube Shorts and X: the claim card while
Chanzo reads it, the verdict card from the buzzer, an end card pointing to chanzo.theluthi.org, and a live waveform throughout.
Files stay under 3.8 MB so they can be uploaded through the browser. post_texts() writes the caption for each platform,
always with the AI-voices disclosure. Used by scripts/chanzo_episode.py (voicing) and scripts/chanzo_social.py
(release pack).
"""
import shutil
import subprocess
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "assets" / "fonts"
ICON = ROOT / "chanzo" / "icons" / "icon-512.png"
W, H = 1080, 1920
INK, CREAM, RED, GREEN, AMBER, STEEL = "#0F2A1E", "#F4EFE6", "#C8102E", "#00663C", "#E8A317", "#5B6F7A"
VERDICT = {
    "FALSE": {"en": "FALSE", "sw": "SI KWELI", "sheng": "SI UKWELI", "colour": RED},
    "MISLEADING": {"en": "MISLEADING", "sw": "INAPOTOSHA", "sheng": "INAPOTOSHA", "colour": AMBER},
    "TRUE": {"en": "TRUE", "sw": "KWELI", "sheng": "NI UKWELI", "colour": GREEN},
    "UNVERIFIED": {"en": "NOT YET VERIFIED", "sw": "HAIJATHIBITISHWA", "sheng": "HAIJATHIBITISHWA", "colour": STEEL},
}
TXT = {
    "en": {"claim": "THE CLAIM", "ask": "Chanzo? Who says so?", "evidence": "THE EVIDENCE", "end1": "Heard a claim?",
           "end2": "Send it in KuraMaisha: kuramaisha.theluthi.org. Every episode at", "ai": "AI voices · every verdict checked by the·lu·thi editors"},
    "sw": {"claim": "DAI", "ask": "Chanzo? Nani anasema?", "evidence": "USHAHIDI", "end1": "Umesikia dai?",
           "end2": "Litume kwenye KuraMaisha: kuramaisha.theluthi.org. Kila kipindi kwenye", "ai": "Sauti za AI · kila uamuzi umehakikiwa na wahariri wa the·lu·thi"},
}
TXT["sheng"] = {**TXT["sw"], "claim": "STORI", "ask": "Chanzo? Nani amesema?", "evidence": "UKWELI NI HUU",
                "end1": "Umeskia stori?", "end2": "Itume kwa KuraMaisha: kuramaisha.theluthi.org. Kila episode kwa"}
SITE = "chanzo.theluthi.org"
MAX_BYTES = 3_800_000


def font(size, serif=False, bold=False):
    f = ImageFont.truetype(str(FONTS / ("DMSerifDisplay-Regular.ttf" if serif else "DMSans-Variable.ttf")), size)
    if not serif:
        try:
            f.set_variation_by_axes([14, 800 if bold else 450])   # opsz, wght
        except Exception:
            pass
    return f


def wrap(draw, text, fnt, width):
    """Lines of text that fit width pixels."""
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=fnt) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def fit(draw, text, width, max_lines, start, smallest, serif=False):
    """The largest font size (down to smallest) at which text fits in max_lines; the text is cut if it never does."""
    size = start
    while True:
        f = font(size, serif=serif)
        lines = wrap(draw, text, f, width)
        if len(lines) <= max_lines or size <= smallest:
            if len(lines) > max_lines:
                lines = lines[:max_lines]
                lines[-1] = lines[-1].rstrip(".,;: ") + "…"
            return f, lines
        size -= 4


def base(label):
    im = Image.new("RGB", (W, H), INK)
    d = ImageDraw.Draw(im)
    try:
        icon = Image.open(ICON).convert("RGBA").resize((120, 120))
        im.paste(icon, (80, 96), icon)
    except Exception:
        pass
    d.text((228, 104), "Chanzo?", font=font(64, serif=True), fill=CREAM)
    d.text((230, 178), label, font=font(30), fill="#9FB5A8")
    d.rectangle([80, 1440, W - 80, 1442], fill="#2B4A3B")    # the waveform sits below this line
    return im, d


def card_claim(path, claim, lang, label, facts=None, pop=False):
    """The claim as said. With facts (timed, since 31 Dec 2026), the quote is smaller at the top and the words that
    matter come up under it, big and one at a time, as Chanzo says them."""
    im, d = base(label)
    t = TXT[lang]
    d.text((80, 360), t["claim"], font=font(34, bold=True), fill=RED)
    if facts is not None:
        f, lines = fit(d, f"“{claim}”", W - 160, 5, 54, 38, serif=True)
        y = 420
        for ln in lines:
            d.text((80, y), ln, font=f, fill=CREAM)
            y += int(f.size * 1.22)
        d.text((80, y + 24), t["ask"], font=font(40, bold=True), fill=AMBER)
        if facts:
            import chanzo_scenes as S
            lab, ic = facts[-1]
            S.beat(d, lab, ic, W // 2, max(y + 380, 1080), AMBER, INK, CREAM, pop, size=110, r=150, width=W - 140)
        im.save(path)
        return
    f, lines = fit(d, f"“{claim}”", W - 160, 9, 78, 46, serif=True)
    y = 430
    for ln in lines:
        d.text((80, y), ln, font=f, fill=CREAM)
        y += int(f.size * 1.22)
    d.text((80, min(y + 50, 1330)), t["ask"], font=font(44, bold=True), fill=AMBER)
    im.save(path)


def card_verdict(path, verdict, evidence, lang, label, facts=None, pop=False):
    """The verdict word, then either the facts said so far (facts: [(label, icon)], since 31 Dec 2026: big, bold, an
    icon each, popping in as FACTCHEKA says them) or, when no timing is known, the evidence as text."""
    im, d = base(label)
    t, v = TXT[lang], VERDICT.get(verdict, VERDICT["UNVERIFIED"])
    word = v.get(lang) or v["en"]
    f = font(110 if len(word) <= 10 else 84, bold=True)
    tw = d.textlength(word, font=f)
    d.rounded_rectangle([80, 330, 80 + tw + 80, 330 + f.size + 70], radius=28, fill=v["colour"])
    d.text((120, 362), word, font=f, fill=CREAM)
    y = 330 + f.size + 140
    if facts is not None:
        if facts:                          # only the latest fact, big, until the next one replaces it
            import chanzo_scenes as S      # here, not at the top: chanzo_scenes imports this module
            lab, ic = facts[-1]
            S.beat(d, lab, ic, W // 2, 960, v["colour"], "#1C1B17" if verdict == "MISLEADING" else "#FFFFFF", CREAM, pop,
                   size=120, r=170, width=W - 140)
        im.save(path)
        return
    d.text((80, y), t["evidence"], font=font(34, bold=True), fill="#9FB5A8")
    fe, lines = fit(d, evidence, W - 160, 12, 50, 34)
    y += 64
    for ln in lines:
        d.text((80, y), ln, font=fe, fill=CREAM)
        y += int(fe.size * 1.35)
    im.save(path)


def card_end(path, lang, label):
    im, d = base(label)
    t = TXT[lang]
    d.text((80, 560), t["end1"], font=font(84, serif=True), fill=CREAM)
    fe, lines = fit(d, t["end2"], W - 160, 3, 54, 40)
    y = 700
    for ln in lines:
        d.text((80, y), ln, font=fe, fill=CREAM)
        y += int(fe.size * 1.3)
    d.text((80, y + 40), SITE, font=font(72, bold=True), fill=AMBER)
    fa, al = fit(d, t["ai"], W - 160, 2, 32, 26)
    y = 1240
    for ln in al:
        d.text((80, y), ln, font=fa, fill="#9FB5A8")
        y += 44
    im.save(path)


def ffprobe_seconds(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout.strip()
    return float(out)


def render_clip(audio, out, claim, verdict, evidence, lang, reveal, label, work, facts=None):
    """audio: the clip's MP3. reveal: seconds into the audio where the buzzer sounds (the verdict card appears).
    facts: [(seconds into the audio, label, icon)] said after the buzzer; each pops up on the verdict card when it is said.
    Without facts the verdict card shows the evidence as text."""
    work = Path(work)
    total = ffprobe_seconds(audio)
    reveal = max(1.0, min(reveal, total - 1.0))
    end = 3.0
    a, b, c = work / "card-claim.png", work / "card-verdict.png", work / "card-end.png"
    card_claim(a, claim, lang, label)
    card_end(c, lang, label)
    if facts is not None:
        import chanzo_scenes as S
        n = [0]

        def draw(done, pop):
            q = work / f"card-verdict-{n[0]:02d}.png"
            n[0] += 1
            card_verdict(q, verdict, evidence, lang, label, facts=[(lab, ic) for lab, ic in done], pop=pop)
            return q

        def draw_claim(done, pop):
            q = work / f"card-claim-{n[0]:02d}.png"
            n[0] += 1
            card_claim(q, claim, lang, label, facts=[(lab, ic) for lab, ic in done], pop=pop)
            return q
        before = [(t, (lab, ic)) for t, lab, ic in facts if t < reveal - 0.3]
        after = [(t, (lab, ic)) for t, lab, ic in facts if t >= reveal - 0.3]
        frames = S.fact_frames(0.0, reveal, before, draw_claim) + S.fact_frames(reveal, total, after, draw) + [(total, c)]
        lst = work / "clip-frames.txt"
        with open(lst, "w") as fh:
            for (t, p), nxt in zip(frames, [x[0] for x in frames[1:]] + [total + end]):
                fh.write(f"file '{Path(p).resolve()}'\nduration {max(nxt - t, 0.05):.3f}\n")
            fh.write(f"file '{Path(frames[-1][1]).resolve()}'\n")
        for crf in (30, 34, 38):
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(audio),
                            "-filter_complex",
                            "[0]fps=24,format=yuv420p[bg];"
                            "[1]aformat=channel_layouts=mono,showwaves=s=920x300:mode=cline:rate=24:colors=0xF4EFE6,format=rgba,"
                            "colorkey=0x000000:0.1:0.0[w];"
                            f"[bg][w]overlay=80:1470:enable='lt(t,{total:.3f})'[v];"
                            f"[1]apad=pad_dur={end}[a]",
                            "-map", "[v]", "-map", "[a]", "-t", f"{total + end:.3f}",
                            "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-crf", str(crf), "-pix_fmt", "yuv420p",
                            "-c:a", "aac", "-b:a", "64k", "-ac", "1", "-movflags", "+faststart", str(out)], check=True)
            if Path(out).stat().st_size <= MAX_BYTES:
                break
        return Path(out)
    card_verdict(b, verdict, evidence, lang, label)
    for crf in (30, 34, 38):
        cmd = ["ffmpeg", "-y", "-loglevel", "error",
               "-loop", "1", "-framerate", "24", "-t", f"{reveal:.3f}", "-i", str(a),
               "-loop", "1", "-framerate", "24", "-t", f"{total - reveal:.3f}", "-i", str(b),
               "-loop", "1", "-framerate", "24", "-t", f"{end:.3f}", "-i", str(c),
               "-i", str(audio),
               "-filter_complex",
               "[0][1][2]concat=n=3:v=1:a=0,format=yuv420p[bg];"
               "[3]aformat=channel_layouts=mono,showwaves=s=920x300:mode=cline:rate=24:colors=0xF4EFE6,format=rgba,"
               "colorkey=0x000000:0.1:0.0[w];"
               f"[bg][w]overlay=80:1470:enable='lt(t,{total:.3f})'[v];"
               f"[3]apad=pad_dur={end}[a]",
               "-map", "[v]", "-map", "[a]", "-t", f"{total + end:.3f}",
               "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-crf", str(crf), "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "64k", "-ac", "1", "-movflags", "+faststart", str(out)]
        subprocess.run(cmd, check=True)
        if Path(out).stat().st_size <= MAX_BYTES:
            break
    return Path(out)


# ---------- the whole episode, 16:9 (1280x720): for the apps' "Watch" and for YouTube ----------
LW, LH = 1280, 720
MAX_EPISODE_BYTES = 45_000_000            # the chanzo-episodes bucket takes up to 50 MB a file
EP_TXT = {"en": {"ep": "EPISODE", "bul": "ELECTION BULLETIN", "of": "of"}, "sw": {"ep": "KIPINDI", "bul": "TAARIFA YA UCHAGUZI", "of": "kati ya"}}


def base_land(label):
    im = Image.new("RGB", (LW, LH), INK)
    d = ImageDraw.Draw(im)
    try:
        icon = Image.open(ICON).convert("RGBA").resize((72, 72))
        im.paste(icon, (56, 44), icon)
    except Exception:
        pass
    d.text((144, 46), "Chanzo?", font=font(40, serif=True), fill=CREAM)
    d.text((146, 92), label, font=font(20), fill="#9FB5A8")
    d.rectangle([56, 590, LW - 56, 591], fill="#2B4A3B")    # the waveform sits below this line
    return im, d


def land_title(path, title, kicker, lang, label):
    im, d = base_land(label)
    d.text((56, 190), kicker, font=font(24, bold=True), fill=RED)
    f, lines = fit(d, title, LW - 112, 3, 66, 40, serif=True)
    y = 232
    for ln in lines:
        d.text((56, y), ln, font=f, fill=CREAM)
        y += int(f.size * 1.18)
    d.text((56, min(y + 30, 540)), TXT[lang]["ask"], font=font(30, bold=True), fill=AMBER)
    im.save(path)


def land_claim(path, claim, n, total, lang, label):
    im, d = base_land(label)
    t = TXT[lang]
    d.text((56, 170), f"{t['claim']} · {n} {EP_TXT[lang]['of']} {total}", font=font(24, bold=True), fill=RED)
    f, lines = fit(d, f"“{claim}”", LW - 112, 5, 54, 32, serif=True)
    y = 214
    for ln in lines:
        d.text((56, y), ln, font=f, fill=CREAM)
        y += int(f.size * 1.2)
    im.save(path)


def land_verdict(path, verdict, evidence, lang, label):
    im, d = base_land(label)
    t, v = TXT[lang], VERDICT.get(verdict, VERDICT["UNVERIFIED"])
    word = v.get(lang) or v["en"]
    f = font(60 if len(word) <= 10 else 48, bold=True)
    tw = d.textlength(word, font=f)
    d.rounded_rectangle([56, 160, 56 + tw + 56, 160 + f.size + 40], radius=20, fill=v["colour"])
    d.text((84, 176), word, font=f, fill=CREAM)
    y = 160 + f.size + 76
    d.text((56, y), t["evidence"], font=font(22, bold=True), fill="#9FB5A8")
    fe, lines = fit(d, evidence or "", LW - 112, 6, 34, 24)
    y += 40
    for ln in lines:
        d.text((56, y), ln, font=fe, fill=CREAM)
        y += int(fe.size * 1.35)
    im.save(path)


def land_end(path, lang, label):
    im, d = base_land(label)
    t = TXT[lang]
    d.text((56, 190), t["end1"], font=font(56, serif=True), fill=CREAM)
    fe, lines = fit(d, t["end2"], LW - 112, 2, 34, 26)
    y = 280
    for ln in lines:
        d.text((56, y), ln, font=fe, fill=CREAM)
        y += int(fe.size * 1.3)
    d.text((56, y + 20), SITE, font=font(48, bold=True), fill=AMBER)
    d.text((56, 540), t["ai"], font=font(22), fill="#9FB5A8")
    im.save(path)


def render_episode(audio, out, title, kicker, lang, label, marks, claims, work):
    """The whole episode as one 16:9 video. marks: [(seconds, kind, claim index)], kind in intro/claim/verdict/outro,
    in time order, built while voicing. claims: the episode's claims (claim, verdict, evidence)."""
    work = Path(work)
    total = ffprobe_seconds(audio)
    cards, starts = [], []
    for i, (at, kind, n) in enumerate(marks):
        if at >= total - 0.5:
            continue
        path = work / f"ep-{lang}-{i}.png"
        c = claims[n] if n is not None and n < len(claims) else {}
        if kind == "claim":
            land_claim(path, c.get("claim_sw") if lang == "sw" and c.get("claim_sw") else c.get("claim", ""), n + 1, len(claims), lang, label)
        elif kind == "verdict":
            land_verdict(path, c.get("verdict"), c.get("evidence_sw") if lang == "sw" and c.get("evidence_sw") else c.get("evidence", ""), lang, label)
        elif kind == "outro":
            land_end(path, lang, label)
        else:
            land_title(path, title, kicker, lang, label)
        if starts and abs(at - starts[-1]) < 0.5:       # two marks at the same moment: keep the later card
            cards[-1] = path
            continue
        cards.append(path)
        starts.append(max(0.0, at))
    if not cards:
        land_title(work / f"ep-{lang}-t.png", title, kicker, lang, label)
        cards, starts = [work / f"ep-{lang}-t.png"], [0.0]
    starts[0] = 0.0
    durs = [b - a for a, b in zip(starts, starts[1:] + [total])]
    for crf in (32, 36, 40):
        cmd = ["ffmpeg", "-y", "-loglevel", "error"]
        for c, dsec in zip(cards, durs):
            cmd += ["-loop", "1", "-framerate", "12", "-t", f"{max(dsec, 0.1):.3f}", "-i", str(c)]
        k = len(cards)
        cmd += ["-i", str(audio), "-filter_complex",
                "".join(f"[{i}]" for i in range(k)) + f"concat=n={k}:v=1:a=0,format=yuv420p[bg];"
                f"[{k}]aformat=channel_layouts=mono,showwaves=s=1168x110:mode=cline:rate=12:colors=0xF4EFE6,format=rgba,"
                "colorkey=0x000000:0.1:0.0[w];[bg][w]overlay=56:600[v]",
                "-map", "[v]", "-map", f"{k}:a", "-t", f"{total:.3f}",
                "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-crf", str(crf), "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "96k", "-ac", "1", "-movflags", "+faststart", str(out)]
        subprocess.run(cmd, check=True)
        if Path(out).stat().st_size <= MAX_EPISODE_BYTES:
            break
    return Path(out)


def render_scenes(audio, out, scenes, work, wave="0xF4EFE6"):
    """Cards [(start seconds, png)] over the episode audio, with the moving sound wave, as one 16:9 video."""
    work = Path(work)
    total = ffprobe_seconds(audio)
    scenes = [(t, p) for t, p in scenes if t < total - 0.3] or scenes[:1]
    lst = work / "scenes.txt"
    with open(lst, "w") as f:
        for (t, p), nxt in zip(scenes, [s[0] for s in scenes[1:]] + [total]):
            f.write(f"file '{Path(p).resolve()}'\nduration {max(nxt - t, 0.1):.3f}\n")
        f.write(f"file '{Path(scenes[-1][1]).resolve()}'\n")
    for crf in (32, 36, 40):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(audio),
                        "-filter_complex",
                        "[0]fps=12,format=yuv420p[bg];[1]aformat=channel_layouts=mono,showwaves=s=1168x110:mode=cline:rate=12:"
                        f"colors={wave},format=rgba,colorkey=0x000000:0.1:0.0[w];[bg][w]overlay=56:600[v]",
                        "-map", "[v]", "-map", "1:a", "-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "veryfast",
                        "-tune", "stillimage", "-crf", str(crf), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-ac", "1",
                        "-movflags", "+faststart", str(out)], check=True)
        if Path(out).stat().st_size <= MAX_EPISODE_BYTES:
            break
    return Path(out)


HASHTAGS = {"en": "#Chanzo #KenyaElections2027 #FactCheck #KuraMaisha", "sw": "#Chanzo #Uchaguzi2027 #UkweliKwanza #KuraMaisha",
            "sheng": "#Chanzo #Uchaguzi2027 #FactCheck #KuraMaisha"}
AI_NOTE = {"en": "Chanzo? uses AI voices. Every verdict is checked and approved by the·lu·thi editors.",
           "sw": "Chanzo? hutumia sauti za AI. Kila uamuzi huhakikiwa na kuidhinishwa na wahariri wa the·lu·thi.",
           "sheng": "Chanzo? inatumia sauti za AI. Kila uamuzi umecheckiwa na ma-editor wa the·lu·thi."}
ASK = {"en": "Heard a claim? Send it in KuraMaisha: https://kuramaisha.theluthi.org · Every episode:",
       "sw": "Umesikia dai? Litume kwenye KuraMaisha: https://kuramaisha.theluthi.org · Kila kipindi:",
       "sheng": "Umeskia stori? Itume kwa KuraMaisha: https://kuramaisha.theluthi.org · Kila episode:"}
LANG_NAME = {"en": "English", "sw": "Kiswahili", "sheng": "Sheng"}


def short(text, n):
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0].rstrip(".,;:") + "…"


def post_texts(claim, verdict, evidence, evidence_url, lang, episode_no, sources=""):
    """Captions for one clip, per platform. Every caption carries the AI note; the evidence link where it fits."""
    v = VERDICT.get(verdict, VERDICT["UNVERIFIED"])
    word = v.get(lang) or v["en"]
    lk = "sw" if lang == "sheng" else lang
    site = f"https://{SITE}"
    ev = f"\n\nEvidence: {evidence_url}" if evidence_url and lk == "en" else (f"\n\nUshahidi: {evidence_url}" if evidence_url else "")
    src = f"\n\n{sources}" if sources else ""
    body = f"{word}: “{short(claim, 160)}”\n\n{short(evidence, 600)}{ev}\n\n{ASK[lang]} {site}{src}\n\n{AI_NOTE[lang]}"
    tag = HASHTAGS[lang]
    # The hosts don't say the episode number, so every caption carries it: "Chanzo? Episode 2" / "Chanzo? Kipindi 2".
    ep = f"Chanzo? {'Episode' if lang == 'en' else 'Kipindi'} {episode_no}" if str(episode_no or "").isdigit() else "Chanzo?"
    short_ep = f"Chanzo? Ep {episode_no}" if str(episode_no or "").isdigit() else "Chanzo?"
    title = short(f"{word}: {claim}", 78) + f" | {short_ep}"
    return {
        "youtube": {"title": title, "description": f"{body}\n\nChanzo? Episode {episode_no} · {LANG_NAME[lang]}\n{tag} #Shorts",
                    "settings": "Shorts · Altered or synthetic content: Yes (AI voices) · Not made for kids · Category: News & Politics"},
        "tiktok": {"caption": short(f"{ep} · {word}: “{short(claim, 120)}” {ASK[lang]} {site} {AI_NOTE[lang]} {tag}", 2000),
                   "settings": "Turn on: AI-generated content label"},
        "instagram": {"caption": short(f"{ep} · {LANG_NAME[lang]}\n\n{word}: “{short(claim, 160)}”\n\n{short(evidence, 500)}\n\n{ASK[lang]} link in bio ({SITE})\n\n{AI_NOTE[lang]}\n\n{tag}", 2100),
                      "settings": "Reel · Turn on: AI label (Advanced settings → AI info)"},
        "x": {"text": short(f"{word}: “{short(claim, 100)}” · {short_ep} {site} {AI_NOTE[lang].split('.')[0]}. #Chanzo", 270),
              "settings": "Attach the video"},
    }


def have_ffmpeg():
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


if __name__ == "__main__":   # quick local preview: python3 scripts/chanzo_video.py /tmp/out
    import sys
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/chanzo-cards")
    out.mkdir(parents=True, exist_ok=True)
    card_claim(out / "claim.png", "Young people don't care about voting: they protest online and in the streets, but won't register.", "en", "Episode 1 · English")
    card_verdict(out / "verdict.png", "MISLEADING", "In TIFA's June 2026 survey, half of unregistered 18 to 24-year-olds said their main reason was having no ID or other documents; fewer than one in five said they had no interest.", "en", "Episode 1 · English")
    card_end(out / "end.png", "sw", "Kipindi 1 · Kiswahili")
    print(textwrap.fill(str(list(out.iterdir())), 100))


EP_YT = {"en": {"ep": "Episode", "claims": "Claims checked in this episode:", "ask": "Heard a claim? Leave Chanzo? a voice note in KuraMaisha:",
                "all": "Every episode, clip and video:", "credits": "Credits and sources:", "playlist": "Chanzo? · English", "language": "English"},
         "sw": {"ep": "Kipindi", "claims": "Madai yaliyokaguliwa katika kipindi hiki:", "ask": "Umesikia dai? Mwachie Chanzo? ujumbe wa sauti kwenye KuraMaisha:",
                "all": "Kila kipindi, kipande na video:", "credits": "Vyanzo na shukrani:", "playlist": "Chanzo? · Kiswahili", "language": "Swahili"}}


def episode_youtube(ep, lang):
    """Title, description and settings for the whole episode on YouTube (long form), as UkweliSRHR's *_youtube.txt."""
    y, no = EP_YT[lang], ep.get("number")
    title = (ep.get(f"title_{lang}") or ep.get("title_en") or "Chanzo?").strip()
    head = f"{title} | Chanzo? {y['ep']} {no}"
    if len(head) > 100:
        head = short(title, 100 - len(f" | Chanzo? {y['ep']} {no}")) + f" | Chanzo? {y['ep']} {no}"
    lines = []
    for c in ep.get("claims") or []:
        claim = (c.get("claim_sw") if lang == "sw" and c.get("claim_sw") else c.get("claim")) or ""
        v = VERDICT.get(c.get("verdict"), VERDICT["UNVERIFIED"])
        lines.append(f"• {v.get(lang) or v['en']}: “{short(claim, 160)}”")
    desc = "\n".join([
        TXT[lang]["ask"] + "\n",
        y["claims"], *lines, "",
        f"{y['ask']} https://kuramaisha.theluthi.org/#kuramaisha/chanzo/ask",
        f"{y['all']} https://chanzo.theluthi.org/{no}",
        f"{y['credits']} https://kuramaisha.theluthi.org/#credits", "",
        AI_NOTE[lang], "",
        HASHTAGS[lang],
    ])[:4900]
    settings = (f"Visibility: Public · Audience: No, it's not made for kids · Altered or synthetic content: Yes (AI voices) · "
                f"Category: News & Politics · Language: {y['language']} · Playlist: {y['playlist']}")
    return {"title": head, "description": desc, "settings": settings, "playlist": y["playlist"]}

