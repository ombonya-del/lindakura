// chanzo-draft: propose a fact-check for a shortlisted Chanzo? note, for an editor to check and edit.
//
// A note often raises several issues. The AI lists every issue raised, then drafts one claim per checkable issue:
// the claim as it would be read on air, a suggested verdict, a plain-words evidence draft and where to confirm it.
// The AI never publishes and never sets a verdict: the admin app shows its suggestion and the editor chooses.
// When the editor sends a draft back ("cover what's missing"), the earlier draft, the missed issues and the
// editor's note are passed in, and the AI writes a complete new draft.
//
// Body: { id, previous?: claims[], missing?: string[], instruction?: string }   Editors only.
// Deploy:  supabase functions deploy chanzo-draft --project-ref ctwekfmjkxatixpfbour
// Secret:  OPENAI_API_KEY (already set for chanzo-transcribe). Optional: DRAFT_MODEL.
import { createClient } from "npm:@supabase/supabase-js@2"

const SUPABASE_URL = Deno.env.get("SUPABASE_URL") ?? ""
const SERVICE = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") ?? ""
const ANON = Deno.env.get("SUPABASE_ANON_KEY") ?? ""
const OPENAI_KEY = Deno.env.get("OPENAI_API_KEY") ?? ""
const sb = createClient(SUPABASE_URL, SERVICE)

const ORIGINS = ["https://admin.theluthi.org", "https://theluthi.org"]
const cors = (req: Request) => {
  const o = req.headers.get("Origin") ?? ""
  return {
    "Access-Control-Allow-Origin": ORIGINS.includes(o) ? o : ORIGINS[0],
    "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Vary": "Origin",
  }
}

const VERDICTS = ["FALSE", "MISLEADING", "TRUE", "UNVERIFIED"]

export const SYSTEM = `You help the editors of Chanzo?, a non-partisan weekly election fact-check show run by the·lu·thi in Kenya, ahead of the August 2027 general election. A member of the public sent the note below (often a transcribed voice note in English, Kiswahili or Sheng, sometimes with transcription errors). Draft a fact-check for an editor to check, correct and complete. You are not publishing anything.

Step 1. List EVERY separate issue the note raises, in the order raised, as short neutral English phrases. Do not merge two issues into one or drop a small one. For each, say its kind: "claim" (a statement that can be checked), "question" (asking what is true or what to do), "experience" (something the person says happened to them or near them) or "opinion".

Step 2. Write one claim for each issue of kind "claim" or "question" (turn a question into the claim behind it, e.g. "Can I vote with a waiting card?" → "You can vote with a Huduma or ID waiting card."). An "experience" that can be checked against public information (e.g. a station that moved) also gets a claim. An "opinion" does not.
For each claim give:
- "on_air": the claim as the host would read it, one neutral sentence in plain English, at most 30 words. Do not say whether it is true.
- "issues": the numbers (from step 1, counting from 1) of the issues it covers.
- "suggested_verdict": FALSE, MISLEADING, TRUE or UNVERIFIED. Use UNVERIFIED unless well-established public facts (the Constitution, the Elections Act and regulations, IEBC's published procedures and timelines, official announcements you are sure of) clearly settle it.
- "evidence": a draft of what the evidence shows, in plain words a young listener understands, 2–4 short sentences. Use only facts you are sure of. Never invent figures, dates, names, quotes, URLs or section numbers. Where the editor must confirm or find something, write [CHECK: what to confirm] inside the text.
- "check_with": where the editor should confirm it (e.g. "IEBC press releases", "Kenya Gazette", "Elections Act 2011", "the county IEBC office", "PesaCheck / Africa Check archive").

Rules: be strictly non-partisan; treat every party, candidate and community the same way. Leave out the names and contact details of private people; keep public figures and institutions. If the note is too unclear to check, say so in "note".

Return ONLY JSON: {"issues":[{"text":"","kind":"claim"}],"claims":[{"on_air":"","issues":[1],"suggested_verdict":"UNVERIFIED","evidence":"","check_with":""}],"note":""}`

async function isEditor(req: Request): Promise<string | null> {
  const jwt = (req.headers.get("Authorization") || "").replace(/^Bearer\s+/i, "").trim()
  if (!jwt) return null
  try {
    const asCaller = createClient(SUPABASE_URL, ANON, {
      global: { headers: { Authorization: `Bearer ${jwt}` } },
      auth: { persistSession: false, autoRefreshToken: false },
    })
    const { data: e } = await asCaller.rpc("is_editor")
    if (e !== true) return null
    const { data } = await sb.auth.getUser(jwt)
    return data?.user?.email ?? "editor"
  } catch { return null }
}

const clip = (s: unknown, n: number) => String(s ?? "").trim().slice(0, n)

