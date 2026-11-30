// Web Word Selector worker: Pyodide + word_selection/ (engine.mjs) off the page's main thread.
// The page (adapter.js) posts {id, method, path, args}; the worker answers {id, status, body}.
// Shards and whole files come from the Hugging Face dataset pinned in shards.json (or the
// bundle's own shards/ folder when no revision is pinned): startup files with fetch(),
// shards during a request with synchronous XHR (see engine.mjs for why).
import { startEngine } from "./engine.mjs";
import { Mecab } from "./src/mecab.mjs";
import { loadPyodide } from "./pyodide/pyodide.mjs";

const post = (type, data = {}) => self.postMessage({ type, ...data });
const here = (p) => new URL(p, self.location.href).href;

async function json(url) {
  const r = await fetch(url, { cache: "no-cache" });
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return r.json();
}

function hfBase(pin, fallbackFolder) {
  if (pin && pin.repo && pin.revision) {
    const kind = pin.type === "dataset" ? "datasets/" : "";
    return `https://huggingface.co/${kind}${pin.repo}/resolve/${pin.revision}/`;
  }
  return here(`${fallbackFolder}/`);
}

let shardBase = "";
let engine = null;
let models = {};

async function fetchFile(rel) {
  const r = await fetch(shardBase + rel);
  if (r.status === 404) return null;
  if (!r.ok) throw new Error(`${rel}: HTTP ${r.status}`);
  return new Uint8Array(await r.arrayBuffer());
}

let syncFetches = 0;
function fetchFileSync(rel) {
  const x = new XMLHttpRequest();
  x.open("GET", shardBase + rel, false);
  x.responseType = "arraybuffer";
  x.send();
  syncFetches += 1;
  if (syncFetches % 10 === 0) post("fetches", { n: syncFetches });
  if (x.status === 404) return null;
  if (x.status !== 200) throw new Error(`${rel}: HTTP ${x.status}`);
  return new Uint8Array(x.response);
}

async function gunzip(gz) {
  const stream = new Blob([gz]).stream().pipeThrough(new DecompressionStream("gzip"));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

// MeCab + IPAdic (the translator's, same Hugging Face pin): only when a Japanese word has no
// romanization (fallback for cutlet, which cannot run here); Python asks, we load, it asks again.
let mecabLoading = null;
function loadMecab() {
  if (!mecabLoading) {
    mecabLoading = (async () => {
      post("status", { text: "Loading the Japanese dictionary (MeCab IPAdic, about 13 MB)…" });
      const base = hfBase(models["mecab/ipadic-utf8"], "mecab/ipadic-utf8");
      const meta = await json(new URL("mecab.json", base).href);
      const files = {};
      await Promise.all(meta.files.map(async (f) => {
        const r = await fetch(new URL(f.url, base).href);
        if (!r.ok) throw new Error(`${f.url}: HTTP ${r.status}`);
        files[f.name] = await gunzip(new Uint8Array(await r.arrayBuffer()));
      }));
      const create = (await import(here("wasm/mecab.mjs"))).default;
      const wasm = new Uint8Array(await (await fetch(here("wasm/mecab.wasm"))).arrayBuffer());
      const m = await Mecab.create(create, files, wasm);
      engine.setMecab((text) => m.parse(text));
      post("status", { text: "Ready" });
    })().catch((err) => { mecabLoading = null; throw err; });
  }
  return mecabLoading;
}

async function init() {
  const pins = await json(here("shards.json"));
  try { models = await json(here("models.json")); } catch { models = {}; }
  shardBase = hfBase(pins.shards, "shards");
  const wheels = (await json(here("wheels.json"))).map((w) => here(`wheels/${w}`));
  const pyZip = new Uint8Array(await (await fetch(here("py.zip"))).arrayBuffer());
  engine = await startEngine({
    loadPyodide, indexURL: here("pyodide/"), wheels, pyZip, fetchFile, fetchFileSync,
    onProgress: (stage) => post("progress", { stage }),
    onStatus: (text) => post("status", { text }),
  });
  post("ready", { manifest: { built: engine.manifest.built, editions: engine.manifest.editions,
                              tmx: engine.manifest.tmx }, shardBase });
}

const ready = init().catch((err) => { post("fatal", { text: String(err && err.stack || err) }); throw err; });

self.onmessage = async (e) => {
  const { id, method, path, args } = e.data;
  try {
    await ready;
    let r = engine.handle(method, path, args);
    if (r.status === 0 && r.body === "mecab") {
      await loadMecab();
      r = engine.handle(method, path, args);
    }
    post("reply", { id, status: r.status || 500, body: r.status ? r.body : JSON.stringify({ error: `resource ${r.body} did not load` }) });
  } catch (err) {
    post("reply", { id, status: 500, body: JSON.stringify({ error: String(err && err.message || err) }) });
  }
};
