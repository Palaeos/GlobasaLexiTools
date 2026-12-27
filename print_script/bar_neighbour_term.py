"""Neighbour term for the bar | as -n (user, 2026-12-10: "My preferred option is the bar in the coda slot"): crowding and confusion between
the | and the onset BEFORE and AFTER it, weighted by how often each (before, after) onset pair occurs in running text (Doxo,
word-internal -n of a block without a medial, as in DECISIONS.md), no hand-set letter preferences. Step 6 adds it to the letter-
assignment objective; this file only computes and reports it on a letter set (default _pn2). Not a search.
Per pair (A before, B after), drawn A | B on one canvas (glyph gap .128, bar slot N_THIN_W x 5/9 x .75 letter heights wide, stem at its
centre, y .4 to 1) and read by the human reader at 12 / 9 / 7 px (mean):
  missed    likeness of "A|B" and "AB" (the bar missed: high is bad)
  merge_a   max over onsets C != A of the likeness of "A|" (A with the bar beside it) to the single letter C
  merge_b   the same for "|B" against every C != B   (misreading the | as part of a neighbouring onset)
  crowd     hinge (GAP - distance) / GAP of the bar's distance to the nearest stroke of A and of B over the bar's height range
            (parallel strokes closer than .3 break the rule the bar may get an exception to), mean of both sides
Total per pair = missed + merge_a + merge_b + crowd; term = sum over pairs of frequency x total.  Reference for size: the letter-
confusion term R = sum over onset pairs f_i f_j likeness(i, j) (frequency-weighted, same canvas) and the single-onset terms.
Env: N_THIN_W (default .2), QAP_TAG (default _pn2), TAG. Writes out/bar_neighbour_term{TAG}.json (new file)."""
import json
import math
import os
import sys
from collections import Counter

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
sys.path.insert(0, HERE)
import blockgram as B                          # noqa: E402
import feature_params as FP                    # noqa: E402
import human_reader as HR                      # noqa: E402

ASPECT, RWF, GAPG, GAP = .75, 5 / 9, .128, FP.GAP
NW = float(os.environ.get("N_THIN_W", .2))
QAP = json.load(open(os.path.join(OUT, f"tejameskri_v3_qap{os.environ.get('QAP_TAG', '_pn2')}.json"), encoding="utf8"))
LINES = {c: [[tuple(p) for p in l] for l in ls] for c, ls in QAP["lines"].items()}
WF = QAP.get("widths", {})
SLOT = NW * RWF * ASPECT
BAR = [[(.5, .4), (.5, 1.)]]
PX = [12, 9, 7]


def place(items):
    """items: [(lines in unit box, x0, width)] -> lines in heights (x in letter heights), total width."""
    out = []
    for ls, x0, w in items:
        out += [[(x0 + x * w, y) for x, y in l] for l in ls]
    return out


def letter(c):
    return LINES[c], ASPECT * WF.get(c, 1.)


def canvas(lines, wtot):
    return [[(x / wtot, y) for x, y in l] for l in lines]


def seq(parts):
    """parts: list of ('L', c) | ('B',) -> (lines, total width), glyphs a letter gap apart."""
    x, items = 0., []
    for k, p in enumerate(parts):
        ls, w = letter(p[1]) if p[0] == "L" else (BAR, SLOT)
        if k:
            x += GAPG
        items.append((ls, x, w))
        x += w
    return place(items), x


def likeness_sets(glyphs):
    """glyphs: [(lines in heights, width)] -> mean over sizes of the symmetrised normalised confusion."""
    out = []
    for h in PX:
        zones = [(max(3, round(w * h)), h) for _, w in glyphs]
        gw = max(z[0] for z in zones)
        M = HR.confusion([canvas(l, w) for l, w in glyphs], zones, gw, h)
        M = (M + M.T) / 2
        d = np.sqrt(np.diag(M))
        out.append(M / np.outer(d, d))
    return np.mean(out, 0)


# ---- pair frequencies in running text (word-internal -n of a block without a medial, next block in the same morpheme chain)
tmx = open(os.path.join(os.path.dirname(HERE), "Doxo_passages.tmx"), encoding="utf8").read()
import re                                      # noqa: E402
glb = re.sub(r"<[^>]+>", " ", " ".join(re.findall(r'xml:lang="glb">\s*<seg>(.*?)</seg>', tmx, re.S)).lower())
parses = B.load_parses()
PAIRS, N_N, N_N_INT = Counter(), 0, 0
for w in B.WORD_RE.findall(glb):
    w = w.replace("-", "")
    if not re.fullmatch(r"[a-z]+", w):
        continue
    els = [e for e in B.word_elements(w, parses)[0]]
    for k, e in enumerate(els):
        if e[0] == "B" and e[4] == "n":
            N_N += 1
            nxt = els[k + 1] if k + 1 < len(els) else None
            if e[2] == "" and nxt is not None and nxt[0] == "B":
                PAIRS[(e[1] or "∅", nxt[1] or "∅")] += 1
            if nxt is not None and nxt[0] == "B":
                N_N_INT += 1
