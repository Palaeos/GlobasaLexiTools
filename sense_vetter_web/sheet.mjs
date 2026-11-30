// sheet.mjs: reading and writing the shared senses sheet (GLB_ENG_WiktionarySenses.xlsx) with
// ExcelJS, as vetted_senses.py reads it. No DOM: the page and the node tests both use it.
//
// Sheet layout (Wiktionary sense based translation extender 3.py):
//   Glb … Example 3 | "|" | Suggestion | Suggested by | Mean | Decision | <vetters> <spare> | "|" | Spa | Epo | …
// Every named column after Decision up to the next "|" is a vetter (vetted_senses.vetter_columns);
// Mean and Decision are formulas. Row key = (Glb, Eng, Prt of Sp, VerbType, Wiktionary Sense),
// cells exactly as written ("kabel " keeps its space).

export const DECISION = "Decision", MEAN = "Mean", VETTERS_END = "|";
export const SUGGESTION = "Suggestion", SUGGESTED_BY = "Suggested by";
export const OWNER = "Paleos";
export const ACCEPT_MEAN = 4, REJECT_MEAN = 2;
const NOT_A_VETTER = ["note", "comment"];
const SUGGESTER_TIER = { script: "a", llm: "l", expert: "e", "cross-check": "" };
const SHEET_NAME = "Senses";
// The generator's validation on the vetter block (vetted_senses / extender 3).
export const SCORE_VALIDATION = {
  type: "whole", operator: "between", formulae: [1, 5], allowBlank: true, showErrorMessage: true,
  errorStyle: "stop", errorTitle: "Score 1-5",
  error: "5 = applies, 4 = probably, 3 = unsure, 2 = probably not, 1 = does not apply",
};
const VETTER_FILL = { type: "pattern", pattern: "solid", fgColor: { argb: "FFFFF2CC" } };
const VETTER_WIDTH = 2 * 4.96;  // the generator's 2 cm

// A cell value as openpyxl would hand it to vetted_senses: string, number or null (formulas: null).
export function cellValue(v) {
  if (v == null || v === "") return v === "" ? "" : null;
  if (typeof v === "string" || typeof v === "number") return v;
  if (typeof v === "boolean") return v ? "True" : "False";
  if (v instanceof Date) return v.toISOString();
  if (v.richText) return v.richText.map(r => r.text).join("");
  if (v.formula !== undefined || v.sharedFormula !== undefined) return null;
  if (v.text !== undefined) return typeof v.text === "string" ? v.text : cellValue(v.text);
  if (v.error !== undefined) return String(v.error);
  return String(v);
}

// Python str() of a cell value ("" for blank).
export function pyStr(v) {
  if (v == null || v === "") return "";
  if (typeof v === "number") return Number.isInteger(v) ? String(v) : String(v);
  return String(v);
}

// vetted_senses.score_value: 1-5 or null; throws on anything else.
export function scoreValue(v) {
  if (v == null || String(v).trim() === "") return null;
  const n = Number(String(v).trim().replace(",", "."));
  if (!Number.isFinite(n) || n !== Math.trunc(n) || n < 1 || n > 5) throw new Error(`not a score: ${v}`);
  return n;
}

// vetted_senses.suggestion_letters: [App?, Tier] from Suggestion / Suggested by.
export function suggestionLetters(number, who) {
  let value;
  try { value = scoreValue(number); } catch (e) { return ["", ""]; }
  if (value == null || value === 3) return ["", ""];
  const w = String(who ?? "").trim();
  const tier = Object.prototype.hasOwnProperty.call(SUGGESTER_TIER, w.toLowerCase()) ? SUGGESTER_TIER[w.toLowerCase()] : w;
  return [value >= 4 ? "s" : "n", tier];
}

// {index: name} of the vetter columns (vetted_senses.vetter_columns); header cells stripped.
export function vetterColumns(header) {
  const out = new Map();
  const d = header.indexOf(DECISION);
  if (d < 0) return out;
  const end = blockEnd(header, d);
  for (let i = d + 1; i < end; i++) {
    const h = header[i].trim();
    if (h && !NOT_A_VETTER.some(w => h.toLowerCase().includes(w))) out.set(i, h);
  }
  return out;
}

function blockEnd(header, d) {
  for (let i = d + 1; i < header.length; i++) if (header[i].trim() === VETTERS_END) return i;
  return header.length;
}

export const keyString = k => JSON.stringify(k);

export function colLetter(n) {  // 1-based
  let s = "";
  for (; n > 0; n = Math.floor((n - 1) / 26)) s = String.fromCharCode(65 + ((n - 1) % 26)) + s;
  return s;
}

