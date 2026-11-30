// The page's word-choice UI (web/site/index.html) under Node with a small DOM shim (the
// Claude sandbox cannot start a browser): a real eng->qgb / qgb->eng result is rendered, the
// ▾ menu, the un/nun chips and the article picker are clicked, and the requests the page
// sends to its worker are checked. Run: python3 web/test/capped.py node web/test/aide_page.mjs
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { loadPyodide } from "pyodide";
import { Translator } from "../src/pipeline.mjs";
import { translateWithChoices } from "../src/aide.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const web = path.join(here, ".."), dist = path.join(web, "dist");

// --- DOM shim: just what index.html's script uses
class Node_ {
  constructor(tag) {
    this.tagName = tag; this.children = []; this.parent = null; this.listeners = {};
    this.attrs = {}; this.dataset = {}; this.className = ""; this.hidden = false; this.value = ""; this._text = "";
    this.classList = { add: (c) => { this.className = (this.className + " " + c).trim(); },
      contains: (c) => this.className.split(/\s+/).includes(c) };
  }
  append(...xs) {
    for (const x of xs) {
      const n = typeof x === "string" ? Object.assign(new Node_("#text"), { _text: x }) : x;
      if (n.tagName === "#fragment") { for (const c of [...n.children]) this.append(c); continue; }
      if (n.parent) n.parent.children.splice(n.parent.children.indexOf(n), 1);
      n.parent = this; this.children.push(n);
    }
  }
  appendChild(x) { this.append(x); return x; }
  replaceChildren(...xs) { for (const c of this.children) c.parent = null; this.children = []; this.append(...xs); }
  remove() { if (this.parent) { this.parent.children.splice(this.parent.children.indexOf(this), 1); this.parent = null; } }
  get textContent() { return this.tagName === "#text" ? this._text : this.children.map((c) => c.textContent).join(""); }
  set textContent(v) { this.children = []; if (v !== "") this.append(String(v)); }
  setAttribute(k, v) { this.attrs[k] = v; }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  focus() {}
  fire(type, extra = {}) {
    const e = { type, target: this, currentTarget: this, key: extra.key, stopPropagation() { this.stopped = true; },
      preventDefault() {}, ...extra };
    for (let n = this; n && !e.stopped; n = n.parent) for (const fn of n.listeners[type] || []) fn(e);
    if (!e.stopped) for (const fn of doc.listeners[type] || []) fn(e);
  }
  *walk() { for (const c of this.children) { yield c; yield* c.walk(); } }
  querySelectorAll(sel) {
    const test = sel.startsWith(".") ? (n) => n.classList.contains(sel.slice(1))
      : sel === "[data-pref]" ? (n) => n.dataset.pref !== undefined : () => false;
    return [...this.walk()].filter(test);
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
}
const ids = {};
const doc = {
  listeners: {},
  getElementById: (id) => (ids[id] ||= Object.assign(new Node_("div"), { id })),
  createElement: (tag) => new Node_(tag),
  createDocumentFragment: () => new Node_("#fragment"),
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); },
  querySelector: (sel) => { for (const el of Object.values(ids)) { const f = el.querySelector(sel); if (f) return f; } return null; },
};
const posted = [];
class WorkerStub { constructor() { workerRef = this; } postMessage(m) { posted.push(m); } }
let workerRef = null;
let failed = 0, passed = 0;
const check = (ok, what) => { if (ok) passed++; else { failed++; console.log(`  FAIL ${what}`); } };

// --- real results from the browser pipeline
const t = new Translator();
await t.init({
  wasm: path.join(dist, "wasm", "apertium.wasm"), mjs: path.join(dist, "wasm", "apertium.mjs"),
  icu: readFileSync(path.join(dist, "wasm", "icudt68l.dat")), nfcn: readFileSync(path.join(dist, "wasm", "nfcn.nrm")),
  pyodide: await loadPyodide(), runnerPy: readFileSync(path.join(web, "py", "runner.py"), "utf8"),
});
for (const mode of ["eng-qgb", "qgb-eng"]) {
  await t.loadMode(JSON.parse(readFileSync(path.join(dist, "pairs", `${mode}.json`), "utf8")),
    async (f) => readFileSync(path.join(dist, "pairs", f.url)));
}
const glosses = JSON.parse(readFileSync(path.join(dist, "glosses.json"), "utf8"));
// the page, with the shim installed only now (Pyodide must not see a document)
globalThis.document = doc;
globalThis.Worker = WorkerStub;
globalThis.Option = class extends Node_ { constructor(text, value) { super("option"); this.textContent = text; this.value = value; } };
globalThis.localStorage = { getItem: () => null, setItem: () => {} };
Object.defineProperty(globalThis, "navigator", { value: { deviceMemory: 8 }, configurable: true });

const html = readFileSync(path.join(web, "site", "index.html"), "utf8");
const script = html.slice(html.indexOf('<script type="module">') + 22, html.lastIndexOf("</script>"));
new Function(script)();
const $ = doc.getElementById;

// answer the page's last translate request the way worker.js does
async function answer() {
  const m = posted[posted.length - 1];
  const r = await translateWithChoices(t, m.mode, m.text, m.setvar, { overrides: m.overrides, articles: m.articles, tenses: m.tenses },
    m.mode.endsWith("qgb") ? glosses : null);
  workerRef.onmessage({ data: { type: "result", id: m.id, mode: m.mode, ...r, ms: 1 } });
  return r;
}

