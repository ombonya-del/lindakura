// chanzo-voice-sample: voice one short line straight away, so editors can hear a voice before an episode is voiced.
// Same voices, models and settings as scripts/chanzo_episode.py (keep the two in step). Editors only.
//
// Body: { speaker: "CHANZO" | "FACTCHEKA", lang: "en" | "sw" | "sheng", text }  → audio/mpeg
// Deploy:  supabase functions deploy chanzo-voice-sample --project-ref ctwekfmjkxatixpfbour
// Secret:  ELEVENLABS_API_KEY (Edge Functions → Secrets), the same key as in GitHub.
import { createClient } from "npm:@supabase/supabase-js@2"

const SUPABASE_URL = Deno.env.get("SUPABASE_URL") ?? ""
const SERVICE = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") ?? ""
const ANON = Deno.env.get("SUPABASE_ANON_KEY") ?? ""
const XI = Deno.env.get("ELEVENLABS_API_KEY") ?? ""
const sb = createClient(SUPABASE_URL, SERVICE)

export const VOICES: Record<string, string> = { CHANZO: "v9jveNHRvJGBWJrgURbD", FACTCHEKA: "KK5Gx9EDWa7fLFEQYUn3" }
export const MODELS: Record<string, string> = { en: "eleven_multilingual_v2", sw: "eleven_v3", sheng: "eleven_v3" }
const FALLBACK = "eleven_multilingual_v2"
const MAX_CHARS = 400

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
  const speaker = String(b?.speaker || ""), lang = String(b?.lang || ""), text = String(b?.text || "").trim().slice(0, MAX_CHARS)
  if (!VOICES[speaker] || !MODELS[lang] || text.length < 2) return json({ error: "Choose a voice, a language and a line." }, 400)

  for (const model of [...new Set([MODELS[lang], FALLBACK])]) {
    const r = await fetch(`https://api.elevenlabs.io/v1/text-to-speech/${VOICES[speaker]}?output_format=mp3_44100_128`, {
      method: "POST",
      headers: { "xi-api-key": XI, "Content-Type": "application/json", Accept: "audio/mpeg" },
      body: JSON.stringify({ text, model_id: model, voice_settings: { stability: 0.45, similarity_boost: 0.8, style: 0.15 } }),
    })
    if (r.ok) {
      await sb.from("admin_log").insert({ who, action: "chanzo voice sample", target: speaker, detail: { lang, model, chars: text.length } })
      return new Response(await r.arrayBuffer(), { headers: { "Content-Type": "audio/mpeg", "X-Model": model, ...CORS } })
    }
    console.error(`chanzo-voice-sample: ${model} ${r.status}`)
    if (![400, 422].includes(r.status)) return json({ error: `ElevenLabs refused it (${r.status}). Check the key and your credits.` }, 502)
  }
  return json({ error: "No voice model accepted that line." }, 502)
})
