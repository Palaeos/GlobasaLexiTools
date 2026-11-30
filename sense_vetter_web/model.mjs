// model.mjs: the senses of a sheet read by sheet.readSheet, ranked as sense_ranking ranks them,
// with every vetter's scores (the owner's column replaced by the repository's scores). No DOM.
import {
  columnIndex, senseColumn, vetterColumns, suggestionLetters, scoreValue, rowKey, ownerScoreFor,
  OWNER, SUGGESTION, SUGGESTED_BY,
} from "./sheet.mjs";
import { sensesFromRows, rank, text } from "./rank.mjs";

// sheet: {header, rows, rowNumbers}; glosses: {word: word-list row}; owner: ownerMap() or null.
// The rows are extended in place (App?/Tier appended) and can be dropped afterwards.
export function buildSenses(sheet, glosses, owner) {
  const { header, rows } = sheet;
  const col = columnIndex(header);
  const senseCol = senseColumn(col);
  if (senseCol === undefined || col.Eng === undefined || col["Prt of Sp"] === undefined) {
    throw new Error("this is not a senses sheet (no Eng, Prt of Sp or Wiktionary Sense column)");
  }
  const vcols = vetterColumns(header);
  if (!header.includes("Decision")) throw new Error("the sheet has no vetter block (Decision … |)");
  // The machine suggestion as App?/Tier (sense_ranking reads those), appended to each row.
  col["App?"] = header.length; col.Tier = header.length + 1;
  const notes = [];
  let ownerFilled = 0;
  const rowScores = rows.map((row, n) => {
    const [app, tier] = suggestionLetters(row[col[SUGGESTION]], row[col[SUGGESTED_BY]]);
    row.push(app, tier);
    const scores = {};
    for (const [i, name] of vcols) {
      try {
        const s = scoreValue(row[i]);
        if (s != null) scores[name] = s;
      } catch (e) { notes.push(`row ${sheet.rowNumbers[n]}: ${name} ${row[i]}`); }
    }
    if (owner) {
      const key = rowKey(row, col, senseCol);
      if (key[0].trim() && key[4].trim()) {
        const want = ownerScoreFor(owner, key);
        if ((scores[OWNER] ?? null) !== want) ownerFilled++;
        if (want == null) delete scores[OWNER]; else scores[OWNER] = want;
      }
    }
    return scores;
  });
  const byId = sensesFromRows(rows, col, glosses, senseCol);
  const { byWord, tags } = rank(byId, glosses);
  for (const s of byId.values()) {
    const first = rows[s.first];
    s.sheet = {};  // per vetter, the first score among the sense's rows
    for (const n of s.rows) for (const [v, score] of Object.entries(rowScores[n])) if (!(v in s.sheet)) s.sheet[v] = score;
    s.examples = ["Example", "Example 2", "Example 3"].map(c => text(first[col[c]])).filter(Boolean);
    s.suggestion = [text(first[col[SUGGESTION]]), text(first[col[SUGGESTED_BY]])];
    s.expert = s.tier === "e" ? s.app : "";
  }
  const vetters = [...new Set(vcols.values())];
  if (owner && !vetters.includes(OWNER)) vetters.unshift(OWNER);
  return {
    col, senses: [...byId.values()], byId, byWord, tags: tags.members, vetters, notes, ownerFilled,
    ownerColumnMissing: ![...vcols.values()].includes(OWNER),
  };
}
