// chanzo-voice-sample: voice a line or a short exchange straight away, so editors can hear the cast before an
// episode is voiced. It uses the same setup as the episodes (supabase/functions/_shared/chanzo_voice.json, read by
// scripts/chanzo_episode.py too): the Imaarisha podcast's ElevenLabs Text to Dialogue, eleven_v4, delivery cues per
// character and language, and the podcast's locked pronunciations. Editors only.
//
// Body: { lang: "en" | "sw" | "sheng", setup?: "podcast" | "inuka", lines: [{ speaker: "CHANZO" | "FACTCHEKA", text }] }  → audio/mpeg
//   (or the older { speaker, lang, text } for one line)
// Deploy:  supabase functions deploy chanzo-voice-sample --project-ref ctwekfmjkxatixpfbour
// Secret:  ELEVENLABS_API_KEY (Edge Functions → Secrets), the same key as in GitHub.
import { createClient } from "npm:@supabase/supabase-js@2"
import CFG from "../_shared/chanzo_voice.json" with { type: "json" }

const SUPABASE_URL = Deno.env.get("SUPABASE_URL") ?? ""
const SERVICE = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") ?? ""
const ANON = Deno.env.get("SUPABASE_ANON_KEY") ?? ""
const XI = Deno.env.get("ELEVENLABS_API_KEY") ?? ""
const sb = createClient(SUPABASE_URL, SERVICE)
const MAX_CHARS = 600
type Setup = { label: string; method: "dialogue" | "speech"; model: string; cues: boolean; direction: string;
  similarity: Record<string, number>; respell_en: boolean }
type Cfg = { fallback_model: string; min_tag_words: number; voices: Record<string, string>; setups: Record<string, Setup>;
  default_setup: string; tags: Record<string, Record<string, string>>; say_as: Record<string, Record<string, string>> }
const C = CFG as unknown as Cfg
const TAG_RE = /\[[^\]]*\]\s*/g
const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")

// The same rules as say_as() in scripts/chanzo_episode.py and the podcast's imaarisha_dialogue.py.
export function sayAs(text: string, lang: string, speaker: string): string {
  const tweaks = C.say_as[lang] ?? {}
  const tail = (k: string) => k.includes("::") ? k.split("::").slice(1).join("::") : k
  const whole = new Set(Object.keys(tweaks).map(tail).filter((k) => k.startsWith("=")).map((k) => k.slice(1)))
  const scoped: Record<string, string> = {}, general: Record<string, string> = {}
  for (const [k, v] of Object.entries(tweaks)) if (k.includes("::") && k.split("::")[0] === speaker) scoped[tail(k)] = v
  for (const [k, v] of Object.entries(tweaks)) if (!k.includes("::") && !(k in scoped)) general[k] = v
  for (const table of [scoped, general]) {
    const t: Record<string, string> = {}
    for (const [k, v] of Object.entries(table)) t[k.replace(/^=+/, "")] = v
    const keys = Object.keys(t).sort((a, b) => b.length - a.length)
    if (!keys.length) continue
    const pat = new RegExp(keys.map((k) => whole.has(k) ? `(?<![\\w'-])${esc(k)}(?![\\w'-])` : esc(k)).join("|"), "g")
    text = text.replace(pat, (m) => t[m])
  }
  return text
}
export const setupOf = (name?: string) => C.setups[name ?? ""] ?? C.setups[C.default_setup]
export function voicedLine(speaker: string, text: string, lang: string, st: Setup = setupOf()): string {
  const t = lang === "en" && !st.respell_en ? text : sayAs(text, lang, speaker)
  const tag = st.cues ? C.tags[lang]?.[speaker] : st.direction
  return tag && t.replace(TAG_RE, "").trim().split(/\s+/).length >= C.min_tag_words ? `${tag} ${t}` : t
}

const ORIGINS = ["https://admin.theluthi.org"]
const cors = (req: Request) => ({
  "Access-Control-Allow-Origin": ORIGINS.includes(req.headers.get("Origin") ?? "") ? req.headers.get("Origin")! : ORIGINS[0],
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
  "Vary": "Origin",
})