tot = sum(PAIRS.values())
F = {k: v / tot for k, v in PAIRS.items()}
print(f"-n blocks {N_N}, word-internal with a block next {N_N_INT}, without a medial {tot} ({len(PAIRS)} distinct pairs)", flush=True)
ONS = [c for c in LINES]

# ---- letter-letter likeness (reference) and single letters
single = likeness_sets([(LINES[c], letter(c)[1]) for c in ONS])
si = {c: k for k, c in enumerate(ONS)}
fon = Counter()
for (a, b), f in F.items():
    fon[a] += f / 2
    fon[b] += f / 2
R = sum(fon[a] * fon[b] * single[si[a], si[b]] for a in ONS for b in ONS if a < b and fon[a] and fon[b])

# ---- merge terms: "A|" and "|B" against every single letter
def merged(c, before):
    parts = [("L", c), ("B",)] if before else [("B",), ("L", c)]
    return seq(parts)


MA, MB = {}, {}
for c in {a for a, _ in F}:
    ga = merged(c, True)
    L = likeness_sets([ga] + [(LINES[x], letter(x)[1]) for x in ONS if x != c])
    MA[c] = float(L[0, 1:].max())
for c in {b for _, b in F}:
    gb = merged(c, False)
    L = likeness_sets([gb] + [(LINES[x], letter(x)[1]) for x in ONS if x != c])
    MB[c] = float(L[0, 1:].max())


def clear_to(lines, x_bar, y0=.4, y1=1.):
    """Smallest distance of the bar (a vertical stem at x_bar, y0..y1) to the strokes of one neighbour glyph."""
    best = 9.
    for l in lines:
        for a, b in zip(l, l[1:]):
            if max(a[1], b[1]) < y0 or min(a[1], b[1]) > y1:
                continue
            best = min(best, FP._seg_dist((x_bar, y0), (x_bar, y1), a, b))
    return best


rows = {}
for (a, b), f in F.items():
    g1, w1 = seq([("L", a), ("B",), ("L", b)])
    g0, w0 = seq([("L", a), ("L", b)])
    L = likeness_sets([(g1, w1), (g0, w0)])
    miss = float(L[0, 1])
    xa = letter(a)[1] + GAPG + SLOT / 2                      # the bar's stem
    da = clear_to(place([(LINES[a], 0., letter(a)[1])]), xa)
    db = clear_to(place([(LINES[b], letter(a)[1] + 2 * GAPG + SLOT, letter(b)[1])]), xa)
    crowd = (max(0., GAP - da) + max(0., GAP - db)) / 2 / GAP
    rows[f"{a}|{b}"] = {"freq": f, "missed": miss, "merge_a": MA[a], "merge_b": MB[b], "crowd": crowd,
                        "clear_a": round(da, 3), "clear_b": round(db, 3)}
comp = {k: sum(r["freq"] * r[k] for r in rows.values()) for k in ("missed", "merge_a", "merge_b", "crowd")}
total = sum(comp.values())
top = sorted(rows.items(), key=lambda kv: -kv[1]["freq"] * (kv[1]["missed"] + kv[1]["merge_a"] + kv[1]["merge_b"] + kv[1]["crowd"]))[:8]
print(f"N_THIN_W {NW:g} (slot {SLOT:.3f} letter heights, about {GAPG + SLOT / 2:.2f} clear each side)")
print("frequency-weighted components:", {k: round(v, 4) for k, v in comp.items()}, "total", round(total, 4))
print(f"reference: frequency-weighted letter-letter confusion R = {R:.4f}  -> bar term / R = {total / R:.2f}")
print("largest pair contributions:", [(k, round(v['freq'] * (v['missed'] + v['merge_a'] + v['merge_b'] + v['crowd']), 4)) for k, v in top])
share_stem = sum(r["freq"] for r in rows.values() if min(r["clear_a"], r["clear_b"]) < GAP)
print(f"share of pairs with the bar closer than {GAP} to a neighbour stroke: {share_stem:.2f}")
json.dump({"n_thin_w": NW, "slot": SLOT, "components": comp, "total": total, "R_letter_confusion": R, "ratio": total / R, "pairs": rows,
           "n_n": N_N, "pairs_without_medial": tot},
          open(os.path.join(OUT, f"bar_neighbour_term{os.environ.get('TAG', '')}.json"), "w"), indent=1)
