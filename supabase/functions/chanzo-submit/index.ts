// chanzo-submit: a claim sent to Chanzo? from public KuraMaisha (kuramaisha.theluthi.org), with no account.
//
// Checks a Cloudflare Turnstile token first, then the limits (5 a day per sender, 300 a day in all; see the
// chanzo_limit trigger). Writes the claim with status 'new' and starts chanzo-transcribe at once (chanzo.yml stays the 20-minute backup).
// The sender's IP address is never stored: only a hash that changes every day, wiped after two days.
// This function logs counts and error types only, never a claim.
//
// Deploy:  supabase functions deploy chanzo-submit --project-ref ctwekfmjkxatixpfbour
// Secret:  TURNSTILE_SECRET (Edge Functions → Secrets). Without it the function refuses every claim.
import { createClient } from "npm:@supabase/supabase-js@2"

const SUPABASE_URL = Deno.env.get("SUPABASE_URL") ?? ""
const SERVICE = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") ?? ""
const TURNSTILE_SECRET = Deno.env.get("TURNSTILE_SECRET") ?? ""
const sb = createClient(SUPABASE_URL, SERVICE, { auth: { persistSession: false } })

const ORIGINS = ["https://kuramaisha.theluthi.org", "https://theluthi.org"]
const HOSTS = ["kuramaisha.theluthi.org"]          // production only: never localhost
const ACTION = "chanzo_claim"                         // set on the widget in index.html
const AUDIO = new Map([["audio/webm", "webm"], ["audio/ogg", "ogg"], ["audio/mp4", "m4a"], ["audio/mpeg", "mp3"],
  ["audio/aac", "aac"], ["audio/x-m4a", "m4a"], ["audio/wav", "wav"]])
const TOPICS = ["disinfo", "bribery", "intimidation", "registration", "station", "results", "other"]
const MAX_AUDIO = 5 * 1024 * 1024

const cors = (req: Request) => {
  const o = req.headers.get("Origin") ?? ""
  return {
    "Access-Control-Allow-Origin": ORIGINS.includes(o) ? o : ORIGINS[0],
    "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Vary": "Origin",
  }
}

async function sha256(s: string) {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s))
  return [...new Uint8Array(d)].map(b => b.toString(16).padStart(2, "0")).join("")
}

// Siteverify: the token must be fresh (each is single-use), made for this action, on our own host.
async function human(token: string, ip: string, key: string) {
  if (!token || token.length > 2048) return false
  const body = new FormData()
  body.set("secret", TURNSTILE_SECRET)
  body.set("response", token)
  body.set("idempotency_key", key)              // a retry of the same claim may re-check the same token
  if (ip) body.set("remoteip", ip)
  try {
    const r = await fetch("https://challenges.cloudflare.com/turnstile/v0/siteverify",
      { method: "POST", body, signal: AbortSignal.timeout(8000) })
    const j = await r.json().catch(() => ({}))
    return j.success === true && j.action === ACTION && HOSTS.includes(String(j.hostname || ""))
  } catch {
    return false                                // Cloudflare unreachable: refuse rather than let it through
  }
}

Deno.serve(async (req) => {
  const CORS = cors(req)
  const json = (body: unknown, status = 200) =>
    new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...CORS } })
  if (req.method === "OPTIONS") return new Response("ok", { headers: CORS })
  if (req.method !== "POST") return json({ error: "Method not allowed" }, 405)
  if (!TURNSTILE_SECRET) return json({ error: "closed" }, 503)

  let f: FormData
  try { f = await req.formData() } catch { return json({ error: "bad form" }, 400) }
  const ip = (req.headers.get("x-forwarded-for") ?? "").split(",")[0].trim()
  // The phone picks the claim's id, so pressing Send twice never makes two claims.
  const id = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(String(f.get("id"))) ? String(f.get("id")).toLowerCase() : crypto.randomUUID()
  if (!(await human(String(f.get("turnstile") ?? ""), ip, id))) return json({ error: "check" }, 403)

  const kind = f.get("kind") === "voice" ? "voice" : "text"
  const lang = f.get("lang") === "sw" ? "sw" : "en"
  const spoken = ["en", "sw", "sheng"].includes(String(f.get("spoken"))) ? String(f.get("spoken")) : null
  const topic = TOPICS.includes(String(f.get("topic"))) ? String(f.get("topic")) : null
  const county = String(f.get("county") ?? "").slice(0, 40) || null
  if (f.get("consent") !== "true") return json({ error: "consent" }, 400)

  const day = new Date().toISOString().slice(0, 10)
  const row: Record<string, unknown> = { id, kind, lang, spoken, topic, county, consent: true, status: "new",
    user_id: null, channel: "public", ip_hash: await sha256(`${ip}|${day}|${TURNSTILE_SECRET}`) }

  let uploaded = ""
  if (kind === "voice") {
    const audio = f.get("audio")
    if (!(audio instanceof File) || audio.size < 1000 || audio.size > MAX_AUDIO) return json({ error: "audio" }, 400)
    const mime = (audio.type || "").split(";")[0]
    const ext = AUDIO.get(mime)
    if (!ext) return json({ error: "audio type" }, 400)
    const dur = Number(f.get("duration_s"))
    row.duration_s = Number.isFinite(dur) ? Math.min(75, Math.max(0, Math.round(dur * 10) / 10)) : null
    row.audio_path = uploaded = `public/${id}.${ext}`
    const { error } = await sb.storage.from("chanzo").upload(uploaded, audio, { contentType: mime, upsert: false })
    if (error) { console.error("upload failed"); return json({ error: "upload" }, 500) }
  } else {
    const text = String(f.get("text") ?? "").trim()
    if (text.length < 10 || text.length > 1000) return json({ error: "text" }, 400)
    row.text = text
  }

  const { error } = await sb.from("chanzo_submissions").insert(row)
  if (error && error.code === "23505") {        // already saved: the same claim sent twice
    if (uploaded) await sb.storage.from("chanzo").remove([uploaded]).catch(() => {})
    return json({ ok: true, id })
  }
  if (error) {
    if (uploaded) await sb.storage.from("chanzo").remove([uploaded])
    const limit = /claims today|a lot of claims/.test(error.message)
    console.error(limit ? "limit reached" : "insert failed")
    return json({ error: limit ? "limit" : "save", message: limit ? error.message : undefined }, limit ? 429 : 500)
  }
  console.log("public claim saved")
  // Transcribe straight away, as signed-in claims are; the chanzo.yml job stays as the backup.
  const transcribe = fetch(`${SUPABASE_URL}/functions/v1/chanzo-transcribe`, {
    method: "POST", headers: { Authorization: `Bearer ${SERVICE}`, apikey: SERVICE, "Content-Type": "application/json" },
    body: JSON.stringify({ id }),
  }).then(r => { if (!r.ok) console.error("transcribe " + r.status) }).catch(() => console.error("transcribe failed"))
  // @ts-ignore EdgeRuntime is provided by Supabase Edge Functions: keep working after the reply
  if (typeof EdgeRuntime !== "undefined") EdgeRuntime.waitUntil(transcribe); else await transcribe
  return json({ ok: true, id })
})
