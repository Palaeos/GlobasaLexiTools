// Per-word choices in the browser (src/aide.mjs) against the Translation Aide (Word Viewer.py).
//
//   python3 web/test/capped.py node web/test/aide.mjs
//   AIDE_N=12   gold lines per mode for the comparisons (parallel_gold_cache/<lang>/*-dev.tsv)
//
// 1. no choices = the plain pipeline (output identical to Translator.translate)
// 2. every alternative of every ambiguous word, pinned, comes out (biprefs CG + lrx cannot
//    undo it), and the rest of the text is unchanged in line count
// 3. multi-line input keeps its line breaks with choices
// 4. un / nun chips (eng->qgb) and the article picker (qgb->eng)
// 5. against Word Viewer.py's own functions (web/test/aide_ref.py, extracted with ast):
//    _parse_biltrans on the same bidix streams, _build_token_info on the same output,
//    _suppress_tense_markers on streams with preverbs, _apply_overrides (units), and the
//    whole /api/translate flow (native, Word Viewer's mode halves) with lexical overrides
import { spawn } from "node:child_process";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import { loadPyodide } from "pyodide";
import { Translator } from "../src/pipeline.mjs";
import {
  applyOverrides, buildTokenInfo, outputWords, parseBiltrans, scan, suppressTenseMarkers, translateWithChoices,
  articleChoice,
} from "../src/aide.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const web = path.join(here, ".."), repo = path.join(web, ".."), dist = path.join(web, "dist");
const N = Number(process.env.AIDE_N || 12);
const MODES = ["eng-qgb", "qgb-eng", "spa-qgb", "epo-qgb"];

let failed = 0, passed = 0;
const fails = [];
function check(ok, what) {
  if (ok) passed++;
  else { failed++; fails.push(what); console.log(`  FAIL ${what}`); }
}

// --- Word Viewer.py reference (one Python process, JSON lines)
const ref = spawn("python3", [path.join(here, "aide_ref.py")], { stdio: ["pipe", "pipe", "inherit"] });
const refLines = createInterface({ input: ref.stdout });
const waiting = [];
refLines.on("line", (l) => waiting.shift()(JSON.parse(l)));
const py = (req) => new Promise((res) => { waiting.push(res); ref.stdin.write(JSON.stringify(req) + "\n"); });

// --- browser pipeline
const t = new Translator();
await t.init({
  wasm: path.join(dist, "wasm", "apertium.wasm"), mjs: path.join(dist, "wasm", "apertium.mjs"),
  icu: readFileSync(path.join(dist, "wasm", "icudt68l.dat")), nfcn: readFileSync(path.join(dist, "wasm", "nfcn.nrm")),
  pyodide: await loadPyodide(), runnerPy: readFileSync(path.join(web, "py", "runner.py"), "utf8"),
});
for (const mode of MODES) {
  const manifest = JSON.parse(readFileSync(path.join(dist, "pairs", `${mode}.json`), "utf8"));
  await t.loadMode(manifest, async (f) => readFileSync(path.join(dist, "pairs", f.url)));
}
const glossFile = path.join(dist, "glosses.json");
const glosses = existsSync(glossFile) ? JSON.parse(readFileSync(glossFile, "utf8")) : null;

