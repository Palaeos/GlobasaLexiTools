// Per-word choices for the browser translator, ported from the local Translation Aide
// ("Word Viewer.py": _parse_biltrans, _apply_overrides, _finite_verbs,
// _suppress_tense_markers, _build_token_info; UI in translation_aide.html).
//
// The browser runs the wblank-mode pipeline, so the streams carry superblanks ([...],
// [[...]] word-bound blanks, newlines). Units (^...$) are edited IN PLACE: the stream is
// scanned into blank and unit segments, units are replaced or inserted, and the blanks
// between them are kept, so line breaks survive. (Word Viewer.py rebuilds the stream from
// bare units joined by spaces.)
//
// Choices (all keyed by the unit's index in the bidix output, as in Word Viewer.py):
//   overrides {idx: lemma}        keep only that translation (biprefs CG and lrx cannot undo it)
//   articles  {idx: "un"|"hin"|"den"|"hin un"|"den un"|"a"|"the"|""}
//       eng->qgb: "un" on a/an, "hin"/"den" on the -> put before its noun phrase (never by default)
//       qgb->eng: "the"/"a" inserted before a Globasa noun
//   tenses    {idx: "nun"}        eng->qgb: "nun" before that present-tense verb
// With no choices the hooks leave the stream as it is, except that a bare present-tense
// preverb is dropped as in Word Viewer.py (the current pairs emit none).
//
// Differences from Word Viewer.py, all because its chips do nothing on the current eng-qgb
// pair (its rtx drops every article and emits no bare present preverb), decided 2026-11-30:
//   - "un" is offered only after a/an before a singular noun (number marking; not plural
//     or uncounted nouns), "hin"/"den" after "the" (2026-11-30); a chosen one is put into
//     the generator's input (^un<num>$, ^hin<det>$, ^den<det>$) before the noun and the
//     adjectives in front of it, instead of keeping the noun <sg> so transfer would add it;
//     an article left alone (or switched off) is not touched at all (Word Viewer.py drops
//     every article from the stream and makes the next noun <sp>).
//   - "nun" is offered on every finite present verb (not be/have, as in Word Viewer.py) and
//     inserted (^u<vbpr><pres>$) before its verb; a preverb the pair emits itself is still
//     dropped unless switched on, exactly as in Word Viewer.py.
//   - qgb->eng: a noun with both an override and an article gets both (Word Viewer.py
//     skipped the article), and the article goes before the noun's adjectives/numerals.
// A word the inserted "un"/"nun" cannot be placed by (transfer merged or renamed it) gets a
// labelled fallback note.

const UNIT_RE = /^([^<>/]+)((?:<[^>]+>)*)/;
const VERB_POS_TAGS = ["<vblex>", "<vbser>", "<vbmod>", "<vbdo>", "<vbhaver>", "<vaux>", "<cop>"];
const FINITE_TAGS = ["<pres>", "<past>", "<fut>", "<cni>", "<imp>"];
// Preverbs whose leading word is nothing but present-tense marking (Word Viewer.py
// _BARE_PRES_VBPR): value = what to put instead (null = drop the unit).
const BARE_PRES_VBPR = {
  "<vbpr><pres>": null,                // nun     -> (nothing)
  "<vbpr><pres><neg>": "^no<adv>$",    // nun no  -> no
  "<vbpr><pres><aff>": "^si<adv>$",    // nun si  -> si
};
const ASPECT_AUX_LEMMAS = new Set(["be", "have"]);
// finite verbs that carry their own preverb (u<vbpr><fut> for will/shall): no nun chip
const OWN_PREVERB_LEMMAS = new Set(["will", "shall"]);
const VBPR_RE = /\^u(<vbpr>(?:<[^>]+>)*)\$( ?)/g;
const UN_UNIT = "un<num>";                 // generates "un" (Globasa has no un<det>)
// what a dropped English article may be kept as, and the generator unit for each
// (in reading order: a demonstrative comes before un)
const ARTICLE_KEEP_UNITS = { un: [UN_UNIT], hin: ["hin<det>"], den: ["den<det>"],
  "hin un": ["hin<det>", UN_UNIT], "den un": ["den<det>", UN_UNIT] };
const NUN_UNIT = "u<vbpr><pres>";          // generates "nun"
const ARTICLE_UNITS = { the: "the<det><def><sp>/the<det><def><sp>", a: "a<det><ind><sg>/a<det><ind><sg>" };