// Keep only what the admin app expects, whatever the model returns.
export function tidy(raw: any) {
  const issues = (Array.isArray(raw?.issues) ? raw.issues : []).slice(0, 12).map((x: any) => ({
    text: clip(typeof x === "string" ? x : x?.text, 200),
    kind: ["claim", "question", "experience", "opinion"].includes(x?.kind) ? x.kind : "claim",
  })).filter((x: any) => x.text)
  const claims = (Array.isArray(raw?.claims) ? raw.claims : []).slice(0, 8).map((c: any) => ({
    on_air: clip(c?.on_air, 300),
    issues: (Array.isArray(c?.issues) ? c.issues : []).map(Number).filter((n: number) => n >= 1 && n <= issues.length),
    suggested_verdict: VERDICTS.includes(String(c?.suggested_verdict).toUpperCase()) ? String(c.suggested_verdict).toUpperCase() : "UNVERIFIED",
    evidence: clip(c?.evidence, 1000),
    check_with: clip(c?.check_with, 200),
  })).filter((c: any) => c.on_air)
  return { issues, claims, note: clip(raw?.note, 400) }
}

export function userMessage(note: { text: string; summary?: string; topic?: string; county?: string }, fix?: { previous?: any[]; missing?: string[]; instruction?: string }) {
  let m = `The note${note.topic ? ` (topic chosen by the sender: ${note.topic})` : ""}${note.county ? ` (county: ${note.county})` : ""}:\n"""\n${note.text}\n"""`
  if (note.summary) m += `\nOne-line summary written earlier: ${note.summary}`
  const prev = (fix?.previous || []).slice(0, 8)
  if (prev.length) {
    m += `\n\nThe editor sent back this earlier draft because it does not cover everything:\n${JSON.stringify(prev.map((c: any) => ({ on_air: clip(c.on_air, 300), evidence: clip(c.evidence, 1000) })))}`
    const miss = (fix?.missing || []).map((x) => clip(x, 200)).filter(Boolean).slice(0, 10)
    if (miss.length) m += `\nIt left out, or did not properly cover:\n${miss.map((x) => `- ${x}`).join("\n")}`
    if (fix?.instruction) m += `\nEditor's note: ${clip(fix.instruction, 1000)}`
    m += `\nWrite a complete new draft that covers EVERY issue, especially those. Keep whatever in the earlier draft was right.`
  }
  return m
}

async function ask(messages: unknown[]) {
  const models = [Deno.env.get("DRAFT_MODEL"), "gpt-4o", "gpt-4o-mini"].filter(Boolean) as string[]
  let lastErr = ""
  for (const model of [...new Set(models)]) {
    const res = await fetch("https://api.openai.com/v1/chat/completions", {
      method: "POST",
      headers: { Authorization: `Bearer ${OPENAI_KEY}`, "Content-Type": "application/json" },
      body: JSON.stringify({ model, temperature: 0.2, max_tokens: 2500, response_format: { type: "json_object" }, messages }),
    })
    const body = await res.json().catch(() => ({}))
    const text = body?.choices?.[0]?.message?.content
    if (res.ok && text && body.choices[0].finish_reason !== "length") {
      try { return { draft: tidy(JSON.parse(text)), model } } catch { lastErr = `${model}: unreadable answer` }
    } else lastErr = `${model}: ${body?.error?.message || (res.ok ? "answer cut off" : `HTTP ${res.status}`)}`
    console.error("chanzo-draft:", lastErr)
  }
  throw new Error(lastErr || "no draft")
}

if (import.meta.main) Deno.serve(async (req) => {
  const CORS = cors(req)
  const json = (body: unknown, status = 200) =>
    new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...CORS } })
  if (req.method === "OPTIONS") return new Response("ok", { headers: CORS })
  if (req.method !== "POST") return json({ error: "Method not allowed" }, 405)
  if (!OPENAI_KEY) return json({ error: "OPENAI_API_KEY is not set (Edge Functions → Secrets)" }, 500)
  const who = await isEditor(req)
  if (!who) return json({ error: "Editors only. Sign out and in again." }, 403)

  const body = await req.json().catch(() => ({}))
  const id = String(body?.id || "")
  if (!/^[0-9a-f-]{36}$/i.test(id)) return json({ error: "Missing claim id" }, 400)
  const { data: c, error } = await sb.from("chanzo_submissions")
    .select("id, kind, text, transcript, transcript_clean, summary, topic, county, status").eq("id", id).single()
  if (error || !c) return json({ error: "Claim not found" }, 404)
  const text = clip(c.transcript_clean || c.transcript || c.text, 4000)
  if (text.length < 5) return json({ error: "There's no transcript to draft from yet." }, 400)

  try {
    const { draft, model } = await ask([
      { role: "system", content: SYSTEM },
      { role: "user", content: userMessage({ text, summary: c.summary, topic: c.topic, county: c.county },
          { previous: body?.previous, missing: body?.missing, instruction: body?.instruction }) },
    ])
    if (!draft.claims.length && !draft.note) throw new Error("empty draft")
    const ai_draft = { ...draft, model, at: new Date().toISOString(), by: who, redraft: Array.isArray(body?.previous) && body.previous.length > 0 }
    const { error: upErr } = await sb.from("chanzo_submissions").update({ ai_draft }).eq("id", id)
    if (upErr) throw new Error(upErr.message)
    await sb.from("admin_log").insert({ who, action: "chanzo ai draft", target: id, detail: { claims: draft.claims.length, model } })
    return json({ ai_draft })
  } catch (e) {
    console.error("chanzo-draft: failed:", (e as Error).message.slice(0, 200))
    return json({ error: "The AI draft failed. Try again in a minute." }, 502)
  }
})
