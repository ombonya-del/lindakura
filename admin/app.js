// the·lu·thi admin. Plain JavaScript, no build step. Every read and write goes to Supabase as the
// signed-in person; the database refuses anyone who is not an editor.
(() => {
"use strict";
const $ = s => document.querySelector(s), main = $("#main");
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const store = { get: k => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch {} } };
const SECTIONS = { violence: "Violence", disinfo: "Disinformation", stations: "Polling stations", results: "Results", registration: "Voters' register", id: "ID cards", nominations: "Nominations" };
const LABELS = ["Threat", "Ethnic incitement", "Ethnic mobilisation", "Abusive language", "Unverified allegation", "Unverified claim", "Disputed", "Reported claim", "Alarmist rhetoric", "Check the bill", "Analysis", "News", "Public figure", "Commentary"];
const HOT = ["Threat", "Ethnic incitement", "Unverified allegation"];   // the labels that can need review
const day = d => new Date(d).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "Africa/Nairobi" });
const when = d => { if (!d) return "never"; const m = Math.round((Date.now() - new Date(d)) / 6e4);
  return m < 1 ? "just now" : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : m < 2880 ? "yesterday" : m < 14400 ? `${Math.round(m / 1440)} days ago` : day(d); };

/* ---------- session ---------- */
let cfg, at = null, atExp = 0, renewing = null;
const keep = s => { at = s.access_token; atExp = Date.now() + (+s.expires_in || 3600) * 1000 - 6e4; if (s.refresh_token) store.set("ta_rt", s.refresh_token); };
const forget = () => { at = null; store.set("ta_rt", null); };
async function renewOnce() {
  const rt = store.get("ta_rt"); if (!rt) return false;
  const r = await fetch(cfg.supabaseUrl + "/auth/v1/token?grant_type=refresh_token", { method: "POST", headers: { apikey: cfg.supabaseAnonKey, "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: rt }) });
  if (r.ok) { keep(await r.json()); return true; }
  if (r.status === 400 || r.status === 401 || r.status === 403) forget();
  return false;
}
// One renewal at a time, across open tabs too.
const renew = () => renewing || (renewing = (navigator.locks ? navigator.locks.request("ta_renew", renewOnce) : renewOnce()).finally(() => { renewing = null; }));
async function api(path, { method = "GET", body, prefer, raw, blob } = {}) {
  if ((!at || Date.now() > atExp) && !(await renew())) { if (!store.get("ta_rt")) { showLogin(); throw new Error("Please sign in again."); } throw new Error("Couldn't reach the server. Try again."); }
  let r;
  try { r = await fetch(cfg.supabaseUrl + path, { method, headers: { apikey: cfg.supabaseAnonKey, Authorization: "Bearer " + at, "Content-Type": "application/json", ...(prefer ? { Prefer: prefer } : {}) }, body: body && JSON.stringify(body) }); }
  catch { throw new Error("No connection. Check your internet and try again."); }
  if (blob && r.ok) return r.blob();
  const t = await r.text(); let j = null; try { j = t ? JSON.parse(t) : null; } catch {}
  if (!r.ok) throw new Error((j && (j.message || j.msg || j.error)) || "Something went wrong (" + r.status + ").");
  return raw ? { data: j, range: r.headers.get("content-range") } : j;
}
const rpc = (f, body = {}) => api("/rest/v1/rpc/" + f, { method: "POST", body });

async function google(hint) {
  try { sessionStorage.setItem("ta_try", "1"); } catch {}
  location.assign(cfg.supabaseUrl + "/auth/v1/authorize?provider=google&redirect_to=" + encodeURIComponent(location.origin + "/") + (hint ? "&login_hint=" + encodeURIComponent(hint) : ""));
}
function showLogin(msg) {
  $("#nav").hidden = $("#signout").hidden = true; setBadge(0);
  main.innerHTML = `<div class="login"><h1>Admin sign-in</h1><p class="muted">For the·lu·thi admins only. Partners sign in at <a href="https://theluthi.org">theluthi.org</a>.</p>
    <button class="go" type="button" id="g">Continue with Google</button><p class="muted or">or</p>
    <form id="lf" novalidate><label for="em">Email address</label><input id="em" type="email" autocomplete="email" inputmode="email"><button>Email me a sign-in link</button></form>
    <p class="err" id="lm" role="alert">${esc(msg || "")}</p></div>`;
  $("#g").onclick = () => google(store.get("ta_google"));
  $("#lf").onsubmit = async e => { e.preventDefault(); const email = $("#em").value.trim(), m = $("#lm");
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) { m.textContent = "Enter a valid email address."; return; }
    try { const r = await fetch(cfg.supabaseUrl + "/auth/v1/otp?redirect_to=" + encodeURIComponent(location.origin + "/"), { method: "POST", headers: { apikey: cfg.supabaseAnonKey, "Content-Type": "application/json" }, body: JSON.stringify({ email, create_user: false }) });
      m.className = "muted"; m.textContent = r.status === 429 ? "Too many requests. Wait a minute and try again." : "If that address has access, a link is on its way. It works once."; }
    catch { m.textContent = "No connection. Check your internet and try again."; } };
}

/* ---------- small helpers ---------- */
let toastT;
function toast(text, undo) { const t = $("#toast"); t.innerHTML = `<span>${esc(text)}</span>`; if (undo) { const b = document.createElement("button"); b.className = "plain"; b.textContent = "Undo"; b.onclick = () => { t.className = ""; undo(); }; t.append(b); }
  t.className = "on"; clearTimeout(toastT); toastT = setTimeout(() => { t.className = ""; }, undo ? 8000 : 5000); }
const busy = async (b, fn) => { b.disabled = true; try { return await fn(); } catch (e) { toast(e.message); } finally { b.disabled = false; } };
const setBadge = n => { try { n ? navigator.setAppBadge?.(n)?.catch(() => {}) : navigator.clearAppBadge?.()?.catch(() => {}); } catch {} };
const count = (id, n) => { const e = $(id); e.textContent = n; e.hidden = !n; };
const TABS = ["review", "chanzo", "archive", "reports", "health", "people"];
const tab = () => { const t = location.hash.slice(1).replace("evidence", "archive"); return TABS.includes(t) ? t : "review"; };

/* ---------- review ---------- */
let posts = [], show = "todo", editing = null;
const due = p => p.needs_review && !p.reviewed && !p.hidden;
const LISTS = { todo: ["To review", due], live: ["On dashboards", p => !p.hidden], hidden: ["Hidden", p => p.hidden] };
const pick = k => posts.filter(LISTS[k][1]).sort((a, b) => (k === "todo" ? (a.review_since || "").localeCompare(b.review_since || "") || b.views - a.views : 0) || b.posted_on.localeCompare(a.posted_on));
async function loadPosts() { posts = await api("/rest/v1/x_watch_items?select=*&order=posted_on.desc&limit=1000"); counts(); }
function postCard(p) {
  const meta = `<div class="meta"><b class="${HOT.includes(p.label) ? "hot" : ""}">${esc(p.label)}</b><span>${esc(SECTIONS[p.section])}</span><span>${p.handle ? "@" + esc(p.handle) : "Small account"}</span><span>${day(p.posted_on)}</span><span>${(p.views || 0).toLocaleString()} views</span>${due(p) ? `<span>Queued ${when(p.review_since)}</span>` : p.reviewed ? `<span class="ok">Approved</span>` : ""}</div>`;
  const open = /^https:\/\/x\.com\//.test(p.url) ? `<a class="x" href="${esc(p.url)}" target="_blank" rel="noopener noreferrer">Open on X</a>` : "";
  if (editing === p.id) return `<form class="card" data-id="${esc(p.id)}">${meta}${open}
    <label for="e-sum">Summary</label><textarea id="e-sum" rows="4" maxlength="300" required>${esc(p.summary)}</textarea>
    <label for="e-lab">Label</label><select id="e-lab">${[...new Set([p.label, ...LABELS])].map(l => `<option${l === p.label ? " selected" : ""}>${esc(l)}</option>`).join("")}</select>
    <label for="e-sec">Section</label><select id="e-sec">${Object.entries(SECTIONS).map(([k, l]) => `<option value="${k}"${k === p.section ? " selected" : ""}>${esc(l)}</option>`).join("")}</select>
    <div class="acts edit"><button class="go">Save and approve</button><button type="button" data-do="cancel">Cancel</button></div></form>`;
  const acts = p.hidden ? `<button data-do="restore">Put back</button>` : `${!due(p) ? "" : `<button class="go" data-do="approve">Approve</button>`}<button data-do="edit">Edit</button><button class="danger" data-do="hide">Hide</button>`;
  return `<article class="card" data-id="${esc(p.id)}">${meta}<p class="sum">${esc(p.summary)}</p>${open}<div class="acts">${acts}</div></article>`;
}
function drawReview() {
  const n = pick("todo").length, list = pick(show);
  main.innerHTML = `<h1>${n ? `${n} post${n > 1 ? "s" : ""} to review` : "Nothing to review"}</h1><p class="muted">Posts go straight to the dashboards. Only threats, incitement and allegations with 1,000 views or more come here, never more than 9.</p>
    <div class="seg" role="group" aria-label="Show">${Object.entries(LISTS).map(([k, [l]]) => `<button type="button" data-show="${k}" aria-pressed="${k === show}">${l} ${pick(k).length}</button>`).join("")}</div>
    ${list.length ? list.map(postCard).join("") : `<p class="muted">${{ todo: "You'll get an email when a post has waited 30 minutes.", live: "No posts yet.", hidden: "No hidden posts." }[show]}</p>`}`;
}
async function change(p, patch, said) {
  const was = Object.fromEntries(Object.keys(patch).map(k => [k, p[k]]));
  const save = async v => { const r = await api("/rest/v1/x_watch_items?id=eq." + encodeURIComponent(p.id), { method: "PATCH", body: v, prefer: "return=representation" }); if (!r || !r.length) throw new Error("That change wasn't saved. Sign out and in again."); Object.assign(p, v); counts(); if (tab() === "review") drawReview(); };
  await save(patch); toast(said, () => save(was).catch(e => toast(e.message)));
}


/* ---------- Chanzo? claims sent from KuraMaisha ---------- */
const chz = { rows: [], eps: [], fc: [], sounds: [], desk: [], posts: [], show: "todo", audio: {}, poll: null, fixing: null };
const VERD = { FALSE: "False", MISLEADING: "Misleading", TRUE: "True", UNVERIFIED: "Unverified" };
// Work in progress, kept on this device until saved (like UkweliSRHR's Uliza desk): text being written, whether it
// came from the AI, and your own words from before an AI draft replaced them.
const chzGet = (k, d) => { try { return JSON.parse(localStorage.getItem("chz." + k)) || d; } catch { return d; } };
const chzSet = (k, v) => { try { localStorage.setItem("chz." + k, JSON.stringify(v)); } catch {} };
const chzW = { text: chzGet("text", {}), said: chzGet("said", {}), ai: chzGet("ai", {}), prev: chzGet("prev", {}) };
const chzPut = () => Object.entries(chzW).forEach(([k, v]) => chzSet(k, v));
const chzSaid = r => chzW.said[r.id] ?? (r.transcript_clean || r.transcript || r.text || "");
// One part per "?" or line, numbering removed: the same rule the chanzo-draft function uses.
function chzParts(text) {
  const parts = String(text || "").replace(/\r/g, "").split(/(?<=\?)\s+|\n+/)
    .map(x => x.replace(/^\s*(?:\(?\d+[.):]|\(?[a-e][.)]|[-•*])\s*/i, "").trim()).filter(x => x.length > 3);
  return parts.length > 1 ? parts.slice(0, 10) : [];
}
const chzReady = r => r.verdict ? 1 : 0;
const CHZ_LISTS = { todo: ["To read", r => ["new", "transcribed", "failed"].includes(r.status)], shortlisted: ["Shortlisted", r => r.status === "shortlisted"], done: ["Used or rejected", r => ["used", "rejected"].includes(r.status)] };
const CHZ_ST = { new: "Transcribing", transcribed: "Ready to read", failed: "Couldn't transcribe: listen to it", shortlisted: "Shortlisted", used: "Used on the show", rejected: "Rejected" };
const CHZ_TOPIC = { disinfo: "Disinformation", bribery: "Vote buying", intimidation: "Intimidation", registration: "Registration", station: "Polling station", results: "Results", other: "Other" };
async function loadChanzo() { [chz.rows, chz.eps, chz.fc] = await Promise.all([api("/rest/v1/chanzo_submissions?select=*&order=created_at.desc&limit=300"), api("/rest/v1/chanzo_episodes?select=*&order=created_at.desc&limit=30"),
    api("/rest/v1/fact_checks?select=id,url,source,published_on,verdict,claim,claim_sw,alert_t,status,hidden_by&status=neq.skipped&order=published_on.desc.nullslast&limit=100").catch(() => [])]);
  chz.sounds = await api("/rest/v1/chanzo_sounds?select=id,name,take,path,chosen,chosen_by,created_at&order=take.desc").catch(() => []);
  chz.posts = await api("/rest/v1/chanzo_social_posts?select=episode,item,platform,url,posted_at&order=posted_at.desc&limit=400").catch(() => []);
  chz.desk = await api("/rest/v1/chanzo_desk?select=*&status=in.(suggested,picked)&order=score.desc,published_on.desc&limit=60").catch(() => []); count("#n-chanzo", chz.rows.filter(r => r.status === "transcribed").length); }
function chzCard(r) {
  const audio = r.kind === "voice" ? (r.audio_deleted_at ? `<p class="muted">Audio deleted after 30 days.</p>` : chz.audio[r.id] ? `<audio controls src="${chz.audio[r.id]}" style="width:100%;margin:6px 0"></audio>` : `<button type="button" data-zlisten="${esc(r.id)}">Listen</button>`) : "";
  const body = r.kind === "voice" ? r.transcript : r.text;
  const vform = r.status === "shortlisted" || r.status === "transcribed" || (r.status === "failed" && r.kind === "text") ? chzForm(r) : "";
  const acts = r.status === "shortlisted" ? `<button data-zset="transcribed">Back to the list</button>`
    : ["used", "rejected"].includes(r.status) ? `<button data-zset="transcribed">Back to the list</button>`
    : `<button class="go" data-zset="shortlisted">Shortlist</button><button class="danger" data-zset="rejected">Reject</button>${["new", "failed", "transcribed"].includes(r.status) && r.kind === "voice" ? `<button data-zredo="${esc(r.id)}">Transcribe again</button>` : ""}`;
  return `<article class="card" data-zid="${esc(r.id)}"><div class="meta"><b>${r.channel === "editor" ? "Added by an editor" : r.channel === "radar" ? "From the radar" + (r.claim_score != null ? " · score " + r.claim_score : "") : r.channel === "factcheck" ? "From a fact-checker" : r.kind === "voice" ? "Voice note" + (r.duration_s ? " · " + Math.round(r.duration_s) + "s" : "") : "Written"}</b>${r.source_name ? `<span>${esc(r.source_name)}</span>` : ""}<span>${r.lang === "sw" ? "Kiswahili" : "English"}</span>${r.county ? `<span>${esc(r.county)}</span>` : ""}${r.topic ? `<span>${esc(CHZ_TOPIC[r.topic] || r.topic)}</span>` : ""}<span>${when(r.created_at)}</span><span class="${r.status === "failed" ? "bad" : ""}">${esc(CHZ_ST[r.status] || r.status)}</span>${r.verdict ? `<b class="${r.verdict === "TRUE" ? "ok" : "hot"}">Verdict: ${esc(VERD[r.verdict])}</b>` : ""}</div>
    <p class="sum">${esc(r.summary || (r.status === "new" ? "Being transcribed…" : "No summary yet."))}</p>
    ${Array.isArray(r.seen_in) && r.seen_in.length ? `<details><summary>Where it was seen (${r.seen_in.length})</summary><ul>${r.seen_in.map(x => `<li><a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">${esc(x.source || x.kind)}</a>${x.kind === "x" ? " · X" + (x.views ? " · " + Number(x.views).toLocaleString() + " views" : "") : x.kind === "show" ? " · show" : " · news"}</li>`).join("")}</ul></details>`
      : r.source_url ? `<a class="x" href="${esc(r.source_url)}" target="_blank" rel="noopener noreferrer">${r.channel === "factcheck" ? "Read the fact-check" : "Open the source"}</a>` : ""}
    ${body ? `<details><summary>${r.kind === "voice" ? "Transcript" : r.channel === "radar" ? "The claim, in our words" : r.channel === "factcheck" ? "The claim, in our words" : "What they wrote"}</summary><p>${esc(body)}</p>${r.transcript_clean ? `<p class="muted"><b>Cleaned up by an editor:</b> ${esc(r.transcript_clean)}</p>` : ""}</details>` : ""}${audio}${chzResearch(r)}${vform}<div class="acts">${acts}</div></article>`;
}
// Claude's research: a complete, sourced fact-check with a proposed verdict. The editor approves, edits or asks for more.
function chzResearch(r) {
  if (!["transcribed", "shortlisted"].includes(r.status) || r.channel === "factcheck") return "";
  const id = esc(r.id), st = r.research_status, x = r.research || {};
  const dig = `<details style="margin-top:6px"><summary>Ask Claude to dig further</summary><textarea name="dignote" rows="2" maxlength="1000" placeholder="e.g. Check IEBC's latest notice on registration dates, and whether this applies to 2027."></textarea>
      <div class="acts"><button type="button" data-zdig="${id}">Send back to Claude</button></div></details>`;
  if (st === "queued" || st === "researching") return `<div class="card" style="background:var(--mist);margin:10px 0"><b>Claude is researching this claim…</b><p class="muted" style="margin:4px 0 0">Usually a few minutes. Press Refresh in Chanzo to see it.</p></div>`;
  if (st === "failed") return `<div class="card" style="background:#FFF4EF;margin:10px 0"><b class="bad">Claude couldn't finish the research.</b><div class="acts"><button type="button" data-zdig="${id}">Try again</button></div></div>`;
  if (st !== "done") return r.status === "transcribed" ? `<div class="acts"><button type="button" data-zdig="${id}">Ask Claude to research this claim</button></div>` : "";
  const warn = (x.warnings || []).length ? `<p class="bad" style="margin:6px 0">⚠ Look closely: ${esc(x.warnings.join("; "))}</p>` : "";
  return `<div class="card" data-zres="${id}" style="background:var(--mist);margin:10px 0">
      <div class="meta"><b>Claude's fact-check</b><b class="${x.verdict === "TRUE" ? "ok" : "hot"}">Proposed verdict: ${esc(VERD[x.verdict] || x.verdict || "")}</b><span>Confidence: ${esc(x.confidence || "")}</span>${x.researched_at ? `<span>${when(x.researched_at)}</span>` : ""}</div>${warn}
      ${x.on_air ? `<p><b>On air:</b> ${esc(x.on_air)}</p>` : ""}<p>${esc(x.evidence || "")}</p>
      ${(x.sources || []).length ? `<p style="margin:6px 0 2px"><b>Sources</b></p><ol style="margin:0 0 6px;padding-left:20px">${x.sources.map(s => `<li><a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.title || s.url)}</a>${s.publisher ? " · " + esc(s.publisher) : ""}${s.date ? " · " + esc(s.date) : ""}</li>`).join("")}</ol>` : ""}
      ${x.unconfirmed ? `<p class="muted"><b>Not confirmed:</b> ${esc(x.unconfirmed)}</p>` : ""}${x.right_of_reply ? `<p class="muted"><b>Offer a right of reply to:</b> ${esc(x.right_of_reply)}</p>` : ""}${x.other_claims ? `<p class="muted"><b>Other claims in this note, not covered:</b> ${esc(x.other_claims)}</p>` : ""}
      <div class="acts">${r.status === "transcribed" ? `<button type="button" class="go" data-zapprove="${id}">Approve and shortlist</button>` : `<span class="ok">Shortlisted</span>`}<span class="muted">or edit it in the form below before saving</span></div>${dig}</div>`;
}
function chzForm(r) {
  const res = r.research_status === "done" ? r.research || {} : {};
  const id = esc(r.id), text = chzW.text[r.id] ?? r.evidence ?? res.evidence ?? "", parts = chzParts(chzSaid(r));
  const fix = chz.fixing === r.id ? `<div class="card" style="background:#FFF4EF;margin:8px 0">
      <b>Ask the AI to cover everything</b><p class="muted" style="margin:2px 0 8px">The AI rewrites the draft in the box, keeping what was right. Your current text is kept so you can restore it.</p>
      ${parts.length ? `<p class="muted" style="margin:0 0 6px"><b>This note raises ${parts.length} things. Tick the ones the draft missed or covered badly:</b></p>
        ${parts.map((x, i) => `<label style="display:flex;gap:8px;align-items:flex-start;font-weight:400;margin:0 0 6px"><input type="checkbox" name="miss_${i}" style="width:16px;height:16px;min-height:0;margin:3px 0 0;padding:0;flex:none"><span>${esc(x)}</span></label>`).join("")}` : ""}
      <label for="fx-${id}">What's missing or wrong${parts.length ? " (optional)" : ""}</label><textarea id="fx-${id}" name="fixnote" rows="2" maxlength="1000" placeholder="e.g. She also asks where she can register."></textarea>
      <div class="acts"><button type="button" class="go" data-zfix="${id}">✨ Redraft: cover everything</button><button type="button" data-znotfix="1">Cancel</button></div></div>` : "";
  return `<form class="card" style="background:var(--bg);margin:10px 0" data-zv="${id}">
      <label for="v-s-${id}">What they said (correct transcription mistakes here; the AI reads this)</label><textarea id="v-s-${id}" name="said" rows="3" maxlength="4000">${esc(chzSaid(r))}</textarea>
      <label for="v-a-${id}">The claim as it will be read on air</label><textarea id="v-a-${id}" name="on_air" rows="2" maxlength="300" required>${esc(r.on_air || res.on_air || r.summary || r.text || "")}</textarea>
      <label for="v-e-${id}">The fact-check, in plain words</label><textarea id="v-e-${id}" name="evidence" rows="8" maxlength="1000" placeholder="What the evidence shows, and who says so. Press ✨ AI draft for a first draft.">${esc(text)}</textarea>
      ${chzW.ai[r.id] ? `<p class="muted" style="margin:2px 0">AI draft: check it covers everything they said, replace every [CHECK: …], then edit before saving.</p>` : ""}
      <div class="acts"><button type="button" data-zdraft="${id}">${text ? "✨ Redraft" : "✨ AI draft"}</button>${text ? `<button type="button" data-znotdone="${id}">⚠ Not complete?</button>` : ""}${chzW.prev[r.id] != null ? `<button type="button" data-zrestore="${id}">↩ Restore my own draft</button>` : ""}</div>
      ${fix}
      <label for="v-v-${id}">Verdict</label><select id="v-v-${id}" name="verdict"><option value="">Choose…</option>${Object.entries(VERD).map(([k, l]) => `<option value="${k}"${(r.verdict || res.verdict) === k ? " selected" : ""}>${l}</option>`).join("")}</select>
      <label for="v-u-${id}">Link to the evidence (archive copy or official page)</label><input id="v-u-${id}" name="evidence_url" type="url" placeholder="https://" value="${esc(r.evidence_url || ((res.sources || [])[0] || {}).url || "")}">
      <div class="acts edit"><button class="go">${r.status === "shortlisted" ? "Save verdict" : "Save and shortlist"}</button></div></form>`;
}
const EP_ST = { drafting: "Drafting the script…", ready: "Script ready to check", approved: "Approved, not voiced yet", voicing: "Voicing…", voiced: "Voiced: listen, then publish", published: "Published in KuraMaisha", failed: "Drafting failed" };
const mins = s => s ? `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}` : "";
const listen = (path, label) => chz.audio[path] ? `<audio controls${chz.vsNew === path ? " autoplay" : ""} src="${chz.audio[path]}" style="width:100%;margin:4px 0"></audio>` : `<button type="button" data-eplisten="${esc(path)}">${esc(label)}</button>`;
// Social media: each clip's 9:16 video, the ready-made post texts, and where it has been posted.
const SOC = [["youtube", "YouTube Shorts"], ["tiktok", "TikTok"], ["instagram", "Instagram Reel"], ["x", "X"]];
const socText = (p, k) => !p?.[k] ? "" : k === "youtube" ? `${p.youtube.title}\n\n${p.youtube.description}` : k === "x" ? p.x.text : p[k].caption;
function social(e) {
  const vids = (e.clips || []).filter(c => c.video);
  if (!vids.length || !["voiced", "published"].includes(e.status)) return "";
  const done = (c, k) => chz.posts.find(x => x.episode === e.id && x.item === `clip-${c.n}-${c.lang}` && x.platform === k);
  const total = vids.length * SOC.length, posted = vids.reduce((n, c) => n + SOC.filter(([k]) => done(c, k)).length, 0);
  const full = ["en", "sw"].filter(l => e["video_" + l]).map(l => `<button type="button" data-epvideo="${esc(e["video_" + l])}">Download full episode video (${l === "sw" ? "Kiswahili" : "English"}, 16:9)</button>`).join("");
  return `<details data-keep="so-${esc(e.id)}"><summary>Social media videos · ${posted} of ${total} posted</summary>
    ${full ? `<p class="muted" style="margin:8px 0 4px">The whole episode, for a YouTube upload (too big for the posting run):</p><div class="acts">${full}</div>` : ""}
    <p class="muted">${e.status === "published" ? "The posting run puts these up each morning (GitHub release chanzo-episode-" + esc(e.number) + "). You can also post by hand: download, copy the text, paste the link back." : "These go to social media only after you publish in KuraMaisha."} Always switch on the platform's AI label.</p>
    ${vids.map(c => `<div class="card" style="background:var(--bg)"><b>Claim ${c.n} · ${{ sw: "Kiswahili", sheng: "Sheng" }[c.lang] || "English"}</b>
      <div class="acts"><button type="button" data-epvideo="${esc(c.video)}">Download video</button>${SOC.map(([k, l]) => c.post?.[k] ? `<button type="button" data-copy="${esc(socText(c.post, k))}">Copy ${l} text</button>` : "").join("")}</div>
      <form data-sop="${esc(e.id)}" data-item="clip-${c.n}-${c.lang}">${SOC.map(([k, l]) => { const d = done(c, k);
        return d?.url ? `<p style="margin:4px 0">${l}: <a href="${esc(d.url)}" target="_blank" rel="noopener">${esc(d.url.replace(/^https:\/\/(www\.)?/, ""))}</a></p>`
          : `<label for="so-${k}-${c.n}-${c.lang}-${esc(e.id)}">${l} link</label><input id="so-${k}-${c.n}-${c.lang}-${esc(e.id)}" name="${k}" type="url" placeholder="https://" pattern="https://.*">`; }).join("")}
      ${SOC.every(([k]) => done(c, k)?.url) ? "" : `<div class="acts edit"><button class="go">Save links</button></div>`}</form></div>`).join("")}</details>`;
}
function epCard(e) {
  const busyNow = ["drafting", "voicing"].includes(e.status);
  const scripts = e.script_en || e.script_sw ? `<details data-keep="sc-${esc(e.id)}"${e.status === "ready" ? " open" : ""}><summary>Scripts (English and Kiswahili, plus Sheng clips)</summary><form data-epf="${esc(e.id)}">
      <p class="muted">One spoken line per line, starting CHANZO: or FACTCHEKA:. [BUZZER] on its own line. Keep the ## headings. Editing an approved script sends it back for approval.</p>
      <label for="s-en-${esc(e.id)}">English</label><textarea id="s-en-${esc(e.id)}" name="script_en" rows="16">${esc(e.script_en || "")}</textarea>
      <label for="s-sw-${esc(e.id)}">Kiswahili</label><textarea id="s-sw-${esc(e.id)}" name="script_sw" rows="16">${esc(e.script_sw || "")}</textarea>
      <label for="s-sh-${esc(e.id)}">Sheng clips (one ## CLAIM section per claim; clips only, no full episode). Have a Sheng speaker read it.</label><textarea id="s-sh-${esc(e.id)}" name="script_sheng" rows="10">${esc(e.script_sheng || "")}</textarea>
      <div class="acts edit"><button class="go">Save scripts</button></div></form></details>` : "";
  const cards = (e.claims || []).length && e.status !== "drafting" ? `<details data-keep="cc-${esc(e.id)}"><summary>Claim cards in KuraMaisha (English and Kiswahili)</summary><form data-epc="${esc(e.id)}">
      <p class="muted">What people see under the episode. The Kiswahili is translated when the episode is drafted; correct it here.</p>
      ${e.claims.map((c, i) => `<div class="card" style="background:var(--bg)"><b>Claim ${i + 1}</b> · ${esc(c.verdict)}<p style="margin:6px 0">${esc(c.claim)}</p><p class="muted">${esc(c.evidence || "")}</p>
        <label for="c-sw-${i}-${esc(e.id)}">Claim in Kiswahili</label><textarea id="c-sw-${i}-${esc(e.id)}" name="claim_sw_${i}" rows="2" maxlength="300">${esc(c.claim_sw || "")}</textarea>
        <label for="e-sw-${i}-${esc(e.id)}">Evidence in Kiswahili</label><textarea id="e-sw-${i}-${esc(e.id)}" name="evidence_sw_${i}" rows="3" maxlength="1000">${esc(c.evidence_sw || "")}</textarea></div>`).join("")}
      <div class="acts edit"><button class="go">Save card text</button></div></form></details>` : "";
  const audio = e.audio_en ? `<h2 style="margin:16px 0 4px">Listen</h2><div class="acts">${listen(e.audio_en, `English episode · ${mins(e.duration_en)}`)}${e.audio_sw ? listen(e.audio_sw, `Kiswahili episode · ${mins(e.duration_sw)}`) : ""}</div>
      <p class="muted" style="margin:10px 0 4px">Clips for WhatsApp and social media</p><div class="acts">${(e.clips || []).map(c => listen(c.path, `Claim ${c.n} · ${{ sw: "SW", sheng: "Sheng" }[c.lang] || "EN"} · ${Math.round(c.seconds)}s`)).join("")}</div>` : "";
  const acts = { ready: `<button class="go" data-epa="approve">Approve script</button><button data-epa="redraft">Redraft</button>`,
    approved: `<button class="go" data-epa="voice">Voice it</button><button data-epa="redraft">Redraft</button>`,
    voiced: `<button class="go" data-epa="publish">Publish in KuraMaisha</button><button data-epa="voice" title="Uses the lines already recorded: no voice credits for unchanged lines">Voice again (re-mix)</button><button data-epa="revoice" title="Records every line again: same credits as the first voicing">Re-record voices</button>${(e.clips || []).length && !(e.clips || []).some(c => c.video) ? `<button data-epa="videos" title="Clip videos only, from the lines already recorded">Make videos</button>` : ""}`,
    published: `<button data-epa="videos" title="Clip videos for social media and KuraMaisha, from the lines already recorded. The episode stays up.">${(e.clips || []).some(c => c.video) ? "Remake videos" : "Make videos"}</button><button data-epa="unpublish">Unpublish</button>`, failed: `<button class="go" data-epa="redraft">Try drafting again</button>` }[e.status] || "";
  return `<article class="card" data-ep="${esc(e.id)}"><div class="meta"><b>${e.kind === "bulletin" ? "Election-week bulletin" : "Episode " + e.number}</b><span class="${e.status === "failed" ? "bad" : e.status === "published" ? "ok" : ""}">${esc(EP_ST[e.status] || e.status)}</span><span>${(e.claims || []).length} claim${(e.claims || []).length === 1 ? "" : "s"}</span><span>${when(e.created_at)}</span>${e.approved_by ? `<span>Approved by ${esc(e.approved_by)}</span>` : ""}${e.publish_not_before && e.status !== "published" ? `<span class="ok">Goes out ${day(e.publish_not_before)}, 07:00</span>` : ""}</div>
    <p class="sum">${esc(e.title_en || (busyNow ? "Working on it. This page updates by itself." : "Untitled"))}${e.title_sw ? `<br><span class="muted">${esc(e.title_sw)}</span>` : ""}</p>
    ${e.error ? `<p class="err">${esc(e.error)}</p>` : ""}${scripts}${cards}${samples(e)}${audio}${social(e)}<div class="acts" style="margin-top:12px">${acts}</div></article>`;
}
// The content watcher's suggestions; editors put the best on the desk (the next episode discusses the first one).
function deskCard(x) {
  const id = esc(x.id), picked = x.status === "picked";
  return `<form class="card" data-desk="${id}"><div class="meta"><b class="${x.score >= 8 ? "ok" : ""}">Score ${x.score}/10</b><span>${esc(x.source)}</span>${x.published_on ? `<span>${day(x.published_on)}</span>` : ""}${x.one_sided ? `<span class="bad">One-sided: present the other side too</span>` : ""}${picked ? `<span class="ok">On the desk${x.picked_by ? " · " + esc(x.picked_by) : ""}</span>` : ""}</div>
    <p class="sum">${esc(x.title)}</p>${x.description ? `<p class="muted" style="font-size:13px">${esc(x.description.slice(0, 280))}${x.description.length > 280 ? "…" : ""}</p>` : ""}
    <a class="x" href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">Open it</a>
    <details${picked ? "" : " open"} data-keep="dk-${id}"><summary>The debate question (edit before putting it on the desk)</summary>
      <label for="q-en-${id}">Question (English)</label><textarea id="q-en-${id}" name="question_en" rows="2" maxlength="200">${esc(x.question_en || "")}</textarea>
      <label for="q-sw-${id}">Question (Kiswahili)</label><textarea id="q-sw-${id}" name="question_sw" rows="2" maxlength="200">${esc(x.question_sw || "")}</textarea>
      <label for="w-en-${id}">Why it matters (English)</label><textarea id="w-en-${id}" name="why_en" rows="2" maxlength="300">${esc(x.why_en || "")}</textarea>
      <label for="w-sw-${id}">Why it matters (Kiswahili)</label><textarea id="w-sw-${id}" name="why_sw" rows="2" maxlength="300">${esc(x.why_sw || "")}</textarea></details>
    <div class="acts">${picked ? `<button type="button" data-deskset="suggested">Take off the desk</button><button class="go">Save changes</button>` : `<button class="go">Put on the desk</button><button type="button" class="danger" data-deskset="dismissed">Dismiss</button>`}</div></form>`;
}
function drawDesk() {
  const on = chz.desk.filter(x => x.status === "picked"), sug = chz.desk.filter(x => x.status === "suggested");
  return `<div class="card" style="background:var(--mist)"><p style="margin:0">Every morning the content watcher looks at public shows, podcasts and videos (sources in data/chanzo/desk_sources.json), and suggests the ones worth a debate segment, with a neutral question. Put the best on the desk: the next episode discusses the first two, fairly and with no verdict, and KuraMaisha shows what's on the desk. Every morning the claim finder also reads these shows, the flagged X posts and the news radar for checkable claims, and sends the 5 best to <b>To read</b>, marked "From the radar" with a score.</p></div>
    <h2 style="margin:16px 0 4px">On the desk (${on.length})</h2>${on.length ? on.map(deskCard).join("") : `<p class="muted">Nothing on the desk yet.</p>`}
    <h2 style="margin:16px 0 4px">Suggestions (${sug.length})</h2>${sug.length ? sug.map(deskCard).join("") : `<p class="muted">No suggestions yet. The watcher runs every morning; Health → Chanzo? content watcher → Run now to look straight away.</p>`}`;
}
function drawFactChecks() {
  return `<div class="card" style="background:var(--mist)"><p style="margin:0">New Kenya election fact-checks from Africa Check and PesaCheck arrive every 3 hours and go straight to KuraMaisha's Alerts and "Is this true?", in English and Kiswahili. Take one down if the summary is wrong or unfair; it stays down. <b>Use in next episode</b> puts a fact-check into Wednesday's draft, with the fact-checker's verdict and credit.</p></div>
    ${chz.fc.length ? chz.fc.map(f => `<article class="card" data-fc="${esc(f.id)}"><div class="meta"><b class="${f.verdict === "TRUE" ? "ok" : "hot"}">${esc(VERD[f.verdict] || f.verdict)}</b><span>${esc(f.source)}</span><span>${f.published_on ? day(f.published_on) : ""}</span>${f.status === "hidden" ? `<span class="bad">Taken down${f.hidden_by ? " by " + esc(f.hidden_by) : ""}</span>` : `<span class="ok">In KuraMaisha</span>`}</div>
      ${f.alert_t ? `<p class="sum">${esc(f.alert_t)}</p>` : ""}<p>${esc(f.claim || "")}</p>${f.claim_sw ? `<p class="muted">${esc(f.claim_sw)}</p>` : ""}
      <a class="x" href="${esc(f.url)}" target="_blank" rel="noopener noreferrer">Read the fact-check</a>
      <div class="acts">${f.status === "hidden" ? `<button data-fcset="published">Put back</button>` : `${chz.rows.some(r => r.source_id === "fc:" + f.id && ["shortlisted", "used"].includes(r.status)) ? `<span class="ok">In the episode queue</span>` : f.verdict ? `<button class="go" data-fcuse="${esc(f.id)}">Use in next episode</button>` : ""}<button class="danger" data-fcset="hidden">Take down</button>`}</div></article>`).join("") : `<p class="muted">None yet. The first run brings in the latest ones.</p>`}`;
}
// Hear each voice in each language before voicing: the first line each character speaks in that script.
const VS_LANG = { en: "English", sw: "Kiswahili", sheng: "Sheng" }, VS_WHO = { CHANZO: "Chanzo (host)", FACTCHEKA: "Miss FactCheka" };
// Two voice setups to compare by ear (supabase/functions/_shared/chanzo_voice.json); the default is the podcast's.
const VS_SETUP = { podcast: ["Imaarisha podcast", "dialogue, each character's cue"], inuka: ["InukaPamoja", "one line at a time, [Kenyan accent]"] };
const vsSetup = () => chz.vsSetup || "podcast";
function firstLine(script, who) { const m = String(script || "").match(new RegExp("^\\s*" + who + "\\s*:\\s*(.+)$", "im")); return m ? m[1].trim() : ""; }
// Only the sample just made plays by itself; older ones wait until you press play.
const sampleOut = k => chz.audio["vs:" + k] ? `<audio controls${chz.vsNew === k ? " autoplay" : ""} src="${chz.audio["vs:" + k]}" style="width:100%;margin:4px 0"></audio>` : "";
// The first claim's exchange in a script: Chanzo reads the claim, Miss FactCheka answers (up to the first two answers).
function claimExchange(script) {
  const m = String(script || "").match(/^##\s*CLAIM[^\n]*\n([\s\S]*?)(?=^##\s|(?![\s\S]))/im); if (!m) return [];
  const out = [];
  for (const l of m[1].split("\n")) { const x = l.match(/^\s*(CHANZO|FACTCHEKA)\s*:\s*(.+)$/i); if (x) out.push({ speaker: x[1].toUpperCase(), text: x[2].trim() }); }
  const f = out.findIndex(x => x.speaker === "FACTCHEKA"); return f < 0 ? out.slice(0, 1) : out.slice(0, Math.min(out.length, f + 2));
}
function samples(e) {
  if (!e.script_en || ["drafting", "published"].includes(e.status)) return "";
  const su = vsSetup(), chosen = e.voice_setup || "podcast";
  const row = (k, label, lang, lines) => (k = su + "|" + k, `<div style="margin:8px 0"><button type="button" data-vs="${esc(k)}" data-vsl="${lang}" data-vssu="${su}" data-vslines="${esc(JSON.stringify(lines))}">${esc(label)}</button>
      <span class="muted" style="font-size:13px">“${esc(lines.map(x => x.text).join(" … ").slice(0, 110))}${lines.map(x => x.text).join(" … ").length > 110 ? "…" : ""}”</span>${sampleOut(k)}</div>`);
  const out = Object.keys(VS_LANG).map(l => { const sc = e["script_" + l]; if (!sc) return "";
    const ex = claimExchange(sc), solo = Object.keys(VS_WHO).map(w => [w, firstLine(sc, w)]).filter(x => x[1]);
    return `<p style="margin:12px 0 0"><b>${VS_LANG[l]}</b></p>${ex.length > 1 ? row(e.id + "|" + l + "|ex", "▶ Both together: claim 1", l, ex) : ""}${solo.map(([w, line]) => row(e.id + "|" + l + "|" + w, VS_WHO[w], l, [{ speaker: w, text: line }])).join("")}`; }).join("");
  return `<details data-keep="vs-${esc(e.id)}"${e.status === "approved" ? " open" : ""}><summary>🎧 Sample the voices before voicing</summary>
    <p class="muted">Voiced exactly as the episode will be. Compare the two setups, then choose one for this episode. Each sample uses a few ElevenLabs credits.</p>
    <div class="seg" role="group" aria-label="Voice setup to sample">${Object.entries(VS_SETUP).map(([k, [l, d]]) => `<button type="button" data-vsset="${k}" aria-pressed="${k === su}" style="flex-direction:column;align-items:flex-start;text-align:left;gap:2px">${esc(l)}<span style="font-size:11.5px;font-weight:400;opacity:.8">${esc(d)}</span></button>`).join("")}</div>
    <p style="margin:8px 0">This episode will be voiced with: <b>${esc(VS_SETUP[chosen][0])}</b>${su !== chosen ? ` <button type="button" class="go" data-vsuse="${su}">Use ${esc(VS_SETUP[su][0])} for this episode</button>` : ""}</p>${out}</details>`;
}
function voiceLab() {
  return `<details class="card" style="background:var(--bg)" data-keep="lab"><summary><b>🎧 Voice lab</b>: try any line in any voice and language</summary>
    <form data-vlab="1" style="margin-top:8px"><label for="vl-w">Voice</label><select id="vl-w" name="who">${Object.entries(VS_WHO).map(([k, l]) => `<option value="${k}">${l}</option>`).join("")}</select>
      <label for="vl-s">Setup</label><select id="vl-s" name="setup">${Object.entries(VS_SETUP).map(([k, [l, d]]) => `<option value="${k}"${k === vsSetup() ? " selected" : ""}>${esc(l)}: ${esc(d)}</option>`).join("")}</select>
      <label for="vl-l">Language</label><select id="vl-l" name="lang">${Object.entries(VS_LANG).map(([k, l]) => `<option value="${k}">${l}</option>`).join("")}</select>
      <label for="vl-t">Line</label><textarea id="vl-t" name="text" rows="3" maxlength="300">${esc(chz.labText || "Sasa wasee! Karibu Chanzo?, the show that asks one question about every election claim: who says so?")}</textarea>
      <label for="vl-r">Reply from the other voice (optional, to hear them together)</label><textarea id="vl-r" name="reply" rows="2" maxlength="300">${esc(chz.labReply || "")}</textarea>
      <div class="acts edit"><button class="go">Play it</button></div></form>${sampleOut("lab")}</details>`;
}
async function voiceSample(key, lang, lines, setup) {
  const blob = await api("/functions/v1/chanzo-voice-sample", { method: "POST", body: { lang, lines, setup: setup || vsSetup() }, blob: true });
  if (!(blob instanceof Blob)) throw new Error("No audio came back.");
  if (chz.audio["vs:" + key]) URL.revokeObjectURL(chz.audio["vs:" + key]);
  chz.audio["vs:" + key] = URL.createObjectURL(blob); chz.vsNew = key; const y = scrollY; drawChanzo(); chz.vsNew = null; scrollTo(0, y);
}
// The sound kit (data/chanzo/sound_kit.json has the prompts). Takes are made by chanzo-sounds.yml; one is chosen per sound.
const KIT = [["theme_intro", "Signature tune (opening)", "Opens every episode; the bumpers between sections are cut from it."],
  ["theme_outro", "Signature tune (closing)", "Closes every episode."],
  ["reveal", "Claim reveal", "Plays before each claim."],
  ["verdict_false", "Verdict: False", "Replaces the buzzer when the verdict is False."],
  ["verdict_misleading", "Verdict: Misleading", ""], ["verdict_true", "Verdict: True", ""], ["verdict_unverified", "Verdict: Not yet verified", ""]];
function soundKit() {
  const ready = KIT.filter(([n]) => chz.sounds.some(x => x.name === n && x.chosen)).length;
  return `<details class="card" style="background:var(--bg)" data-keep="kit"><summary><b>🎵 Sound kit</b>: signature tune, bumpers and verdict sounds · ${ready} of ${KIT.length} chosen</summary>
    <p class="muted">Made with ElevenLabs Music and Sound Effects (uses credits; music costs more). Listen to the takes and choose one for each sound; every episode and clip voiced after that uses them. Takes appear in a minute or two: press Refresh.</p>
    <div class="acts"><button type="button" class="go" data-kitmake="">Make takes of the whole kit</button><button type="button" data-kitrefresh="1">Refresh</button></div>
    ${KIT.map(([n, label, what]) => { const takes = chz.sounds.filter(x => x.name === n);
      return `<div style="border-top:1px solid var(--line);margin-top:12px;padding-top:10px"><b>${esc(label)}</b>${what ? `<span class="muted" style="font-size:13px"> · ${esc(what)}</span>` : ""}
        ${takes.length ? takes.map(t => `<div style="margin:8px 0"><div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center"><b>Take ${t.take}</b>${chz.audio[t.path] ? "" : listen(t.path, "▶ Listen")}${t.chosen ? `<span class="ok"><b>✓ In use</b></span>` : `<button type="button" data-kituse="${esc(t.id)}">Use this take</button>`}</div>${chz.audio[t.path] ? listen(t.path, "") : ""}</div>`).join("") : `<p class="muted" style="margin:6px 0">No takes yet.</p>`}
        <button type="button" data-kitmake="${n}">Make 2 new takes</button></div>`; }).join("")}</details>`;
}
function drawEpisodes() {
  const ready = chz.rows.filter(r => r.status === "shortlisted").reduce((n, r) => n + chzReady(r), 0);
  // One episode at a time: while one is being prepared, new claims go in with Redraft on that episode.
  const busyEp = chz.eps.find(e => (e.kind || "episode") === "episode" && ["drafting", "ready", "approved", "voicing", "voiced"].includes(e.status));
  return `<div class="card" style="background:var(--mist)"><p style="margin:0 0 10px">${ready ? `${ready} shortlisted claim${ready > 1 ? "s have" : " has"} a verdict.` : "Shortlist claims and give them a verdict first."} A draft takes about a minute; voicing both languages takes a few minutes.</p>
    ${busyEp ? `<p class="muted" style="margin:0">Episode ${busyEp.number} is being prepared. To add claims to it, shortlist them, then select <b>Redraft</b> on Episode ${busyEp.number} (before it is voiced).</p>` : `<button class="go" type="button" data-epa="new"${ready ? "" : " disabled"}>Draft an episode</button>`}</div>${voiceLab()}${soundKit()}
    ${chz.eps.length ? chz.eps.map(epCard).join("") : `<p class="muted">No episodes yet.</p>`}`;
}
function watchEpisodes() {
  clearTimeout(chz.poll);
  if (chz.eps.some(e => ["drafting", "voicing"].includes(e.status)))
    chz.poll = setTimeout(async () => { if (tab() !== "chanzo" || chz.show !== "episodes") return; const y = scrollY; await loadChanzo(); if (!main.querySelector("[data-epf] textarea:focus")) { drawChanzo(); scrollTo(0, y); } watchEpisodes(); }, 15000);
}
function drawChanzo() {
  // Keep open sections open across redraws (playing a take or a sample redraws the page).
  const opened = new Set([...main.querySelectorAll("details[data-keep]")].filter(d => d.open).map(d => d.dataset.keep));
  const closed = new Set([...main.querySelectorAll("details[data-keep]")].filter(d => !d.open).map(d => d.dataset.keep));
  queueMicrotask(() => main.querySelectorAll("details[data-keep]").forEach(d => { if (opened.has(d.dataset.keep)) d.open = true; else if (closed.has(d.dataset.keep)) d.open = false; }));
  // To read: the public's claims first (newest first), then the claim finder's, highest score first.
  const list = CHZ_LISTS[chz.show] ? chz.rows.filter(CHZ_LISTS[chz.show][1]).sort((a, b) => chz.show !== "todo" ? 0
      : (a.channel === "radar") - (b.channel === "radar") || (a.channel === "radar" ? (b.claim_score || 0) - (a.claim_score || 0) : 0)) : [], ready = chz.rows.filter(r => r.status === "transcribed").length;
  main.innerHTML = `<h1>${ready ? `${ready} claim${ready > 1 ? "s" : ""} to read` : "Chanzo?"}</h1><p class="muted">Claims people sent from KuraMaisha for the weekly show. Draft the fact-check with AI, edit it until you are satisfied, then save to shortlist it. Voice notes are never played on air, and their audio is deleted after 30 days.</p>
    <div class="seg" role="group" aria-label="Show">${Object.entries(CHZ_LISTS).map(([k, [l, f]]) => `<button type="button" data-zshow="${k}" aria-pressed="${k === chz.show}">${l} ${chz.rows.filter(f).length}</button>`).join("")}<button type="button" data-zshow="episodes" aria-pressed="${chz.show === "episodes"}">Episodes ${chz.eps.length}</button><button type="button" data-zshow="desk" aria-pressed="${chz.show === "desk"}">Desk ${chz.desk.filter(x => x.status === "suggested").length}</button><button type="button" data-zshow="factchecks" aria-pressed="${chz.show === "factchecks"}">Fact-checks ${chz.fc.filter(f => f.status === "published").length}</button></div>
    ${chz.show === "todo" ? `<details class="card" data-keep="addclaim"><summary><b>Add a claim</b> you've heard (Claude researches it straight away)</summary><form data-zadd="1" style="margin-top:8px">
      <label for="za-t">The claim, in a full sentence, credited</label><textarea id="za-t" name="text" rows="2" maxlength="600" required placeholder="e.g. Opposition leaders say Miru Systems' technology has failed in other countries' elections."></textarea>
      <label for="za-u">Link to where it was said (optional)</label><input id="za-u" name="url" type="url" placeholder="https://">
      <label for="za-n">Anything Claude should check (optional)</label><input id="za-n" name="note" maxlength="1000" placeholder="e.g. Look at DR Congo 2023, Iraq 2018 and the Philippines 2025.">
      <div class="acts"><button class="go">Add and research</button></div></form></details>` : ""}
    ${chz.show === "desk" ? drawDesk() : chz.show === "factchecks" ? drawFactChecks() : chz.show === "episodes" ? drawEpisodes() : list.length ? list.map(chzCard).join("") : `<p class="muted">Nothing here.</p>`}`;
  watchEpisodes();
}

/* ---------- evidence ---------- */
const KIND = { x: "X post", radar: "News", gazette: "IEBC notice", source: "Source", manual: "Reported link" };
const STOP = new Set("the and for with that this from are was were has have had its his her their they them who what when where which how not but all any can will would said says say about into over after before than then also just more most some such only even".split(" "));
const ev = { q: "", kind: "", from: "", to: "", rows: [], total: 0, mirrors: {}, chain: "", checked: {}, certs: {}, exports: {}, cs: null, exporting: null, profileEdit: false, only: null };
const words = () => [...new Set(ev.q.toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g, "").replace(/'s\b/g, "").split(/[^\p{L}\p{N}@_]+/u).map(w => w.replace(/^@/, "")).filter(w => w.length >= 3 && !STOP.has(w)))].slice(0, 8);
const postOf = x => x.kind === "x" ? posts.find(p => p.id === x.ref) : null;
const titleOf = x => { const p = postOf(x), m = x.meta || {}; return p ? p.summary : m.title || (m.author ? "@" + m.author : "") || x.ref; };
const textOf = x => { const p = postOf(x) || {}, m = x.meta || {}; return [x.url, x.ref, m.title, m.author, m.outlet, m.text, p.summary, p.label, p.handle].join(" ").toLowerCase(); };
const size = b => b > 1048576 ? (b / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round((b || 0) / 1024)) + " KB";
async function findEvidence(more) {
  if (!more) ev.rows = [];
  const ws = words(); let q = "select=seq,kind,ref,url,method,content_sha256,bytes,storage_path,meta,captured_at,row_hash&order=seq.desc";
  if (ev.only) q += `&seq=in.(${ev.only.seqs.join(",") || 0})`;
  if (ev.kind) q += "&kind=eq." + ev.kind;
  if (ev.from) q += "&captured_at=gte." + ev.from + "T00:00:00%2B03:00";
  if (ev.to) q += "&captured_at=lte." + ev.to + "T23:59:59%2B03:00";
  if (ws.length) { const or = ws.flatMap(w => ["url", "ref", "meta->>title", "meta->>author", "meta->>outlet", "meta->>text", "meta->>category"].map(c => `${c}.ilike.${encodeURIComponent("*" + w + "*")}`));
    const ids = posts.filter(p => { const t = [p.summary, p.label, p.handle].join(" ").toLowerCase(); return ws.some(w => t.includes(w)); }).map(p => p.id);
    if (ids.length) or.push(`ref.in.(${ids.join(",")})`); q += `&or=(${or.join(",")})`; }
  const r = await api(`/rest/v1/evidence_items?${q}&limit=25&offset=${ev.rows.length}`, { prefer: "count=exact", raw: true }), rows = r.data;
  const hits = x => { const t = textOf(x); return ws.filter(w => t.includes(w)).length; };
  if (ws.length) rows.sort((a, b) => hits(b) - hits(a) || b.seq - a.seq);
  ev.total = +(r.range || "").split("/")[1] || rows.length; ev.rows.push(...rows);
  if (rows.length) await forRows(rows);
}
async function forRows(rows) {
  const seqs = rows.map(x => x.seq).join(",");
  const none = () => [];   // until the certificates migration is applied
  const [ms, cs, xs] = await Promise.all([api(`/rest/v1/evidence_mirrors?select=evidence_seq,mirror_url&evidence_seq=in.(${seqs})`),
    api(`/rest/v1/evidence_certificates?select=id,evidence_seq,pdf_path,pdf_sha256,signed_at,signer_name,test&evidence_seq=in.(${seqs})&order=signed_at.asc`).catch(none),
    api(`/rest/v1/evidence_exports?select=evidence_seq,at,recipient,purpose,sent_by&evidence_seq=in.(${seqs})&order=at.asc`).catch(none)]);
  ms.forEach(m => { ev.mirrors[m.evidence_seq] = m.mirror_url; });
  cs.forEach(c => { const o = ev.certs[c.evidence_seq]; if (!o || o.test || !c.test) ev.certs[c.evidence_seq] = c; });   // newest, a real one over a test one
  rows.forEach(x => { ev.exports[x.seq] = xs.filter(e => e.evidence_seq === x.seq); });
}
async function loadEvidence() { if (!posts.length) await loadPosts(); [ev.cs] = await Promise.all([rpc("cert_status").catch(() => null), findEvidence()]); if (BUSY.includes(ev.cs?.batch?.status)) setTimeout(watchBatch); }
const web = u => /^https?:\/\//.test(u) ? esc(u) : "#archive";
function drawEvidence() {
  main.innerHTML = `<h1>${ev.total.toLocaleString()} item${ev.total === 1 ? "" : "s"} ${ev.only ? "in " + esc(ev.only.label) : ev.q || ev.kind || ev.from || ev.to ? "found" : "in the archive"}</h1>${ev.only ? `<div class="seg"><button type="button" data-do="showall">Show the whole archive</button></div>` : ""}<p class="muted">Copies of flagged posts, news and IEBC notices. Nothing here can be changed or deleted.</p>
    <form id="ef"><label for="e-q">Search</label><div class="invite"><input id="e-q" type="search" value="${esc(ev.q)}"><button class="go">Search</button></div>
    <div class="cols"><div><label for="e-k">Type</label><select id="e-k"><option value="">All types</option>${Object.entries(KIND).map(([k, l]) => `<option value="${k}"${k === ev.kind ? " selected" : ""}>${l}</option>`).join("")}</select></div><div><label for="e-f">From</label><input id="e-f" type="date" value="${ev.from}"></div><div><label for="e-t">To</label><input id="e-t" type="date" value="${ev.to}"></div></div></form>
    <div class="seg"><button type="button" data-do="chain">Check nothing was altered</button></div>${ev.chain}${certPanel()}
    ${ev.rows.map(x => `<article class="card"><div class="meta"><b>No. ${x.seq}</b><span>${esc(KIND[x.kind] || x.kind)}</span><span>${day(x.captured_at)}</span><span>${size(x.bytes)}</span>${x.method === "wayback-copy" ? `<span class="wait">From the Wayback copy</span>` : ""}</div>
      <p class="sum">${esc(titleOf(x))}</p><div class="links"><a class="x" href="${web(x.url)}" target="_blank" rel="noopener noreferrer">Original</a>${ev.mirrors[x.seq] ? `<a class="x" href="${web(ev.mirrors[x.seq])}" target="_blank" rel="noopener noreferrer">Wayback copy</a>` : ""}</div>
      ${ev.checked[x.seq] || ""}${sentList(x)}<div class="acts">${x.storage_path ? `<button type="button" data-file="${x.seq}">Download</button><button type="button" data-hash="${x.seq}">Check file</button>` : ""}${ev.certs[x.seq] ? `<button type="button" data-signed="${x.seq}">${ev.certs[x.seq].test ? "Test certificate" : "Signed certificate"}</button>` : `<button type="button" data-cert="${x.seq}">Draft certificate</button>`}${ev.cs ? `<button type="button" data-export="${x.seq}">Log a copy sent</button>` : ""}</div>${ev.exporting === x.seq ? exportForm(x) : ""}</article>`).join("") || `<p class="muted">Nothing matches. Try fewer or different words.</p>`}
    ${ev.rows.length < ev.total ? `<button type="button" data-do="more">Show 25 more</button>` : ""}`;
}
/* ---------- signed certificates ---------- */
const BUSY = ["requested", "checking", "approved", "signing"];
function certPanel() {
  const s = ev.cs; if (!s) return "";
  const b = s.batch, r = (b && b.report) || {}, bad = (r.items || []).filter(i => !i.ok), pr = s.profile || {};
  const complete = pr.full_name && pr.position && pr.address, n = v => (+v || 0).toLocaleString();
  let h = `<h2>Signed certificates</h2><p class="muted">${n(s.signed)} item${s.signed === 1 ? " has" : "s have"} a signed certificate. ${n(s.unsigned)} ${s.unsigned === 1 ? "has" : "have"} none yet${s.test_only ? `, and ${n(s.test_only)} only a test one` : ""}. Certificates are dated the day they are signed.</p>`;
  if (s.can_sign && (!complete || ev.profileEdit)) h += `<form id="sp" class="card"><p class="sum">Your details, as they appear on every certificate</p>
    <label for="sp-n">Full name</label><input id="sp-n" autocomplete="name" value="${esc(pr.full_name || "")}" required>
    <label for="sp-p">Position at Community Media Trust</label><input id="sp-p" value="${esc(pr.position || "")}" required>
    <label for="sp-a">Address</label><input id="sp-a" autocomplete="street-address" value="${esc(pr.address || "")}" required>
    <div class="acts edit"><button class="go">Save</button>${complete ? `<button type="button" data-do="profilecancel">Cancel</button>` : ""}</div></form>`;
  else if (s.can_sign) h += `<p class="muted">You sign as ${esc(pr.full_name)}, ${esc(pr.position)}. <button type="button" class="plain" data-do="profile">Change</button></p>`;
  const again = s.unsigned || s.test_only ? `<div class="seg"><button type="button" data-do="certcheck">Check the next items</button></div>` : "";
  if (!b) return h + again;
  const label = `Batch ${b.id}${b.test ? " (test)" : ""}`;
  if (BUSY.includes(b.status)) return h + `<p class="st wait">${label}: ${b.status === "approved" || b.status === "signing" ? "signing. This takes about a minute for every 30 certificates." : b.status === "requested" ? `waiting to start (asked ${when(b.created_at)}). If this stays for more than 10 minutes, open Health and look at Evidence certificates.` : "checking every item and its file. This takes a few minutes."}</p><div class="seg"><button type="button" data-do="certreload">Refresh</button></div>`;
  if (b.status === "signed") h += `<p class="st ok">${label}: ${n(b.signed_count)} certificate${b.signed_count === 1 ? "" : "s"} signed ${when(b.signed_at)}.${b.detail ? " " + esc(b.detail) : ""}</p>${b.signed_count && !ev.only ? `<div class="seg"><button type="button" data-do="showbatch">Show these items</button></div>` : ""}`;
  if (b.status === "failed") h += `<p class="err">${label} wasn't signed: ${esc(b.detail || "the run failed")}</p>`;
  if (b.status !== "ready") return h + again;
  h += `<div class="card"><p class="sum">${label}: ${n(r.ok)} item${r.ok === 1 ? "" : "s"} passed the check${r.bad ? `, ${n(r.bad)} didn't` : ""}.</p><p class="muted">Checked ${when(b.checked_at)}: the whole chain of ${n(r.chain_items)} records, and each item's file against its fingerprint.</p>`;
  if (!r.chain_ok) h += `<p class="err">The chain check found an altered or missing record. Don't sign. Ask Claude to look.</p>`;
  if (bad.length) h += `<ul class="rows">${bad.slice(0, 12).map(i => `<li><div class="t"><b>No. ${i.seq}</b><span>${esc(i.reason || "failed")}</span></div><span class="st bad">Not signed</span></li>`).join("")}</ul>${bad.length > 12 ? `<p class="muted">and ${bad.length - 12} more.</p>` : ""}`;
  if (b.test) h += `<p class="st wait">This batch will be signed with the test certificate. Test certificates are marked TEST and are not for use as evidence.</p>`;
  if (s.can_sign && complete && r.chain_ok && r.ok) h += `<label class="tick"><input type="checkbox" id="c-ok"> I have reviewed these results, and the archive was working properly throughout the period these items were captured.</label>
    <div class="acts"><button type="button" class="go" data-do="certsign">Sign ${n(r.ok)} certificate${r.ok === 1 ? "" : "s"}</button><button type="button" data-do="certcancel">Cancel batch</button></div>`;
  else if (!s.can_sign) h += `<p class="muted">Waiting for the signer to review and sign.</p>`;
  else h += `<div class="acts"><button type="button" data-do="certcancel">Cancel batch</button></div>`;
  return h + `</div>`;
}
async function reloadCerts() { ev.cs = await rpc("cert_status"); if (ev.rows.length) await forRows(ev.rows); if (tab() === "archive" && !ev.exporting && !ev.profileEdit) redrawEv(); }
let watching = false;
async function watchBatch() {   // refresh while a batch is being checked or signed
  if (watching) return; watching = true;
  try { for (let i = 0; i < 60 && tab() === "archive"; i++) { await new Promise(r => setTimeout(r, 10000)); await reloadCerts(); if (!BUSY.includes(ev.cs?.batch?.status)) break; } }
  catch {} finally { watching = false; }
}
const redrawEv = () => { const y = scrollY; drawEvidence(); scrollTo(0, y); };
function sentList(x) { const l = ev.exports[x.seq] || []; return l.length ? `<p class="muted note">${l.map(e => `Sent to ${esc(e.recipient)} (${esc(e.purpose)}) by ${esc(e.sent_by)}, ${day(e.at)}`).join("<br>")}</p>` : ""; }
function exportForm(x) {
  return `<form id="xf" data-seq="${x.seq}"><label for="x-r">Sent to</label><input id="x-r" placeholder="For example: NCIC, or the advocate's name" required>
    <label for="x-p">Purpose</label><input id="x-p" placeholder="For example: complaint about this post" required>
    <p class="muted note">${ev.certs[x.seq] && !ev.certs[x.seq].test ? "The signed certificate is logged with it." : "This item has no signed certificate yet."} The log can't be changed afterwards.</p>
    <div class="acts edit"><button class="go">Log it</button><button type="button" data-do="exportcancel">Cancel</button></div></form>`;
}
const hex = async blob => [...new Uint8Array(await crypto.subtle.digest("SHA-256", await blob.arrayBuffer()))].map(n => n.toString(16).padStart(2, "0")).join("");
const fileOf = path => api("/storage/v1/object/authenticated/evidence/" + path.split("/").map(encodeURIComponent).join("/"), { blob: true });
// Evidence files come from the locked Backblaze copy, or from Supabase until that is set up.
async function evidenceFile(x) {
  let u = null; try { u = await rpc("admin_evidence_url", { p_seq: x.seq }); } catch {}
  if (u) { const r = await fetch(u, { referrerPolicy: "no-referrer" }).catch(() => null); if (r && r.ok) return { blob: await r.blob(), from: "Backblaze" }; }
  return { blob: await fileOf(x.storage_path), from: "Supabase" };
}
function save(blob, name) { const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 6e4); }
// Our own documents open as pages. They inherit this app's security policy, so no script in them can run.
// Captured web pages are never opened here, only downloaded.
function page(w, html) { const u = URL.createObjectURL(new Blob([html], { type: "text/html;charset=utf-8" })); if (w) w.location = u; else save(new Blob([html], { type: "text/html" }), "document.html"); setTimeout(() => URL.revokeObjectURL(u), 6e5); }
function certificate(x) {
  const w = ev.mirrors[x.seq], m = x.meta || {}, desc = x.kind==="x"?`the publicly available record of X post ${x.ref}, retrieved from X's oEmbed and syndication services`:x.method==="wayback-copy"?`the Internet Archive's snapshot of ${x.url}`:`the page or document published at ${x.url}`;
  return `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Certificate, archive item ${x.seq}</title><style>body{font:15px/1.6 Georgia,serif;max-width:720px;margin:40px auto;padding:0 20px;color:#111}h1{font-size:20px}ol li{margin:8px 0}.m{font-family:ui-monospace,monospace;font-size:12.5px;word-break:break-all}.f{border:1px dashed #999;padding:2px 6px}</style></head><body>
  <h1>Certificate under section 106B(4) of the Evidence Act (Cap. 80)</h1>
  <p>I, <span class="f">[full name]</span>, <span class="f">[position]</span> of Community Media Trust, <span class="f">[address]</span>, certify as follows.</p><ol>
  <li>I am responsible for the operation of the theluthi evidence archive, the system that produced the electronic record described below.</li>
  <li>The record is ${esc(desc)}${m.title?` ("${esc(m.title)}")`:""}. It was captured automatically on <b>${x.captured_at.slice(0,19).replace("T"," ")} UTC</b> and stored as file <span class="m">${esc(x.storage_path||"—")}</span>, whose SHA-256 fingerprint is <span class="m">${x.content_sha256}</span>. It is entry <b>${x.seq}</b> in the archive, with chain hash <span class="m">${x.row_hash}</span>.</li>
  <li>The record was produced by an automated process run on GitHub Actions servers, which retrieved the content over the internet and ${m.stored === "backblaze" ? "stored it unaltered in a private, locked storage bucket (hosted by Backblaze, Inc.) and recorded it in a Supabase database (hosted by Supabase Inc.)" : "stored it unaltered in a Supabase database and storage bucket (hosted by Supabase Inc.)"}. The database rejects any change or deletion of archived entries, and links each entry to the one before it by a cryptographic hash.</li>
  <li>Throughout the material period the system was operating properly. On <span class="f">[date]</span> I re-ran the archive's integrity check, which confirmed the entry and the chain were unaltered, and re-computed the file's SHA-256 fingerprint, which matched.</li>
  ${w?`<li>An independent copy is held by the Internet Archive at <span class="m">${esc(w)}</span>.</li>`:""}
  <li>The attached printout or file is a true reproduction of the record.</li></ol>
  <p>To the best of my knowledge and belief, the above is true.</p><p>Signed: ____________________ &nbsp; Date: ______________</p>
  <p style="font-size:12px;color:#555">Prepared from the theluthi evidence archive. Have an advocate review it for the specific case before relying on it.</p></body></html>`;
}

/* ---------- reports ---------- */
let reports = [];
async function loadReports() { const r = await fetch("/data/reports/index.json", { cache: "no-store" }).catch(() => null); if (!r || !r.ok) throw new Error("Couldn't load the reports. Try again."); reports = await r.json(); }
function drawReports() {
  const K = { weekly: "Weekly bulletin", monthly: "Monthly brief", quarterly: "Quarterly brief" }, at = u => "https://theluthi.org/" + esc(u);
  main.innerHTML = `<h1>Reports</h1><p class="muted">Bulletins are built on Mondays, monthly briefs on the 1st, and quarterly briefs in January, April, July and October.</p>
    <div class="seg"><button type="button" data-run="reports">Rebuild last week's bulletin</button></div>
    ${reports.map(r => `<article class="card"><div class="meta"><b>${K[r.kind] || "Report"}</b><span>Built ${day(r.built)}</span><span>${r.totals.news} news reports</span><span>${r.totals.flagged_posts} flagged posts</span></div><p class="sum">${esc(r.label)}</p>
      <div class="acts"><a class="btn" href="${at(r.url)}" target="_blank" rel="noopener">Open</a>${r.image ? `<a class="btn" href="${at(r.image)}" target="_blank" rel="noopener">Social card</a>` : ""}${r.kind === "weekly" ? "" : `<button type="button" data-doc="reports/${esc(r.id)}/referrals.html">Referral annex</button><button type="button" data-doc="reports/${esc(r.id)}/dossier.html">Archive dossier</button>`}</div>
      ${r.kind === "weekly" ? "" : `<p class="muted note">The annex and dossier are private. Send each annex section only to the institution it names.</p>`}</article>`).join("") || `<p class="muted">No reports yet.</p>`}`;
}

/* ---------- health ---------- */
let jobs = [], alerts = [], hs = null;
const state = j => j.last_status === "failed" && j.alert_on_fail ? "bad" : Date.now() - new Date(j.last_ok_at) > secs(j.max_age) * 1000 ? "bad" : j.last_status === "waiting" ? "wait" : "ok";
const secs = s => { const d = +(/(\d+) days?/.exec(s) || [])[1] || 0, t = /(\d+):(\d+):(\d+)/.exec(s) || [0, 0, 0, 0]; return d * 86400 + t[1] * 3600 + t[2] * 60 + +t[3]; };
const NAMES = { evidence: "Archive", chain: "Archive integrity" };
async function loadHealth() { [jobs, alerts, hs] = await Promise.all([api("/rest/v1/job_health?select=*&order=sort"), api("/rest/v1/health_alerts?select=*&order=opened_at.desc&limit=10"), rpc("admin_health")]); jobs.forEach(j => { j.label = NAMES[j.job] || j.label; }); counts(); }
const stale = () => hs && (!hs.scanned_at || Date.now() - new Date(hs.scanned_at) > 45 * 6e4);
const mailBad = () => hs && (!hs.mail_ready || hs.mail_ok === false);
const problems = () => jobs.filter(j => state(j) === "bad").length + (stale() ? 1 : 0) + (mailBad() ? 1 : 0);
function drawHealth() {
  const n = problems(), name = Object.fromEntries(jobs.map(j => [j.job, j.label]));
  main.innerHTML = `<h1>${n ? `${n} thing${n > 1 ? "s need" : " needs"} attention` : "Everything is working"}</h1>
    <p class="muted">Checked automatically every 15 minutes. Last check ${when(hs.scanned_at)}.</p>
    ${stale() ? `<p class="err">The automatic check has stopped. Select Check now; if this message stays, ask Claude to look at the Supabase clock.</p>` : ""}
    <div class="seg"><button type="button" data-do="scan">Check now</button></div>
    <ul class="rows">${[...jobs].sort((a, b) => (state(b) === "bad") - (state(a) === "bad")).map(j => { const s = state(j); return `<li><div class="t"><b>${esc(j.label)}</b><span>${esc(j.what)}</span><span>${j.last_status === "waiting" ? "Waiting for its first report" : `Last worked ${when(j.last_ok_at)}`}${j.detail ? ` · ${esc(j.detail)}` : ""}</span>${s === "bad" ? `<span class="fix">${esc(j.fix)}</span>` : ""}</div><span class="st ${s}">${{ ok: "Working", bad: "Needs attention", wait: "Waiting" }[s]}</span>${j.workflow ? `<button type="button" data-run="${esc(j.job)}">Run now</button>` : ""}</li>`; }).join("")}
      <li><div class="t"><b>Email alerts</b><span>Emails you when something breaks and when a post has waited 30 minutes for review</span>${hs.mail_at ? `<span>Last email ${when(hs.mail_at)}</span>` : ""}${mailBad() ? `<span class="fix">${hs.mail_ready ? "The last email was refused: " + esc(hs.mail_detail) : "Add the Resend key in Supabase to switch these on."}</span>` : ""}</div><span class="st ${mailBad() ? "bad" : hs.mail_ok ? "ok" : "wait"}">${!hs.mail_ready ? "Off" : hs.mail_ok === false ? "Needs attention" : hs.mail_ok ? "Working" : hs.mail_at ? "Sending" : "Not tested"}</span><button type="button" data-do="mail"${hs.mail_ready ? "" : " hidden"}>Send a test</button></li></ul>
    <h2>Recent problems</h2>${alerts.length ? `<ul class="rows">${alerts.map(a => `<li><div class="t"><b>${esc(name[a.job])}</b><span>${esc(a.message)}</span></div><span class="muted">${a.closed_at ? `Fixed ${when(a.closed_at)}` : `Since ${when(a.opened_at)}`}</span></li>`).join("")}</ul>` : `<p class="muted">None recorded.</p>`}`;
}

/* ---------- people ---------- */
let people = [], invites = [], log = [], removing = null;
async function loadPeople() { [people, invites, log] = await Promise.all([rpc("admin_people"), api("/rest/v1/admin_invites?select=*&order=created_at.desc&limit=30"), api("/rest/v1/admin_log?select=at,who,action,target,detail&order=at.desc&limit=15")]); }
const did = l => { if (l.action !== "post changed") return `${{ invited: "Invited", removed: "Removed", "job started": "Started", "certificates approved": "Signed certificates in", "certificates cancelled": "Cancelled certificate", "signer details saved": "Updated signer details:" }[l.action] || l.action} ${l.target || ""}`; const b = l.detail.before, a = l.detail.after;
  return (a.hidden !== b.hidden ? (a.hidden ? "Hid a post" : "Put a post back") : a.summary !== b.summary || a.label !== b.label || a.section !== b.section ? "Edited a post" : a.reviewed ? "Approved a post" : "Undid an approval") + ": " + a.summary; };
function drawPeople(msg = "", val = "") {
  const known = new Set(people.map(p => p.email.toLowerCase())), seen = new Set(), guests = people.filter(p => !p.admin).length;
  const pend = invites.filter(i => { if (seen.has(i.email)) return false; seen.add(i.email); return i.status === "failed" || (i.status === "queued" && !known.has(i.email)); });
  main.innerHTML = `<h1>${guests ? `${guests} ${guests === 1 ? "person" : "people"} invited` : "Nobody invited yet"}</h1><p class="muted">Invited people can view theluthi.org. They can't review posts or open this app.</p>
    <form id="inv" novalidate><label for="i-em">Invite by email</label><div class="invite"><input id="i-em" type="email" inputmode="email" autocomplete="off" value="${esc(val)}"><button class="go">Send invitation</button></div><p class="err" role="alert">${esc(msg)}</p></form>
    ${pend.length ? `<h2>Invitations</h2><ul class="rows">${pend.map(i => `<li><div class="t"><b>${esc(i.email)}</b><span>${i.status === "failed" ? esc(i.detail || "It could not be sent.") : "Usually takes under a minute"}</span></div><span class="st ${i.status === "failed" ? "bad" : "wait"}">${i.status === "failed" ? "Not sent" : "Sending"}</span><button type="button" data-again="${esc(i.email)}">Try again</button></li>`).join("")}</ul>` : ""}
    <h2>Access</h2><ul class="rows">${people.map(p => `<li><div class="t"><b>${esc(p.email)}</b><span>${p.joined_at ? `Last signed in ${when(p.last_seen_at)}` : `Invited ${when(p.invited_at)}, hasn't signed in yet`}</span></div>${p.admin ? `<span class="st ok">Admin</span>` : removing === p.id ? `<button type="button" class="danger" data-remove="${esc(p.id)}">Remove access</button><button type="button" data-do="keep">Keep</button>` : `${p.joined_at ? "" : `<button type="button" data-again="${esc(p.email)}">Send again</button>`}<button type="button" data-ask="${esc(p.id)}">Remove</button>`}</li>`).join("")}</ul>
    <h2>Recent activity</h2>${log.length ? `<ul class="rows">${log.map(l => `<li><div class="t"><b>${esc(did(l))}</b><span>${esc(l.who || "System")}, ${when(l.at)}</span></div></li>`).join("")}</ul>` : `<p class="muted">Approvals, edits and invitations will be listed here.</p>`}`;
}
async function sendInvite(email) {
  const id = await rpc("admin_invite", { p_email: email }); toast("Sending the invitation…"); await loadPeople(); if (tab() === "people") drawPeople();
  for (let i = 0; i < 24; i++) { await new Promise(r => setTimeout(r, 5000)); if (tab() !== "people") return;
    const [row] = await api("/rest/v1/admin_invites?select=status,detail&id=eq." + id); if (!row || row.status === "queued") continue;
    await loadPeople(); if (tab() === "people" && !$("#i-em").value) drawPeople(); toast(row.status === "sent" ? "Invitation sent to " + email : "The invitation could not be sent."); return; }
  toast("Still sending. Check back in a few minutes.");
}

/* ---------- routing and events ---------- */
const counts = () => { const n = pick("todo").length, h = problems(); count("#n-review", n); count("#n-health", h); setBadge(n + h); };
const LOAD = { review: loadPosts, chanzo: loadChanzo, archive: loadEvidence, reports: loadReports, health: loadHealth, people: loadPeople }, DRAW = { review: drawReview, chanzo: drawChanzo, archive: drawEvidence, reports: drawReports, health: drawHealth, people: () => drawPeople() };
async function route(focus) {
  const t = tab(); editing = removing = null;
  document.querySelectorAll("nav a").forEach(a => a.getAttribute("href") === "#" + t ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  main.innerHTML = `<p class="muted">Loading…</p>`; scrollTo(0, 0);
  try { await LOAD[t](); if (tab() === t) { DRAW[t](); if (focus) main.focus({ preventScroll: true }); } }
  catch (e) { if (at || store.get("ta_rt")) { main.innerHTML = `<p class="err">${esc(e.message)}</p><button type="button" data-do="reload">Try again</button>`; } }
}
main.addEventListener("click", e => {
  const b = e.target.closest("button"); if (!b) return; const d = b.dataset, p = posts.find(x => x.id === b.closest("[data-id]")?.dataset.id);
  if (d.show) { show = d.show; editing = null; drawReview(); main.querySelector(`[data-show="${show}"]`).focus(); }
  else if (d.zshow) { chz.show = d.zshow; drawChanzo(); main.querySelector(`[data-zshow="${chz.show}"]`).focus(); }
  else if (d.epvideo) busy(b, async () => { const a = document.createElement("a"); a.href = URL.createObjectURL(await api("/storage/v1/object/chanzo-episodes/" + d.epvideo.split("/").map(encodeURIComponent).join("/"), { blob: true }));
    a.download = "chanzo-" + d.epvideo.split("/").pop(); document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); });
  else if (d.copy !== undefined) navigator.clipboard.writeText(d.copy).then(() => toast("Copied. Paste it into the post."), () => toast("Couldn't copy. Select the text by hand."));
  else if (d.eplisten) busy(b, async () => { chz.audio[d.eplisten] = URL.createObjectURL(await api("/storage/v1/object/chanzo-episodes/" + d.eplisten.split("/").map(encodeURIComponent).join("/"), { blob: true })); chz.vsNew = d.eplisten; const y = scrollY; drawChanzo(); chz.vsNew = null; scrollTo(0, y); });
  else if (d.epa) busy(b, async () => { const id = b.closest("[data-ep]")?.dataset.ep;
    const ep = chz.eps.find(x => x.id === id);
    if (d.epa === "publish" && ep?.publish_not_before && ep.publish_not_before > new Date().toISOString().slice(0, 10)
        && !confirm(`This episode is set to go out by itself on ${day(ep.publish_not_before)} at 07:00. Publish it now instead?`)) return;
    if (d.epa === "revoice" && !confirm("Record every line again? This uses the same ElevenLabs credits as the first voicing.")) return;
    if (["new", "redraft", "voice", "revoice", "videos"].includes(d.epa)) await rpc("chanzo_episode_run", { p_action: ["voice", "revoice", "videos"].includes(d.epa) ? d.epa : "draft", p_id: id || null });
    else { const out = await api("/rest/v1/chanzo_episodes?id=eq." + encodeURIComponent(id), { method: "PATCH", body: { status: { approve: "approved", publish: "published", unpublish: "voiced" }[d.epa] }, prefer: "return=representation" });
      if (!out || !out.length) throw new Error("That change wasn't saved. Sign out and in again."); }
    await loadChanzo(); const y = scrollY; drawChanzo(); scrollTo(0, y);
    toast({ new: "Drafting started", redraft: "Redrafting started", voice: "Voicing started: lines already recorded are reused", revoice: "Re-recording every line", videos: "Making the clip videos: about five minutes", approve: "Approved", publish: "Published in KuraMaisha", unpublish: "Taken down" }[d.epa]); });
  else if (d.zdraft || d.zfix) busy(b, async () => { const f = b.closest("form"), id = f.dataset.zv, r = chz.rows.find(x => x.id === id), v = Object.fromEntries(new FormData(f));
    chzW.said[id] = v.said; chzW.text[id] = v.evidence; const said = (v.said || "").trim();
    if (said.length < 5) { toast("There's nothing to draft from yet."); return; }
    const body = { id, said };
    if (d.zfix) { const parts = chzParts(said), missing = parts.filter((_, i) => v["miss_" + i] != null), note = (v.fixnote || "").trim();
      if (!missing.length && !note) { toast(parts.length ? "Tick what it missed, or say what's missing." : "Say what's missing."); return; }
      Object.assign(body, { previous_draft: v.evidence || "", missing, instruction: note || (parts.length ? "" : "Cover every part of what they said.") }); }
    toast(d.zfix ? "Redrafting…" : "Drafting…");
    const out = await api("/functions/v1/chanzo-draft", { method: "POST", body });
    if (!out?.draft) throw new Error(out?.error || "No draft came back.");
    if ((v.evidence || "").trim() && !chzW.ai[id]) chzW.prev[id] = v.evidence;   // keep your own words
    chzW.text[id] = out.draft; chzW.ai[id] = true; chz.fixing = null; chzPut();
    const y = scrollY; drawChanzo(); scrollTo(0, y);
    toast(d.zfix ? "Redrafted to cover everything: check each part" : "AI draft ready: check it, then edit before saving"); });
  else if (d.znotdone || d.znotfix) { const f = b.closest("form"), id = f.dataset.zv, v = Object.fromEntries(new FormData(f)); chzW.said[id] = v.said; chzW.text[id] = v.evidence; chzPut();
    chz.fixing = d.znotdone && chz.fixing !== id ? id : null; const y = scrollY; drawChanzo(); scrollTo(0, y); }
  else if (d.zrestore) { const id = d.zrestore; chzW.text[id] = chzW.prev[id]; delete chzW.prev[id]; delete chzW.ai[id]; chzPut(); const y = scrollY; drawChanzo(); scrollTo(0, y); }
  else if (d.vs) busy(b, async () => { toast("Voicing the sample…"); await voiceSample(d.vs, d.vsl, JSON.parse(d.vslines), d.vssu); });
  else if (d.kitmake != null) busy(b, async () => { await rpc("chanzo_sounds_make", { p_names: d.kitmake }); toast(d.kitmake ? "Making 2 new takes. Press Refresh in a minute or two." : "Making the whole kit. Press Refresh in a few minutes."); });
  else if (d.kitrefresh) busy(b, async () => { await loadChanzo(); const y = scrollY; drawChanzo(); scrollTo(0, y); });
  else if (d.kituse) busy(b, async () => { await rpc("chanzo_sound_choose", { p_id: d.kituse }); await loadChanzo(); const y = scrollY; drawChanzo(); scrollTo(0, y); toast("In use from the next voicing"); });
  else if (d.vsset) { chz.vsSetup = d.vsset; const y = scrollY; drawChanzo(); scrollTo(0, y); }
  else if (d.vsuse) busy(b, async () => { const id = b.closest("[data-ep]").dataset.ep;
    const out = await api("/rest/v1/chanzo_episodes?id=eq." + encodeURIComponent(id), { method: "PATCH", body: { voice_setup: d.vsuse }, prefer: "return=representation" });
    if (!out || !out.length) throw new Error("That change wasn't saved. Sign out and in again."); await loadChanzo(); const y = scrollY; drawChanzo(); scrollTo(0, y); toast(`This episode will be voiced with the ${VS_SETUP[d.vsuse][0]} setup`); });
  else if (d.deskset) busy(b, async () => { const id = b.closest("[data-desk]").dataset.desk, x = chz.desk.find(y => y.id === id);
    const out = await api("/rest/v1/chanzo_desk?id=eq." + encodeURIComponent(id), { method: "PATCH", body: { status: d.deskset }, prefer: "return=representation" });
    if (!out || !out.length) throw new Error("That change wasn't saved. Sign out and in again."); Object.assign(x, out[0]);
    if (x.status === "dismissed") chz.desk = chz.desk.filter(y => y.id !== id); const y = scrollY; drawChanzo(); scrollTo(0, y); toast(d.deskset === "dismissed" ? "Dismissed" : "Taken off the desk"); });
  else if (d.zapprove) busy(b, async () => { const r = chz.rows.find(x => x.id === d.zapprove), x = r.research || {};
    if (!x.verdict || (x.evidence || "").length < 10) throw new Error("This fact-check is incomplete: edit it in the form below.");
    const out = await api("/rest/v1/chanzo_submissions?id=eq." + encodeURIComponent(r.id), { method: "PATCH", prefer: "return=representation",
      body: { status: "shortlisted", on_air: (x.on_air || r.on_air || r.summary || "").slice(0, 300), verdict: x.verdict, evidence: x.evidence.slice(0, 1000), evidence_url: ((x.sources || [])[0] || {}).url || null, claims: [] } });
    if (!out || !out.length) throw new Error("That change wasn't saved. Sign out and in again."); Object.assign(r, out[0]);
    const y = scrollY; drawChanzo(); scrollTo(0, y); toast("Approved and shortlisted: it goes into the next episode's draft"); });
  else if (d.zdig) busy(b, async () => { const r = chz.rows.find(x => x.id === d.zdig), card = b.closest("[data-zid]"), note = card && card.querySelector("[name=dignote]");
    await rpc("chanzo_research", { p_id: r.id, p_note: note ? note.value : null }); r.research_status = "queued";
    const y = scrollY; drawChanzo(); scrollTo(0, y); toast("Sent to Claude. The fact-check appears here in a few minutes."); });
  else if (d.fcuse) busy(b, async () => { await rpc("chanzo_claim_from_fact_check", { p_id: d.fcuse }); await loadChanzo(); const y = scrollY; drawChanzo(); scrollTo(0, y);
    toast("Shortlisted with the fact-checker's verdict: it goes into Wednesday's draft"); });
  else if (d.fcset) busy(b, async () => { const id = b.closest("[data-fc]").dataset.fc, f = chz.fc.find(x => x.id === id);
    const out = await api("/rest/v1/fact_checks?id=eq." + encodeURIComponent(id), { method: "PATCH", body: { status: d.fcset }, prefer: "return=representation" });
    if (!out || !out.length) throw new Error("That change wasn't saved. Sign out and in again."); Object.assign(f, out[0]);
    const y = scrollY; drawChanzo(); scrollTo(0, y); toast(d.fcset === "hidden" ? "Taken down from KuraMaisha" : "Back in KuraMaisha"); });
  else if (d.zredo) busy(b, async () => { const r = chz.rows.find(x => x.id === d.zredo); toast("Transcribing…");
    await api("/functions/v1/chanzo-transcribe", { method: "POST", body: { id: r.id } }); await loadChanzo(); drawChanzo(); toast("Done"); });
  else if (d.zlisten) busy(b, async () => { const r = chz.rows.find(x => x.id === d.zlisten); chz.audio[r.id] = URL.createObjectURL(await api("/storage/v1/object/chanzo/" + r.audio_path.split("/").map(encodeURIComponent).join("/"), { blob: true })); drawChanzo(); });
  else if (d.zset) busy(b, async () => { const id = b.closest("[data-zid]").dataset.zid, r = chz.rows.find(x => x.id === id), was = r.status;
    const out = await api("/rest/v1/chanzo_submissions?id=eq." + encodeURIComponent(id), { method: "PATCH", body: { status: d.zset }, prefer: "return=representation" });
    if (!out || !out.length) throw new Error("That change wasn't saved. Sign out and in again.");
    Object.assign(r, out[0]); count("#n-chanzo", chz.rows.filter(x => x.status === "transcribed").length); drawChanzo();
    toast({ shortlisted: "Shortlisted", rejected: "Rejected", used: "Marked as used", transcribed: "Back on the list" }[d.zset], () => api("/rest/v1/chanzo_submissions?id=eq." + encodeURIComponent(id), { method: "PATCH", body: { status: was }, prefer: "return=representation" }).then(o => { Object.assign(r, o[0]); drawChanzo(); }).catch(e => toast(e.message))); });
  else if (d.do === "approve") busy(b, () => change(p, { reviewed: true }, "Approved"));
  else if (d.do === "hide") busy(b, () => change(p, { hidden: true }, "Hidden from the dashboards"));
  else if (d.do === "restore") busy(b, () => change(p, { hidden: false }, "Back on the dashboards"));
  else if (d.do === "edit") { editing = p.id; $("#toast").className = ""; drawReview(); $("#e-sum").focus(); }
  else if (d.do === "cancel") { editing = null; drawReview(); }
  else if (d.do === "reload") route();
  else if (d.do === "more") busy(b, async () => { await findEvidence(true); const y = scrollY; drawEvidence(); scrollTo(0, y); });
  else if (d.do === "chain") busy(b, async () => { const v = await rpc("evidence_verify_editor"), bad = v.filter(r => !r.ok); ev.chain = bad.length ? `<p class="err">Items ${bad.slice(0, 10).map(r => r.seq).join(", ")} don't match. Don't change anything, and ask Claude to look.</p>` : `<p class="st ok">All ${v.length.toLocaleString()} records checked: none changed or removed.</p>`; if (tab() === "archive") drawEvidence(); });
  else if (d.file) busy(b, async () => { const x = ev.rows.find(r => r.seq === +d.file); save((await evidenceFile(x)).blob, `archive-${x.seq}.${x.storage_path.split(".").pop()}`); });
  else if (d.hash) busy(b, async () => { const x = ev.rows.find(r => r.seq === +d.hash), f = await evidenceFile(x), h = await crypto.subtle.digest("SHA-256", await f.blob.arrayBuffer());
    const ok = [...new Uint8Array(h)].map(n => n.toString(16).padStart(2, "0")).join("") === x.content_sha256; ev.checked[x.seq] = ok ? `<p class="st ok">The ${f.from} copy matches its fingerprint.</p>` : `<p class="err">The ${f.from} copy does not match its fingerprint. Don't use it, and ask Claude to look.</p>`; if (tab() === "archive") { const y = scrollY; drawEvidence(); scrollTo(0, y); } });
  else if (d.signed) busy(b, async () => { const c = ev.certs[+d.signed], f = await fileOf(c.pdf_path);
    if (await hex(f) !== c.pdf_sha256) throw new Error("This certificate file doesn't match its record. Don't use it, and ask Claude to look.");
    save(f, `certificate-${d.signed}${c.test ? "-TEST" : ""}.pdf`); });
  else if (d.export) { ev.exporting = +d.export; redrawEv(); $("#x-r").focus(); }
  else if (d.do === "exportcancel") { ev.exporting = null; redrawEv(); }
  else if (d.do === "profile") { ev.profileEdit = true; redrawEv(); $("#sp-n").focus(); }
  else if (d.do === "profilecancel") { ev.profileEdit = false; redrawEv(); }
  else if (d.do === "certreload") busy(b, reloadCerts);
  else if (d.do === "showbatch") busy(b, async () => { const id = ev.cs.batch.id, l = await api(`/rest/v1/evidence_certificates?select=evidence_seq&batch_id=eq.${id}`);
    ev.only = { label: `batch ${id}`, seqs: [...new Set(l.map(c => c.evidence_seq))] }; await findEvidence(); drawEvidence(); scrollTo(0, 0); });
  else if (d.do === "showall") busy(b, async () => { ev.only = null; await findEvidence(); drawEvidence(); });
  else if (d.do === "certcheck") busy(b, async () => { await rpc("cert_request_batch"); toast("Checking. This takes a few minutes."); await reloadCerts(); watchBatch(); });
  else if (d.do === "certcancel") busy(b, async () => { await rpc("cert_cancel_batch", { p_id: ev.cs.batch.id }); await reloadCerts(); toast("Batch cancelled"); });
  else if (d.do === "certsign") { if (!$("#c-ok").checked) { toast("Tick the box to confirm you have reviewed the results."); $("#c-ok").focus(); return; }
    busy(b, async () => { await rpc("cert_approve_batch", { p_id: ev.cs.batch.id }); toast("Signing has started."); await reloadCerts(); watchBatch(); }); }
  else if (d.cert) page(window.open("about:blank", "_blank"), certificate(ev.rows.find(r => r.seq === +d.cert)));
  else if (d.doc) { const w = window.open("about:blank", "_blank"); busy(b, async () => { try { page(w, await (await fileOf(d.doc)).text()); } catch (x) { if (w) w.close(); throw x; } }); }
  else if (d.do === "scan") busy(b, async () => { await rpc("admin_scan_now"); await loadHealth(); drawHealth(); toast("Checked"); });
  else if (d.do === "mail") busy(b, async () => { toast(await rpc("admin_test_email") ? "Test email on its way" : "Add the Resend key first."); await new Promise(r => setTimeout(r, 5000)); await loadHealth(); if (tab() === "health") drawHealth(); });
  else if (d.run) busy(b, async () => { toast(await rpc("admin_run_job", { p_job: d.run }) ? "Started. The result shows here in a few minutes." : "Couldn't start it: the GitHub token is missing in Supabase."); });
  else if (d.ask) { removing = d.ask; drawPeople(); main.querySelector("[data-remove]").focus(); }
  else if (d.do === "keep") { removing = null; drawPeople(); }
  else if (d.remove) busy(b, async () => { await rpc("admin_remove_person", { p_id: d.remove }); removing = null; await loadPeople(); drawPeople(); toast("Access removed"); });
  else if (d.again) busy(b, () => sendInvite(d.again));
});
main.addEventListener("change", e => { if (["e-k", "e-f", "e-t"].includes(e.target.id)) $("#ef").requestSubmit(); });
// One player at a time: starting one pauses the others (samples, episodes and clips).
main.addEventListener("play", e => { if (e.target.tagName === "AUDIO") main.querySelectorAll("audio").forEach(a => { if (a !== e.target) a.pause(); }); }, true);
main.addEventListener("submit", e => {
  if (e.target.id === "lf") return; e.preventDefault(); const b = e.target.querySelector("button.go");
  if (e.target.dataset.sop) { const f = e.target, rows = Object.entries(Object.fromEntries(new FormData(f))).filter(([, u]) => u.trim())
      .map(([platform, url]) => ({ episode: f.dataset.sop, item: f.dataset.item, platform, url: url.trim() }));
    if (!rows.length) { toast("Paste at least one link."); return; }
    if (rows.some(r => !/^https:\/\//.test(r.url))) { toast("Links start with https://"); return; }
    busy(b, async () => { await api("/rest/v1/chanzo_social_posts?on_conflict=episode,item,platform", { method: "POST", body: rows, prefer: "resolution=merge-duplicates" });
      await loadChanzo(); const y = scrollY; drawChanzo(); scrollTo(0, y); toast(`Saved ${rows.length} link${rows.length === 1 ? "" : "s"}.`); }); return; }
  if (e.target.dataset.zadd) { const f = e.target, v = Object.fromEntries(new FormData(f));
    if (v.text.trim().length < 15) { toast("Write the claim in a full sentence."); return; }
    if (v.url && !/^https:\/\//.test(v.url)) { toast("The link must start with https://"); return; }
    busy(b, async () => { await rpc("chanzo_add_claim", { p_text: v.text, p_url: v.url || null, p_note: v.note || null }); f.reset();
      await loadChanzo(); const y = scrollY; drawChanzo(); scrollTo(0, y); toast("Added. Claude is researching it: the fact-check appears on its card in a few minutes."); }); return; }
  if (e.target.dataset.zv) { const f = e.target, id = f.dataset.zv, r = chz.rows.find(x => x.id === id), v = Object.fromEntries(new FormData(f));
    if (!v.verdict) { toast("Choose a verdict."); return; } if (v.evidence.trim().length < 10) { toast("Say what the evidence is."); return; }
    if (/\[CHECK/i.test(v.evidence)) { toast("Replace every [CHECK: …] with what you confirmed."); return; }
    if (v.evidence_url && !/^https:\/\//.test(v.evidence_url)) { toast("The link must start with https://"); return; }
    const orig = r.transcript || r.text || "", said = v.said.trim(); const was = r.status;
    busy(b, async () => { const out = await api("/rest/v1/chanzo_submissions?id=eq." + encodeURIComponent(id), { method: "PATCH", prefer: "return=representation",
        body: { ...(r.status === "shortlisted" ? {} : { status: "shortlisted" }), on_air: v.on_air.trim(), verdict: v.verdict, evidence: v.evidence.trim(), evidence_url: v.evidence_url || null, transcript_clean: said && said !== orig ? said : null, claims: [] } });
      if (!out || !out.length) throw new Error("That change wasn't saved. Sign out and in again."); Object.assign(r, out[0]);
      ["text", "said", "ai", "prev"].forEach(k => delete chzW[k][id]); chzPut(); const y = scrollY; drawChanzo(); scrollTo(0, y); toast(was === "shortlisted" ? "Verdict saved" : "Saved and shortlisted"); }); return; }
  if (e.target.dataset.epc) { const f = e.target, id = f.dataset.epc, ep = chz.eps.find(x => x.id === id), v = Object.fromEntries(new FormData(f));
    const claims = ep.claims.map((c, i) => ({ ...c, claim_sw: (v["claim_sw_" + i] || "").trim() || null, evidence_sw: (v["evidence_sw_" + i] || "").trim() || null }));
    busy(b, async () => { const out = await api("/rest/v1/chanzo_episodes?id=eq." + encodeURIComponent(id), { method: "PATCH", body: { claims }, prefer: "return=representation" });
      if (!out || !out.length) throw new Error("That change wasn't saved. Sign out and in again."); Object.assign(ep, out[0]); const y = scrollY; drawChanzo(); scrollTo(0, y); toast("Card text saved"); }); return; }
  if (e.target.dataset.desk) { const f = e.target, id = f.dataset.desk, x = chz.desk.find(y => y.id === id), v = Object.fromEntries(new FormData(f));
    if (!(v.question_en || "").trim() || !(v.question_sw || "").trim()) { toast("Write the question in English and Kiswahili."); return; }
    const body = { question_en: v.question_en.trim(), question_sw: v.question_sw.trim(), why_en: v.why_en.trim() || null, why_sw: v.why_sw.trim() || null, status: "picked" };
    busy(b, async () => { const out = await api("/rest/v1/chanzo_desk?id=eq." + encodeURIComponent(id), { method: "PATCH", body, prefer: "return=representation" });
      if (!out || !out.length) throw new Error("That change wasn't saved. Sign out and in again."); const was = x.status; Object.assign(x, out[0]);
      const y = scrollY; drawChanzo(); scrollTo(0, y); toast(was === "picked" ? "Saved" : "On the desk: the next episode will discuss it"); }); return; }
  if (e.target.dataset.vlab) { const v = Object.fromEntries(new FormData(e.target)); chz.labText = v.text; chz.labReply = v.reply;
    if (v.text.trim().length < 2) { toast("Write a line to hear."); return; }
    busy(b, async () => { toast("Voicing…"); const lines = [{ speaker: v.who, text: v.text.trim() }];
      if ((v.reply || "").trim()) lines.push({ speaker: v.who === "CHANZO" ? "FACTCHEKA" : "CHANZO", text: v.reply.trim() });
      chz.vsSetup = v.setup; await voiceSample("lab", v.lang, lines, v.setup); }); return; }
  if (e.target.dataset.epf) { const f = e.target, id = f.dataset.epf, v = Object.fromEntries(new FormData(f));
    for (const [k, name] of [["script_en", "English"], ["script_sw", "Kiswahili"], ["script_sheng", "Sheng"]]) {
      if (k === "script_sheng" && !v[k].trim()) continue;
      const bad = v[k].split("\n").findIndex(l => l.trim() && !/^\s*(##\s|title:|chanzo\s*:|factcheka\s*:|\[buzzer\]\s*$)/i.test(l));
      if (bad >= 0) { toast(`${name} script, line ${bad + 1}: start it with CHANZO: or FACTCHEKA:`); f.querySelector(`[name=${k}]`).focus(); return; }
      if (!/^##\s*claim/im.test(v[k])) { toast(`The ${name} script needs at least one ## CLAIM section.`); return; } }
    busy(b, async () => { const out = await api("/rest/v1/chanzo_episodes?id=eq." + encodeURIComponent(id), { method: "PATCH", body: { script_en: v.script_en, script_sw: v.script_sw, script_sheng: v.script_sheng.trim() || null }, prefer: "return=representation" });
      if (!out || !out.length) throw new Error("That change wasn't saved. Sign out and in again."); await loadChanzo(); const y = scrollY; drawChanzo(); scrollTo(0, y); toast("Scripts saved"); }); return; }
  if (e.target.id === "ef") { ev.only = null; ev.q = $("#e-q").value.trim(); ev.kind = $("#e-k").value; ev.from = $("#e-f").value; ev.to = $("#e-t").value; busy(b, async () => { await findEvidence(); drawEvidence(); }); return; }
  if (e.target.id === "sp") { busy(b, async () => { await rpc("cert_save_profile", { p_name: $("#sp-n").value, p_position: $("#sp-p").value, p_address: $("#sp-a").value }); ev.profileEdit = false; await reloadCerts(); redrawEv(); toast("Saved"); }); return; }
  if (e.target.id === "xf") { const seq = +e.target.dataset.seq, recipient = $("#x-r").value.trim(), purpose = $("#x-p").value.trim(), c = ev.certs[seq];
    if (recipient.length < 2 || purpose.length < 3) { toast("Say who it went to and why."); return; }
    busy(b, async () => { await api("/rest/v1/evidence_exports", { method: "POST", body: { evidence_seq: seq, certificate_id: c && !c.test ? c.id : null, recipient, purpose }, prefer: "return=minimal" });
      ev.exporting = null; await forRows(ev.rows.filter(x => x.seq === seq)); redrawEv(); toast("Logged"); }); return; }
  if (e.target.id === "inv") { const v = $("#i-em").value.trim(); if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(v)) return drawPeople("Enter a valid email address.", v);
    b.disabled = true; sendInvite(v).catch(x => tab() === "people" && drawPeople(x.message, v)); return; }
  const p = posts.find(x => x.id === e.target.dataset.id), summary = $("#e-sum").value.trim(); if (!summary) { toast("The summary can't be empty."); return; }
  busy(b, async () => { const id = editing; editing = null; try { await change(p, { summary, label: $("#e-lab").value, section: $("#e-sec").value, reviewed: true }, "Saved and approved"); } catch (x) { editing = id; throw x; } });
});
addEventListener("hashchange", () => { if (at) route(true); });
document.addEventListener("visibilitychange", () => { if (!document.hidden && at && !editing && !removing && !$("#i-em")?.value) Promise.all([loadPosts(), loadHealth()]).then(() => { if (["review", "health"].includes(tab()) && !editing) DRAW[tab()](); }).catch(() => {}); });
$("#signout").onclick = async () => { try { await fetch(cfg.supabaseUrl + "/auth/v1/logout?scope=local", { method: "POST", headers: { apikey: cfg.supabaseAnonKey, Authorization: "Bearer " + at } }); } catch {} forget(); store.set("ta_google", null); posts = []; jobs = []; people = []; log = []; ev.rows = []; hs = null; showLogin(); };

(async () => {
  const h = new URLSearchParams(location.hash.slice(1)), q = new URLSearchParams(location.search), err = h.get("error_description") || q.get("error_description");
  let tried = null; try { tried = sessionStorage.getItem("ta_try"); } catch {}
  if (h.get("access_token") || err) history.replaceState(null, "", "/" + (store.get("ta_tab") || ""));
  else if (/^#(review|chanzo|archive|reports|health|people)$/.test(location.hash)) store.set("ta_tab", location.hash);
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/admin-sw.js").catch(() => {});
  try { const r = await fetch("/config.json", { cache: "no-store" }); if (!r.ok) throw 0; cfg = await r.json(); } catch { main.innerHTML = `<p class="err">No connection. Check your internet, then reopen the app.</p>`; return; }
  if (err) { store.set("ta_google", null); return showLogin(tried ? "Google sign-in didn't work. Choose your admin Google account." : "That link has expired or was already used."); }
  try {
    if (h.get("access_token")) { keep({ access_token: h.get("access_token"), refresh_token: h.get("refresh_token"), expires_in: h.get("expires_in") });
      if (tried) { try { sessionStorage.removeItem("ta_try"); store.set("ta_google", JSON.parse(atob(at.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))).email); } catch {} } }
    else if (!(await renew())) { const hint = store.get("ta_google"); if (store.get("ta_rt")) throw new Error("Couldn't reach the server. Reopen the app to try again."); if (hint && !tried) return google(hint); return showLogin(); }
    if (!(await rpc("is_editor"))) { forget(); store.set("ta_google", null); return showLogin("That account isn't an admin. Choose your admin account."); }
  } catch (e) { main.innerHTML = `<p class="err">${esc(e.message)}</p>`; return; }
  $("#nav").hidden = $("#signout").hidden = false;
  await route(); Promise.allSettled([tab() === "review" ? null : loadPosts(), tab() === "health" ? null : loadHealth()]);
})();
})();
