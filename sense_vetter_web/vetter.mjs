// vetter.mjs: the static web sense vetter. A vetter loads their copy of the senses sheet, scores
// senses 1-5 in their own column (keys as on the local sense_vetter.html) and downloads the sheet.
// Scores in progress are kept in IndexedDB; the owner's column (Paleos) is filled from the
// repository's scores (data/owner_scores.json) and is read-only here.
import {
  readSheet, writeSheet, ownerMap, OWNER, ACCEPT_MEAN, REJECT_MEAN,
} from "./sheet.mjs";
import { judgedKey, text, baseSenseId, posGroup } from "./rank.mjs";
import { buildSenses } from "./model.mjs";

const $ = id => document.getElementById(id);
const PAGE = 40;            // cards rendered per step of the endless list
const MAX_USAGES = 3;       // usages shown before "show all"
// Sheet "Prt of Sp" -> globasa_pos tags of a usage that fits it.
const POS_TAGS = {
  noun: ["N"], name: ["N", "PROPN"], verb: ["V"], adj: ["ADJ"], adv: ["ADV"], pron: ["PRON", "POSS"],
  prep: ["PREP", "POSTP"], prep_phrase: ["PREP"], conj: ["CONJ"], prefix: ["PFX"], det: ["DET", "POSS"],
  intj: ["INTJ"], num: ["NUM"], phrase: ["PHRS"], particle: ["PAR"],
};
const SCORES = [[5, "5 applies", "yes"], [4, "4 probably", "lean-yes"], [3, "3 unsure", ""],
                [2, "2 probably not", "lean-no"], [1, "1 doesn't", "no"]];
const MARK_NAMES = { s: "applies", n: "doesn't apply", u: "unsure" };
const RESERVED = ["mean", "decision", "|", "suggestion", "suggested by"];

const S = {
  file: null,          // {name, buffer, lastModified}
  header: [], col: {}, rows: [], senses: [], byId: new Map(), byWord: new Map(), tags: new Map(),
  vetters: [],         // names in the sheet's vetter block (plus the owner if added)
  name: "",            // this vetter's column
  session: new Map(),  // sense id -> score | null, set on this page
  undo: [], dirty: 0,
  glosses: {}, owner: null, ownerInfo: null, contexts: [],
  view: [], rendered: 0, focus: 0, pinned: -1, notes: [],
};
const fallbacks = [];

// ---------------------------------------------------------------- small helpers

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// word_viewer.html siteKey(): the usage shard's file name.
function siteKey(word) {
  let out = "";
  for (const ch of word) {
    if (/[a-z0-9-]/.test(ch)) out += ch;
    else if (ch !== ch.toLowerCase() && /[a-z]/.test(ch.toLowerCase())) out += "_" + ch.toLowerCase();
    else out += "~" + ch.codePointAt(0).toString(16).padStart(4, "0");
  }
  return out;
}

function markWords(sentence, surfaces) {
  let html = esc(sentence);
  for (const s of surfaces || []) {
    const pattern = esc(s).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    html = html.replace(new RegExp(`(^|[^\\p{L}-])(${pattern})(?![\\p{L}-])`, "u"), "$1<mark>$2</mark>");
  }
  return html;
}

const today = () => new Date().toISOString().slice(0, 10);
const status = msg => { $("status").innerHTML = msg; };

async function fetchJson(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return r.json();
}

// ---------------------------------------------------------------- IndexedDB autosave

function idb() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open("globasa-sense-vetter", 1);
    req.onupgradeneeded = () => req.result.createObjectStore("kv");
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}
async function idbGet(key) {
  try {
    const db = await idb();
    return await new Promise((resolve, reject) => {
      const req = db.transaction("kv").objectStore("kv").get(key);
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
  } catch (e) { return undefined; }
}
async function idbSet(key, value) {
  try {
    const db = await idb();
    await new Promise((resolve, reject) => {
      const tx = db.transaction("kv", "readwrite");
      tx.objectStore("kv").put(value, key);
      tx.oncomplete = resolve;
      tx.onerror = () => reject(tx.error);
    });
    return true;
  } catch (e) {
    status(`<span class="fallback">Could not keep your scores in this browser (${esc(e.message || e)}): download the sheet before closing the page (fallback: no IndexedDB)</span>`);
    return false;
  }
}
const sessionKey = () => `session:${S.file.name}:${S.name}`;
let saveTimer = 0;
function autosave() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => idbSet(sessionKey(), {
    scores: [...S.session], undo: S.undo.slice(-500), dirty: S.dirty, savedAt: new Date().toISOString() }), 300);
}

