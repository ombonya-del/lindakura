// chanzo-transcribe: turn a Chanzo? claim into text and a one-line summary, straight away.
//
// Called two ways:
//   • by KuraMaisha, the moment a person sends a claim (they may only process their own, while it is new)
//   • by an editor in the admin app ("Transcribe again")
//   • by chanzo-submit, the moment a member of the public sends a claim from KuraMaisha (server to server)
// Body: { id: <chanzo_submissions.id> }. Reads the audio from the PRIVATE chanzo bucket, sends it to OpenAI's
// transcription API, writes a neutral one-sentence summary, and marks the claim "transcribed" (or "failed").
// The audio leaves Supabase only for that one call. The chanzo.yml workflow stays as a backup for anything missed.
//
// Deploy:  supabase functions deploy chanzo-transcribe --project-ref ctwekfmjkxatixpfbour
// Secret:  OPENAI_API_KEY (Edge Functions → Secrets). Optional: TRANSCRIBE_MODEL, SUMMARY_MODEL.
import { createClient } from "npm:@supabase/supabase-js@2"

const SUPABASE_URL = Deno.env.get("SUPABASE_URL") ?? ""
const SERVICE = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") ?? ""
const ANON = Deno.env.get("SUPABASE_ANON_KEY") ?? ""
const OPENAI_KEY = Deno.env.get("OPENAI_API_KEY") ?? ""
const SUMMARY_MODEL = Deno.env.get("SUMMARY_MODEL") ?? "gpt-4o-mini"
const sb = createClient(SUPABASE_URL, SERVICE)

const ORIGINS = ["https://theluthi.org", "https://admin.theluthi.org"]
const cors = (req: Request) => {
  const o = req.headers.get("Origin") ?? ""
  return {
    "Access-Control-Allow-Origin": ORIGINS.includes(o) ? o : ORIGINS[0],
    "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Vary": "Origin",
  }
}

// Shared with scripts/chanzo.py (the backup): keep the two in step.
const HINT = "A young Kenyan describing something they heard about the 2027 election, in English, Kiswahili or " +
  "Sheng, often mixed in one sentence. Election words: IEBC, usajili, kujiandikisha, kitambulisho, ID, Huduma, kura, " +
  "kupiga kura, kituo cha kupigia kura, MCA, mbunge, gavana, seneta, Woman Rep, chama, uteuzi, Form 34A, KIEMS, " +
  "wino, rushwa, hongo, kununua kura. Sheng: msee, wasee, mbogi, mabeste, mtaa, ghetto, rada, poa, sanse, doh, " +
  "ganji, chapaa, mkwanja, kitu kidogo, keja, kanjo, karao, mapolo, ma-goons, wahuni, kuchomeka, kuteka, form ni " +
  "gani, uko na form, nimeskia, wanasema, eti, ati, buda, manzi, dem, kijana, vijana, Gen Z."

const SUMMARY_PROMPT = "You help a non-partisan Kenyan election fact-checking desk. A member of the public sent the " +
  "claim below, in English, Kiswahili or Sheng. Write ONE neutral sentence in English, under 30 words, saying what is " +
  "being claimed, so an editor can decide whether to check it. Do not judge whether it is true. Do not add facts. " +
  "Leave out the names and contact details of private people; keep the names of public figures and institutions. " +
  "Reply with the sentence only."

async function transcribe(audio: Blob, filename: string, lang: string): Promise<string> {
  const models = [Deno.env.get("TRANSCRIBE_MODEL"), "gpt-4o-transcribe", "whisper-1"].filter(Boolean) as string[]
  let lastErr = ""
  for (const model of [...new Set(models)]) {
    const fd = new FormData()
    fd.append("file", audio, filename)
    fd.append("model", model)
    fd.append("prompt", HINT)
    // Force a language only when the person said which one; Sheng and mixed speech are left to the model.
    if (lang === "en" || lang === "sw") fd.append("language", lang)
    const res = await fetch("https://api.openai.com/v1/audio/transcriptions", {
      method: "POST", headers: { Authorization: `Bearer ${OPENAI_KEY}` }, body: fd,
    })
    const body = await res.json().catch(() => ({}))
    if (res.ok && typeof body.text === "string") return body.text.trim()
    lastErr = body?.error?.message || `HTTP ${res.status}`
    console.error(`chanzo-transcribe: ${model} failed (${res.status})`)
  }
  throw new Error(lastErr || "transcription failed")
}

