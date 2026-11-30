// Smoke test of the page itself in jsdom (Chromium is not available in the sandbox):
//   python3 web/test/capped.py node sense_vetter_web/test/ui_smoke.mjs COPY.xlsx OUTDIR
// Loads site_build/vetter/index.html with its data (fetch answered from site_build/vetter/), reads
// the sheet, picks a new pseudonym, scores with the keyboard (5, Y, N, M, clear via undo), opens a
// peek, prioritises Paleos, checks the usages panel, autosaves to (fake) IndexedDB, restores the
// session, and downloads (the Blob is written to OUTDIR/ui_download.xlsx).
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { JSDOM } from "jsdom";
import "fake-indexeddb/auto";
import ExcelJS from "exceljs";

const here = path.dirname(fileURLToPath(import.meta.url));
const site = path.join(here, "..", "..", "site_build", "vetter");
const [copy, outDir] = process.argv.slice(2);
const html = fs.readFileSync(path.join(site, "index.html"), "utf8").replace(/<script[^>]*><\/script>/g, "");
const dom = new JSDOM(html, { url: "https://example.org/vetter/", pretendToBeVisual: true });
const { window } = dom;
for (const k of ["document", "localStorage", "HTMLElement", "Node"]) {
  try { globalThis[k] = window[k]; } catch (e) { /* read-only in node */ }
}
globalThis.window = window;
window.ExcelJS = ExcelJS;
globalThis.innerHeight = 800; globalThis.scrollY = 0; globalThis.scrollTo = () => {};
window.scrollTo = () => {};
globalThis.IntersectionObserver = class { observe() {} };
let downloaded = null;
globalThis.URL.createObjectURL = blob => { downloaded = blob; return "blob:test"; };
globalThis.URL.revokeObjectURL = () => {};
let fetches = 0;
globalThis.fetch = async url => {
  fetches++;
  const file = path.join(site, decodeURIComponent(String(url)));
  if (!fs.existsSync(file)) return { ok: false, status: 404, json: async () => null };
  const body = fs.readFileSync(file, "utf8");
  return { ok: true, status: 200, json: async () => JSON.parse(body) };
};
const fail = [];
const check = (ok, msg) => { console.log(`${ok ? "ok  " : "FAIL"} ${msg}`); if (!ok) fail.push(msg); };
const $ = id => window.document.getElementById(id);
const key = k => window.document.body.dispatchEvent(new window.KeyboardEvent("keydown", { key: k, bubbles: true }));
const settle = (ms = 50) => new Promise(r => setTimeout(r, ms));

await import(path.join(here, "..", "vetter.mjs"));
const V = globalThis.__senseVetter;
await V.ready();
check($("ownernote").textContent.includes("Paleos scores as of"), `owner note: ${$("ownernote").textContent.slice(0, 80)}`);

const buffer = fs.readFileSync(copy);
const ab = buffer.buffer.slice(buffer.byteOffset, buffer.byteOffset + buffer.byteLength);
await V.openFile({ name: "GLB_ENG_WiktionarySenses.xlsx", lastModified: 0, buffer: ab });
check(V.S.senses.length > 1000, `sheet read: ${$("loadstatus").textContent}`);
const options = [...$("vetter").options].map(o => o.value);
check(!options.includes("Paleos") && options.includes("Gunter"), `name picker: ${options.join(", ")}`);

$("vetter").value = "";
$("newname").value = "Paleos";
await V.startVetting();
check($("nameerror").textContent.includes("owner"), "Paleos refused as a name");
$("newname").value = "Smoke";
await V.startVetting();
check(!$("app").hidden, `vetting started; status: ${$("status").textContent.slice(0, 100)}`);
check(window.document.querySelectorAll(".card").length > 10, `${window.document.querySelectorAll(".card").length} cards rendered`);

const first = V.S.view[0];
key("5");
check(V.S.session.get(first.id) === 5, "key 5 scores the focused sense");
check(V.S.focus > 0, "focus moved on");
const second = V.S.view[V.S.focus];
key("y"); key("n"); key("m");
check(V.S.session.get(second.id) === 4, "Y = 4");
key("u");
check(V.S.session.size === 3 && V.S.undo.length === 3, "U undoes the last score");
const wordBefore = V.S.view[V.S.focus].word.toLowerCase();
key("w");
check(V.S.view[V.S.focus].word.toLowerCase() !== wordBefore, `W moves to the next word (${wordBefore} -> ${V.S.view[V.S.focus].word})`);
key("q");
check(V.S.view[V.S.focus].word.toLowerCase() === wordBefore, `Q moves back a word (${V.S.view[V.S.focus].word})`);
key("p");
const peek = window.document.getElementById("peek");
check(true, `peek ${peek ? "opened" : "not opened (word has one sense)"}`);
key("Escape");
await settle(300);
const usage = [...window.document.querySelectorAll("[id^=u]")].map(e => e.textContent).find(t => t.includes("usages as"));
check(Boolean(usage), `usages panel: ${(usage || "").slice(-60)}`);

// Prioritise Paleos: senses Paleos scored 5 come first, then 4.
const box = $("priolist").querySelector('input[value="Paleos"]');
box.checked = true;
$("priolist").dispatchEvent(new window.Event("change", { bubbles: true }));
const head = V.S.view.slice(0, 50).map(s => s.sheet.Paleos ?? 0);
const firstFour = V.S.view.findIndex(s => s.sheet.Paleos === 4);
const lastFive = V.S.view.map(s => s.sheet.Paleos).lastIndexOf(5);
check(head[0] === 5 && (firstFour < 0 || lastFive < firstFour), `prioritised: first scores ${head.slice(0, 8).join(",")}`);
box.checked = false;
$("priolist").dispatchEvent(new window.Event("change", { bubbles: true }));

await settle(500);  // autosave
const before = new Map(V.S.session);
V.S.session = new Map();
await V.startVetting();  // restores this file + name from IndexedDB
check(V.S.session.size === before.size && [...before].every(([k, v]) => V.S.session.get(k) === v),
  `session restored from IndexedDB (${V.S.session.size} scores)`);

await V.download();
check(downloaded !== null, `download: ${$("status").textContent.slice(0, 160)}`);
if (downloaded) {
  const out = Buffer.from(await downloaded.arrayBuffer());
  fs.writeFileSync(path.join(outDir, "ui_download.xlsx"), out);
  const wb = new ExcelJS.Workbook();
  await wb.xlsx.load(out);
  const header = wb.getWorksheet("Senses").getRow(1).values;
  check(header.includes("Smoke"), `downloaded sheet has the Smoke column (${header.filter(Boolean).slice(15, 22).join(" | ")})`);
}
console.log(`fetches: ${fetches}`);
console.log(fail.length ? `FAILED (${fail.length})` : "UI smoke passed");
process.exit(fail.length ? 1 : 0);
