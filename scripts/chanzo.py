#!/usr/bin/env python3
"""Chanzo? desk: transcribe new voice notes, summarise every new claim, and delete audio after 30 days.

    python3 scripts/chanzo.py            # uses SUPABASE_URL, SUPABASE_SERVICE_KEY, OPENAI_API_KEY

The GitHub log is public, so this never prints a transcript, a claim or a user id: only counts.
Models can be changed with CHANZO_STT_MODEL (speech to text) and CHANZO_LLM_MODEL (summary).
"""
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

STT_MODELS = [m for m in (os.environ.get("CHANZO_STT_MODEL"), "gpt-4o-transcribe", "whisper-1") if m]
# Shared with supabase/functions/chanzo-transcribe: keep the two in step.
HINT = ("A young Kenyan describing something they heard about the 2027 election, in English, Kiswahili or "
        "Sheng, often mixed in one sentence. Election words: IEBC, usajili, kujiandikisha, kitambulisho, ID, Huduma, kura, "
        "kupiga kura, kituo cha kupigia kura, MCA, mbunge, gavana, seneta, Woman Rep, chama, uteuzi, Form 34A, KIEMS, "
        "wino, rushwa, hongo, kununua kura. Sheng: msee, wasee, mbogi, mabeste, mtaa, ghetto, rada, poa, sanse, doh, "
        "ganji, chapaa, mkwanja, kitu kidogo, keja, kanjo, karao, mapolo, ma-goons, wahuni, kuchomeka, kuteka, form ni "
        "gani, uko na form, nimeskia, wanasema, eti, ati, buda, manzi, dem, kijana, vijana, Gen Z.")
LLM_MODEL = os.environ.get("CHANZO_LLM_MODEL", "gpt-4o-mini")
KEEP_AUDIO_DAYS = 30
SUMMARY_PROMPT = (
    "You help a non-partisan Kenyan election fact-checking desk. A member of the public sent the claim below, "
    "in English, Kiswahili or Sheng. Write ONE neutral sentence in English, under 30 words, saying what is being "
    "claimed, so an editor can decide whether to check it. Do not judge whether it is true. Do not add facts. "
    "Leave out the names and contact details of private people; keep the names of public figures and institutions. "
    "Reply with the sentence only."
)
MIME = {"webm": "audio/webm", "ogg": "audio/ogg", "m4a": "audio/mp4", "mp4": "audio/mp4", "mp3": "audio/mpeg", "aac": "audio/aac", "wav": "audio/wav"}


def http(method, url, headers=None, data=None, timeout=90):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


