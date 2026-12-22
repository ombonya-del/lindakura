// Chanzo? · chanzo.theluthi.org — the public app for the·lu·thi's audio fact-check show.
// Read-only and open to everyone: published episodes and desk items come from public views (no sign-in, anon key only).
// Nothing plays until it is tapped. Media is fetched with the anon key and played from memory.
"use strict";
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const https = u => /^https:\/\//.test(u || "");

const KM = "https://kuramaisha.theluthi.org";
const ASK_URL = KM + "/?from=chanzo#kuramaisha/chanzo/ask";   // KuraMaisha opens with the recorder ready
const MIC = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0014 0M12 18v3"/></svg>';
const askCard = () => `<a class="card ask" href="${ASK_URL}"><span class="ask-mic">${MIC}</span>
  <span><b>${esc(t("vn_h"))}</b><span class="muted meta">${esc(t("vn_p"))}</span><span class="ask-go">${esc(t("vn_go"))} →</span></span></a>`;
const ACCOUNTS = [
  ["YouTube", "@ChanzoKE", "https://www.youtube.com/@ChanzoKE"],
  ["TikTok", "@chanzoke", "https://www.tiktok.com/@chanzoke"],
  ["Instagram", "@chanzoke", "https://www.instagram.com/chanzoke/"],
  ["X", "@Chanzo_KE", "https://x.com/Chanzo_KE"],
];
const VERDICT = { en: { FALSE: "FALSE", MISLEADING: "MISLEADING", UNVERIFIED: "UNVERIFIED", PREBUNK: "PREBUNK", TRUE: "TRUE" },
  sw: { FALSE: "SI KWELI", MISLEADING: "INAPOTOSHA", UNVERIFIED: "HAIJATHIBITISHWA", PREBUNK: "TAHADHARI", TRUE: "KWELI" } };
