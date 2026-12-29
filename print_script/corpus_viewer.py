"""Corpus viewer (user, 2026-12-28: "Make a viewer of the corpus with the most promising script"): every text of Doxo_passages_extended.tmx
in the print script, as one self-contained page out/corpus_viewer.html. Script: onset set n50xyC1 (n50x with a tidier y), signs h1 (runs/sac2.sh), the base
styles (flat, Song) refined by typography.py; the page (corpus_viewer_template.html) breaks the lines itself with the layout rules of
script_sheet.py. Paragraphs come from doxo-pages-grav and Corpora/thirty_paragraph_breaks.tsv; a text found in neither has one sentence per line.
Contains texts under copyright (Christie, Graham): the output is git-ignored, for local use.
The public page (user, 2026-12-29: "share the script work on the public word viewer") is made by export_word_viewer_site.py: PUBLIC=1 adds the
site menu and an introduction (corpus_viewer_about.html), EXCLUDE_TEXTS (JSON list) leaves out the texts whose names begin so.
Usage: corpus_viewer.py [out.html] [onset set tag]"""
import copy
import csv
import glob
import hashlib
import json
import multiprocessing
import os
import re
import subprocess
import sys
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import blockgram as B              # noqa: E402
import typography as T             # noqa: E402
from punctuation import PUNCT      # noqa: E402

out = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(HERE, "out", "corpus_viewer.html")
tag = sys.argv[2] if len(sys.argv) > 2 else "_n50xyC1_c"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
WORD = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*")     # the page splits words by the same rule
READING = {"vanege": "vaneje"}                     # stays in Latin type, its reading beneath (user, 2026-12-28)
BRANDS = set("chatgpt openai claude opus anthropic discord reddit".split())      # stay in Latin type (user, 2026-12-28)
# names not adapted to Globasa phonology stay in Latin type too (user, 2026-12-28): spelled so that Globasa would misread them (Alex = Alesh,
# Agatha, Paul). Names in Globasa spelling or that read right as they stand (Espayk, Eyre, Robert, Toledo) are in the script
NAMES = set("""agatha christie paul graham quin satterthwaite evesham royston conway keene john harry mary sally richard laura alex lopez monges
samhain colle halloween hallows srinivasan""".split())
# whole names: a foreign full name does not change script halfway (our reading); (text or "" = any, name)
FULL = [("", n) for n in ("Rita Monges", "Ana Lopez", "Srinivasan V R", "All Hallows’ Eve", "Alex Portal", "GURGES ATER", "CURSUS CANCELLARE MAXIMUS", "And in the end, the tree falls")]
FULL += [("Preata de Mansenyor Quin", n) for n in ("Tom Evesham", "Lady Laura Keene", "Sir Richard Conway", "Portal", "Tom", "Laura")]
# words quoted from other languages
LATIN = BRANDS | NAMES | set("thirty short stories saltimbocca saltintesta cancellare gurges cursus the and thank you tree falls end".split())
KEEP = "\x03"                                      # before a token that stays in Latin type
EMPH = "\x02"                                      # before an emphasised token
KEY = {"onsets": "a ta sa ma da ka la na fa ba ha pa ra ya ga ja xa ca wa va za".split(), "vowels": "ta ti te to tu t".split(),
       "medials": "kra kla kya kwa pre fle bya swi".split(), "codas": "tan tal tar tam tas".split(), "stacks": "syon swal nyor prem plas".split()}
COLS = {"en": "Eng", "eo": "Epo", "es": "Spa", "pt": "Por", "de": "Deu", "fr": "Fra", "ru": "Rus", "zh": "Zho", "hi": "Hin", "ar": "Ara"}


def norm(s):
    return re.sub(r"[\W_]", "", unicodedata.normalize("NFC", s).lower())


def clean(s):
    """Text without Markdown marks; emphasised tokens get EMPH in front."""
    s = " ".join(s.split())
    paired = len(re.findall(r"\*+|_+", s)) % 2 == 0
    on, toks = False, []
    for t in s.split(" "):
        o, em = "", False
        for p in re.split(r"(\*+|_+)", t):
            if p[:1] in ("*", "_"):
                on = not on
            else:
                o += p
                em |= on and any(c.isalpha() for c in p)
        if o:
            toks.append((EMPH if em and paired else "") + o)
    return " ".join(toks)


