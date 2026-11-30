// Node smoke test of the web Word Selector's engine (site/engine.mjs) with Pyodide: one concept
// through /api/senses, /api/run, /api/dossier, /api/check, /api/entry on a local shard directory,
// and, when web_selector/test_parity.py has run, /api/run compared with the CPython shard side.
//
//   web_selector/build.sh   (dist/: py.zip, wheels/)
//   python3 web/test/capped.py ~/.nvm/versions/node/v24.*/bin/node web_selector/test/smoke.mjs [word]
//   WS_SHARDS=dir  the shard directory (default: build_shards.py's output)
// Node >= 18 (top-level await). Synchronous shard reads use readFileSync here (XHR in the browser).
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { startEngine } from "../site/engine.mjs";
import { Mecab, DIC_FILES } from "../../web/src/mecab.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, "../..");
const DIST = path.join(ROOT, "web_selector/dist");
const SHARDS = process.env.WS_SHARDS || "/media/paleos/Warehouse2/Language/Claude/word_selector_shards";
const PARITY = process.env.WS_PARITY_OUT || "/media/paleos/Warehouse2/Language/Claude/word_selector_parity";
const WORD = process.argv[2] || "tea";
const { loadPyodide } = await import(path.join(ROOT, "web/node_modules/pyodide/pyodide.mjs"));

let fetches = 0;
const readOrNull = (rel) => {
  try { fetches += 1; return new Uint8Array(fs.readFileSync(path.join(SHARDS, rel))); }
  catch (e) { if (e.code === "ENOENT") return null; throw e; }
};
const wheels = JSON.parse(fs.readFileSync(path.join(DIST, "wheels.json"), "utf8")).map((w) => path.join(DIST, "wheels", w));

const t0 = Date.now();
const engine = await startEngine({
  loadPyodide, indexURL: path.join(ROOT, "web/node_modules/pyodide") + "/", wheels,
  pyZip: new Uint8Array(fs.readFileSync(path.join(DIST, "py.zip"))),
  fetchFile: async (rel) => readOrNull(rel), fetchFileSync: readOrNull,
  onStatus: (t) => console.log(`[${((Date.now() - t0) / 1000).toFixed(1)} s] ${t}`),
});

async function loadMecab() {
  const dic = process.env.MECAB_DIC || "/var/lib/mecab/dic/ipadic-utf8";
  const files = Object.fromEntries(DIC_FILES.map((n) => [n, new Uint8Array(fs.readFileSync(path.join(dic, n)))]));
  const create = (await import(path.join(ROOT, "web/dist/wasm/mecab.mjs"))).default;
  const m = await Mecab.create(create, files, new Uint8Array(fs.readFileSync(path.join(ROOT, "web/dist/wasm/mecab.wasm"))));
  engine.setMecab((text) => m.parse(text));
}

let failures = 0;
async function call(method, p, args) {
  const t = Date.now();
  let r = engine.handle(method, p, args);
  if (r.status === 0 && r.body === "mecab") {
    console.log("  (loading MeCab, as the worker does)");
    await loadMecab();
    r = engine.handle(method, p, args);
  }
  const body = JSON.parse(r.body);
  console.log(`${method} ${p}: HTTP ${r.status} in ${((Date.now() - t) / 1000).toFixed(1)} s`);
  if (r.status !== 200) { failures += 1; console.log("  ", body); }
  return body;
}

const senses = await call("GET", "/api/senses", { word: WORD });
const s = senses[0];
const concept = { label: WORD, word_class: "b", wikt_senses: [["en", WORD, s.pos, s.sense]], qids: [], articles: [],
                  seeds: [], taxa: [], excluded: [], no_word: [] };
const run = await call("POST", "/api/run", { concept, overrides: {} });
console.log(`  ${run.words.length} words, ${run.clusters.length} clusters; top proposals: ` +
            (run.clusters[0].proposals || []).slice(0, 3).map((p) => p.form).join(", "));
const dossier = await call("POST", "/api/dossier", { concept, overrides: {}, cluster: 0 });
console.log(`  dossier markdown ${dossier.markdown.length} chars`);
const form = (run.clusters[0].proposals || [{ form: WORD }])[0].form;
const check = await call("POST", "/api/check", { form, concept, overrides: {}, cluster: 0 });
console.log(`  check ${form}: ${check.distances.length} distances, collision ${JSON.stringify(check.collision).slice(0, 80)}`);
const w = run.words[0];
const entry = await call("GET", "/api/entry", { lang: w.lang, word: w.word });
console.log(`  entry ${w.lang}:${w.word}: ${entry.senses.length} senses`);
const field = await call("POST", "/api/field", { terms: "ja:妖怪", spread: true });
console.log(`  field ja:妖怪: ${field.hits.length} hits (${field.fallback})`);
const expand = await call("POST", "/api/expand", { seeds: "ja:妖怪, cmn:妖怪" });
console.log(`  expand: ${expand.seeds.length} seeds, ${expand.senses.length} related senses`);
const contrasts = await call("POST", "/api/contrasts", { concept, overrides: {} });
console.log(`  contrasts: ${contrasts.contrasts.length}`);
const meth = await call("GET", "/api/methodology", {});
console.log(`  methodology: ${Object.keys(meth).length} documents`);
console.log(`shard reads: ${fetches}; python stats ${JSON.stringify(engine.stats())}`);