// ---------------------------------------------------------------- start: data, file, name

async function loadAssistance() {
  const [words, owner, contexts] = await Promise.allSettled([
    fetchJson("data/words.json"), fetchJson("data/owner_scores.json"), fetchJson("data/contexts.json")]);
  if (words.status === "fulfilled") {
    const { columns, words: w } = words.value;
    for (const [word, values] of Object.entries(w)) {
      const entry = {};
      columns.forEach((c, i) => { entry[c] = values[i]; });
      S.glosses[word] = entry;
    }
  } else {
    fallbacks.push("word-list glosses not reachable: no glosses and fewer ranking cues (fallback: data/words.json missing)");
  }
  if (owner.status === "fulfilled") {
    S.ownerInfo = owner.value;
    S.owner = ownerMap(owner.value);
    $("ownernote").textContent = `${owner.value.vetter} scores as of ${owner.value.as_of}`
      + (owner.value.latest_score ? ` (latest score ${owner.value.latest_score})` : "")
      + `: the ${owner.value.vetter} column is filled from the repository and read-only here.`;
  } else {
    fallbacks.push(`owner scores not reachable: the ${OWNER} column stays as in your sheet (fallback: data/owner_scores.json missing)`);
    $("ownernote").textContent = `${OWNER} scores: not available (fallback: data/owner_scores.json missing); the column stays as in your sheet.`;
  }
  if (contexts.status === "fulfilled") S.contexts = contexts.value;
}

async function offerResume() {
  const saved = await idbGet("file");
  if (!saved) return;
  $("resume").innerHTML = `<button id="resumebtn">Resume ${esc(saved.name)}</button>
    <span class="note">kept in this browser since ${esc((saved.savedAt || "").slice(0, 16).replace("T", " "))}</span>`;
  $("resumebtn").addEventListener("click", () => openFile(saved, true));
}

async function openFile(file, resumed = false) {
  if (!window.ExcelJS) {
    $("loadstatus").innerHTML = `<span class="error">ExcelJS did not load (vendor/exceljs.min.js): the page cannot read sheets.</span>`;
    return;
  }
  $("loadstatus").textContent = `Reading ${file.name}…`;
  await new Promise(r => setTimeout(r, 30));
  const t0 = performance.now();
  try {
    const sheet = await readSheet(window.ExcelJS, file.buffer);
    S.file = file;
    if (!resumed) await idbSet("file", { ...file, savedAt: new Date().toISOString() });
    buildModel(sheet);
  } catch (e) {
    $("loadstatus").innerHTML = `<span class="error">Could not read ${esc(file.name)}: ${esc(e.message || e)}</span>`;
    return;
  }
  $("loadstatus").textContent = `${S.senses.length} senses of ${S.byWord.size} words read in ${((performance.now() - t0) / 1000).toFixed(1)} s.`
    + (S.notes.length ? ` ${S.notes.length} cells were not scores 1-5 and were skipped.` : "");
  showNamePicker();
}

function buildModel(sheet) {
  const m = buildSenses(sheet, S.glosses, S.owner);
  S.notes.push(...m.notes);
  S.header = sheet.header; S.col = m.col;
  S.senses = m.senses; S.byId = m.byId; S.byWord = m.byWord; S.tags = m.tags;
  S.vetters = m.vetters;
  S.ownerFilled = m.ownerFilled;
  S.ownerColumnMissing = m.ownerColumnMissing;
}

function showNamePicker() {
  $("namebox").hidden = false;
  const others = S.vetters.filter(v => v !== OWNER);
  let remembered = "";
  try { remembered = localStorage.getItem("vetterName") || ""; } catch (e) {}
  $("vetter").innerHTML = others.map(v => `<option value="${esc(v)}">${esc(v)}</option>`).join("")
    + `<option value="">New pseudonym…</option>`;
  if (remembered && others.includes(remembered)) $("vetter").value = remembered;
  else if (remembered || !others.length) { $("vetter").value = ""; $("newname").value = remembered; }
  $("newname").hidden = $("vetter").value !== "";
}

