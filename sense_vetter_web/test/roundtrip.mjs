// Node round trip of the web vetter's sheet code on a COPY of the senses sheet.
//   python3 web/test/capped.py node sense_vetter_web/test/roundtrip.mjs COPY.xlsx OUTDIR [RANK_PY.json]
// 1. reads the copy as the page does (readSheet + buildSenses, owner scores from
//    site_build/vetter/data), and, given rank_parity.py's JSON, compares the JS ranking with Python;
// 2. scores senses under an existing name (Gunter) and under a new name (Tester), writes
//    OUTDIR/existing.xlsx, OUTDIR/new.xlsx and OUTDIR/expected.json for check_roundtrip.py.
// Prints the time and the peak memory (RSS) of each step.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import ExcelJS from "exceljs";
import { readSheet, writeSheet, ownerMap, senseIdOf } from "../sheet.mjs";
import { buildSenses } from "../model.mjs";
import { baseSenseId } from "../rank.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const [copy, outDir, rankPy] = process.argv.slice(2);
if (!copy || !outDir) { console.error("usage: roundtrip.mjs COPY.xlsx OUTDIR [RANK_PY.json]"); process.exit(2); }
const data = process.env.VETTER_DATA || path.join(here, "..", "..", "site_build", "vetter", "data");

let peak = 0;
const sample = () => { peak = Math.max(peak, process.memoryUsage().rss); };
const timer = setInterval(sample, 50);
const step = async (label, fn) => {
  const t0 = Date.now(); peak = 0;
  const out = await fn();
  sample();
  console.log(`${label}: ${((Date.now() - t0) / 1000).toFixed(1)} s, peak RSS ${(peak / 1e6).toFixed(0)} MB`);
  return out;
};

const buffer = fs.readFileSync(copy);
const words = JSON.parse(fs.readFileSync(path.join(data, "words.json"), "utf8"));
const glosses = {};
for (const [w, values] of Object.entries(words.words)) {
  const e = {};
  words.columns.forEach((c, i) => { e[c] = values[i]; });
  glosses[w] = e;
}
const ownerData = JSON.parse(fs.readFileSync(path.join(data, "owner_scores.json"), "utf8"));
const owner = ownerMap(ownerData);

const sheet = await step("read", () => readSheet(ExcelJS, buffer));
const model = await step("model + ranking", () => buildSenses(sheet, glosses, owner));
console.log(`senses ${model.senses.length}, words ${model.byWord.size}, vetters ${model.vetters.join(", ")}, `
  + `owner rows changed by the repository scores ${model.ownerFilled}, unreadable cells ${model.notes.length}`);

let failures = 0;
if (rankPy) {
  const py = JSON.parse(fs.readFileSync(rankPy, "utf8"));
  let same = 0, diff = 0, missing = 0;
  const shown = [];
  // Python ranks a sense across all its VerbTypes; the page splits a verb's transitive and
  // intransitive uses into separate senses (2026-11-30), so those are counted on their own.
  const perBase = new Map();
  for (const s of model.senses) perBase.set(baseSenseId(s.id), (perBase.get(baseSenseId(s.id)) || 0) + 1);
  let split = 0;
  for (const s of model.senses) {
    const p = py[baseSenseId(s.id)];
    if (!p) { missing++; continue; }
    if (perBase.get(baseSenseId(s.id)) > 1) { split++; continue; }
    const ok = p[0] === s.score && JSON.stringify(p[1]) === JSON.stringify(s.why) && p[2] === s.gloss_pos;
    if (ok) same++;
    else {
      diff++;
      if (shown.length < 8) shown.push({ id: s.id, py: p, js: [s.score, s.why, s.gloss_pos] });
    }
  }
  const splitBases = [...perBase.values()].filter(n => n > 1).length;
  const extra = Object.keys(py).length - (same + diff + splitBases);
  console.log(`ranking parity: ${same} identical, ${diff} differ, ${missing} missing in Python, ${extra} only in Python; `
    + `${split} verb senses split by VerbType (from ${splitBases} Python senses, not compared)`);
  for (const d of shown) console.log("  differs:", JSON.stringify(d));
  if (diff || missing || extra) failures++;
}
const senseCol = model.col["Wiktionary Sense (in Translations)"] ?? model.col["Wiktionary Sense"];
const spacedRow = sheet.rows.find(r => typeof r[0] === "string" && r[0] !== r[0].trimEnd() && r[senseCol]);
sheet.rows = null;