// Directions with the article / tense chips (Word Viewer.py compares the mode name).
export const ENG_QGB = (mode) => mode === "eng-qgb";
export const QGB_ENG = (mode) => mode === "qgb-eng";
const has = (o, k) => Object.prototype.hasOwnProperty.call(o || {}, String(k));

// ---------------------------------------------------------------------------
// Stream scanning

// Stream -> segments: {u: "inner text of ^...$"}, {b: "blank text"} or {w: "[[...]]"} (a
// word-bound blank, belonging to the unit after it). Backslash escapes are kept as they are.
export function scan(stream) {
  const segs = [];
  let blank = "";
  const flush = () => { if (blank) { segs.push({ b: blank }); blank = ""; } };
  for (let i = 0; i < stream.length;) {
    const c = stream[i];
    if (c === "\\") { blank += stream.slice(i, i + 2); i += 2; continue; }
    if (c === "[") {
      // a superblank (or [[word-bound blank]]): up to its unescaped closing bracket
      const wb = stream[i + 1] === "[";
      let j = i + (wb ? 2 : 1), depth = wb ? 2 : 1;
      while (j < stream.length && depth) {
        if (stream[j] === "\\") { j += 2; continue; }
        if (stream[j] === "[") depth++;
        else if (stream[j] === "]") depth--;
        j++;
      }
      if (wb) { flush(); segs.push({ w: stream.slice(i, j) }); }
      else blank += stream.slice(i, j);
      i = j;
      continue;
    }
    if (c === "^") {
      let j = i + 1;
      while (j < stream.length && stream[j] !== "$") j += stream[j] === "\\" ? 2 : 1;
      flush();
      segs.push({ u: stream.slice(i + 1, j) });
      i = j + 1;
      continue;
    }
    blank += c;
    i++;
  }
  flush();
  return segs;
}

export function join(segs) {
  return segs.map((s) => (s.u !== undefined ? `^${s.u}$` : s.b !== undefined ? s.b : s.w)).join("");
}

// split on "/" that is not escaped
function splitReadings(u) {
  const out = [];
  let cur = "";
  for (let i = 0; i < u.length; i++) {
    if (u[i] === "\\") { cur += u.slice(i, i + 2); i++; continue; }
    if (u[i] === "/") { out.push(cur); cur = ""; continue; }
    cur += u[i];
  }
  out.push(cur);
  return out;
}

// Insert unit text before segment position p (before its word-bound blank, if any), with
// one space after it.
function insertAt(segs, p, unit) {
  const at = p > 0 && segs[p - 1].w !== undefined ? p - 1 : p;
  segs.splice(at, 0, { u: unit }, { b: " " });
}

// ---------------------------------------------------------------------------
// _parse_biltrans

export function parseBiltrans(stream) {
  const segs = scan(stream);
  const tokens = [];
  segs.forEach((seg, pos) => {
    if (seg.u === undefined) return;
    const parts = splitReadings(seg.u);
    const src = parts[0];
    const sm = UNIT_RE.exec(src);
    const sourceLemma = sm ? sm[1] : src, sourceTags = sm ? sm[2] : "";
    const alternatives = [];
    for (const alt of parts.slice(1)) {
      const am = UNIT_RE.exec(alt.replace(/^@+/, ""));
      if (am) alternatives.push({ lemma: am[1], tags: am[2], raw: alt });
    }
    const isSuppressed = src.startsWith("@") || (alternatives.length > 0 && alternatives[0].raw.startsWith("@"));
    const isDet = sourceTags.includes("<det>");
    tokens.push({
      pos, raw: `^${seg.u}$`, src,
      source_lemma: sourceLemma.replace(/^@+/, ""), source_tags: sourceTags, alternatives,
      is_noun: alternatives.some((a) => a.tags.includes("<n>")),
      is_verb: alternatives.some((a) => VERB_POS_TAGS.some((t) => a.tags.includes(t))),
      is_det: isDet,
      is_suppressed_article: isDet && isSuppressed,
      is_numeral: sourceTags.includes("<num>"),
    });
  });
  return { segs, tokens };
}

// ---------------------------------------------------------------------------
// _apply_overrides, in place (lexical overrides for every mode; qgb->eng articles)