function chosenName() {
  const name = ($("vetter").value || $("newname").value).trim();
  if (!name) return [null, "Type a pseudonym."];
  if (name.toLowerCase() === OWNER.toLowerCase()) return [null, `${OWNER} is the owner's column, filled from the repository: choose your own pseudonym.`];
  if (RESERVED.includes(name.toLowerCase()) || /note|comment/i.test(name)) return [null, "That name is a column of the sheet or would not be read as a vetter (it contains 'note' or 'comment')."];
  if (name.length > 40) return [null, "Keep the pseudonym under 40 characters."];
  return [name, ""];
}

async function startVetting() {
  const [name, error] = chosenName();
  $("nameerror").textContent = error;
  if (!name) return;
  S.name = name;
  try { localStorage.setItem("vetterName", name); } catch (e) {}
  const saved = await idbGet(sessionKey());
  S.session = new Map();
  // Scores autosaved before verbs were split by VerbType (2026-11-30) carry the old id
  // (word + label): they go to every sense that id now covers.
  let migrated = 0;
  for (const [id, v] of saved?.scores || []) {
    if (S.byId.has(id)) { S.session.set(id, v); continue; }
    const split = S.senses.filter(o => baseSenseId(o.id) === id);
    for (const o of split) S.session.set(o.id, v);
    if (split.length) migrated++;
  }
  S.undo = saved?.undo || [];
  S.dirty = saved?.dirty || 0;
  if (!S.vetters.includes(name)) S.vetters.push(name);
  $("start").hidden = true;
  $("app").hidden = false;
  fillTagMenu();
  fillPrioritise();
  const notes = [];
  if (S.ownerInfo) notes.push(`${esc(S.ownerInfo.vetter)} scores as of ${esc(S.ownerInfo.as_of)}`
    + (S.ownerFilled ? ` (${S.ownerFilled} rows updated from the repository${S.ownerColumnMissing ? `; the ${OWNER} column is added on download` : ""})` : ""));
  if (saved?.scores?.length) notes.push(`${saved.scores.length} scores restored from this browser`
    + (migrated ? ` (${migrated} applied to both transitive and intransitive senses; fallback: saved before the split)` : ""));
  notes.push(...fallbacks.map(f => `<span class="fallback">${esc(f)}</span>`));
  status(notes.join(" · "));
  reload();
}

// ---------------------------------------------------------------- scores of a sense

function allScores(s) {
  const all = { ...s.sheet };
  if (S.session.has(s.id)) {
    const v = S.session.get(s.id);
    if (v == null) delete all[S.name]; else all[S.name] = v;
  }
  return all;
}
const mineOf = s => allScores(s)[S.name] ?? null;
function meanOf(scores) {
  const given = Object.values(scores).filter(Boolean);
  return given.length ? Math.round(given.reduce((a, b) => a + b, 0) / given.length * 100) / 100 : null;
}
// 's' / 'n' / '' undecided / null unscored; an expert's suggestion decides outright.
function decision(s) {
  if (s.expert) return s.expert === "s" ? "s" : "n";
  const m = meanOf(allScores(s));
  return m == null ? null : m >= ACCEPT_MEAN ? "s" : m <= REJECT_MEAN ? "n" : "";
}
const markClass = score => score == null ? "" : score >= 4 ? "s" : score <= 2 ? "n" : "u";
function verdict(s) {
  const mine = mineOf(s);
  if (mine != null) return markClass(mine);
  const d = decision(s);
  return d === "s" || d === "n" ? d : "";
}

// ---------------------------------------------------------------- views

function fillTagMenu() {
  const glossOf = tag => ((S.glosses[tag.toLowerCase()] || {}).TranslationEng || "").split(/[,;]/)[0].trim();
  const tags = [...S.tags].sort((a, b) => a[0].toLowerCase().localeCompare(b[0].toLowerCase()));
  $("tag").insertAdjacentHTML("beforeend", tags.map(([tag, words]) =>
    `<option value="${esc(tag)}">${esc(tag)}${glossOf(tag) ? ` (${esc(glossOf(tag))})` : ""}: ${words.size}</option>`).join(""));
}

function fillPrioritise() {
  const others = S.vetters.filter(v => v !== S.name);
  $("priolist").innerHTML = others.length
    ? others.map(v => `<label><input type="checkbox" value="${esc(v)}"> ${esc(v)}</label>`).join("")
    : `<span class="note">No other vetters in this sheet.</span>`;
}
const prioritised = () => [...$("priolist").querySelectorAll("input:checked")].map(i => i.value);