async function summarise(text: string): Promise<string> {
  const res = await fetch("https://api.openai.com/v1/chat/completions", {
    method: "POST",
    headers: { Authorization: `Bearer ${OPENAI_KEY}`, "Content-Type": "application/json" },
    body: JSON.stringify({ model: SUMMARY_MODEL, temperature: 0, max_tokens: 80,
      messages: [{ role: "system", content: SUMMARY_PROMPT }, { role: "user", content: text.slice(0, 4000) }] }),
  })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(body?.error?.message || `HTTP ${res.status}`)
  return String(body.choices?.[0]?.message?.content ?? "").trim().slice(0, 300)
}

// Who is calling: the person who sent the claim, an editor, or chanzo-submit (with the service key, server side only).
async function caller(req: Request): Promise<{ uid: string; editor: boolean; system?: boolean } | null> {
  const jwt = (req.headers.get("Authorization") || "").replace(/^Bearer\s+/i, "").trim()
  if (!jwt) return null
  if (SERVICE && jwt === SERVICE) return { uid: "", editor: false, system: true }
  const { data } = await sb.auth.getUser(jwt)
  const uid = data?.user?.id
  if (!uid) return null
  let editor = false
  try {
    const asCaller = createClient(SUPABASE_URL, ANON, {
      global: { headers: { Authorization: `Bearer ${jwt}` } },
      auth: { persistSession: false, autoRefreshToken: false },
    })
    const { data: e } = await asCaller.rpc("is_editor")
    editor = e === true
  } catch { /* not an editor */ }
  return { uid, editor }
}

Deno.serve(async (req) => {
  const CORS = cors(req)
  const json = (body: unknown, status = 200) =>
    new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...CORS } })
  if (req.method === "OPTIONS") return new Response("ok", { headers: CORS })
  if (req.method !== "POST") return json({ error: "Method not allowed" }, 405)
  if (!OPENAI_KEY) return json({ error: "OPENAI_API_KEY is not set (Edge Functions → Secrets)" }, 500)

  const who = await caller(req)
  if (!who) return json({ error: "Sign in first" }, 401)
  const { id } = await req.json().catch(() => ({}))
  if (!id || !/^[0-9a-f-]{36}$/i.test(String(id))) return json({ error: "Missing claim id" }, 400)

  const { data: c, error } = await sb.from("chanzo_submissions")
    .select("id, user_id, kind, lang, spoken, text, audio_path, status").eq("id", id).single()
  if (error || !c) return json({ error: "Claim not found" }, 404)
  // A sender may only start their own new claim; editors may redo a new or failed one.
  const mine = (who.system ? c.user_id === null : c.user_id === who.uid) && c.status === "new"
  const redo = who.editor && ["new", "failed", "transcribed"].includes(c.status)
  if (!mine && !redo) return json({ error: "Not allowed" }, 403)

  try {
    let claim = String(c.text || "")
    const patch: Record<string, unknown> = { status: "transcribed" }
    if (c.kind === "voice") {
      const { data: audio, error: dlErr } = await sb.storage.from("chanzo").download(c.audio_path)
      if (dlErr || !audio) throw new Error("audio missing")
      claim = await transcribe(audio, c.audio_path.split("/").pop() || "note.webm", String(c.spoken || ""))
      if (claim.length < 3) throw new Error("empty transcript")
      patch.transcript = claim.slice(0, 4000)
    }
    patch.summary = await summarise(claim)
    const { error: upErr } = await sb.from("chanzo_submissions").update(patch).eq("id", id)
    if (upErr) throw new Error(upErr.message)
    return json({ status: "transcribed" })
  } catch (e) {
    console.error("chanzo-transcribe: failed:", (e as Error).name)
    await sb.from("chanzo_submissions").update({ status: "failed" }).eq("id", id)
    return json({ error: "Transcription failed. An editor can try again from the admin app." }, 502)
  }
})