def keep_names(s, text):
    """KEEP before the tokens of whole foreign names."""
    for where, n in FULL:
        if text.startswith(where):
            words = f" {EMPH}?".join(re.escape(w) for w in n.split())
            s = re.sub(rf"(?<![\w{KEEP}]){words}(?!\w)", lambda m: KEEP + re.sub(rf" ({EMPH}?)", rf" \1{KEEP}", m[0]), s)
    return s


def md_blocks(path):
    """[(kind, text)] of a Doxo page, as saccade_info.py reads it."""
    s = re.sub(r"\A---\n.*?\n---\n", "", open(path, encoding="utf8").read(), flags=re.S)
    return [("heading", q.lstrip("# ")) if q.startswith("#") else ("line" if k else "para", q) for p in re.split(r"\n\s*\n", s.strip())
            if p.strip() and not re.match(r"[<!|\[]|-{3}", p.strip()) for k, q in enumerate(re.split(r" {2,}\n|\\\n|<br\s*/?>", p.strip())) if q.strip()]


def place(units, blocks):
    """Block number of each sentence: the block that holds it, reading on from the last one; a sentence edited since is placed by its words."""
    N, W = [norm(t) for _, t in blocks], [set(WORD.findall(t.lower())) for _, t in blocks]
    cur, o = 0, []
    for u in units:
        n, w = norm(u), set(WORD.findall(u.lower()))
        near = range(cur, min(len(N), cur + (6 if len(n) > 7 else 2)))
        hit = next((b for b in near if n in N[b] and (blocks[b][0] != "heading" or n == N[b])), None)
        if hit is None and len(n) > 15:
            hit = next((b for b in range(cur, len(N)) if n in N[b]), None)
        if hit is None and w:
            s, b = max(((len(w & W[b]) / len(w), -b) for b in near), default=(0, 0))
            hit = -b if s >= .5 else None
        cur = cur if hit is None else hit
        o.append(cur)
    return o


EXCLUDE = tuple(json.loads(os.environ.get("EXCLUDE_TEXTS", "[]")))
assert EXCLUDE or os.environ.get("PUBLIC") != "1", "a public page needs EXCLUDE_TEXTS"


def read_corpus():
    texts = {}
    for _, tu in ET.iterparse(os.path.join(ROOT, "Doxo_passages_extended.tmx")):
        if tu.tag == "tu":
            segs = {v.get(XML_LANG): " ".join("".join(v.find("seg").itertext()).split()) for v in tu.findall("tuv")}
            g = segs.pop("glb", "") or segs.pop("qgb", "")
            ctx = next((p.text for p in tu.findall("prop") if p.get("type") == "x-context"), "?")
            if g and not ctx.startswith(EXCLUDE):
                texts.setdefault(ctx, []).append((g, {k: re.sub(r"\*\*|__", "", v) for k, v in segs.items() if v and "-x-" not in k}))
            tu.clear()
    pages = [md_blocks(p) for p in glob.glob(os.path.join(ROOT, "doxo-pages-grav/**/*.eng.md"), recursive=True)]
    whole = [norm("".join(t for _, t in p)) for p in pages]
    with open(os.path.join(ROOT, "Corpora/thirty_paragraph_breaks.tsv"), encoding="utf8") as fh:
        stories = [(norm(r["GlobasaTitle"]), {int(i) for i in r["BreakBeforeSentenceIndices"].split(",") if i}) for r in csv.DictReader(fh, delimiter="\t")]
    res = []
    for name, units in texts.items():
        gs = [norm(g) for g, _ in units]
        share, best = max((sum(g in w for g in gs) / len(gs), i) for i, w in enumerate(whole))
        kinds, src = [], "one sentence per line: no paragraphs known for this text"
        if name.startswith("Thirty Short Stories"):
            st, k, src = 0, 0, "paragraphs from the Typst edition"
            for g in gs:
                if st < len(stories) and g == stories[st][0]:
                    brk, st, k = stories[st][1], st + 1, 0
                    kinds.append(("heading", True))
                else:
                    kinds.append(("para", k == 0 or k in brk))
                    k += 1
            units = [(g if k == "heading" or re.search(r"[.!?\"”’)…]$", g) else g + ".", tr) for (g, tr), (k, _) in zip(units, kinds)]      # as in the Typst edition: sentences without a stop would run together
            if st < len(stories):
                print(f"(fallback: {len(stories) - st} story titles not found, their stories run on)")
        elif share >= .7:
            at, src = place([g for g, _ in units], pages[best]), "paragraphs from the Doxo page"
            kinds = [(pages[best][b][0], i == 0 or b != at[i - 1]) for i, b in enumerate(at)]
        else:
            kinds = [("heading" if i == 0 and re.match(r"Mon \d+:", g) else "line", True) for i, (g, _) in enumerate(units)]
        blocks = []
        for i, (kind, first) in enumerate(kinds):
            if i == 0 and gs[0] == norm(name):
                blocks.append(["title", [0]])
            elif first or blocks[-1][0] == "title":
                blocks.append([kind, [i]])
            else:
                blocks[-1][1].append(i)
        print(f"{name}: {len(units)} sentences, {len(blocks)} blocks ({src}; {share:.0%} on a Doxo page)")
        res.append({"name": name, "src": src, "units": [[keep_names(clean(g), name), tr] for g, tr in units], "blocks": blocks})
    return res