// Deterministic picks: spread over the sheet, plus a sense with several rows and one whose Glb
// ends in a space (keys are exact: "kabel ").
const pick = new Set();
for (let i = 0; i < 40; i++) pick.add(model.senses[(i * 1103) % model.senses.length]);
const multi = model.senses.find(s => s.rows.length > 2);
if (multi) pick.add(multi);
const spaced = spacedRow && model.byId.get(senseIdOf(spacedRow[0], spacedRow[senseCol], spacedRow[model.col.VerbType]));
// an ambitransitive verb's two senses, scored differently: each score must land only on its VerbType's rows
const ambi = [...new Set(model.senses.filter(s => s.vt).map(s => baseSenseId(s.id)))]
  .map(b => model.senses.filter(s => baseSenseId(s.id) === b)).find(g => g.length > 1 && g.every(s => s.pos === "verb" && s.vt));
if (spaced) pick.add(spaced);
const scores = new Map();
let n = 0;
for (const s of pick) scores.set(s.id, (n++ % 5) + 1);
if (ambi) { scores.set(ambi[0].id, 5); scores.set(ambi[1].id, 1); }
console.log(`ambitransitive pair: ${ambi ? ambi.map(s => `${s.word} (${s.vt})`).join(" / ") + " scored 5 / 1" : "none found"}`);

const expected = { scores: Object.fromEntries(scores), multi: multi?.id, owner: ownerData.vetter, runs: {} };
for (const [file, name] of [["existing.xlsx", "Gunter"], ["new.xlsx", "Tester"]]) {
  const result = await step(`write ${file} as ${name}`, () => writeSheet(ExcelJS, buffer, { name, scores, owner }));
  fs.writeFileSync(path.join(outDir, file), Buffer.from(result.buffer));
  console.log(`  ${file}: column ${result.column}, ${result.written} cells written, ${result.ownerChanged} owner cells, `
    + `${result.formulas} formula rows, ${result.report.join(" | ") || "no column added"}`);
  expected.runs[file] = { name, column: result.column, written: result.written, inserted: result.inserted };
}
// A sheet without the owner's column (removed from the copy): the page adds it (and the new
// name) before "|" and fills it from the repository's scores.
{
  const wb = new ExcelJS.Workbook();
  await wb.xlsx.load(buffer);
  const ws = wb.getWorksheet("Senses");
  const at = ws.getRow(1).values.findIndex(v => v === ownerData.vetter);
  ws.spliceColumns(at, 1);
  const tampered = Buffer.from(await wb.xlsx.writeBuffer());
  fs.writeFileSync(path.join(outDir, "no_owner.xlsx"), tampered);
  const result = await step("write no_owner_out.xlsx as Tester", () => writeSheet(ExcelJS, tampered, { name: "Tester", scores, owner }));
  fs.writeFileSync(path.join(outDir, "no_owner_out.xlsx"), Buffer.from(result.buffer));
  console.log(`  no_owner_out.xlsx: column ${result.column}, ${result.written} cells written, ${result.ownerChanged} owner cells, `
    + `${result.report.join(" | ")}`);
  expected.runs["no_owner_out.xlsx"] = { name: "Tester", column: result.column, written: result.written, inserted: result.inserted };
  if (!result.ownerChanged) { console.log("FAIL: the owner's column was not filled"); failures++; }
}
// The Paleos column must be refused as a name.
try {
  await writeSheet(ExcelJS, buffer, { name: "Paleos", scores, owner });
  console.log("FAIL: the owner's column was accepted as a vetter name"); failures++;
} catch (e) { console.log(`owner name refused: ${e.message}`); }
expected.spaced = spaced ? spaced.id : null;
fs.writeFileSync(path.join(outDir, "expected.json"), JSON.stringify(expected));
clearInterval(timer);
console.log(failures ? `FAILED (${failures})` : "node part passed; now run check_roundtrip.py");
process.exit(failures ? 1 : 0);