const STR = {
  en: { loading: "Loading…", install: "Install", nav_latest: "This week", nav_eps: "Episodes", nav_follow: "Follow",
    tag: "Who says so?", latest: "Latest", ep: "Episode", bul: "Election-week bulletin", listen: "Listen to the episode", watch: "Watch the episode", listen_s: "Listen", watch_s: "Watch",
    checked: "{n} claims checked", checked1: "1 claim checked", next: "A new episode every Friday morning.",
    onair: "Claims on air", why: "Why?", ev: "See the evidence", clip: "Clip", sheng: "Sheng", video: "Video",
    share_vid: "Share video", share_card: "Share verdict", share_ep: "Share episode", share_epv: "Share video", share_link: "Share link", preparing: "Getting the video ready to share…",
    desk: "On the desk this week", debate: "Debate point", watch: "Watch or listen to the source",
    eps_h: "All episodes", none: "The first episode is coming soon. Follow us to hear it first.",
    follow_h: "Follow Chanzo?", follow_p: "Short checks of the claims going round, every week until the 2027 election.",
    ask_h: "Heard a claim?", ask_p: "Send it to us in KuraMaisha, by voice note or in writing. No account needed. We check claims, not people.", ask_go: "Leave a voice note in KuraMaisha", back_km: "Back to KuraMaisha", km_h: "KuraMaisha", km_p: "Check a rumour against claims already checked, take a two-minute lesson on spotting fakes, or send Chanzo? a claim. Free, no account.", km_go: "Open KuraMaisha", vn_h: "Heard something about the election?", vn_p: "Leave Chanzo? a voice note, up to a minute, or write it down. It opens KuraMaisha. No account needed.", vn_go: "Leave a voice note", nav_ask: "Ask",
    about_h: "About", about_p: "Chanzo? is the fact-check show of the·lu·thi, a non-partisan project of Community Media Trust that watches the 2027 Kenyan election. We rate claims, not candidates, and link every source.",
    ai: "Chanzo? uses AI voices. Every verdict is checked and approved by our editors before it is voiced.",
    credits: "Credits and sources", privacy: "Privacy", theluthi: "A the·lu·thi project",
    install_ios: "To install: tap Share, then “Add to Home Screen”.", installed: "Chanzo? is on your home screen.",
    copied: "Link copied. Paste it anywhere.", saved: "Saved, and the link copied. Share it on WhatsApp.",
    e_load: "Couldn't load it. Check your connection and try again.", e_eps: "Couldn't load the episodes. Check your connection.",
    card: "AI voices, checked by the·lu·thi editors" },
  sw: { loading: "Inapakia…", install: "Sakinisha", nav_latest: "Wiki hii", nav_eps: "Vipindi", nav_follow: "Tufuate",
    tag: "Nani kasema?", latest: "Kipya", ep: "Kipindi", bul: "Taarifa fupi ya wiki ya uchaguzi", listen: "Sikiliza kipindi", watch: "Tazama kipindi", listen_s: "Sikiliza", watch_s: "Tazama",
    checked: "Madai {n} yamehakikiwa", checked1: "Dai 1 limehakikiwa", next: "Kipindi kipya kila Ijumaa asubuhi.",
    onair: "Madai hewani", why: "Kwa nini?", ev: "Tazama ushahidi", clip: "Kipande", sheng: "Sheng", video: "Video",
    share_vid: "Shiriki video", share_card: "Shiriki uamuzi", share_ep: "Shiriki kipindi", share_epv: "Shiriki video", share_link: "Shiriki kiungo", preparing: "Inaandaa video ili uishiriki…",
    desk: "Mezani wiki hii", debate: "Hoja ya mjadala", watch: "Tazama au sikiliza chanzo",
    eps_h: "Vipindi vyote", none: "Kipindi cha kwanza kinakuja hivi karibuni. Tufuate ukisikie kwanza.",
    follow_h: "Fuata Chanzo?", follow_p: "Ukaguzi mfupi wa madai yanayozunguka, kila wiki hadi uchaguzi wa 2027.",
    ask_h: "Umesikia dai?", ask_p: "Tutumie kwenye KuraMaisha, kwa ujumbe wa sauti au kwa maandishi. Hakuna haja ya akaunti. Tunakagua madai, si watu.", ask_go: "Acha ujumbe wa sauti kwenye KuraMaisha", back_km: "Rudi KuraMaisha", km_h: "KuraMaisha", km_p: "Kagua uvumi dhidi ya madai yaliyokwisha kukaguliwa, chukua somo la dakika mbili la kutambua uongo, au mtumie Chanzo? dai. Bure, bila akaunti.", km_go: "Fungua KuraMaisha", vn_h: "Umesikia jambo kuhusu uchaguzi?", vn_p: "Mwachie Chanzo? ujumbe wa sauti, hadi dakika moja, au liandike. Linafunguka kwenye KuraMaisha. Hakuna haja ya akaunti.", vn_go: "Acha ujumbe wa sauti", nav_ask: "Uliza",
    about_h: "Kuhusu", about_p: "Chanzo? ni kipindi cha ukaguzi wa ukweli cha the·lu·thi, mradi usioegemea upande wowote wa Community Media Trust unaofuatilia uchaguzi wa Kenya wa 2027. Tunapima madai, si wagombea, na tunaunganisha kila chanzo.",
    ai: "Chanzo? hutumia sauti za AI. Kila uamuzi huhakikiwa na kuidhinishwa na wahariri wetu kabla ya kusomwa.",
    credits: "Vyanzo na shukrani", privacy: "Faragha", theluthi: "Mradi wa the·lu·thi",
    install_ios: "Kusakinisha: gusa Share, kisha “Add to Home Screen”.", installed: "Chanzo? iko kwenye skrini yako.",
    copied: "Kiungo kimenakiliwa. Kibandike popote.", saved: "Imehifadhiwa, na kiungo kimenakiliwa. Kishiriki kwenye WhatsApp.",
    e_load: "Haikupakia. Hakiki mtandao wako kisha ujaribu tena.", e_eps: "Vipindi havikupakia. Hakiki mtandao wako.",
    card: "Sauti za AI, zimehakikiwa na wahariri wa the·lu·thi" },
};
let lang = (() => { let l = null; try { l = localStorage.getItem("chz_lang"); } catch {} return l === "sw" || l === "en" ? l : (navigator.language || "").toLowerCase().startsWith("sw") ? "sw" : "en"; })();
const t = (k, v = {}) => (STR[lang][k] || STR.en[k] || k).replace(/\{(\w+)\}/g, (_, x) => v[x]);
const S = { view: "latest", eps: [], desk: [], media: {}, focus: null, err: "", cfg: null, loaded: false };