def in_script(w):
    return not any(p in LATIN or p in READING for p in w.split("-")) and set(w) <= set("abcdefghijklmnoprstuvwxyz-")


def script_words(tok):
    """Words of a token that need blocks; a compound with a Latin part changes script at the hyphen (user, 2026-12-28: Discord-servitul)."""
    for w in WORD.findall(tok.lower()) if KEEP not in tok else ():
        yield from [w] if in_script(w) else [p for p in w.split("-") if in_script(p)] if "-" in w else []


def path(pieces):
    """SVG path, thousandths of a letter height; every piece turns the same way, so overlaps stay filled."""
    o = []
    for l in pieces:
        if T.is_dot([p[:2] for p in l]):
            r, x, y = (len(l) - 2) * 10, round(l[0][0] * 1000), round(l[0][1] * 1000)
            o.append(f"M{x - r} {y}a{r} {r} 0 1 1 {2 * r} 0a{r} {r} 0 1 1 {-2 * r} 0z")
            continue
        P = [(round(p[0] * 1000), round(p[1] * 1000)) for p in l]
        P = [p for p, q in zip(P, P[1:] + P[:1]) if p != q]
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(P, P[1:] + P[:1]))
        if area:
            P = P if area > 0 else P[::-1]
            o.append(f"M{P[0][0]} {P[0][1]}l" + " ".join(f"{b[0] - a[0]} {b[1] - a[1]}" for a, b in zip(P, P[1:])) + "z")
    return "".join(o)


def variant(job):
    """One style and weight: {glyph: [paths]}, {word: [glyph, x, ..., width]}, {mark: [path, width]}."""
    name, ends, weight, counts = job
    T.ENDS, T.WEIGHT[0] = ends, weight
    T._FLOOR.clear()
    toks = [{"w": w, "glyphs": [dict(g) for g in GLYPHS[w]]} for w, n in counts.items() for _ in range(n)]      # as often as in the text: the spacing keeps ITS length
    T.refine(dict(DUMP, blocks=[{"tokens": toks}]), quiet=True)
    shapes, words, group = {}, {}, defaultdict(list)
    for t in toks:
        if t["w"] in words:
            continue
        x, row = 0., []
        for g in t["glyphs"]:
            if g["key"] not in shapes:
                shapes[g["key"]] = g["lines"]
                group[g["onset"]].append(g["key"])
            row += [g["key"], round(x * 1000)]
            x += g["adv"] + DUMP["gap"]
        words[t["w"]] = row + [round(x * 1000)]
    paths = {}
    for keys in group.values():                    # the onset is stored once, its signs apart
        ls = [shapes[k] for k in keys]
        n = 0
        while len(ls) > 1 and all(len(l) > n and l[n] == ls[0][n] for l in ls):
            n += 1
        for k, l in zip(keys, ls):
            paths[k] = [p for p in (path(l[:n]), path(l[n:])) if p]
    T.WEIGHT[0] = 1.
    marks = {c: [path(T.finished(l, sign=True)), round(w * 1000)] for c, (l, w) in PUNCT.items()}
    return name, paths, words, marks