function sensesSheet(wb) {
  return wb.getWorksheet(SHEET_NAME) || wb.worksheets[0];
}

function readHeader(ws) {
  const values = ws.getRow(1).values;  // 1-based, sparse
  const header = [];
  for (let i = 1; i < values.length; i++) header.push(pyStr(cellValue(values[i])).trim());
  return header;
}

// Loads the workbook and keeps only plain values: {header, rows: [[value…]], rowNumbers}.
// The workbook itself is dropped (it is re-read from the file when saving), which keeps the
// page's memory down while vetting.
export async function readSheet(ExcelJS, buffer) {
  const wb = new ExcelJS.Workbook();
  await wb.xlsx.load(buffer);
  const ws = sensesSheet(wb);
  if (!ws) throw new Error("the file has no worksheet");
  const header = readHeader(ws);
  const rows = [], rowNumbers = [];
  ws.eachRow({ includeEmpty: false }, (row, n) => {
    if (n === 1) return;
    const values = row.values;
    const out = new Array(header.length);
    for (let i = 0; i < header.length; i++) out[i] = cellValue(values[i + 1]);
    rows.push(out);
    rowNumbers.push(n);
  });
  return { header, rows, rowNumbers, sheetName: ws.name, sheets: wb.worksheets.map(w => w.name) };
}

export function columnIndex(header) {
  const col = {};
  header.forEach((h, i) => { if (!(h in col)) col[h] = i; });
  // A later duplicate name (the second "|") does not hide the first; translation columns are unique.
  return col;
}

export function senseColumn(col) {
  return col["Wiktionary Sense (in Translations)"] ?? col["Wiktionary Sense"];
}

// The exact key of a row, as push_owner_scores builds it.
export function rowKey(row, col, senseCol) {
  const get = i => (i === undefined || i >= row.length) ? "" : pyStr(row[i]);
  return [get(0), get(col.Eng), get(col["Prt of Sp"]), get(col.VerbType), get(senseCol)];
}

// Owner scores (owner_scores.json) -> Map(keyString -> score|null).
export function ownerMap(ownerData) {
  const map = new Map();
  for (const r of ownerData.rows) map.set(keyString(r.slice(0, 5)), r[5]);
  return map;
}

// push_owner_scores' matching: the exact key, then the key with VerbType empty; else blank.
export function ownerScoreFor(map, key) {
  const k = keyString(key);
  if (map.has(k)) return map.get(k);
  const k4 = keyString([key[0], key[1], key[2], "", key[4]]);
  return map.has(k4) ? map.get(k4) : null;
}

export function senseIdOf(glb, sense, vt = "") {
  const v = String(vt ?? "").trim();
  return `${String(glb).trim().toLowerCase()}\u0000${String(sense).trim()}` + (v ? `\u0000${v}` : "");
}

function meanOf(values) {
  const given = values.filter(v => typeof v === "number");
  if (!given.length) return null;
  return Math.round(given.reduce((a, b) => a + b, 0) / given.length * 100) / 100;
}

function decisionOf(mean) {
  if (mean == null) return "";
  return mean >= ACCEPT_MEAN ? "accepted" : mean <= REJECT_MEAN ? "rejected" : "undecided";
}

// A column for `name` in the vetter block: its own, else the first blank (spare) header, else a
// new column inserted before the closing "|" (fallback: the sheet has no spare column left).
function ensureColumn(ws, name, report) {
  const header = readHeader(ws);
  const d = header.indexOf(DECISION);
  if (d < 0) throw new Error("the sheet has no Decision column (regenerate it with the sense generator)");
  const end = blockEnd(header, d);
  for (let i = d + 1; i < end; i++) if (header[i] === name) return i + 1;
  for (let i = d + 1; i < end; i++) {
    if (!header[i]) {
      setHeader(ws, i + 1, name, d);
      report.push(`${name}: took the free column ${colLetter(i + 1)}`);
      return i + 1;
    }
  }
  ws.spliceColumns(end + 1, 0, []);
  report.inserted.push(end + 1);
  setHeader(ws, end + 1, name, d);
  ws.getColumn(end + 1).width = VETTER_WIDTH;
  report.push(`${name}: column ${colLetter(end + 1)} inserted before "|" (fallback: the sheet has no free vetter column)`);
  return end + 1;
}

function setHeader(ws, c, name, d) {
  const cell = ws.getRow(1).getCell(c);
  const model = ws.getRow(1).getCell(d + 2);  // first vetter header, for its look
  cell.value = name;
  cell.font = { ...(model.font || {}), bold: true };
  cell.fill = VETTER_FILL;
}