class Desk:
    def __init__(self, sb_url, sb_key, openai_key, fetch=http):
        self.sb, self.key, self.oa, self.fetch = sb_url.rstrip("/"), sb_key, openai_key, fetch

    # ---------- Supabase ----------
    def _sbh(self, extra=None):
        h = {"apikey": self.key, "Authorization": "Bearer " + self.key}
        h.update(extra or {})
        return h

    def rows(self, query):
        return json.loads(self.fetch("GET", f"{self.sb}/rest/v1/chanzo_submissions?{query}", self._sbh()) or b"[]")

    def patch(self, rid, values):
        self.fetch("PATCH", f"{self.sb}/rest/v1/chanzo_submissions?id=eq.{urllib.parse.quote(rid)}",
                   self._sbh({"Content-Type": "application/json", "Prefer": "return=minimal"}), json.dumps(values).encode())

    def audio(self, path):
        return self.fetch("GET", f"{self.sb}/storage/v1/object/chanzo/{urllib.parse.quote(path)}", self._sbh(), timeout=60)

    def delete_audio(self, path):
        self.fetch("DELETE", f"{self.sb}/storage/v1/object/chanzo/{urllib.parse.quote(path)}", self._sbh())

    # ---------- OpenAI ----------
    def transcribe(self, blob, filename, lang):
        last = None
        for model in dict.fromkeys(STT_MODELS):
            try:
                return self._transcribe(blob, filename, lang, model)
            except urllib.error.HTTPError as e:
                last = e
        raise last

    def _transcribe(self, blob, filename, lang, model):
        """lang is the language the person said they would speak; Sheng or unknown is left to the model."""
        boundary = "chanzo" + uuid.uuid4().hex
        ext = filename.rsplit(".", 1)[-1].lower()
        parts = []
        for name, value in (("model", model), ("prompt", HINT), ("language", lang if lang in ("en", "sw") else "")):
            if value:
                parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="note.{ext}"\r\n'
                     f'Content-Type: {MIME.get(ext, "application/octet-stream")}\r\n\r\n'.encode() + blob + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        out = self.fetch("POST", "https://api.openai.com/v1/audio/transcriptions",
                         {"Authorization": "Bearer " + self.oa, "Content-Type": f"multipart/form-data; boundary={boundary}"},
                         b"".join(parts), timeout=180)
        return (json.loads(out).get("text") or "").strip()

    def summarise(self, text):
        body = {"model": LLM_MODEL, "temperature": 0, "max_tokens": 80,
                "messages": [{"role": "system", "content": SUMMARY_PROMPT}, {"role": "user", "content": text[:4000]}]}
        out = self.fetch("POST", "https://api.openai.com/v1/chat/completions",
                         {"Authorization": "Bearer " + self.oa, "Content-Type": "application/json"}, json.dumps(body).encode())
        return json.loads(out)["choices"][0]["message"]["content"].strip()[:300]

    # ---------- the run ----------
    def process_new(self, limit=40):
        done = failed = 0
        # Claims are normally transcribed the moment they are sent (Edge Function chanzo-transcribe);
        # this backup only takes those still new after 10 minutes.
        stale = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=10)).isoformat()
        for r in self.rows(f"select=id,kind,lang,spoken,text,audio_path&status=eq.new&created_at=lt.{urllib.parse.quote(stale)}"
                           f"&order=created_at.asc&limit={limit}"):
            try:
                if r["kind"] == "voice":
                    transcript = self.transcribe(self.audio(r["audio_path"]), r["audio_path"], r.get("spoken"))
                    if not transcript:
                        raise ValueError("empty transcript")
                    claim = transcript
                else:
                    transcript, claim = None, r["text"]
                values = {"status": "transcribed", "summary": self.summarise(claim)}
                if transcript is not None:
                    values["transcript"] = transcript[:4000]
                self.patch(r["id"], values)
                done += 1
            except Exception as e:  # one bad note must not stop the rest; the log shows the kind of error only
                failed += 1
                print(f"  one {r['kind']} submission failed: {type(e).__name__}", file=sys.stderr)
                self.patch(r["id"], {"status": "failed"})
        return done, failed

    def clean_audio(self, now=None):
        cutoff = ((now or dt.datetime.now(dt.timezone.utc)) - dt.timedelta(days=KEEP_AUDIO_DAYS)).isoformat()
        n = 0
        for r in self.rows("select=id,audio_path&audio_path=not.is.null&audio_deleted_at=is.null"
                           f"&created_at=lt.{urllib.parse.quote(cutoff)}&limit=200"):
            try:
                self.delete_audio(r["audio_path"])
            except urllib.error.HTTPError as e:
                if e.code not in (400, 404):  # already gone is fine
                    raise
            self.patch(r["id"], {"audio_deleted_at": dt.datetime.now(dt.timezone.utc).isoformat()})
            n += 1
        return n


def main():
    desk = Desk(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"], os.environ.get("OPENAI_API_KEY", ""))
    if not desk.oa:
        print("OPENAI_API_KEY is not set: add it under GitHub → Settings → Secrets and variables → Actions.", file=sys.stderr)
        sys.exit(1)
    done, failed = desk.process_new()
    print(f"Claims processed: {done}, failed: {failed}")
    print(f"Voice notes past {KEEP_AUDIO_DAYS} days deleted: {desk.clean_audio()}")
    if failed and not done:
        sys.exit(1)


if __name__ == "__main__":
    main()