// the same call on CPython's shard side (test_parity.py), if it covered this word
const side = path.join(PARITY, "shards.json");
if (fs.existsSync(side)) {
  const calls = JSON.parse(fs.readFileSync(side, "utf8")).calls;
  const ref = calls.find((c) => c.call === "run" && c.args[0].label === WORD);
  if (ref) {
    const same = JSON.stringify(sortKeys(ref.result)) === JSON.stringify(sortKeys(run));
    console.log(`/api/run vs CPython shard side: ${same ? "identical" : "DIFFERENT"}`);
    if (!same) { failures += 1; fs.writeFileSync(path.join(PARITY, `node_run_${WORD}.json`), JSON.stringify(run)); }
  }
}
// the page side: site/adapter.js in a minimal window whose Worker is this engine (no IndexedDB,
// as in a private window: overrides still merge from the request, saves report the fallback)
{
  const vm = await import("node:vm");
  const downloads = [];
  class FakeWorker {
    constructor() { this.onmessage = null; }
    postMessage(m) {
      setTimeout(() => {
        const r = engine.handle(m.method, m.path, m.args);
        this.onmessage({ data: { type: "reply", id: m.id, status: r.status, body: r.body } });
      }, 0);
    }
  }
  const doc = {
    addEventListener() {}, getElementById: () => null,
    createElement: () => ({ click() { downloads.push(this.download); }, remove() {}, set href(v) {}, get href() { return ""; } }),
    body: { appendChild() {}, insertBefore() {} },
  };
  const win = { fetch: async () => { throw new Error("real fetch called"); } };
  const ctx = vm.createContext({ window: win, document: doc, Worker: FakeWorker, location: { href: "http://localhost/selector/", origin: "http://localhost" },
    URL, Response, Blob, Promise, JSON, Object, Date, Math, setTimeout, console,
    indexedDB: { open() { throw new Error("no IndexedDB"); } } });
  ctx.URL.createObjectURL = () => "blob:x"; ctx.URL.revokeObjectURL = () => {};
  vm.runInContext(fs.readFileSync(path.join(HERE, "../site/adapter.js"), "utf8"), ctx);
  const f = win.fetch;
  const post = (p, body) => f(p, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  // an override no word has: a fresh cache entry (dossier.build adds fields to the cached result's
  // proposals, natively too, so a cached /api/run after /api/dossier is not the first run's JSON)
  const viaPage = await (await post("/api/run", { concept, overrides: { "xx\tnone": "q" } })).json();
  const same = JSON.stringify(sortKeys(viaPage)) === JSON.stringify(sortKeys(run));
  if (!same) fs.writeFileSync(path.join(PARITY, `adapter_run_${WORD}.json`), JSON.stringify([viaPage, run]));
  const prog = await (await f("/api/progress")).json();
  const ov = await (await post("/api/override", { lang: "en", word: WORD, form: "x" })).json();
  const red = await (await post("/api/reddit", { concept, overrides: {} })).json();
  const save = await (await post("/api/save", { form: "abc", concept, markdown: "# x" })).json();
  const ent = await (await f(`/api/entry?lang=en&word=${encodeURIComponent(WORD)}`)).json();
  const ok = same && prog.running === false && ov.ok && red.path.startsWith("downloaded:") &&
             save.dossier.includes("fallback") && ent.word === WORD && downloads.length === 2;
  console.log(`adapter: /api/run via the page ${same ? "identical" : "DIFFERENT"}; progress, override, ` +
              `reddit (${red.path}), save (${save.dossier}), entry: ${ok ? "ok" : "FAILED"}`);
  if (!ok) failures += 1;
}
function sortKeys(x) {
  if (Array.isArray(x)) return x.map(sortKeys);
  if (x && typeof x === "object") return Object.fromEntries(Object.keys(x).sort().map((k) => [k, sortKeys(x[k])]));
  return x;
}
console.log(failures ? `FAILED (${failures})` : "smoke test passed");
process.exit(failures ? 1 : 0);
