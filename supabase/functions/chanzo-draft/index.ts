// chanzo-draft: draft the fact-check for a Chanzo? note, for an editor to check and edit. Modelled on UkweliSRHR's
// uliza-draft: the AI only proposes plain text, which appears in the editor's box. It never sets a verdict and
// never publishes. If the editor says the draft is not complete, the earlier draft, the parts it missed and the
// editor's note come back here and the AI rewrites it to cover everything.
//
// Body: { id, said?, previous_draft?, missing?: string[], instruction? }   Editors only.
//   said = the note as the editor corrected it (transcription fixes); otherwise the stored transcript is used.
// Deploy:  supabase functions deploy chanzo-draft --project-ref ctwekfmjkxatixpfbour
// Secret:  OPENAI_API_KEY (already set). Optional: DRAFT_MODEL.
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

export const SYSTEM = `You are drafting a fact-check for Chanzo?, a non-partisan weekly election fact-check show run by the·lu·thi in Kenya, ahead of the August 2027 general election. A member of the public sent a note (often a transcribed voice note in English, Kiswahili or Sheng) about something they heard. Draft what Miss FactCheka, the show's fact-checker, would explain about it.

Cover what was actually said:
- Open with what the evidence shows about the main claim, in the first sentence or two. No praise, no restating the note, no introduction.
- If the note raises more than one thing, cover EVERY one, in the order raised, each in its own short paragraph. Never skip one, even a small one.
- A question ("can I vote with a waiting card?") gets the plain answer. An opinion gets one neutral sentence at most.

Accuracy:
- Use only facts you are sure of: the Constitution, the Elections Act and regulations, IEBC's published procedures and timelines, official announcements. Never invent figures, dates, names, quotes, URLs or section numbers.
- Wherever the editor must confirm or find something, write [CHECK: what to confirm] in the text. Do not guess.
- Say who says so (IEBC, the law, a court) where you can.
- Do not give a verdict word (true, false, misleading). The editor decides the verdict.

Voice and fairness:
- Strictly non-partisan: treat every party, candidate and community the same way. No opinions on candidates.
- Plain, warm English a young Kenyan understands. Short sentences. No markdown, headings, bullets or emojis.
- 60–140 words for a single issue; up to about 70 words per issue when there are several. Stay under 1,000 characters in total.
- Leave out the names and contact details of private people.
This is a DRAFT an editor will check and edit. Write only the fact-check text.`

export function splitParts(text: string): string[] {
  const parts = String(text || "").replace(/\r/g, "").split(/(?<=\?)\s+|\n+/)
    .map((s) => s.replace(/^\s*(?:\(?\d+[.):]|\(?[a-e][.)]|[-•*])\s*/i, "").trim()).filter((s) => s.length > 3)
  return parts.length > 1 ? parts.slice(0, 10) : []
}

const clip = (s: unknown, n: number) => String(s ?? "").trim().slice(0, n)

export function userMessage(said: string, extra: { topic?: string; county?: string; previous?: string; missing?: string[]; instruction?: string }) {
  let m = `The note${extra.topic ? ` (topic: ${extra.topic})` : ""}${extra.county ? ` (county: ${extra.county})` : ""}:\n"""\n${said}\n"""`
  const parts = splitParts(said)
  if (parts.length) m += `\n\nThis note raises ${parts.length} separate things. Cover all ${parts.length}, in this order:\n${parts.map((p, i) => `${i + 1}. ${p}`).join("\n")}`
  if (extra.previous) {
    m += `\n\nThe editor rejected this earlier draft because it does not cover everything:\n<earlier_draft>\n${clip(extra.previous, 3000)}\n</earlier_draft>\n`
    const miss = (extra.missing || []).map((x) => clip(x, 300)).filter(Boolean).slice(0, 10)
    if (miss.length) m += `It left out, or did not properly cover:\n${miss.map((x) => `- ${x}`).join("\n")}\n`
    if (extra.instruction) m += `Editor's note: ${clip(extra.instruction, 1000)}\n`
    m += `Write a complete new draft that covers EVERY part, especially those. Keep whatever in the earlier draft was right.`
  }
  return m
}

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
    .select("id, text, transcript, transcript_clean, topic, county").eq("id", id).single()
  if (error || !c) return json({ error: "Claim not found" }, 404)
  const said = clip(body?.said || c.transcript_clean || c.transcript || c.text, 4000)
  if (said.length < 5) return json({ error: "There's nothing to draft from yet." }, 400)

  const content = userMessage(said, { topic: c.topic, county: c.county, previous: clip(body?.previous_draft, 3000),
    missing: Array.isArray(body?.missing) ? body.missing : [], instruction: clip(body?.instruction, 1000) })
  const models = [Deno.env.get("DRAFT_MODEL"), "gpt-4o", "gpt-4o-mini"].filter(Boolean) as string[]
  let lastErr = ""
  for (const model of [...new Set(models)]) {
    const res = await fetch("https://api.openai.com/v1/chat/completions", {
      method: "POST",
      headers: { Authorization: `Bearer ${OPENAI_KEY}`, "Content-Type": "application/json" },
      body: JSON.stringify({ model, temperature: 0.3, max_tokens: 900,
        messages: [{ role: "system", content: SYSTEM }, { role: "user", content }] }),
    })
    const out = await res.json().catch(() => ({}))
    const draft = String(out?.choices?.[0]?.message?.content ?? "").trim()
    if (res.ok && draft && out.choices[0].finish_reason === "length") return json({ error: "The draft was cut off. Press Redraft." }, 502)
    if (res.ok && draft) {
      await sb.from("admin_log").insert({ who, action: "chanzo ai draft", target: id, detail: { model, redraft: !!body?.previous_draft } })
      return json({ draft: draft.slice(0, 1000), model })
    }
    lastErr = `${model}: ${out?.error?.message || `HTTP ${res.status}`}`
    console.error("chanzo-draft:", lastErr.slice(0, 200))
  }
  return json({ error: "The AI draft failed. Try again in a minute." }, 502)
})