async function editor(req: Request): Promise<string | null> {
  const jwt = (req.headers.get("Authorization") || "").replace(/^Bearer\s+/i, "").trim()
  if (!jwt) return null
  try {
    const asCaller = createClient(SUPABASE_URL, ANON, { global: { headers: { Authorization: `Bearer ${jwt}` } }, auth: { persistSession: false } })
    const { data: ok } = await asCaller.rpc("is_editor")
    if (ok !== true) return null
    const { data } = await sb.auth.getUser(jwt)
    return data?.user?.email ?? "editor"
  } catch { return null }
}

if (import.meta.main) Deno.serve(async (req) => {
  const CORS = cors(req)
  const json = (body: unknown, status: number) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...CORS } })
  if (req.method === "OPTIONS") return new Response("ok", { headers: CORS })
  if (req.method !== "POST") return json({ error: "Method not allowed" }, 405)
  if (!XI) return json({ error: "ELEVENLABS_API_KEY is not set (Edge Functions → Secrets)" }, 500)
  const who = await editor(req)
  if (!who) return json({ error: "Editors only. Sign out and in again." }, 403)
  const b = await req.json().catch(() => ({}))
  const lang = String(b?.lang || "")
  const lines = (Array.isArray(b?.lines) ? b.lines : [{ speaker: b?.speaker, text: b?.text }])
    .map((l: any) => ({ speaker: String(l?.speaker || ""), text: String(l?.text || "").trim() }))
    .filter((l: any) => C.voices[l.speaker] && l.text.length > 1).slice(0, 4)
  const chars = lines.reduce((n: number, l: any) => n + l.text.length, 0)
  if (!C.tags[lang] || !lines.length) return json({ error: "Choose a voice, a language and a line." }, 400)
  if (chars > MAX_CHARS) return json({ error: `Keep samples under ${MAX_CHARS} characters.` }, 400)
  const st = setupOf(String(b?.setup || ""))
  const H = { "xi-api-key": XI, "Content-Type": "application/json", Accept: "audio/mpeg" }
  // One request: the podcast voices the lines together; InukaPamoja voices one line at a time.
  const once = async (model: string): Promise<Response[]> => {
    if (st.method === "dialogue") {
      const inputs = lines.map((l: any) => ({ text: voicedLine(l.speaker, l.text, lang, st), voice_id: C.voices[l.speaker] }))
      return [await fetch("https://api.elevenlabs.io/v1/text-to-dialogue?output_format=mp3_44100_128", { method: "POST", headers: H, body: JSON.stringify({ inputs, model_id: model }) })]
    }
    const sim = st.similarity[lang]
    const out: Response[] = []
    for (const l of lines) {
      const body = { text: voicedLine(l.speaker, l.text, lang, st), model_id: model, ...(sim != null ? { voice_settings: { similarity_boost: sim } } : {}) }
      const r = await fetch(`https://api.elevenlabs.io/v1/text-to-speech/${C.voices[l.speaker]}?output_format=mp3_44100_128`, { method: "POST", headers: H, body: JSON.stringify(body) })
      out.push(r); if (!r.ok) break
    }
    return out
  }
  for (const model of [...new Set([Deno.env.get("CHANZO_VOICE_MODEL") || st.model, C.fallback_model])]) {
    const rs = await once(model), bad = rs.find((r) => !r.ok)
    if (!bad) {
      const parts = await Promise.all(rs.map((r) => r.arrayBuffer()))
      const audio = new Uint8Array(parts.reduce((n, p) => n + p.byteLength, 0)); let o = 0
      for (const p of parts) { audio.set(new Uint8Array(p), o); o += p.byteLength }
      await sb.from("admin_log").insert({ who, action: "chanzo voice sample", target: lines.map((l: any) => l.speaker).join("+"), detail: { lang, model, chars, setup: st.label } })
      return new Response(audio, { headers: { "Content-Type": "audio/mpeg", "X-Model": model, ...CORS } })
    }
    console.error(`chanzo-voice-sample: ${model} ${bad.status}`)
    if (![400, 404, 422].includes(bad.status)) return json({ error: `ElevenLabs refused it (${bad.status}). Check the key and your credits.` }, 502)
  }
  return json({ error: "No voice model accepted that sample." }, 502)
})