// 5 if a chosen vetter scored 5, 4 if one scored 4, else 0.
function priority(s, chosen) {
  let best = 0;
  for (const v of chosen) {
    const score = s.sheet[v];
    if (score >= 4 && score > best) best = score;
  }
  return best;
}

function listed(s) {
  const scope = $("scope").value, q = $("q").value.trim().toLowerCase(), tag = $("tag").value;
  if (q && s.word.toLowerCase() !== q) return false;
  if (tag && !wordTagList(s.word).includes(tag)) return false;
  // per sense only: which words and parts of speech are listed never depends on what this
  // vetter has already scored for them (user, 2026-11-30)
  if (scope === "unscored" && mineOf(s) != null) return false;
  if ($("hidedone").checked && posDone(s)) return false;
  if (scope === "unsure") {
    const mine = mineOf(s);
    if (!(mine === 3 || (mine == null && decision(s) === ""))) return false;
  }
  return true;
}
const wordTagList = word => text((S.glosses[word.toLowerCase()] || {}).Tags).split(",").map(t => t.trim()).filter(Boolean);
// Option: once this vetter scored a sense 4 or 5 for a word + part of speech (a verb's
// VerbType counting as its own part of speech), hide that group's other unscored candidates.
function posDone(s) {
  if (mineOf(s) != null) return false;
  const g = posGroup(s);
  return S.byWord.get(s.word.toLowerCase()).some(o => o !== s && posGroup(o) === g && mineOf(o) >= 4);
}
const isHidden = k => k !== S.pinned && (($("hide").checked && mineOf(S.view[k]) != null)
  || ($("hidedone").checked && posDone(S.view[k])));

function reload() {
  const chosen = prioritised();
  let view = S.senses.filter(s => listed(s) && !($("hide").checked && mineOf(s) != null));
  if (chosen.length) {
    // Stable: within each priority the sheet's order, so a word's senses stay together.
    const p = new Map(view.map(s => [s.id, priority(s, chosen)]));
    view = view.map((s, i) => [s, i]).sort((a, b) => (p.get(b[0].id) - p.get(a[0].id)) || (a[1] - b[1])).map(x => x[0]);
  }
  S.view = view; S.rendered = 0; S.focus = 0; S.pinned = -1;
  S.prio = chosen;
  $("list").innerHTML = "";
  renderMore();
  if (!view.length) $("list").innerHTML = `<div class="empty">Nothing left to vet here.</div>`;
  setFocus(0);
  showTally();
}

function showTally() {
  const mine = S.senses.reduce((n, s) => n + (mineOf(s) != null), 0);
  const left = S.view.reduce((n, s) => n + (mineOf(s) == null), 0);
  $("tally").textContent = `${S.name}: ${mine} scored · ${S.view.length} in view, ${left} left`;
  $("undo").disabled = !S.undo.length;
  $("undo").textContent = S.undo.length ? `Undo (${S.undo.length})` : "Undo";
  $("download").classList.toggle("dirty", S.dirty > 0);
  $("download").textContent = S.dirty ? `Download sheet (${S.dirty} new)` : "Download sheet";
}

function renderMore() {
  const end = Math.min(S.view.length, S.rendered + PAGE);
  const html = [];
  for (let k = S.rendered; k < end; k++) html.push(cardHtml(S.view[k], k));
  $("list").insertAdjacentHTML("beforeend", html.join(""));
  for (let k = S.rendered; k < end; k++) loadUsages(k);
  S.rendered = end;
  $("more").textContent = !S.view.length ? "" : S.rendered >= S.view.length ? `End of this view (${S.view.length} senses)` : "Loading more…";
}

// ---------------------------------------------------------------- cards

function scoreButtons(attr, extra) {
  return SCORES.map(([n, label, cls]) => `<button class="${cls}" ${attr}="${n}" ${extra}>${label}</button>`).join("");
}