workerRef.onmessage({ data: { type: "ready", modes: [{ mode: "eng-qgb", label: "English → Globasa", bytes: 1, prefs: [] },
  { mode: "qgb-eng", label: "Globasa → English", bytes: 1, prefs: [] }], excluded: {}, version: "test", litbankBytes: 0, mecabBytes: 0 } });
$("mode").value = "eng-qgb";
$("src").value = "I see a big cat and the dog.\n\nHe does not run.";
$("go").fire("click");
check(posted.at(-1).type === "translate" && JSON.stringify(posted.at(-1).overrides) === "{}", "first request has no choices");
let r = await answer();
const out = $("out");
// the output's own text, without the controls (chips, article picker, ▾)
const plain = (n) => n.tagName === "#text" ? n._text
  : ["chip", "art", "ind"].some((c) => n.classList.contains(c)) ? "" : n.children.map(plain).join("");
console.log(`  rendered: ${JSON.stringify(plain(out))} (with controls: ${JSON.stringify(out.textContent)})`);
check(plain(out).includes("\n\n"), "line break kept in the rendered output");
const alts = out.querySelectorAll(".alt");
check(alts.some((a) => a.textContent.startsWith("bwaw")), "dog has a ▾ menu");
const chips = out.querySelectorAll(".chip").map((c) => c.textContent);
check(chips.includes("un") && chips.filter((c) => c === "nun").length === 2, `un chip + two nun chips (got ${chips})`);
check(chips.includes("hin") === chips.includes("den") && (!/\bthe\b/i.test($("src").value) || chips.includes("hin")), `hin/den chips on a noun after "the" (got ${chips})`);
check(!/\b(un|nun|hin|den)\b/.test(plain(out)), "no un/nun/hin/den in the default output");
// open the menu on bwaw, pick manbwaw
alts.find((a) => a.textContent.startsWith("bwaw")).fire("click");
const items = doc.querySelector(".menu").querySelectorAll(".lemma").map((x) => x.textContent);
const gl = doc.querySelector(".menu").querySelectorAll(".gloss").map((x) => x.textContent);
console.log(`  menu: ${items.join(", ")}  ${gl.join(" ")}`);
check(items.join() === "bwaw,manbwaw" && gl.some((g) => g.includes("dog")), "menu lists the alternatives with glosses");
const pick = doc.querySelector(".menu").children.find((b) => b.textContent.includes("manbwaw"));
pick.fire("click");
check(doc.querySelector(".menu") === null, "menu closes after a pick");
const dogIdx = r.interactions.find((x) => x.source === "dog").biltrans_idx;
check(posted.at(-1).overrides[dogIdx] === "manbwaw", "override sent for the dog");
r = await answer();
check(plain(out).includes("manbwaw"), "manbwaw in the new output");
check($("choices-bar").hidden === false, "choices bar shown");
// un chip on, then a nun chip
out.querySelectorAll(".chip").find((c) => c.textContent === "un").fire("click");
check(Object.values(posted.at(-1).articles).includes("un") && posted.at(-1).overrides[dogIdx] === "manbwaw", "un sent, override kept");
r = await answer();
check(/un day myaw/.test(plain(out)), `un in the output (${plain(out)})`);
check(out.querySelectorAll(".chip").find((c) => c.textContent === "un").classList.contains("on"), "un chip shown on");
out.querySelectorAll(".chip").filter((c) => c.textContent === "nun")[1].fire("click");
r = await answer();
check(/nun no pawbu/.test(plain(out)), `nun in the output (${plain(out)})`);
// same text again with the button: choices kept; new text: cleared
$("go").fire("click");
check(Object.keys(posted.at(-1).overrides).length === 1, "Translate on the same text keeps the choices");
await answer();
$("src").value = "The dog runs.";
$("go").fire("click");
const m = posted.at(-1);
check(!Object.keys(m.overrides).length && !Object.keys(m.articles).length && !Object.keys(m.tenses).length, "new text clears the choices");
await answer();
// qgb->eng article picker
$("mode").value = "qgb-eng";
$("src").value = "Mi oko bon myaw.";
$("go").fire("click");
r = await answer();
const art = out.querySelectorAll(".art");
check(art.length >= 1 && art[0].textContent === "∅", "article picker on the noun");
art[0].fire("click");
doc.querySelector(".menu").children.find((b) => b.textContent.includes("the")).fire("click");
r = await answer();
console.log(`  qgb-eng with the: ${plain(out)}`);
check(/the good cat/.test(plain(out)), "the inserted");
// keyboard: Enter on a ▾ opens the menu, Escape closes it
const a2 = out.querySelectorAll(".alt")[0];
if (a2) {
  a2.fire("keydown", { key: "Enter" });
  check(doc.querySelector(".menu") !== null, "Enter opens a menu");
  doc.listeners.keydown.forEach((fn) => fn({ key: "Escape" }));
  check(doc.querySelector(".menu") === null, "Escape closes it");
}
$("reset").fire("click");
check(!Object.keys(posted.at(-1).articles).length, "Undo all clears the choices");

console.log(failed ? `${failed} check(s) failed, ${passed} passed` : `all ${passed} checks passed`);
process.exit(failed ? 1 : 0);