export function applyOverrides(parsed, mode, overrides = {}, articles = {}) {
  const { segs, tokens } = parsed;
  const out = segs.map((s) => ({ ...s }));
  const inserts = [];
  tokens.forEach((tok, i) => {
    if (has(overrides, i) && tok.alternatives.length) {
      // keep only the chosen reading(s), so neither lexical selection nor a preference
      // (biprefs CG never removes a cohort's last reading) can undo the choice
      const chosen = tok.alternatives.filter((a) => a.lemma === overrides[i]);
      const keep = chosen.length ? chosen : tok.alternatives;
      out[tok.pos].u = [tok.src, ...keep.map((a) => a.raw)].join("/");
    }
    // qgb->eng: the chosen article goes in before the noun and the adjectives and numerals
    // in front of it ("bon myaw" -> "the good cat"; Word Viewer.py put it right before the
    // noun: "good the cat")
    if (QGB_ENG(mode) && tok.is_noun && ARTICLE_UNITS[articles[i]]) {
      let p = tok.pos;
      for (let q = prevUnit(out, p); q >= 0 && /<(adj|num)>/.test(out[q].u.split("/")[0]); q = prevUnit(out, q)) p = q;
      inserts.push([p, ARTICLE_UNITS[articles[i]]]);
    }
  });
  inserts.sort((a, b) => a[0] - b[0]);
  for (const [p, unit] of inserts.reverse()) insertAt(out, p, unit);
  return join(out);
}

// ---------------------------------------------------------------------------
// _finite_verbs / _suppress_tense_markers

export function finiteVerbs(tokens) {
  const out = [];
  tokens.forEach((tok, i) => {
    if (FINITE_TAGS.some((t) => tok.source_tags.includes(t)) && VERB_POS_TAGS.some((t) => tok.source_tags.includes(t))) out.push(i);
  });
  return out;
}

// Word Viewer.py _suppress_tense_markers: drop the bare present-tense preverb ("nun") the
// transfer emitted, unless the user switched it back on. Returns {stream, togglable}.
export function suppressTenseMarkers(stream, tokens, tenses, mode) {
  if (!ENG_QGB(mode)) return { stream, togglable: new Set() };
  const finite = finiteVerbs(tokens);
  const togglable = new Set();
  let seen = 0;
  const outStream = stream.replace(VBPR_RE, (whole, tags, space) => {
    const k = seen++;
    if (!(tags in BARE_PRES_VBPR) || k >= finite.length) return whole;
    const idx = finite[k];
    // a preverb not made from a finite verb shifts the count; a mismatched tense shows it
    if (!tokens[idx].source_tags.includes("<pres>")) return whole;
    if (ASPECT_AUX_LEMMAS.has(tokens[idx].source_lemma.toLowerCase())) return whole;
    togglable.add(idx);
    if (has(tenses, idx) && tenses[idx] === "nun") return whole;
    const rest = BARE_PRES_VBPR[tags];
    return rest === null ? "" : rest + space;
  });
  return { stream: outStream, togglable };
}

// ---------------------------------------------------------------------------
// "un" / "nun" put into the generator's input

// The Globasa lemma a token is expected to come out as (override first), then the others.
function candidates(tok, overrides) {
  const lemmas = tok.alternatives.filter((a) => !a.raw.startsWith("@")).map((a) => a.lemma.toLowerCase());
  const o = has(overrides, tok.idx) ? String(overrides[tok.idx]).toLowerCase() : null;
  return [...new Set(o && lemmas.includes(o) ? [o] : lemmas)];
}

// Segment position in the generator's input of token t's word, with tags passing `ok`:
// the n-th unit of that lemma, n = how many earlier tokens could also give that lemma.
function locate(segs, tokens, t, overrides, ok) {
  for (const lemma of candidates(tokens[t], overrides)) {
    const n = tokens.slice(0, t).filter((x) => x.alternatives.some((a) => a.lemma.toLowerCase() === lemma)).length;
    let seen = 0;
    for (let p = 0; p < segs.length; p++) {
      const s = segs[p];
      if (s.u === undefined) continue;
      const m = UNIT_RE.exec(s.u);
      if (!m || m[1].toLowerCase() !== lemma || !ok(m[2])) continue;
      if (seen++ === n) return p;
    }
  }
  return -1;
}

// the unit before position p across one plain space (or none): its position or -1
function prevUnit(segs, p) {
  let q = p - 1;
  if (q >= 0 && segs[q].b !== undefined && /^ ?$/.test(segs[q].b)) q--;
  return q >= 0 && segs[q].u !== undefined ? q : -1;
}

const isVerbTags = (tags) => VERB_POS_TAGS.some((t) => tags.includes(t));

// The English verb whose Globasa verb a present-tense finite token stands for: the token
// itself, or for do-support ("does not eat") the next verb.
function lexicalVerb(tokens, i) {
  if (!tokens[i].source_tags.includes("<vbdo>")) return i;
  for (let j = i + 1; j < tokens.length && j <= i + 4; j++) if (tokens[j].is_verb) return j;
  return i;
}