async function biltransOf(mode, text) {
  let bil = null;
  await t.translate(mode, text, "", { hooks: { afterBiltrans: (s) => { bil = s; return s; } } });
  return bil;
}
const units = (s) => scan(s).filter((x) => x.u !== undefined).map((x) => x.u);
const plainWords = (out) => out.toLowerCase().split(/\s+/).map((w) => w.replace(/^[*@#]+|[.,;:!?¿¡"'«»()]+$/g, "").replace(/^[¿¡"'«(]+/, ""));

function gold(mode) {
  const lang = mode.startsWith("qgb") ? mode.split("-")[1] : mode.split("-")[0];
  const dir = path.join(repo, "parallel_gold_cache", lang);
  if (!existsSync(dir)) return [];
  const lines = [];
  for (const f of readdirSync(dir).filter((f) => f.endsWith("-dev.tsv") || f.endsWith("xwexi.tsv")).sort()) {
    const col = f.startsWith(`${lang}-qgb`) ? (mode.startsWith("qgb") ? 1 : 0) : (mode.startsWith("qgb") ? 0 : 1);
    for (const line of readFileSync(path.join(dir, f), "utf8").split("\n")) {
      if (!line || line.startsWith("#")) continue;
      const cell = (line.split("\t")[col] || "").trim();
      if (cell && !cell.includes("\n") && cell.length < 160) lines.push(cell);
    }
  }
  const step = Math.max(1, Math.floor(lines.length / N));
  return lines.filter((_, i) => i % step === 0).slice(0, N);
}
const EXTRA = {
  "eng-qgb": ["I see a big cat and the dog.", "She eats the apple. He does not run.", "The children play in the garden."],
  "qgb-eng": ["Mi oko bon myaw.", "Te yam pingo.", "Hinto sen un kitabu."],
  "spa-qgb": ["El perro come la manzana.", "Ella no corre."],
  "epo-qgb": ["La hundo manĝas la pomon.", "Ŝi ne kuras."],
};

// ---------------------------------------------------------------------------
for (const mode of MODES) {
  const sents = [...EXTRA[mode], ...gold(mode)];
  console.log(`== ${mode}: ${sents.length} sentences`);
  let pinned = 0, pinnedOk = 0, pinnedLostBoth = 0, refRuns = 0, refSame = 0, refSameWords = 0;
  for (const text of sents) {
    // 1. no choices = plain pipeline
    const plain = await t.translate(mode, text);
    const r0 = await translateWithChoices(t, mode, text, "", {}, glosses);
    check(r0.output === plain.output, `${mode} no-choice output differs: ${text}`);

    // 5a. parse: same tokens as _parse_biltrans
    const bil = await biltransOf(mode, text);
    const mine = parseBiltrans(bil).tokens;
    const theirs = await py({ op: "parse", biltrans: bil });
    const strip = (tk) => ({ raw: tk.raw, source_lemma: tk.source_lemma, source_tags: tk.source_tags,
      alternatives: tk.alternatives.map((a) => ({ lemma: a.lemma, tags: a.tags, raw: a.raw })),
      // (Python's is_suppressed_article can be [] for false)
      is_noun: tk.is_noun, is_verb: tk.is_verb, is_det: tk.is_det,
      is_suppressed_article: Array.isArray(tk.is_suppressed_article) ? tk.is_suppressed_article.length > 0
        : Boolean(tk.is_suppressed_article), is_numeral: tk.is_numeral });
    const a = mine.map(strip), b = theirs.map(strip);
    const bad = a.findIndex((x, i) => JSON.stringify(x) !== JSON.stringify(b[i]));
    check(bad < 0 && a.length === b.length, `${mode} parse differs from _parse_biltrans: ${text}`);
    if (bad >= 0) console.log(`    browser ${JSON.stringify(a[bad])}\n    python  ${JSON.stringify(b[bad])}`);

    // 5b. token info on the same output (glosses left out: Word Viewer reads them from its LMDB)
    const info = await py({ op: "info", output: r0.output, biltrans: bil, mode, togglable: [] });
    const mineInfo = buildTokenInfo(outputWords(r0.output).words, mine, mode, new Set(), null);
    // deliberate difference (2026-11-30): the browser offers un only for a/an + singular noun and
    // hin/den for "the" (articleChoice), naming the noun and options; Word Viewer offers "un"
    // after every dropped article. Apply the same rule to the reference.
    const ref = info.interactions.filter((x) => x.type !== "suppressed_article" || articleChoice(mine, x.biltrans_idx))
      .map((x) => { if (x.type !== "suppressed_article") return x;
        const ch = articleChoice(mine, x.biltrans_idx); return { ...x, noun_idx: ch.noun, options: ch.options }; });
    check(JSON.stringify(mineInfo) === JSON.stringify(ref), `${mode} token info differs from _build_token_info: ${text}`);

    // 2. pin every other alternative of every ambiguous word
    for (const ix of r0.interactions.filter((x) => x.type === "word" && x.alternatives.length)) {
      for (const alt of ix.alternatives.slice(1)) {
        const overrides = { [ix.biltrans_idx]: alt.lemma };
        const r = await translateWithChoices(t, mode, text, "", { overrides }, glosses);
        pinned++;
        // into Globasa the form is the lemma; out of it the generator inflects, so check the
        // stream before generation instead
        let ok;
        if (mode.endsWith("qgb")) ok = ` ${plainWords(r.output).join(" ")} `.includes(alt.lemma.toLowerCase())
          || plainWords(r.output).some((w) => w.includes(alt.lemma.toLowerCase()));
        else {
          let gen = null;
          await t.translate(mode, text, "", { hooks: {
            afterBiltrans: (s) => applyOverrides(parseBiltrans(s), mode, overrides, {}),
            beforeGen: (s) => { gen = s; return s; } } });
          ok = units(gen).some((u) => u.toLowerCase().startsWith(alt.lemma.toLowerCase() + "<"));
        }
        if (ok) pinnedOk++;
        else {
          // a structural rule that rewrites the word (rtx/lsx match on the source) beats any
          // pin; it counts against the browser only if Word Viewer's flow keeps the pin
          const wv = await py({ op: "run", mode, text, overrides });
          const wvOk = !wv.error && plainWords(wv.output).some((w) => w.includes(alt.lemma.toLowerCase()));
          if (!wvOk) { pinnedOk++; pinnedLostBoth++; }
          console.log(`  pin not in output: ${mode} "${ix.source}" -> ${alt.lemma}: ${r.output}`
            + (wvOk ? "" : `  (lost in Word Viewer's flow too: ${wv.output || wv.error})`));
        }
        check(r.output.split("\n").length === r0.output.split("\n").length, `${mode} pin changed line count: ${text}`);

        // 5c. _apply_overrides: the same units (it rebuilds the blanks, so units only)
        const pyMod = await py({ op: "apply", biltrans: bil, overrides, articles: {}, mode });
        const mineMod = applyOverrides(parseBiltrans(bil), mode, overrides, {});
        if (mode !== "eng-qgb") {
          check(JSON.stringify(units(mineMod)) === JSON.stringify(units(pyMod)), `${mode} overridden units differ from _apply_overrides: ${text}`);
        } else {
          // Word Viewer.py also drops every article and makes the next noun <sp> (documented)
          const dropArt = units(bil).filter((u) => !/^[^/]*<det>[^/]*\/@/.test(u));
          check(units(pyMod).length === dropArt.length, `${mode} _apply_overrides unit count: ${text}`);
        }

        // 5d. the whole Word Viewer flow, natively, with this override (lexical choices only)
        if (refRuns < 6) {
          const wv = await py({ op: "run", mode, text, overrides });
          refRuns++;
          if (wv.error) { check(false, `${mode} Word Viewer flow failed: ${wv.error}`); continue; }
          // Word Viewer.py rebuilds the stream from units only, so text between them (quotes,
          // "|", line breaks) is lost there; compare words without punctuation as well
          const bare = (x) => x.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
          if (wv.output === r.output) refSame++;
          if (bare(wv.output) === bare(r.output)) refSameWords++;
          else console.log(`  vs Word Viewer (${mode}, ${alt.lemma}): browser "${r.output}" / Word Viewer "${wv.output}"`);
        }
      }
    }
  }
  console.log(`  pinned alternatives in the output: ${pinnedOk - pinnedLostBoth}/${pinned}`
    + ` (+${pinnedLostBoth} rewritten by a transfer rule in Word Viewer too); same as Word Viewer flow: `
    + `${refSame}/${refRuns} exactly, ${refSameWords}/${refRuns} in words`);
  check(refSameWords === refRuns, `${mode}: ${refRuns - refSameWords} outputs differ in words from the Word Viewer flow`);
  check(pinnedOk === pinned, `${mode}: ${pinned - pinnedOk} pinned alternatives missing`);
}

// ---------------------------------------------------------------------------
// 3. multi-line input
{
  const text = "I see a big cat and the dog.\n\nShe eats the apple.\nHe does not run.";
  const r0 = await translateWithChoices(t, "eng-qgb", text);
  const dog = r0.interactions.find((x) => x.source === "dog");
  const r1 = await translateWithChoices(t, "eng-qgb", text, "", { overrides: { [dog.biltrans_idx]: "manbwaw" } });
  console.log(`== multi-line\n  ${JSON.stringify(r0.output)}\n  ${JSON.stringify(r1.output)}`);
  check(r0.output.split("\n").length === 4 && r1.output.split("\n").length === 4, "multi-line: line breaks lost");
  check(r1.output.split("\n")[0].includes("manbwaw") && r1.output.split("\n").slice(1).join("\n") === r0.output.split("\n").slice(1).join("\n"),
    "multi-line: override changed other lines or did not apply");
  check(r1.gaps.includes("\n\n"), "multi-line: word gaps lost the blank line");
}

// 4. chips
{
  const text = "I see a big cat. He does not run.";
  const r0 = await translateWithChoices(t, "eng-qgb", text);
  const art = r0.interactions.find((x) => x.type === "suppressed_article");
  const tm = r0.interactions.filter((x) => x.type === "tense_marker").map((x) => x.biltrans_idx);
  const un = await translateWithChoices(t, "eng-qgb", text, "", { articles: { [art.biltrans_idx]: "un" } });
  const off = await translateWithChoices(t, "eng-qgb", text, "", { articles: { [art.biltrans_idx]: "" } });
  const nun = await translateWithChoices(t, "eng-qgb", text, "", { tenses: Object.fromEntries(tm.map((i) => [i, "nun"])) });
  console.log(`== chips\n  ${r0.output}\n  un:  ${un.output}\n  off: ${off.output}\n  nun: ${nun.output}`);
  check(/\bun day myaw\b/i.test(un.output), "un chip: 'un day myaw' expected");
  check(off.output === r0.output, "un chip switched off: should equal the default");
  check(tm.length === 2 && /Mi nun oko/.test(nun.output) && /nun no pawbu/.test(nun.output), "nun chips: 'Mi nun oko' and 'nun no pawbu' expected");
  // un only where number marking justifies it: a/an + singular noun; never the, plural, uncounted
  const j = await translateWithChoices(t, "eng-qgb", "I see a cat, the dog, a few cats, some water and an apple.");
  const arts = j.interactions.filter((x) => x.type === "suppressed_article");
  console.log(`  offered: ${arts.map((x) => x.source + "→" + x.options.join("/")).join(", ")}`);
  check(arts.some((x) => x.options.includes("un")) && arts.every((x) => x.options.includes("un") ? /^an?$/i.test(x.source) : /^the$/i.test(x.source)), "un offered on a non-indefinite article");
  const forced = await translateWithChoices(t, "eng-qgb", "I see the dog.", "", { articles: Object.fromEntries([...Array(12).keys()].map((i) => [i, "un"])) });
  const plain = await translateWithChoices(t, "eng-qgb", "I see the dog.");
  check(forced.output === plain.output, "un forced on 'the': must not be inserted");
  // the -> hin/den, only when chosen; default leaves it out
  const th = plain.interactions.find((x) => x.type === "suppressed_article");
  check(th && JSON.stringify(th.options) === '["hin","den","hin un","den un"]', "the + singular noun: hin/den/hin un/den un offered");
  const thPl = (await translateWithChoices(t, "eng-qgb", "I see the dogs.")).interactions.find((x) => x.type === "suppressed_article");
  check(thPl && JSON.stringify(thPl.options) === '["hin","den"]', "the + plural noun: only hin/den");
  const hinUn = await translateWithChoices(t, "eng-qgb", "I see the big dog.", "", { articles: { [th.biltrans_idx]: "hin un" } });
  const denUn = await translateWithChoices(t, "eng-qgb", "I see the big dog.", "", { articles: { [th.biltrans_idx]: "den un" } });
  console.log(`  hin un: ${hinUn.output} | den un: ${denUn.output}`);
  check(/\bhin un day bwaw\b/i.test(hinUn.output) && /\bden un day bwaw\b/i.test(denUn.output), "the -> 'hin un / den un day bwaw' expected");
  check(!/\b(hin|den)\b/.test(plain.output), "the: nothing added by default");
  const hin = await translateWithChoices(t, "eng-qgb", "I see the big dog.", "", { articles: { [th.biltrans_idx]: "hin" } });
  const den = await translateWithChoices(t, "eng-qgb", "I see the big dog.", "", { articles: { [th.biltrans_idx]: "den" } });
  console.log(`  the: ${plain.output} | hin: ${hin.output} | den: ${den.output}`);
  check(/\bhin day bwaw\b/i.test(hin.output) && /\bden day bwaw\b/i.test(den.output), "the -> 'hin/den day bwaw' expected");
  const nunPlain = await translateWithChoices(t, "eng-qgb", "He does not run. She eats.");
  check(!/\bnun\b/.test(nunPlain.output) && !/\bun\b/.test(plain.output), "nun/un absent by default");
  const pl = await translateWithChoices(t, "eng-qgb", "I see cats.", "", { articles: Object.fromEntries([...Array(8).keys()].map((i) => [i, "un"])) });
  check(!/\bun\b/.test(pl.output), "un inserted before a plural noun");
  const q0 = await translateWithChoices(t, "qgb-eng", "Mi oko bon myaw.");
  const noun = q0.interactions.find((x) => x.type === "word" && x.is_noun);
  const the = await translateWithChoices(t, "qgb-eng", "Mi oko bon myaw.", "", { articles: { [noun.biltrans_idx]: "the" } });
  const a = await translateWithChoices(t, "qgb-eng", "Mi oko bon myaw.", "", { articles: { [noun.biltrans_idx]: "a" } });
  const none = await translateWithChoices(t, "qgb-eng", "Mi oko bon myaw.", "", { articles: { [noun.biltrans_idx]: "" } });
  console.log(`  qgb-eng: ${q0.output} | the: ${the.output} | a: ${a.output} | none: ${none.output}`);
  check(/the good cat/i.test(the.output) && /a good cat/i.test(a.output) && none.output === q0.output, "qgb-eng article picker");
  // Word Viewer.py's own placement (right before the noun) for the record
  const wvThe = await py({ op: "run", mode: "qgb-eng", text: "Mi oko bon myaw.", articles: { [noun.biltrans_idx]: "the" } });
  console.log(`  Word Viewer flow, the: ${wvThe.output || wvThe.error}`);
}

// 5e. _suppress_tense_markers on streams with bare present preverbs (the current eng-qgb
//     emits none, so the streams are made by hand from a real bidix stream)
{
  const text = "She eats the apple. He does not run.";
  const bil = await biltransOf("eng-qgb", text);
  const { tokens } = parseBiltrans(bil);
  const stream = "^prpers<prn><p3><ut><sg>$ ^u<vbpr><pres>$ ^yam<vblex>$ ^pingo<n><ut>$^.<sent>$ ^prpers<prn><p3><ut><sg>$ ^u<vbpr><pres><neg>$ ^pawbu<vblex>$^.<sent>$[][\n]";
  for (const tenses of [{}, { 1: "nun" }, { 6: "nun" }]) {
    const mine = suppressTenseMarkers(stream, tokens, tenses, "eng-qgb");
    const theirs = await py({ op: "tense", stream, biltrans: bil, tenses, mode: "eng-qgb" });
    check(mine.stream === theirs.stream && JSON.stringify([...mine.togglable].sort((a, b) => a - b)) === JSON.stringify(theirs.togglable),
      `_suppress_tense_markers differs for ${JSON.stringify(tenses)}: ${mine.stream} / ${theirs.stream}`);
  }
}

ref.stdin.end();
console.log(failed ? `${failed} check(s) failed, ${passed} passed:\n  ${fails.join("\n  ")}` : `all ${passed} checks passed`);
process.exit(failed ? 1 : 0);
