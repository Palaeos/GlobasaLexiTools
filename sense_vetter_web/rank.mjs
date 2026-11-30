// rank.mjs: JS port of sense_ranking.py (score_row, score_against_siblings and the helpers they
// use), for the "why" chips of the web sense vetter. Python is the reference: keep the two in step
// (test/rank_parity.py compares them on a sheet). Regexes follow Python's Unicode semantics:
// \w = letters, numbers and "_", \b emulated with lookarounds, bare() drops exactly the
// characters unicodedata.combining() marks (table generated from Python's Unicode 13.0.0).

const COMBINING = new RegExp("[\u{300}-\u{34e}\u{350}-\u{36f}\u{483}-\u{487}\u{591}-\u{5bd}\u{5bf}\u{5c1}-\u{5c2}\u{5c4}-\u{5c5}\u{5c7}\u{610}-\u{61a}\u{64b}-\u{65f}\u{670}\u{6d6}-\u{6dc}\u{6df}-\u{6e4}\u{6e7}-\u{6e8}\u{6ea}-\u{6ed}\u{711}\u{730}-\u{74a}\u{7eb}-\u{7f3}\u{7fd}\u{816}-\u{819}\u{81b}-\u{823}\u{825}-\u{827}\u{829}-\u{82d}\u{859}-\u{85b}\u{8d3}-\u{8e1}\u{8e3}-\u{8ff}\u{93c}\u{94d}\u{951}-\u{954}\u{9bc}\u{9cd}\u{9fe}\u{a3c}\u{a4d}\u{abc}\u{acd}\u{b3c}\u{b4d}\u{bcd}\u{c4d}\u{c55}-\u{c56}\u{cbc}\u{ccd}\u{d3b}-\u{d3c}\u{d4d}\u{dca}\u{e38}-\u{e3a}\u{e48}-\u{e4b}\u{eb8}-\u{eba}\u{ec8}-\u{ecb}\u{f18}-\u{f19}\u{f35}\u{f37}\u{f39}\u{f71}-\u{f72}\u{f74}\u{f7a}-\u{f7d}\u{f80}\u{f82}-\u{f84}\u{f86}-\u{f87}\u{fc6}\u{1037}\u{1039}-\u{103a}\u{108d}\u{135d}-\u{135f}\u{1714}\u{1734}\u{17d2}\u{17dd}\u{18a9}\u{1939}-\u{193b}\u{1a17}-\u{1a18}\u{1a60}\u{1a75}-\u{1a7c}\u{1a7f}\u{1ab0}-\u{1abd}\u{1abf}-\u{1ac0}\u{1b34}\u{1b44}\u{1b6b}-\u{1b73}\u{1baa}-\u{1bab}\u{1be6}\u{1bf2}-\u{1bf3}\u{1c37}\u{1cd0}-\u{1cd2}\u{1cd4}-\u{1ce0}\u{1ce2}-\u{1ce8}\u{1ced}\u{1cf4}\u{1cf8}-\u{1cf9}\u{1dc0}-\u{1df9}\u{1dfb}-\u{1dff}\u{20d0}-\u{20dc}\u{20e1}\u{20e5}-\u{20f0}\u{2cef}-\u{2cf1}\u{2d7f}\u{2de0}-\u{2dff}\u{302a}-\u{302f}\u{3099}-\u{309a}\u{a66f}\u{a674}-\u{a67d}\u{a69e}-\u{a69f}\u{a6f0}-\u{a6f1}\u{a806}\u{a82c}\u{a8c4}\u{a8e0}-\u{a8f1}\u{a92b}-\u{a92d}\u{a953}\u{a9b3}\u{a9c0}\u{aab0}\u{aab2}-\u{aab4}\u{aab7}-\u{aab8}\u{aabe}-\u{aabf}\u{aac1}\u{aaf6}\u{abed}\u{fb1e}\u{fe20}-\u{fe2f}\u{101fd}\u{102e0}\u{10376}-\u{1037a}\u{10a0d}\u{10a0f}\u{10a38}-\u{10a3a}\u{10a3f}\u{10ae5}-\u{10ae6}\u{10d24}-\u{10d27}\u{10eab}-\u{10eac}\u{10f46}-\u{10f50}\u{11046}\u{1107f}\u{110b9}-\u{110ba}\u{11100}-\u{11102}\u{11133}-\u{11134}\u{11173}\u{111c0}\u{111ca}\u{11235}-\u{11236}\u{112e9}-\u{112ea}\u{1133b}-\u{1133c}\u{1134d}\u{11366}-\u{1136c}\u{11370}-\u{11374}\u{11442}\u{11446}\u{1145e}\u{114c2}-\u{114c3}\u{115bf}-\u{115c0}\u{1163f}\u{116b6}-\u{116b7}\u{1172b}\u{11839}-\u{1183a}\u{1193d}-\u{1193e}\u{11943}\u{119e0}\u{11a34}\u{11a47}\u{11a99}\u{11c3f}\u{11d42}\u{11d44}-\u{11d45}\u{11d97}\u{16af0}-\u{16af4}\u{16b30}-\u{16b36}\u{16ff0}-\u{16ff1}\u{1bc9e}\u{1d165}-\u{1d169}\u{1d16d}-\u{1d172}\u{1d17b}-\u{1d182}\u{1d185}-\u{1d18b}\u{1d1aa}-\u{1d1ad}\u{1d242}-\u{1d244}\u{1e000}-\u{1e006}\u{1e008}-\u{1e018}\u{1e01b}-\u{1e021}\u{1e023}-\u{1e024}\u{1e026}-\u{1e02a}\u{1e130}-\u{1e136}\u{1e2ec}-\u{1e2ef}\u{1e8d0}-\u{1e8d6}\u{1e944}-\u{1e94a}]", "gu");
const W = "[\\p{L}\\p{N}_]";                 // Python's \w on str patterns
const B = `(?:(?<=${W})(?!${W})|(?<!${W})(?=${W}))`;  // Python's \b