// A dropped English article may be kept, never by default, only when a translator picks it:
//   a/an (<det><ind><sg>) before a singular noun -> "un" (justified by number marking;
//     not before plural or uncounted nouns)
//   the (<det><def>) -> "hin" or "den", for the places a demonstrative is wanted
//     (Vanege's stories; user request 2026-11-30); before a singular noun also
//     "hin un" / "den un", keeping the number too
// Returns {noun, options} or null.
export function articleChoice(tokens, i) {
  const tok = tokens[i];
  if (!tok.is_suppressed_article) return null;
  const noun = tokens.findIndex((t, j) => j > i && t.is_noun);
  if (noun < 0) return null;
  if (tok.source_tags.includes("<ind>") && tok.source_tags.includes("<sg>"))
    return tokens[noun].source_tags.includes("<sg>") ? { noun, options: ["un"] } : null;
  // a definite singular noun may also keep its number: hin un / den un (user, 2026-11-30)
  if (tok.source_tags.includes("<def>"))
    return { noun, options: tokens[noun].source_tags.includes("<sg>") ? ["hin", "den", "hin un", "den un"] : ["hin", "den"] };
  return null;
}

// "nun" is only justified by tense marking: the English finite verb carries <pres>.

// eng->qgb: nun chips on finite present verbs that have no preverb of their own; "un" and
// "nun" switched on go into the stream. Returns {stream, togglable, notes}.
export function insertMarkers(stream, tokens, choices, mode, emitted = new Set()) {
  const togglable = new Set(), notes = [];
  if (!ENG_QGB(mode)) return { stream, togglable, notes };
  const { overrides = {}, articles = {}, tenses = {} } = choices;
  const toks = tokens.map((t, idx) => ({ ...t, idx }));
  const segs = scan(stream);
  const inserts = [];        // [position, unit]
  for (const i of finiteVerbs(tokens)) {
    if (emitted.has(i) || !tokens[i].source_tags.includes("<pres>")) continue;
    const lem = tokens[i].source_lemma.toLowerCase();
    if (ASPECT_AUX_LEMMAS.has(lem) || OWN_PREVERB_LEMMAS.has(lem)) continue;
    togglable.add(i);
    if (!(has(tenses, i) && tenses[i] === "nun")) continue;
    let p = locate(segs, toks, lexicalVerb(tokens, i), overrides, isVerbTags);
    if (p < 0) { notes.push(`nun for "${tokens[i].source_lemma}": (fallback: verb not found after transfer; not inserted)`); continue; }
    // before a negation/affirmation particle: "nun no pawbu", as the preverb generates
    const q = prevUnit(segs, p);
    if (q >= 0 && /^(no|si)<adv>/.test(segs[q].u)) p = q;
    inserts.push([p, NUN_UNIT]);
  }
  tokens.forEach((tok, i) => {
    const want = has(articles, i) ? articles[i] : "";
    const ch = want ? articleChoice(tokens, i) : null;
    if (!ch || !ch.options.includes(want)) return;   // not offered here: never inserted
    const noun = ch.noun;
    let p = locate(segs, toks, noun, overrides, (tags) => tags.includes("<n>"));
    if (p < 0) { notes.push(`${want} for "${tok.source_lemma}": (fallback: noun not found after transfer; not inserted)`); return; }
    // in front of the adjectives before the noun: un day myaw
    for (let q = prevUnit(segs, p); q >= 0 && /^[^<]+<adj>/.test(segs[q].u); q = prevUnit(segs, q)) p = q;
    // each unit goes in at p before the ones already there, so push them last-first
    for (const u of [...ARTICLE_KEEP_UNITS[want]].reverse()) inserts.push([p, u]);
  });
  if (!inserts.length) return { stream, togglable, notes };
  inserts.sort((a, b) => b[0] - a[0]);
  for (const [p, unit] of inserts) insertAt(segs, p, unit);
  return { stream: join(segs), togglable, notes };
}

// ---------------------------------------------------------------------------
// _build_token_info

// Output text -> words with the whitespace before each (line breaks kept for the page;
// Word Viewer.py drops control characters, newlines included, and splits on spaces).
export function outputWords(text) {
  const clean = text.replace(/[￿\x00-\x08\x0b-\x1f]+/g, "").trim();
  const words = [], gaps = [];
  const re = /(\s*)(\S+)/g;
  let m;
  while ((m = re.exec(clean))) { gaps.push(m[1]); words.push(m[2]); }
  return { words, gaps };
}