function scoresHtml(s) {
  const all = allScores(s);
  const others = Object.entries(all).filter(([v]) => v !== S.name).map(([v, n]) => `${esc(v)} ${n}`).join(", ");
  const parts = [`${esc(S.name)}: <b>${all[S.name] ?? "–"}</b>`];
  if (others) parts.push(`others: ${others}`);
  const m = meanOf(all), d = decision(s);
  if (m != null) parts.push(`mean ${m}${d === "" ? " (undecided)" : ""}`);
  if (s.expert) parts.push(`expert: ${s.expert === "s" ? "applies" : "doesn't"}`);
  return parts.join(" · ");
}

function cardHtml(s, k) {
  const entry = S.glosses[s.word.toLowerCase()] || {};
  const translations = s.translations.map(c =>
    `<b>${esc(c.lang)}:</b> ` + c.terms.slice(0, 5).map(t => t.hit ? `<span class="hit">${esc(t.t)}</span>` : esc(t.t)).join(", ")
  ).slice(0, 4).join(" &nbsp; ");
  const p = S.prio?.length ? priority(s, S.prio) : 0;
  const hint = s.suggestion[0] ? `<span class="chip hint" title="The machine's suggestion (never counts toward the mean)">suggested ${esc(s.suggestion[0])}${s.suggestion[1] ? ` (${esc(s.suggestion[1])})` : ""}</span>` : "";
  const accepted = S.byWord.get(s.word.toLowerCase()).filter(o => o !== s && decision(o) === "s").map(o => o.label).slice(0, 6);
  const tags = wordTagList(s.word);
  const others = S.byWord.get(s.word.toLowerCase()).length - 1;
  return `<div class="card ${verdict(s)}${isHidden(k) ? " off" : ""}" id="c${k}" data-i="${k}">
    <div>
      <div><span class="word">${esc(s.word)}</span><span class="pos">${esc(s.pos)}${s.vt ? ` (${esc(s.vt)})` : ""} · "${esc(s.eng)}"</span></div>
      <div class="sense">${esc(s.label)}</div>
      ${s.definition && s.definition.toLowerCase() !== s.label.toLowerCase() ? `<div class="def">${esc(s.definition.slice(0, 260))}</div>` : ""}
      ${s.examples.map(e => `<div class="wex small">e.g. ${esc(e.slice(0, 200))}</div>`).join("")}
      <div class="small gloss">${translations}</div>
      <div class="chips">${p ? `<span class="chip prio">${p} from ${esc(S.prio.filter(v => s.sheet[v] === p).join(", "))}</span>` : ""}${hint}${s.why.map(w => `<span class="chip ${w[0]}">${esc(w[1])}</span>`).join("")}</div>
      ${others ? `<button class="peek-toggle" data-peek="${k}" title="Compare with this word's other senses (P)">Other senses (${others})</button>` : ""}
    </div>
    <div>
      <div class="gloss"><b>en:</b> ${esc(entry.TranslationEng)}</div>
      <div class="gloss"><b>eo:</b> ${esc(entry.TranslationEpo)}</div>
      <div class="gloss"><b>es:</b> ${esc(entry.TranslationSpa)}</div>
      ${entry.LexiliAsel ? `<div class="gloss"><b>from:</b> ${esc(entry.LexiliAsel)}</div>` : ""}
      ${entry.WordClass ? `<div class="gloss"><b>class:</b> ${esc(entry.WordClass)}</div>` : ""}
      ${tags.length ? `<div class="gloss"><b>tags:</b> ${tags.map(t => `<button class="tag-link" data-tag="${esc(t)}" title="Browse this tag">${esc(t)}</button>`).join("")}</div>` : ""}
      ${accepted.length ? `<div class="small">Already accepted: ${accepted.map(esc).join("; ")}</div>` : ""}
      <div id="u${k}" class="small">…</div>
    </div>
    <div class="actions">
      <div class="scores">${scoresHtml(s)}</div>
      ${scoreButtons("data-act", `data-i="${k}"`)}
      <button class="clear" data-act="clear" data-i="${k}" title="Remove your score">Clear</button>
    </div>
  </div>`;
}

// ---------------------------------------------------------------- corpus usages

const usageCache = new Map();
function wordUsages(word) {
  const key = word.trim().toLowerCase();
  if (!usageCache.has(key)) {
    if (usageCache.size > 400) usageCache.delete(usageCache.keys().next().value);
    usageCache.set(key, fetch(`data/usages/${siteKey(key)}.json`).then(r => {
      if (r.status === 404) return [];
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return r.json();
    }).catch(e => ({ error: e.message || String(e) })));
  }
  return usageCache.get(key);
}