export const HUMAN_TIERS = ["v", "e"];
// Sheet column -> [word-list column, short name], the two proofread languages first.
export const LANGUAGES = [["Epo", "TranslationEpo", "Eo"], ["Spa", "TranslationSpa", "Es"],
  ["French", "TranslationFra", "Fr"], ["German", "TranslationDeu", "De"],
  ["Russian", "TranslationRus", "Ru"], ["Mandarin", "TranslationZho", "Zh"],
  ["Hindi", "TranslationHin", "Hi"], ["Arabic", "TranslationAra", "Ar"]];
const FIELD_LABEL = /^[a-z][a-z ,'-]{2,30}:/u;
const REGISTER = new RegExp(`${B}(slang|vulgar|archaic|obsolete|dated|dialect${W}*|nonstandard|colloquial|derogatory)${B}`, "u");
const STOP = new Set(["the", "and", "for", "with", "that", "this", "from", "which", "used", "not", "are", "was"]);
const BINOMIAL = new RegExp(`(?:(?<=[a-z,;:] )|(?<=\\())([A-Z][a-z]{3,}) ([a-z]{3,})${B}`, "gu");
const HIGHER_TAXON = new RegExp(`${B}(?:genus|family|order|subfamily|class|species|tribe|subspecies|suborder|phylum)\\s+([A-Z][a-z]{3,})${B}`
  + `|${B}([A-Z][a-z]{3,}(?:idae|aceae|ales|inae|oidea|iformes|ineae))${B}`, "gu");
const GLOSS_NOTE = /_([A-Z][a-z]+(?: [a-z]+)?)_/gu;
const MIN_TAG_WORDS = 5;
const NOT_A_GENUS = /(?:an|ish|ese|ic|ch)$|^(?:Latin|Greek|Thai|Swiss|Human)$/u;
const BIOLOGICAL_TAGS = new Set(["hewan", "mamoyen", "piu", "mahi", "planta", "fruta", "sabzi", "flura", "bio"]);
const ADV_LABEL = new RegExp(`(?:^|;\\s*)adv${B}`, "u");
export const ETYMOLOGY_COLUMNS = {Espanisa: "Spa", Fransesa: "French", Italisa: "Italian", Rumanisa: "Romanian",
  Doycisa: "German", Nederisa: "Dutch", Rusisa: "Russian", Bulgarsa: "Bulgarian", Arabisa: "Arabic",
  Turkisa: "Turkish", Putunhwa: "Mandarin", Niponsa: "Japanese", Koreasa: "Korean", Parsisa: "Persian",
  Hindi: "Hindi"};
const SOURCE = /([A-Z][\p{L}\p{N}_-]+)\s*\(([^()]*)\)/gu;
const ROMANIZATION = /[“"][^”"]*[”"]/gu;
const ETYM_BONUS = 3, ETYM_SIBLING_PENALTY = 2;
const TOKEN = /[\p{L}\p{Nl}\p{No}]+/gu;      // Python [^\W\d_]+
const TERM_NOTES = /<[^>]*>|\([^)]*\)|_[^_]*_/gu;
const TERM_POS = /(^|[;,])\s*[^\s,;:]{1,6}:/gu;
const TERM_SPLIT = /[,;/、，；]/u;

const plen = s => [...s].length;            // Python len(): code points
export const text = v => (v == null ? "" : String(v).trim());

function stripChars(s, chars) {
  let a = 0, b = s.length;
  while (a < b && chars.includes(s[a])) a++;
  while (b > a && chars.includes(s[b - 1])) b--;
  return s.slice(a, b);
}

export function contentTokens(value) {
  const normal = value.normalize("NFKC").toLowerCase();
  return new Set((normal.match(TOKEN) || []).filter(w => plen(w) > 2 && !STOP.has(w)));
}

export function terms(value) {
  let normal = String(value).normalize("NFKC").toLowerCase();
  normal = normal.replace(TERM_NOTES, "").replace(TERM_POS, "$1");
  return normal.split(TERM_SPLIT).map(t => stripChars(t, " /")).filter(Boolean);
}

export function bare(term) {
  return term.toLowerCase().normalize("NFKD").replace(COMBINING, "").trim();
}

const unique = list => [...new Set(list)];

export function sourceWords(entry) {
  const found = {};
  for (const m of text(entry.LexiliAsel).matchAll(SOURCE)) {
    const column = ETYMOLOGY_COLUMNS[m[1]];
    if (!column) continue;
    found[column] ??= new Set();
    for (const f of m[2].replace(ROMANIZATION, "").split(",")) {
      const w = bare(f);
      if (w) found[column].add(w);
    }
  }
  return found;
}

function etymologyHits(row, col, sources) {
  const hits = new Set();
  for (const [column, forms] of Object.entries(sources)) {
    if (!(column in col) || col[column] >= row.length) continue;
    const own = terms(text(row[col[column]])).map(bare);
    if (own.some(t => forms.has(t))) hits.add(column);
  }
  return hits;
}

export function compareTranslations(row, col, entry) {
  const compared = [];
  for (const [column, glossColumn, short] of LANGUAGES) {
    const cell = column in col ? text(row[col[column]]) : "";
    if (!cell) continue;
    const own = new Set(terms(entry[glossColumn] || ""));
    if (!own.size) continue;
    const found = unique(terms(cell)).map(t => ({ t, hit: own.has(t) }));
    if (found.length) compared.push({ lang: short, terms: found, hit: found.some(f => f.hit) });
  }
  return compared;
}

// rows: arrays shaped like sense_rows.HEADER (col = {name: index}); glosses: {word: word-list row}.
// Returns Map(id -> sense) in first-seen order; id = word.toLowerCase() + "\u0000" + label, plus
// "\u0000" + VerbType for verbs: transitive and intransitive uses of an ambitransitive verb are
// different senses (user, 2026-11-30).
export function sensesFromRows(rows, col, glosses, senseCol) {
  const senses = new Map();
  const perGloss = new Map();
  const sourcesOf = new Map();
  for (const [n, row] of rows.entries()) {
    if (row.length <= senseCol) continue;
    const word = text(row[col.Glb]), label = text(row[senseCol]);
    if (!word || !label) continue;
    const lower = word.toLowerCase();
    const vt = text(row[col.VerbType]);
    const id = senseId(word, label, vt);
    const eng = text(row[col.Eng]), pos = text(row[col["Prt of Sp"]]);
    const gk = `${lower}\u0000${eng}\u0000${pos}`;
    perGloss.set(gk, (perGloss.get(gk) || 0) + 1);
    let sense = senses.get(id);
    if (!sense) {
      sense = {
        id, word, label, eng, pos, vt, first: n,
        definition: text(row[col.Definition]), example: text(row[col.Example]),
        clarification: text(row[col.Clarification]),
        keys: [], tier: "", app: "", glosses: 0, engs: new Set(),
        first_listed: perGloss.get(gk) === 1,
        translations: compareTranslations(row, col, glosses[lower] || {}),
        etymology: new Set(), rows: [],
      };
      senses.set(id, sense);
    }
    sense.rows.push(n);
    if (!sourcesOf.has(lower)) sourcesOf.set(lower, sourceWords(glosses[lower] || {}));
    for (const h of etymologyHits(row, col, sourcesOf.get(lower))) sense.etymology.add(h);
    if (!sense.keys.some(k => k[0] === eng && k[1] === pos && k[2] === vt)) sense.keys.push([eng, pos, vt]);
    sense.glosses += 1;
    sense.engs.add(eng.toLowerCase());
    const tier = text(row[col.Tier]), app = text(row[col["App?"]]);
    if (HUMAN_TIERS.includes(tier) || !sense.tier) { sense.tier = tier; sense.app = app; }
  }
  return senses;
}

export const senseId = (word, label, vt = "") =>
  `${text(word).toLowerCase()}\u0000${text(label)}` + (text(vt) ? `\u0000${text(vt)}` : "");
// the id without the VerbType (sense_ranking.py's sense, and ids autosaved before 2026-11-30)
export const baseSenseId = id => id.split("\u0000").slice(0, 2).join("\u0000");
// word + part of speech group: a verb's VerbType makes its own group
export const posGroup = s => s.gloss_pos + (s.vt ? ` (${s.vt})` : "");

export function scoreRow(sense) {
  const label = sense.label.toLowerCase();
  const full = `${label} ${sense.definition.toLowerCase()}`;
  const hits = new Set(sense.translations.filter(c => c.hit).map(c => c.lang));
  let score = 0;
  const why = [];
  if (hits.has("Eo")) { score += 3; why.push(["good", "Eo matches"]); }
  if (hits.has("Es")) { score += 3; why.push(["good", "Es matches"]); }
  const others = [...hits].filter(h => h !== "Eo" && h !== "Es").length;
  if (others) { score += Math.min(others, 3); why.push(["good", `${others} other language${others > 1 ? "s" : ""}`]); }
  if (sense.first_listed) { score += 1; why.push(["good", "listed first"]); }
  if (sense.glosses > 1) { score += 1; why.push(["good", "under 2+ glosses"]); }
  if (sense.app === "s") { score += 1; why.push(["good", "script said yes"]); }
  else if (sense.tier === "a" && sense.app === "n") { score -= 2; why.push(["bad", "script said no"]); }
  if (FIELD_LABEL.test(label) || REGISTER.test(full)) { score -= 2; why.push(["bad", "field or register label"]); }
  const clarifier = contentTokens(sense.clarification);
  if (clarifier.size) {
    const own = contentTokens(full);
    if (![...clarifier].some(t => own.has(t))) { score -= 2; why.push(["bad", "gloss clarifier not mentioned"]); }
  }
  if (!sense.translations.length) { score -= 1; why.push(["bad", "nothing to compare"]); }
  return [score, why];
}

export function wordTags(glosses, word) {
  return text((glosses[word] || {}).Tags).split(",").map(t => t.trim()).filter(Boolean);
}

const senseText = s => `${s.label} ${s.definition}`.normalize("NFKC").toLowerCase();

// Python's \b at UTF-16 index i of s: a word character on exactly one side.
const WORD_CHAR = /^[\p{L}\p{N}_]$/u;
function charBefore(s, i) {
  if (i <= 0) return "";
  const lo = s.charCodeAt(i - 1);
  return lo >= 0xdc00 && lo <= 0xdfff && i >= 2 ? s.slice(i - 2, i) : s[i - 1];
}
function charAt(s, i) { return i >= s.length ? "" : String.fromCodePoint(s.codePointAt(i)); }
const isWord = ch => ch !== "" && WORD_CHAR.test(ch);
const boundary = (s, i) => isWord(charBefore(s, i)) !== isWord(charAt(s, i));

// re.search(rf"\b{re.escape(term)}(?:s|es)?\b", lowered), without a regex per term (a cached
// RegExp per gloss term cost ~1 GB of compiled Unicode classes).
function mentions(term, lowered) {
  if (!term) return false;
  for (let p = lowered.indexOf(term); p >= 0; p = lowered.indexOf(term, p + 1)) {
    if (!boundary(lowered, p)) continue;
    const q = p + term.length;
    if ((lowered[q] === "s" && boundary(lowered, q + 1))
        || (lowered.startsWith("es", q) && boundary(lowered, q + 2))
        || boundary(lowered, q)) return true;
  }
  return false;
}

function stripPunct(w) { return stripChars(w, ".,;:()[]\"'"); }

export function plainEnglishWords(allSenses) {
  const plain = new Set();
  for (const s of allSenses) {
    const words = s.definition.split(/\s+/u).filter(Boolean);
    for (let i = 0; i + 1 < words.length; i++) {
      if (isLower(words[i]) && isLower(words[i + 1])) plain.add(stripPunct(words[i + 1]));
    }
  }
  return plain;
}

// Python str.islower(): at least one cased character and no uppercase/titlecase ones.
function isLower(w) {
  let cased = false;
  for (const ch of w) {
    if (/[\p{Lu}\p{Lt}]/u.test(ch)) return false;
    if (/\p{Ll}/u.test(ch)) cased = true;
  }
  return cased;
}

function findTaxa(sense, plain) {
  const found = new Set();
  for (const m of sense.definition.matchAll(BINOMIAL)) {
    if (!plain.has(m[2]) && !NOT_A_GENUS.test(m[1])) found.add(`${m[1]} ${m[2]}`);
  }
  for (const m of sense.definition.matchAll(HIGHER_TAXON)) found.add(m[1] || m[2]);
  return found;
}

export function tagProfiles(byWord, glosses) {
  const members = new Map(), tokens = new Map();
  for (const [word, group] of byWord) {
    const all = new Set();
    for (const s of group) for (const t of contentTokens(senseText(s))) all.add(t);
    tokens.set(word, all);
    for (const tag of wordTags(glosses, word)) {
      if (!members.has(tag)) members.set(tag, new Set());
      members.get(tag).add(word);
    }
  }
  const spread = new Map();
  for (const found of tokens.values()) for (const t of found) spread.set(t, (spread.get(t) || 0) + 1);
  const glossTerms = new Map(), typical = new Map();
  for (const [tag, words] of members) {
    const entry = glosses[tag.toLowerCase()];
    if (entry) glossTerms.set(tag, terms(text(entry.TranslationEng)).filter(t => plen(t) > 2));
    if (entry && words.size >= MIN_TAG_WORDS) {
      const counted = new Map();
      for (const w of words) for (const t of tokens.get(w)) counted.set(t, (counted.get(t) || 0) + 1);
      const typ = new Set();
      for (const [t, n] of counted) {
        if (n >= 3 && n / words.size >= 0.2 && (n / words.size) / (spread.get(t) / tokens.size) >= 5) typ.add(t);
      }
      typical.set(tag, typ);
    }
  }
  return { members, glossTerms, typical };
}

function tagFit(sense, tag, glossTerms, typical) {
  if (BIOLOGICAL_TAGS.has(tag) && sense.taxa.size) return 2;
  const lowered = senseText(sense);
  if ((glossTerms.get(tag) || []).some(t => !sense.engs.has(t) && mentions(t, lowered))) return 2;
  const own = contentTokens(lowered);
  return Math.min([...(typical.get(tag) || [])].filter(t => own.has(t)).length, 2);
}

function pyMin(set) { return [...set].reduce((a, b) => (b < a ? b : a)); }

export function scoreAgainstSiblings(word, group, plain, glossTerms, typical, glosses) {
  const entry = glosses[word] || {};
  const allGlosses = unique(terms(text(entry.TranslationEng)));
  const notes = [...text(entry.TranslationEng).matchAll(GLOSS_NOTE)].map(m => m[1]).filter(n => plen(n) > 2);
  const tags = wordTags(glosses, word);
  for (const sense of group) {
    const lowered = senseText(sense);
    sense.also_says = allGlosses.filter(t => plen(t) > 2
      && ![...sense.engs].some(own => own.includes(t) || t.includes(own)) && mentions(t, lowered));
    sense.taxa = findTaxa(sense, plain);
    const where = `${sense.label} ${sense.definition}`;
    sense.note_found = notes.filter(n => where.includes(n.split(/\s+/u)[0]));
    sense.fits = new Map();
    for (const tag of tags) {
      const fit = tagFit(sense, tag, glossTerms, typical);
      if (fit) sense.fits.set(tag, fit);
    }
  }
  // count per Wiktionary sense: a verb sense split by VerbType is still one sibling
  const saidPer = new Map();
  for (const s of group) {
    const b = baseSenseId(s.id);
    if (!saidPer.has(b)) saidPer.set(b, new Set());
    for (const t of s.also_says) saidPer.get(b).add(t);
  }
  const saidBy = new Map();
  for (const set of saidPer.values()) for (const t of set) saidBy.set(t, (saidBy.get(t) || 0) + 1);
  const anySource = group.some(s => s.etymology.size);
  const anyNote = group.some(s => s.note_found.length);
  const anyTaxon = group.some(s => s.taxa.size);
  const anyFit = group.some(s => s.fits.size);
  const limit = Math.max(1, Math.floor(saidPer.size / 3));
  for (const sense of group) {
    const distinct = sense.also_says.filter(t => saidBy.get(t) <= limit);
    if (distinct.length) { sense.score += 2; sense.why.push(["good", `also says "${distinct[0]}"`]); }
    else if (sense.also_says.length) { sense.score += 1; sense.why.push(["good", `also says "${sense.also_says[0]}"`]); }
    if (sense.note_found.length) { sense.score += 3; sense.why.push(["good", `gloss names ${sense.note_found[0]}`]); }
    else if (anyNote) { sense.score -= 2; sense.why.push(["bad", "another sense has the gloss's name"]); }
    else if (sense.taxa.size) { sense.score += 1; sense.why.push(["good", `names ${pyMin(sense.taxa)}`]); }
    else if (anyTaxon) { sense.score -= 1; sense.why.push(["bad", "another sense names a species"]); }
    if (sense.etymology.size) {
      sense.score += ETYM_BONUS;
      sense.why.push(["good", `source word in ${[...sense.etymology].sort().join(", ")}`]);
    } else if (anySource) { sense.score -= ETYM_SIBLING_PENALTY; sense.why.push(["bad", "another sense has the source word"]); }
    if (sense.fits.size) {
      let tag = null, best = -Infinity;
      for (const [t, f] of sense.fits) if (f > best) { best = f; tag = t; }
      sense.score += best;
      sense.why.push(["good", `fits tag ${tag}`]);
    } else if (anyFit) { sense.score -= 2; sense.why.push(["bad", "another sense fits the tag"]); }
  }
}

export function glossPos(sense, glosses) {
  const pos = sense.pos;
  if (pos === "name") return "noun";
  if (pos === "adv" && !ADV_LABEL.test(text((glosses[sense.word.toLowerCase()] || {}).TranslationEng))) return "adj";
  return pos;
}

// Scores every sense in place (score, why, gloss_pos, ...); returns {byWord, tags}.
export function rank(senses, glosses) {
  for (const s of senses.values()) [s.score, s.why] = scoreRow(s);
  const byWord = new Map();
  for (const s of senses.values()) {
    const w = s.word.toLowerCase();
    if (!byWord.has(w)) byWord.set(w, []);
    byWord.get(w).push(s);
  }
  const tags = tagProfiles(byWord, glosses);
  const plain = plainEnglishWords(senses.values());
  for (const [word, group] of byWord) scoreAgainstSiblings(word, group, plain, tags.glossTerms, tags.typical, glosses);
  for (const s of senses.values()) s.gloss_pos = glossPos(s, glosses);
  return { byWord, tags };
}

// sense_ranking.judged_key: accepted first (highest mean first), then open, then rejected.
export function judgedKey(scores, accept = 4, reject = 2) {
  const given = Object.values(scores || {}).filter(Boolean);
  if (!given.length) return [1, 0];
  const mean = given.reduce((a, b) => a + b, 0) / given.length;
  if (mean >= accept) return [0, -mean];
  if (mean <= reject) return [2, -mean];
  return [1, 0];
}