// glosses: {qgb lemma: English gloss} for X->qgb alternatives (or null)
export function buildTokenInfo(words, tokens, mode, togglable = new Set(), glosses = null) {
  const lemmaToOut = new Map();
  const used = new Set();
  const lemmas = tokens.map((t) => (t.alternatives.length ? t.alternatives[0].lemma : null));
  // pass 1: exact match, each output word claimed by one lemma
  for (const lemma of lemmas) {
    if (!lemma || lemmaToOut.has(lemma)) continue;
    const ll = lemma.toLowerCase();
    for (let j = 0; j < words.length; j++) {
      if (used.has(j)) continue;
      if (words[j].toLowerCase().replace(/^[*@#]+/, "") === ll) { lemmaToOut.set(lemma, j); used.add(j); break; }
    }
  }
  // pass 2: substring match (compounds merged by transfer: myaw+somno -> myawsomno)
  for (const lemma of lemmas) {
    if (!lemma || lemmaToOut.has(lemma)) continue;
    const ll = lemma.toLowerCase();
    for (let j = 0; j < words.length; j++) {
      if (words[j].toLowerCase().includes(ll)) { lemmaToOut.set(lemma, j); break; }
    }
  }
  const toQgb = (mode.split("-")[1] || "").startsWith("qgb");
  const interactions = [];
  tokens.forEach((tok, i) => {
    if (ENG_QGB(mode) && tok.is_suppressed_article) {
      const ch = articleChoice(tokens, i);
      if (ch) interactions.push({ biltrans_idx: i, type: "suppressed_article", source: tok.source_lemma, noun_idx: ch.noun, options: ch.options });
      return;
    }
    if (togglable.has(i)) interactions.push({ biltrans_idx: i, type: "tense_marker", source: tok.source_lemma });
    if (!tok.alternatives.length) return;
    const outPos = lemmaToOut.has(lemmas[i]) ? lemmaToOut.get(lemmas[i]) : null;
    const seen = new Set();
    let alts = [];
    for (const a of tok.alternatives) {
      if (seen.has(a.lemma)) continue;
      seen.add(a.lemma);
      alts.push({ lemma: a.lemma, gloss: toQgb && glosses ? glosses[a.lemma] || glosses[a.lemma.toLowerCase()] || "" : "" });
    }
    if (alts.length <= 1) alts = [];
    if (outPos !== null || alts.length || tok.is_noun || tok.is_verb) {
      interactions.push({ biltrans_idx: i, type: "word", source: tok.source_lemma, output_idx: outPos,
        is_noun: tok.is_noun, is_verb: tok.is_verb, is_numeral: tok.is_numeral, alternatives: alts });
    }
  });
  return interactions;
}

// ---------------------------------------------------------------------------
// One translation with choices: the hooks for Translator.translate and the result the page
// renders ({output, words, gaps, interactions, notes, steps}).
export async function translateWithChoices(translator, mode, text, setvar = "", choices = {}, glosses = null) {
  const { overrides = {}, articles = {}, tenses = {} } = choices;
  let parsed = null, togglable = new Set(), notes = [];
  // a failure in here must not cost the translation: the stream goes on unchanged
  const guard = (name, fn) => (stream) => {
    try { return fn(stream); } catch (e) {
      notes.push(`word choices, ${name}: (fallback: ${e.message || e}; choices not applied)`);
      return stream;
    }
  };
  const hooks = {
    afterBiltrans: guard("after the bidix", (stream) => {
      parsed = parseBiltrans(stream);
      const any = Object.keys(overrides).length || (QGB_ENG(mode) && Object.keys(articles).length);
      return any ? applyOverrides(parsed, mode, overrides, articles) : stream;
    }),
    beforeGen: guard("before generation", (stream) => {
      if (!parsed) return stream;
      const r = suppressTenseMarkers(stream, parsed.tokens, tenses, mode);
      const m = insertMarkers(r.stream, parsed.tokens, choices, mode, r.togglable);
      togglable = new Set([...r.togglable, ...m.togglable]);
      notes.push(...m.notes);
      return m.stream;
    }),
  };
  const r = await translator.translate(mode, text, setvar, { hooks });
  const { words, gaps } = outputWords(r.output);
  const interactions = parsed ? buildTokenInfo(words, parsed.tokens, mode, togglable, glosses) : [];
  return { ...r, notes: [...r.notes, ...notes], words, gaps, interactions };
}