texts = read_corpus()
mixed = set()                                      # compounds in two scripts
count = {k: Counter() for k in ("body", "title", "heading", "emph")}
for t in texts:
    kind = {u: k for k, us in t["blocks"] for u in us}
    for i, (g, _) in enumerate(t["units"] + [[t["name"], None]]):
        for tok in g.split():
            k = kind.get(i, "title") if kind.get(i, "title") in ("title", "heading") else "emph" if tok[0] == EMPH else "body"
            ws = list(script_words(tok))
            mixed.update(w for w in WORD.findall(tok.lower()) if "-" in w and not in_script(w))
            count[k].update(ws)
            if k != "body":
                count["body"].update(ws)           # search results show every sentence as body text
count["body"].update({w: 1 for ws in KEY.values() for w in ws if w not in count["body"]})
count["body"].update(READING.values())
vocab = sorted(count["body"])

inputs = [os.path.join(HERE, f) for f in ("saccade_info.py", "headline_signs.py", "blockgram.py", "runs/sac2.sh", os.environ.get("SIGN_SET", "out/sign_set_h1.json"), f"out/tejameskri_v3_qap{tag}.json")] + [os.path.join(ROOT, "word-list.csv")]
state = [" ".join(vocab), tag] + [os.path.getmtime(p) for p in inputs if os.path.exists(p)] + [f"{k}={v}" for k, v in sorted(os.environ.items()) if k in ("SIGN_SET", "SIGNS", "ROW", "MED")]
dump = os.path.join(HERE, "cache", f"viewer_dump_{hashlib.md5(json.dumps(state).encode()).hexdigest()[:12]}.json")
if not os.path.exists(dump):                       # the block shapes of all words: remade when a word, the set or the drawing code changes
    for old in glob.glob(os.path.join(HERE, "cache", "viewer_dump_*.json")) if len(sys.argv) < 2 else []:
        os.remove(old)                             # only for the page itself: candidate sets are measured side by side
    page = dump[:-5] + ".md"
    open(page, "w").write(" ".join(vocab))
    subprocess.run([os.path.join(HERE, "runs", "sac2.sh"), tag, "_viewer", "1"], check=True, stdout=subprocess.DEVNULL,
                   env=dict(os.environ, SHEET_DUMP=dump + ".part", SHEET_TEXT=page, SHEET_WORDS="1000000", SHEET_LATIN="", BEARINGS=".06"))
    os.replace(dump + ".part", dump)
    os.remove(page)
DUMP = json.load(open(dump))
GLYPHS = {t["latin"]: t["glyphs"] for b in DUMP.pop("blocks") for t in b["tokens"]}
if missing := [w for w in vocab if not GLYPHS.get(w)]:
    print(f"(fallback: no blocks, shown in Latin type) {missing}")
    count = {k: Counter({w: n for w, n in c.items() if GLYPHS.get(w)}) for k, c in count.items()}
known = {(g["onset"], tuple(g["marks"])) for g in DUMP["glyphs"]}
for gs in GLYPHS.values():                         # typography.py looks shapes up here: add the blocks its own word sample lacks
    for g in gs:
        t = T.ast.literal_eval(g["key"])
        g["onset"], g["marks"] = (None, [t]) if g["kind"] == "coda" else (t[0], list(t[1]))
        g["key"] = f"{g['kind']}:{g['key']}"
        if (g["onset"], tuple(g["marks"])) not in known:
            known.add((g["onset"], tuple(g["marks"])))
            DUMP["glyphs"].append(copy.copy(g))
for gs in GLYPHS.values():
    for g in gs:
        g["id"], g["key"] = g["key"], g["key"].split(":", 1)[1]