// An address or range moved right past the inserted columns (1-based, in insertion order).
function shiftAddress(addr, inserted) {
  return addr.replace(/([A-Z]+)(\d+)/g, (_, letters, row) => {
    let c = 0;
    for (const ch of letters) c = c * 26 + ch.charCodeAt(0) - 64;
    for (const at of inserted) if (c >= at) c++;
    return colLetter(c) + row;
  });
}

function isFormula(v) {
  return v && typeof v === "object" && (v.formula !== undefined || v.sharedFormula !== undefined);
}

function sameValidation(dv) {
  return dv && dv.type === "whole" && String(dv.formulae?.[0]) === "1" && String(dv.formulae?.[1]) === "5";
}

// Writes the vetter's scores and the owner's column into the workbook and returns the new file.
//   name      the vetter's column (existing, a spare, or inserted)
//   scores    Map(sense id -> score | null) set on the page (null clears the vetter's cell)
//   owner     Map from ownerMap(), or null to leave the owner's column as it is
export async function writeSheet(ExcelJS, buffer, { name, scores, owner, ownerName = OWNER }) {
  const wb = new ExcelJS.Workbook();
  await wb.xlsx.load(buffer);
  const ws = sensesSheet(wb);
  const report = [];
  report.inserted = [];
  if (name === ownerName) throw new Error(`${ownerName} is the owner's column, filled from the repository`);
  if (owner) ensureColumn(ws, ownerName, report);
  ensureColumn(ws, name, report);
  const header = readHeader(ws);  // after any insertion
  const col = columnIndex(header);
  const sCol = senseColumn(col);
  const d = header.indexOf(DECISION), end = blockEnd(header, d);
  const mine = header.indexOf(name) + 1, ownerCol = owner ? header.indexOf(ownerName) + 1 : 0;
  const meanCol = col[MEAN] + 1, decisionCol = col[DECISION] + 1;
  const first = colLetter(d + 2), last = colLetter(end), meanL = colLetter(meanCol);
  let written = 0, ownerChanged = 0, formulas = 0, lastRow = 1;
  ws.eachRow({ includeEmpty: false }, (row, n) => {
    lastRow = Math.max(lastRow, n);
    if (n === 1) return;
    const values = row.values;
    const key = rowKey(header.map((_, i) => cellValue(values[i + 1])), col, sCol);
    const hasSense = key[0].trim() && key[4].trim();
    if (hasSense) {
      const id = senseIdOf(key[0], key[4], key[3]);
      if (scores.has(id)) {
        const cell = row.getCell(mine), want = scores.get(id);
        if ((cell.value ?? null) !== want) { cell.value = want; written++; }
      }
      if (owner) {
        const cell = row.getCell(ownerCol), want = ownerScoreFor(owner, key);
        if ((cell.value === "" ? null : cell.value ?? null) !== want) { cell.value = want; ownerChanged++; }
      }
    }
    // Mean and Decision over the whole vetter block, with the values cached for readers that do
    // not calculate (Python, previews).
    if (meanCol > 0 && (hasSense || isFormula(row.getCell(meanCol).value))) {
      const block = [];
      for (let c = d + 2; c <= end; c++) block.push(row.getCell(c).value);
      const mean = meanOf(block);
      row.getCell(meanCol).value = {
        formula: `IFERROR(ROUND(AVERAGE(${first}${n}:${last}${n}),2),"")`, result: mean ?? "" };
      row.getCell(decisionCol).value = {
        formula: `IF(${meanL}${n}="","",IF(${meanL}${n}>=${ACCEPT_MEAN},"accepted",IF(${meanL}${n}<=${REJECT_MEAN},"rejected","undecided")))`,
        result: decisionOf(mean) };
      formulas++;
    }
  });
  // One validation range over the vetter block (ExcelJS keeps one entry per cell and merges them
  // badly on save); other validations stay where they are.
  const kept = {};
  for (const [addr, dv] of Object.entries(ws.dataValidations.model)) {
    if (dv && !sameValidation(dv)) kept[shiftAddress(addr, report.inserted)] = dv;
  }
  kept[`${first}2:${last}${Math.max(lastRow, 2)}`] = SCORE_VALIDATION;
  ws.dataValidations.model = kept;
  ws.autoFilter = `A1:${colLetter(header.length)}${lastRow}`;
  wb.calcProperties = { ...(wb.calcProperties || {}), fullCalcOnLoad: true };
  const out = await wb.xlsx.writeBuffer();
  return { buffer: out, report: [...report], inserted: report.inserted, written, ownerChanged, formulas, column: colLetter(mine) };
}