// Arrived from KuraMaisha (?from=km): keep a "Back to KuraMaisha" bar for this visit.
const fromKM = (() => { try { if (/[?&]from=km\b/.test(location.search)) sessionStorage.setItem("chz_from", "km"); return sessionStorage.getItem("chz_from") === "km"; } catch { return false; } })();
const backBar = () => fromKM ? `<a class="back" href="${KM}/#kuramaisha">← ${esc(t("back_km"))}</a>` : "";
const focusFromPath = () => { const m = location.pathname.match(/^\/(\d{1,4})\/?$/); return m ? +m[1] : null; };
S.focus = focusFromPath();
if (S.focus) S.view = "episodes";
const epUrl = n => `${location.origin}/${n}`;
const local = (e, f) => (lang === "sw" && e[f + "_sw"]) || e[f + "_en"] || e[f] || "";
const claimT = (k, f) => (lang === "sw" && k[f + "_sw"]) || k[f] || "";
const day = d => new Date(d).toLocaleDateString(lang === "sw" ? "sw-KE" : "en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "Africa/Nairobi" });
const mmss = s => s ? `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}` : "";
let toastT;
function toast(msg) { const el = $("#toast"); el.textContent = msg; el.className = "on"; clearTimeout(toastT); toastT = setTimeout(() => { el.className = ""; }, 4500); }

// ---------- data ----------
async function cfg() { return S.cfg || (S.cfg = await fetch("/config.json", { cache: "no-store" }).then(r => r.json())); }
async function rest(path) {
  const c = await cfg();
  const r = await fetch(c.supabaseUrl + "/rest/v1/" + path, { headers: { apikey: c.supabaseAnonKey, Authorization: "Bearer " + c.supabaseAnonKey } });
  if (!r.ok) throw new Error(r.status);
  return r.json();
}
async function blob(path) {
  const c = await cfg();
  const r = await fetch(`${c.supabaseUrl}/storage/v1/object/chanzo-episodes/${path.split("/").map(encodeURIComponent).join("/")}`,
    { headers: { apikey: c.supabaseAnonKey, Authorization: "Bearer " + c.supabaseAnonKey } });
  if (!r.ok) throw new Error(r.status);
  return r.blob();
}
// The episode video streams from a short-lived signed link, so it starts at once instead of downloading first.
async function signed(path) {
  const c = await cfg();
  const r = await fetch(`${c.supabaseUrl}/storage/v1/object/sign/chanzo-episodes/${path.split("/").map(encodeURIComponent).join("/")}`,
    { method: "POST", headers: { apikey: c.supabaseAnonKey, Authorization: "Bearer " + c.supabaseAnonKey, "Content-Type": "application/json" }, body: JSON.stringify({ expiresIn: 7200 }) });
  if (!r.ok) throw new Error(r.status);
  const j = await r.json();
  return c.supabaseUrl + "/storage/v1" + (j.signedURL || j.signedUrl);
}
async function load() {
  try {
    const [eps, desk] = await Promise.all([
      rest("chanzo_public_episodes?select=*&order=published_at.desc&limit=60"),
      rest("chanzo_public_desk?select=*&order=picked_at.asc&limit=5").catch(() => []),
    ]);
    S.eps = Array.isArray(eps) ? eps : []; S.desk = Array.isArray(desk) ? desk : []; S.err = "";
  } catch { S.err = t("e_eps"); }
  S.loaded = true; draw();
}

// ---------- pieces ----------
const pill = v => `<span class="pill v-${esc(v)}">${esc(VERDICT[lang][v] || v)}</span>`;
const epLabel = e => e.kind === "bulletin" ? t("bul") : `${t("ep")} ${e.number}`;
const checked = e => { const n = (e.claims || []).length; return n === 1 ? t("checked1") : t("checked", { n }); };
function player(path, label, primary) {
  if (S.media[path]) return `<audio controls preload="metadata" src="${S.media[path]}"></audio>`;
  return `<button type="button" class="btn${primary ? " primary" : ""}" data-play="${esc(path)}">▶ ${esc(label)}</button>`;
}
function videoBox(path) {
  if (S.media[path]) return `<video controls playsinline preload="metadata" src="${S.media[path]}"></video>`;
  return `<button type="button" class="btn" data-play="${esc(path)}">▶ ${esc(t("video"))}</button>`;
}
function claimBlock(e, k, i) {
  const L = e["audio_" + lang] ? lang : "en", find = g => (e.clips || []).find(c => +c.n === i + 1 && c.lang === g);
  const clip = find(L), sheng = find("sheng"), vid = [find(L), find("en"), sheng].find(c => c && c.video);
  return `<div class="claim">${pill(k.verdict)}<q>${esc(claimT(k, "claim"))}</q>
    ${k.evidence ? `<details class="why"><summary>${esc(t("why"))}</summary>${esc(claimT(k, "evidence"))}${https(k.evidence_url) ? ` · <a href="${esc(k.evidence_url)}" target="_blank" rel="noopener noreferrer">${esc(t("ev"))}</a>` : ""}</details>` : ""}
    <div class="acts">${clip ? player(clip.path, `${t("clip")}${clip.seconds ? " · " + Math.round(clip.seconds) + "s" : ""}`) : ""}${sheng ? player(sheng.path, t("sheng")) : ""}${vid ? videoBox(vid.video) : ""}
      ${vid ? `<button type="button" class="btn" data-sharevid="${esc(vid.video)}" data-claim="${e.number}:${i}">${esc(t("share_vid"))}</button>` : ""}
      <button type="button" class="btn" data-card="${e.number}:${i}">${esc(t("share_card"))}</button></div></div>`;
}
const ICON_EAR = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M4 15v-3a8 8 0 0116 0v3"/><rect x="3" y="14" width="4" height="7" rx="1.5"/><rect x="17" y="14" width="4" height="7" rx="1.5"/></svg>';
const ICON_PLAY = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><rect x="2" y="4" width="20" height="16" rx="3" fill="none" stroke="currentColor" stroke-width="2"/><path d="M10 9l5 3-5 3z" fill="currentColor"/></svg>';
// Listen or watch: two choices side by side at the top of an episode. Nothing plays until it is tapped.
function epMedia(e, hero) {
  const L = e["audio_" + lang] ? lang : "en", audio = e["audio_" + L], video = e["video_" + lang] || e.video_en;
  if (video && S.media["v:" + video]) return `<video class="ep-video" controls playsinline preload="metadata" src="${S.media["v:" + video]}"></video>`;
  if (audio && S.media[audio]) return `<audio controls preload="metadata" src="${S.media[audio]}"></audio>${video ? `<div class="acts"><button type="button" class="btn" data-watch="${esc(video)}">▶ ${esc(t("watch_s"))}</button></div>` : ""}`;
  if (!video) return audio ? player(audio, t("listen"), hero) : "";
  return `<div class="lw">${audio ? `<button type="button" class="btn${hero ? " primary" : ""}" data-play="${esc(audio)}">${ICON_EAR}${esc(t("listen_s"))}</button>` : ""}<button type="button" class="btn${hero ? " primary" : ""}" data-watch="${esc(video)}">${ICON_PLAY}${esc(t("watch_s"))}</button></div>`;
}
function epBody(e, hero) {
  return `${epMedia(e, hero)}
    <div class="acts">${epVideo(e) ? `<button type="button" class="btn" data-shareepv="${e.number}">${esc(t("share_epv"))}</button><button type="button" class="btn" data-shareep="${e.number}">${esc(t("share_link"))}</button>` : `<button type="button" class="btn" data-shareep="${e.number}">${esc(t("share_ep"))}</button>`}</div>
    ${hero ? "" : (e.claims || []).map((k, i) => claimBlock(e, k, i)).join("")}`;
}

// ---------- views ----------
function latestView() {
  const e = S.eps[0];
  if (!e) return `<div class="card hero"><span class="kicker">${esc(t("tag"))}</span><h1>Chanzo?</h1><p class="muted">${esc(S.err || t("none"))}</p></div>${askCard()}${followBits()}`;
  const L = e["audio_" + lang] ? lang : "en", dur = e["duration_" + L];
  return `<section class="card hero" aria-labelledby="ep-h"><span class="kicker">${esc(t("latest"))} · ${esc(epLabel(e))} · ${esc(day(e.published_at))}</span>
      <h1 id="ep-h">${esc(local(e, "title"))}</h1><p class="muted meta">${dur ? mmss(dur) + " · " : ""}${esc(checked(e))}</p>
      ${epBody(e, true)}<p class="muted meta next">${esc(t("next"))}</p></section>
    ${(e.claims || []).length ? `<h2>${esc(t("onair"))}</h2><div class="card">${e.claims.map((k, i) => claimBlock(e, k, i)).join("")}</div>` : ""}
    ${askCard()}
    ${S.desk.length ? `<h2>${esc(t("desk"))}</h2>${S.desk.map(d => `<div class="desk"><span class="pill v-UNVERIFIED">${esc(t("debate"))}</span>
      <p class="desk-q">${esc((lang === "sw" && d.question_sw) || d.question_en || d.title)}</p>
      <p class="muted meta desk-s">${esc(d.source)}${d.published_on ? " · " + esc(d.published_on) : ""}</p>
      <p class="meta desk-w">${esc((lang === "sw" && d.why_sw) || d.why_en || "")}</p>
      ${https(d.url) ? `<a class="meta" href="${esc(d.url)}" target="_blank" rel="noopener noreferrer">${esc(t("watch"))} →</a>` : ""}</div>`).join("")}` : ""}
    ${foot()}`;
}
function episodesView() {
  if (!S.eps.length) return `<h2>${esc(t("eps_h"))}</h2><p class="muted">${esc(S.err || t("none"))}</p>${foot()}`;
  return `<h2>${esc(t("eps_h"))}</h2>${S.eps.map(e => {
      const L = e["audio_" + lang] ? lang : "en", dur = e["duration_" + L], open = S.focus === e.number;
      return `<details class="card ep" id="ep-${e.number}"${open ? " open" : ""}><summary><span><span class="kicker">${esc(epLabel(e))} · ${esc(day(e.published_at))}</span>
        <span class="ep-t">${esc(local(e, "title"))}</span><span class="muted meta">${dur ? mmss(dur) + " · " : ""}${esc(checked(e))}</span></span></summary>
        <div class="ep-b">${epBody(e, false)}</div></details>`; }).join("")}${foot()}`;
}
const followBits = () => `<h2>${esc(t("follow_h"))}</h2><p class="muted">${esc(t("follow_p"))}</p>
  <div class="follow">${ACCOUNTS.map(([p, h, u]) => `<a href="${u}" target="_blank" rel="noopener noreferrer"><b>${p}</b><span>${h}</span></a>`).join("")}</div>`;
function followView() {
  return `${followBits()}
    <h2>${esc(t("ask_h"))}</h2><p>${esc(t("ask_p"))}</p><a class="btn" href="${ASK_URL}">${esc(t("ask_go"))} →</a>
    <a class="card ask km" href="${KM}/?from=chanzo#kuramaisha"><img src="/kuramaisha/icons/icon-192.png" width="52" height="52" alt="" class="km-ic"><span><b>${esc(t("km_h"))}</b><span class="muted meta">${esc(t("km_p"))}</span><span class="ask-go">${esc(t("km_go"))} →</span></span></a>
    <h2>${esc(t("about_h"))}</h2><p>${esc(t("about_p"))}</p>
    <div class="acts"><button type="button" class="btn" id="install2"${S.canInstall || isIOS() ? "" : " hidden"}>${esc(t("install"))}</button></div>${foot()}`;
}
const foot = () => `<p class="foot">${esc(t("ai"))}<br><a href="${KM}/?from=chanzo#credits">${esc(t("credits"))}</a> · <a href="/privacy">${esc(t("privacy"))}</a> · <a href="${KM}/?from=chanzo">KuraMaisha</a> · ${esc(t("theluthi"))}</p>`;

function draw() {
  document.documentElement.lang = lang === "sw" ? "sw" : "en";
  $$("[data-t]").forEach(el => { el.textContent = t(el.dataset.t); });
  $$(".lang button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.lang === lang)));
  $$(".bnav button").forEach(b => b.setAttribute("aria-current", b.dataset.view === S.view ? "page" : "false"));
  if (!S.loaded) return;
  $("#main").innerHTML = { latest: latestView, episodes: episodesView, follow: followView }[S.view]();
  if (S.focus && S.view === "episodes" && !S.scrolled) { const el = $("#ep-" + S.focus); if (el) { S.scrolled = true; el.scrollIntoView({ block: "start" }); } }
}
// Redraw without losing the reader's place or which episodes are open.
function redraw() {
  const y = scrollY, open = $$("details[open]").map(d => d.id || d.querySelector("summary")?.textContent).filter(Boolean);
  draw();
  $$("details").forEach(d => { if (open.includes(d.id || d.querySelector("summary")?.textContent)) d.open = true; });
  scrollTo(0, y);
}

// ---------- sharing ----------
function wrap(ctx, text, x, y, w, lh, max) {
  const words = String(text).split(/\s+/); let line = "", n = 0;
  for (let i = 0; i < words.length; i++) {
    const test = line ? line + " " + words[i] : words[i];
    if (ctx.measureText(test).width > w && line) { if (n === max - 1) { line += "…"; break; } ctx.fillText(line, x, y + n * lh); n++; line = words[i]; } else line = test;
  }
  if (line) { ctx.fillText(line, x, y + n * lh); n++; }
  return n;
}
async function share(data, fallbackText) {
  try { if (navigator.share && (!data.files || (navigator.canShare && navigator.canShare({ files: data.files })))) { await navigator.share(data); return true; } }
  catch (e) { if (e && e.name === "AbortError") return true; }
  try { await navigator.clipboard.writeText(fallbackText); } catch {}
  return false;
}
function download(b, name) { const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = name; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); }
function claimOf(key) { const [n, i] = key.split(":"), e = S.eps.find(x => x.number === +n); return [e, e && e.claims[+i], +n, +i]; }
async function shareVideo(path, key) {
  const [e, k, n, i] = claimOf(key), b = await blob(path), file = new File([b], `chanzo-ep${n}-claim${i + 1}.mp4`, { type: "video/mp4" });
  const text = k ? `Chanzo? ${VERDICT[lang][k.verdict] || k.verdict}: “${claimT(k, "claim")}” ${epUrl(n)}` : epUrl(n);
  if (!(await share({ files: [file], title: "Chanzo?", text }, text))) { download(b, file.name); toast(t("saved")); }
}
async function shareCard(key) {
  const [e, k, n, i] = claimOf(key); if (!k) return;
  await document.fonts.ready.catch(() => {});
  const cv = document.createElement("canvas"); cv.width = 1080; cv.height = 1080; const x = cv.getContext("2d");
  x.fillStyle = "#0F2A1E"; x.fillRect(0, 0, 1080, 1080);
  [["#000", 0], ["#C8102E", 360], ["#00663C", 720]].forEach(([c, o]) => { x.fillStyle = c; x.fillRect(o, 0, 360, 14); });
  x.fillStyle = "#fff"; x.font = "64px 'DM Serif Display', Georgia, serif"; x.fillText("Chanzo?", 80, 150);
  const col = { FALSE: "#C8102E", MISLEADING: "#E8A317", TRUE: "#1E8A57", UNVERIFIED: "#5B6F7A" }[k.verdict] || "#5B6F7A";
  const vt = VERDICT[lang][k.verdict] || k.verdict; x.font = "800 40px 'DM Sans', sans-serif"; const vw = x.measureText(vt).width + 60;
  x.fillStyle = col; x.beginPath(); x.roundRect(80, 210, vw, 70, 35); x.fill(); x.fillStyle = k.verdict === "MISLEADING" ? "#1C1B17" : "#fff"; x.fillText(vt, 110, 258);
  x.fillStyle = "#fff"; x.font = "52px 'DM Serif Display', Georgia, serif"; const rows = wrap(x, "“" + claimT(k, "claim") + "”", 80, 380, 920, 66, 6);
  if (k.evidence) { x.fillStyle = "#B7C8B5"; x.font = "400 32px 'DM Sans', sans-serif"; wrap(x, claimT(k, "evidence"), 80, 380 + rows * 66 + 40, 920, 44, 5); }
  x.fillStyle = "#FAF7F0"; x.font = "700 30px 'DM Sans', sans-serif"; x.fillText("chanzo.theluthi.org/" + n, 80, 990);
  x.fillStyle = "#B7C8B5"; x.font = "400 24px 'DM Sans', sans-serif"; x.fillText(t("card"), 80, 1030);
  const b = await new Promise(r => cv.toBlob(r, "image/png")), file = new File([b], `chanzo-${n}-${i + 1}.png`, { type: "image/png" });
  const text = `Chanzo? ${vt}: “${claimT(k, "claim")}” ${epUrl(n)}`;
  if (!(await share({ files: [file], title: "Chanzo?", text }, text))) { download(b, file.name); toast(t("saved")); }
}
// The whole episode as a video file, so it plays right inside WhatsApp, Telegram or Instagram, like the claim clips.
const epVideo = e => e && (e["video_" + lang] || e.video_en);
async function shareEpVideo(n) {
  const e = S.eps.find(x => x.number === +n), path = epVideo(e); if (!path) return shareEp(n);
  toast(t("preparing"));
  const b = await blob(path), lng = e["video_" + lang] ? lang : "en";
  const file = new File([b], `Chanzo-Episode-${n}-${lng === "sw" ? "Kiswahili" : "English"}.mp4`, { type: "video/mp4" });
  const text = `Chanzo? ${t("ep")} ${n}: ${local(e, "title")} ${epUrl(n)}`;
  if (!(await share({ files: [file], title: "Chanzo?", text }, text))) { download(b, file.name); toast(t("saved")); }
}
async function shareEp(n) {
  const e = S.eps.find(x => x.number === +n), url = epUrl(n), title = `Chanzo? ${t("ep")} ${n}${e ? ": " + local(e, "title") : ""}`;
  if (!(await share({ title: "Chanzo?", text: title, url }, `${title} ${url}`))) toast(t("copied"));
}

// ---------- events ----------
document.addEventListener("click", ev => {
  const b = ev.target.closest("button"); if (!b) return; const d = b.dataset;
  if (d.view) { S.view = d.view; S.focus = null; if (location.pathname !== "/") history.replaceState(null, "", "/"); draw(); scrollTo(0, 0); $("#main").focus({ preventScroll: true }); }
  else if (d.lang) { lang = d.lang; try { localStorage.setItem("chz_lang", lang); } catch {} redraw(); }
  else if (d.watch) { b.disabled = true; signed(d.watch).then(u => { S.media["v:" + d.watch] = u; redraw(); }).catch(() => { b.disabled = false; toast(t("e_load")); }); }
  else if (d.play) { b.disabled = true; blob(d.play).then(x => { S.media[d.play] = URL.createObjectURL(x); redraw(); }).catch(() => { b.disabled = false; toast(t("e_load")); }); }
  else if (d.sharevid) { b.disabled = true; shareVideo(d.sharevid, d.claim).catch(() => toast(t("e_load"))).finally(() => { b.disabled = false; }); }
  else if (d.card) shareCard(d.card).catch(() => toast(t("e_load")));
  else if (d.shareepv) { b.disabled = true; shareEpVideo(d.shareepv).catch(() => toast(t("e_load"))).finally(() => { b.disabled = false; }); }
  else if (d.shareep) shareEp(d.shareep);
  else if (b.id === "install" || b.id === "install2") install();
});
// One player at a time.
document.addEventListener("play", e => { $$("audio,video").forEach(m => { if (m !== e.target) m.pause(); }); }, true);
window.addEventListener("popstate", () => { S.focus = focusFromPath(); S.scrolled = false; if (S.focus) S.view = "episodes"; draw(); });

// ---------- install ----------
const isIOS = () => /iphone|ipad|ipod/i.test(navigator.userAgent) && !(window.navigator.standalone || matchMedia("(display-mode: standalone)").matches);
let deferred = null;
window.addEventListener("beforeinstallprompt", e => { e.preventDefault(); deferred = e; S.canInstall = true; $("#install").hidden = false; const b = $("#install2"); if (b) b.hidden = false; });
window.addEventListener("appinstalled", () => { deferred = null; S.canInstall = false; $("#install").hidden = true; toast(t("installed")); });
async function install() { if (deferred) { deferred.prompt(); await deferred.userChoice; deferred = null; $("#install").hidden = true; } else if (isIOS()) toast(t("install_ios")); }

// ---------- offline shell ----------
if ("serviceWorker" in navigator && location.protocol === "https:") {
  window.addEventListener("load", () => navigator.serviceWorker.register("/chanzo-sw.js", { scope: "/" }).catch(() => {}));
  let reloaded = false;
  navigator.serviceWorker.addEventListener("controllerchange", () => { if (!reloaded) { reloaded = true; location.reload(); } });
}

draw();
load();