async function loadUsages(k, showAll = false) {
  const s = S.view[k];
  const all = await wordUsages(s.word);
  const box = document.getElementById(`u${k}`);
  if (!box || S.view[k] !== s) return;
  if (all.error) {
    box.innerHTML = `<span class="fallback">Corpus usages not reachable (${esc(all.error)}; fallback: open the page from the site or a local web server)</span>`;
    return;
  }
  if (!all.length) { box.innerHTML = "Not in the corpus"; return; }
  const tags = POS_TAGS[s.pos];
  const fits = tags ? all.filter(u => u[3].some(t => tags.includes(t))) : all;
  const shown = showAll ? fits : fits.slice(0, MAX_USAGES);
  box.className = "";
  box.innerHTML = shown.map(u => `<div class="usage">${markWords(u[0], u[4])}<span class="pos-tag">${esc(u[3].join("/"))}</span>`
      + `${u[1] ? `<br><span class="en">${esc(u[1])}</span>` : ""}</div>`).join("")
    + `<div class="small">${tags ? `${fits.length} of ${all.length} usages as ${esc(s.pos)}` : `${all.length} usages (fallback: no PoS filter for "${esc(s.pos)}")`}`
    + `${fits.length > shown.length ? ` <button class="more-usages" data-usages="${k}">show all</button>` : ""}</div>`;
}

// ---------------------------------------------------------------- focus and moving

function nearestVisible(i, direction) {
  for (let k = Math.max(0, i); k >= 0 && k < S.view.length; k += direction) if (!isHidden(k)) return k;
  return -1;
}

function setFocus(i, direction = 1) {
  document.getElementById(`c${S.focus}`)?.classList.remove("focus");
  let next = nearestVisible(i, direction);
  if (next < 0) next = nearestVisible(i, -direction);
  if (next !== S.focus) closePeek();
  if (next < 0) return;
  while (next >= S.rendered - 5 && S.rendered < S.view.length) renderMore();
  S.focus = next;
  const el = document.getElementById(`c${S.focus}`);
  if (el) {
    el.classList.add("focus");
    const top = el.getBoundingClientRect().top;
    if (top < 60 || top > innerHeight * 0.55) window.scrollTo({ top: scrollY + top - 70 });
  }
}

function jumpWord(direction) {
  const word = (S.view[S.focus]?.word || "").toLowerCase();
  for (let k = S.focus + direction; k >= 0 && k < S.view.length; k += direction) {
    if (isHidden(k) || S.view[k].word.toLowerCase() === word) continue;
    const target = S.view[k].word.toLowerCase();
    let first = k;
    for (let j = k - 1; j >= 0; j--) {
      if (isHidden(j)) continue;
      if (S.view[j].word.toLowerCase() !== target) break;
      first = j;
    }
    setFocus(first, direction);
    return;
  }
}

// ---------------------------------------------------------------- scoring

function setScore(s, value) {
  const before = S.session.has(s.id) ? S.session.get(s.id) : undefined;
  S.undo.push([s.id, before === undefined ? "__none__" : before]);
  S.session.set(s.id, value);
  S.dirty++;
  autosave();
}

function refreshCard(k) {
  const el = document.getElementById(`c${k}`);
  if (!el) return;
  const s = S.view[k];
  el.className = `card ${verdict(s)}${isHidden(k) ? " off" : ""}${k === S.focus ? " focus" : ""}`;
  el.querySelector(".scores").innerHTML = scoresHtml(s);
}

// the other cards of a word + part of speech, whose "Hide rest once one fits" state may change
function refreshGroup(s) {
  if (!$("hidedone").checked) return;
  const g = posGroup(s), w = s.word.toLowerCase();
  for (let k = 0; k < S.rendered; k++) {
    const o = S.view[k];
    if (o !== s && o.word.toLowerCase() === w && posGroup(o) === g) refreshCard(k);
  }
}

function decide(k, act) {
  const s = S.view[k];
  if (!s || isHidden(k)) return;
  setScore(s, act === "clear" ? null : Number(act));
  refreshCard(k);
  refreshGroup(s);
  showTally();
  if (k === S.focus) setFocus(act === "clear" ? k : k + 1);
}