jobs = []
for style, other in (("flat", "song"), ("song", "flat")):
    ws = T.STYLE_W[style]
    jobs += [(style, style, 1., count["body"]), (style + "_small", style, T.SMALL_W, count["body"]), (style + "_title", other, ws[0], count["title"]),
             (style + "_heading", other, ws[1], count["heading"]), (style + "_emph", other, ws[2], count["emph"])]
if os.environ.get("ONLY"):                         # ONLY=flat_small: a page just for compactness.py
    jobs = [j for j in jobs if j[0] == os.environ["ONLY"]]
with multiprocessing.get_context("fork").Pool(min(4, len(jobs))) as pool:
    done = pool.map(variant, jobs, chunksize=1)

pool_, glyphs, V = {}, [], {}                      # every path once
ref = lambda p: pool_.setdefault(p, len(pool_))
for name, paths, words, marks in done:
    at = {}
    for k, ps in paths.items():
        at[k] = len(glyphs)
        glyphs.append([ref(p) for p in ps])
    pm = {}
    for c, (p, w) in marks.items():
        pm[c] = [len(glyphs), w]
        glyphs.append([ref(p)])
    V[name] = {"w": {w: [at[v] if isinstance(v, str) else v for v in row] for w, row in words.items()}, "p": pm}

gloss, listed = {}, defaultdict(list)
with open(os.path.join(ROOT, "word-list.csv"), encoding="utf8") as fh:
    for r in csv.DictReader(fh):
        listed[r["Word"].strip().lower()].append({k: r["Translation" + c].strip() for k, c in COLS.items() if r["Translation" + c].strip()})
merged = lambda w: {k: " / ".join(e[k] for e in listed[w] if k in e) for k in COLS if any(k in e for e in listed[w])}
for w in mixed:
    gloss[w] = {"parts": [p for p in w.split("-") if in_script(p)]}
for w in set(vocab) | set(READING):
    if w in listed:
        gloss[w] = merged(w)
        continue
    ms = [m for p in w.split("-") for m in (B.split_unlisted(p) or [(p, "root")])]
    if len(ms) > 1:                                # a derived word the list lacks: its parts
        ps = [(f"-{m}" if k == "suffix" and f"-{m}" in listed else f"{m}-" if k == "prefix" else m) for m, k in ms]
        gloss[w] = {"parts": ps}
        gloss.update({p: merged(p) for p in ps if p in listed and p not in gloss})

compact = os.environ.get("COMPACT", os.path.join(HERE, "out", "compactness.json"))      # COMPACT: the sizes of another set
if os.path.exists(compact):                        # smallest comfortable sizes (compactness.py; run it again after a new letter set)
    c = json.load(open(compact))
    compact = {"script": c["script"]["px"], "latin": {r["font"]: r["px"] for r in c["latin"]},
               "face": {r["font"]: [r["family"], r["caps"], round(r["pitch_em"], 3)] for r in c["latin"]},
               "share": {r["font"]: round(c["script"]["area_usual"] / r["area_usual"], 3) for r in c["latin"]}}
else:
    print("(fallback: out/compactness.json missing: no comparison with Latin; run compactness.py, then this again)")
    compact = None
data = {"compact": compact, "texts": texts, "paths": list(pool_), "glyphs": glyphs, "V": V, "gloss": gloss, "reading": READING, "key": KEY,
        "gap": round(DUMP["gap"] * 1000), "space": round(DUMP["space"] * 1000), "set": tag.strip("_")}
html = open(os.path.join(HERE, "corpus_viewer_template.html"), encoding="utf8").read()
html = html.replace("/*DATA*/null", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c"))
about = open(os.path.join(HERE, "corpus_viewer_about.html"), encoding="utf8").read() if os.environ.get("PUBLIC") == "1" else ""
html = html.replace("<!--SITE-->\n", about, 1)
open(out, "w", encoding="utf8").write(html)
print(f"wrote {out}: {len(texts)} texts, {len(vocab)} words, {len(glyphs)} glyphs, {len(html) / 1e6:.1f} MB")
