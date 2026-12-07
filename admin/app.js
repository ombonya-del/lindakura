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
async function api(path, { method = "GET", body, prefer } = {}) {
  if ((!at || Date.now() > atExp) && !(await renew())) { if (!store.get("ta_rt")) { showLogin(); throw new Error("Please sign in again."); } throw new Error("Couldn't reach the server. Try again."); }
  let r;
  try { r = await fetch(cfg.supabaseUrl + path, { method, headers: { apikey: cfg.supabaseAnonKey, Authorization: "Bearer " + at, "Content-Type": "application/json", ...(prefer ? { Prefer: prefer } : {}) }, body: body && JSON.stringify(body) }); }
  catch { throw new Error("No connection. Check your internet and try again."); }
  const t = await r.text(), j = t ? JSON.parse(t) : null;
  if (!r.ok) throw new Error((j && (j.message || j.msg)) || "Something went wrong (" + r.status + ").");
  return j;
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
const tab = () => ["review", "health", "people"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "review";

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

/* ---------- health ---------- */
let jobs = [], alerts = [], hs = null;
const state = j => j.last_status === "failed" && j.alert_on_fail ? "bad" : Date.now() - new Date(j.last_ok_at) > secs(j.max_age) * 1000 ? "bad" : j.last_status === "waiting" ? "wait" : "ok";
const secs = s => { const d = +(/(\d+) days?/.exec(s) || [])[1] || 0, t = /(\d+):(\d+):(\d+)/.exec(s) || [0, 0, 0, 0]; return d * 86400 + t[1] * 3600 + t[2] * 60 + +t[3]; };
async function loadHealth() { [jobs, alerts, hs] = await Promise.all([api("/rest/v1/job_health?select=*&order=sort"), api("/rest/v1/health_alerts?select=*&order=opened_at.desc&limit=10"), rpc("admin_health")]); counts(); }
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
let people = [], invites = [], removing = null;
async function loadPeople() { [people, invites] = await Promise.all([rpc("admin_people"), api("/rest/v1/admin_invites?select=*&order=created_at.desc&limit=30")]); }
function drawPeople(msg = "", val = "") {
  const known = new Set(people.map(p => p.email.toLowerCase())), seen = new Set(), guests = people.filter(p => !p.admin).length;
  const pend = invites.filter(i => { if (seen.has(i.email)) return false; seen.add(i.email); return i.status === "failed" || (i.status === "queued" && !known.has(i.email)); });
  main.innerHTML = `<h1>${guests ? `${guests} ${guests === 1 ? "person" : "people"} invited` : "Nobody invited yet"}</h1><p class="muted">Invited people can view theluthi.org. They can't review posts or open this app.</p>
    <form id="inv" novalidate><label for="i-em">Invite by email</label><div class="invite"><input id="i-em" type="email" inputmode="email" autocomplete="off" value="${esc(val)}"><button class="go">Send invitation</button></div><p class="err" role="alert">${esc(msg)}</p></form>
    ${pend.length ? `<h2>Invitations</h2><ul class="rows">${pend.map(i => `<li><div class="t"><b>${esc(i.email)}</b><span>${i.status === "failed" ? esc(i.detail || "It could not be sent.") : "Usually takes under a minute"}</span></div><span class="st ${i.status === "failed" ? "bad" : "wait"}">${i.status === "failed" ? "Not sent" : "Sending"}</span><button type="button" data-again="${esc(i.email)}">Try again</button></li>`).join("")}</ul>` : ""}
    <h2>Access</h2><ul class="rows">${people.map(p => `<li><div class="t"><b>${esc(p.email)}</b><span>${p.joined_at ? `Last signed in ${when(p.last_seen_at)}` : `Invited ${when(p.invited_at)}, hasn't signed in yet`}</span></div>${p.admin ? `<span class="st ok">Admin</span>` : removing === p.id ? `<button type="button" class="danger" data-remove="${esc(p.id)}">Remove access</button><button type="button" data-do="keep">Keep</button>` : `${p.joined_at ? "" : `<button type="button" data-again="${esc(p.email)}">Send again</button>`}<button type="button" data-ask="${esc(p.id)}">Remove</button>`}</li>`).join("")}</ul>`;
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
const LOAD = { review: loadPosts, health: loadHealth, people: loadPeople }, DRAW = { review: drawReview, health: drawHealth, people: () => drawPeople() };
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
  else if (d.do === "approve") busy(b, () => change(p, { reviewed: true }, "Approved"));
  else if (d.do === "hide") busy(b, () => change(p, { hidden: true }, "Hidden from the dashboards"));
  else if (d.do === "restore") busy(b, () => change(p, { hidden: false }, "Back on the dashboards"));
  else if (d.do === "edit") { editing = p.id; $("#toast").className = ""; drawReview(); $("#e-sum").focus(); }
  else if (d.do === "cancel") { editing = null; drawReview(); }
  else if (d.do === "reload") route();
  else if (d.do === "scan") busy(b, async () => { await rpc("admin_scan_now"); await loadHealth(); drawHealth(); toast("Checked"); });
  else if (d.do === "mail") busy(b, async () => { toast(await rpc("admin_test_email") ? "Test email on its way" : "Add the Resend key first."); await new Promise(r => setTimeout(r, 5000)); await loadHealth(); if (tab() === "health") drawHealth(); });
  else if (d.run) busy(b, async () => { toast(await rpc("admin_run_job", { p_job: d.run }) ? "Started. The result shows here in a few minutes." : "Couldn't start it: the GitHub token is missing in Supabase."); });
  else if (d.ask) { removing = d.ask; drawPeople(); main.querySelector("[data-remove]").focus(); }
  else if (d.do === "keep") { removing = null; drawPeople(); }
  else if (d.remove) busy(b, async () => { await rpc("admin_remove_person", { p_id: d.remove }); removing = null; await loadPeople(); drawPeople(); toast("Access removed"); });
  else if (d.again) busy(b, () => sendInvite(d.again));
});
main.addEventListener("submit", e => {
  if (e.target.id === "lf") return; e.preventDefault(); const b = e.target.querySelector("button.go");
  if (e.target.id === "inv") { const v = $("#i-em").value.trim(); if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(v)) return drawPeople("Enter a valid email address.", v);
    b.disabled = true; sendInvite(v).catch(x => tab() === "people" && drawPeople(x.message, v)); return; }
  const p = posts.find(x => x.id === e.target.dataset.id), summary = $("#e-sum").value.trim(); if (!summary) { toast("The summary can't be empty."); return; }
  busy(b, async () => { const id = editing; editing = null; try { await change(p, { summary, label: $("#e-lab").value, section: $("#e-sec").value, reviewed: true }, "Saved and approved"); } catch (x) { editing = id; throw x; } });
});
addEventListener("hashchange", () => { if (at) route(true); });
document.addEventListener("visibilitychange", () => { if (!document.hidden && at && !editing && !removing && !$("#i-em")?.value) Promise.all([loadPosts(), loadHealth()]).then(() => { if (tab() !== "people" && !editing) DRAW[tab()](); }).catch(() => {}); });
$("#signout").onclick = async () => { try { await fetch(cfg.supabaseUrl + "/auth/v1/logout?scope=local", { method: "POST", headers: { apikey: cfg.supabaseAnonKey, Authorization: "Bearer " + at } }); } catch {} forget(); store.set("ta_google", null); posts = []; jobs = []; people = []; hs = null; showLogin(); };

(async () => {
  const h = new URLSearchParams(location.hash.slice(1)), q = new URLSearchParams(location.search), err = h.get("error_description") || q.get("error_description");
  let tried = null; try { tried = sessionStorage.getItem("ta_try"); } catch {}
  if (h.get("access_token") || err) history.replaceState(null, "", "/" + (store.get("ta_tab") || ""));
  else if (/^#(review|health|people)$/.test(location.hash)) store.set("ta_tab", location.hash);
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