function undo() {
  const last = S.undo.pop();
  if (!last) return;
  const [id, before] = last;
  if (before === "__none__") S.session.delete(id); else S.session.set(id, before);
  S.dirty = Math.max(0, S.dirty - 1);
  autosave();
  const k = S.view.findIndex(s => s.id === id);
  if (document.getElementById("peek") && S.view[S.focus]?.word.toLowerCase() === S.byId.get(id).word.toLowerCase()) {
    refreshPeekRow(S.byId.get(id));
    refreshCard(S.focus);
  } else if (k >= 0) {
    refreshCard(k);
    setFocus(k);
  } else {
    status(`Undone: ${esc(S.byId.get(id).word)} · ${esc(S.byId.get(id).label)} (not in this view)`);
  }
  refreshGroup(S.byId.get(id));
  showTally();
}

// ---------------------------------------------------------------- peek

function peekRow(s) {
  const mine = mineOf(s), m = meanOf(allScores(s)), v = verdict(s);
  const definition = s.definition && s.definition.toLowerCase() !== s.label.toLowerCase() ? s.definition.slice(0, 220) : "";
  return `<div class="peek-row ${v}" id="p-${esc(cssId(s.id))}">
    <b>${esc(s.label)}</b><span class="pos">${esc(s.pos)}${s.vt ? ` (${esc(s.vt)})` : ""} · "${esc(s.eng)}"</span>
    ${v ? `<span class="peek-mark">${MARK_NAMES[v] || ""}${mine != null ? ` (${mine})` : ""}${m != null && m !== mine ? ` · mean ${m}` : ""}</span>` : ""}
    ${definition ? `<div class="def">${esc(definition)}</div>` : ""}
    <div class="chips">${s.why.map(w => `<span class="chip ${w[0]}">${esc(w[1])}</span>`).join("")}</div>
    <div class="peek-actions">
      ${scoreButtons("data-peek-act", `data-id="${esc(s.id)}"`)}
      ${mine != null ? `<button data-peek-act="clear" data-id="${esc(s.id)}" title="Remove your score">Clear</button>` : ""}
    </div>
  </div>`;
}
const cssId = id => [...id].map(c => /[A-Za-z0-9_-]/.test(c) ? c : `_${c.codePointAt(0).toString(16)}`).join("");

function refreshPeekRow(s) {
  const row = document.getElementById(`p-${cssId(s.id)}`);
  if (row) row.outerHTML = peekRow(s);
}

function closePeek() {
  const open = document.getElementById("peek");
  if (open) open.remove();
  const unpinned = S.pinned;
  S.pinned = -1;
  if (unpinned >= 0) document.getElementById(`c${unpinned}`)?.classList.toggle("off", isHidden(unpinned));
  return !!open;
}

function closePeekAndMove() {
  const closed = closePeek();
  if (closed && S.view[S.focus] && isHidden(S.focus)) setFocus(S.focus + 1);
  return closed;
}

function togglePeek(k) {
  const s = S.view[k];
  if (closePeekAndMove() || !s) return;
  const group = S.byWord.get(s.word.toLowerCase()).filter(o => o !== s);
  if (!group.length) return;
  group.sort((a, b) => (posGroup(a) < posGroup(b) ? -1 : posGroup(a) > posGroup(b) ? 1 : 0)
    || cmp(judgedKey(allScores(a)), judgedKey(allScores(b))) || (b.score - a.score) || (a.first - b.first));
  document.getElementById(`c${k}`)?.insertAdjacentHTML("beforeend", `<div id="peek">${group.map(peekRow).join("")}</div>`);
}
const cmp = (a, b) => (a[0] - b[0]) || (a[1] - b[1]);

function decideFromPeek(id, act) {
  const s = S.byId.get(id);
  if (!s) return;
  S.pinned = S.focus;  // several senses can be scored in one peek; closing it moves on
  setScore(s, act === "clear" ? null : Number(act));
  refreshPeekRow(s);
  const k = S.view.indexOf(s);
  if (k >= 0) refreshCard(k);
  refreshCard(S.focus);
  refreshGroup(s);
  showTally();
}

// ---------------------------------------------------------------- download

async function download() {
  const button = $("download");
  button.disabled = true;
  status("Writing your sheet… (reading it again takes 10 to 30 seconds)");
  await new Promise(r => setTimeout(r, 30));
  try {
    const result = await writeSheet(window.ExcelJS, S.file.buffer, { name: S.name, scores: S.session, owner: S.owner });
    const stem = S.file.name.replace(/\.xlsx$/i, "");
    const safe = S.name.replace(/[^\p{L}\p{N}_-]+/gu, "_");
    const filename = `${stem}_${safe}_${today()}.xlsx`;
    const url = URL.createObjectURL(new Blob([result.buffer], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: filename });
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
    S.dirty = 0;
    autosave();
    showTally();
    status(`Downloaded ${esc(filename)}: ${result.written} cells in your column ${esc(result.column)}`
      + (S.owner ? `, ${result.ownerChanged} cells of the ${OWNER} column updated from the repository` : "")
      + (result.report.length ? ` · ${result.report.map(esc).join(" · ")}` : "")
      + ". Send this file back to the sheet's owner.");
  } catch (e) {
    status(`<span class="error">Could not write the sheet: ${esc(e.message || e)}. Your scores are still kept in this browser.</span>`);
  } finally {
    button.disabled = false;
  }
}

// ---------------------------------------------------------------- events

$("file").addEventListener("change", async e => {
  const f = e.target.files[0];
  if (!f) return;
  openFile({ name: f.name, lastModified: f.lastModified, buffer: await f.arrayBuffer() });
});
$("vetter").addEventListener("change", () => { $("newname").hidden = $("vetter").value !== ""; if (!$("newname").hidden) $("newname").focus(); });
$("usename").addEventListener("click", startVetting);
$("newname").addEventListener("keydown", e => { if (e.key === "Enter") startVetting(); });
$("download").addEventListener("click", download);
$("undo").addEventListener("click", undo);
$("nextWord").addEventListener("click", e => { e.currentTarget.blur(); jumpWord(1); });
for (const box of [$("scope"), $("tag")]) box.addEventListener("change", () => { box.blur(); reload(); });
$("q").addEventListener("change", reload);
$("hide").addEventListener("change", reload);
$("hidedone").addEventListener("change", () => { try { localStorage.setItem("hideDone", $("hidedone").checked ? "1" : ""); } catch (e) {} reload(); });
try { $("hidedone").checked = localStorage.getItem("hideDone") === "1"; } catch (e) {}
$("priolist").addEventListener("change", reload);

document.addEventListener("click", e => {
  const d = e.target.dataset || {};
  if (d.act) { decide(+d.i, d.act); return; }
  if (d.peekAct) { decideFromPeek(d.id, d.peekAct); return; }
  if (d.tag) { $("tag").value = d.tag; reload(); return; }
  if (d.usages) { loadUsages(+d.usages, true); return; }
  if (d.peek) {
    const k = +d.peek;
    if (k !== S.focus) setFocus(k);
    togglePeek(k);
    return;
  }
  const c = e.target.closest?.(".card");
  if (c && !e.target.closest("#peek")) setFocus(+c.dataset.i);
});

document.addEventListener("keydown", e => {
  if ($("app").hidden || e.target.matches?.("input, select") || e.ctrlKey || e.metaKey || e.altKey) return;
  const key = e.key.toLowerCase();
  if (["1", "2", "3", "4", "5"].includes(key)) decide(S.focus, key);
  else if (key === "y") decide(S.focus, "4");
  else if (key === "n") decide(S.focus, "2");
  else if (key === "m" || key === "?") decide(S.focus, "3");
  else if (key === "p") togglePeek(S.focus);
  else if (e.key === "Escape") closePeekAndMove();
  else if (key === "s" || key === "j" || e.key === "ArrowDown") { e.preventDefault(); setFocus(S.focus + 1); }
  else if (key === "k" || e.key === "ArrowUp") { e.preventDefault(); setFocus(S.focus - 1, -1); }
  else if (key === "w") { e.preventDefault(); jumpWord(1); }
  else if (key === "q") { e.preventDefault(); jumpWord(-1); }
  else if (key === "u") undo();
});

new IntersectionObserver(entries => {
  if (entries.some(e => e.isIntersecting) && S.rendered < S.view.length) renderMore();
}, { rootMargin: "0px 0px 600px 0px" }).observe($("more"));

const assistance = loadAssistance().then(offerResume);

// For test/ui_smoke.mjs (jsdom): the page's entry points, no behaviour of their own.
globalThis.__senseVetter = { S, openFile, startVetting, download, decide, undo, reload, togglePeek, ready: () => assistance };
