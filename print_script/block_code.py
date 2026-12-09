"""Block-level bitstream (user, 2026-12-08): marks share the bitstream with the letters, so a mark's bit is reserved
("if a dot above letter were used in the Latin script, then i and j would not work due to the bit for the dot
marker occupying that for the i and j"); medials carry few bits, so they get simpler markers; the empty codeword of
each slot goes to its most frequent value (vowel: a, medial: none, coda: none).

Layout = the implicit-headline layout of headline_render.py, in letter heights (y down): the letter in x 0..ASPECT,
y 0..1; vowel signs on the headline y = -LIFT (dash / tick / caret, -n a dot at the right end); the medial slot right
of the letter (gap GAP, width SLOT_W, hanging from the top, height MED_H). Every block is drawn on one fixed canvas
covering all slots, so the reader (human_reader.confusion) sees marks and letter strokes in their real places.

1. Calibration: likeness of letter pairs 1 and 2 bits apart (feature_code.py) drawn on the block canvas: the 1-bit
   level HARD1 (median of 1-bit pairs) and the 2-bit level HARD2.
2. Collision audit: for every letter feature f and mark feature m, the reader likeness of
       letter X + f, no mark      vs      letter X + mark m
   over letters X (feature_code letters with f addable). Median >= HARD1: m reserves bit f (the i/j case: the mark
   reads as the letter's own stroke). Swept over the headline lift and the medial-slot gap.
3. Medial markers: codewords of marker strokes in the medial slot (v vertical, h top bar, p /, n \\, o ring, d dot),
   1-3 strokes; r, y, l, w get distinct codewords (none = empty), minimising medial minimal-pair misreads (Globasa
   word list, freq_blend weights) x block likeness, + Huffman excess (budgets given a medial: r 1, y 2, l 3, w 3
   strokes) + collisions with the letters' bits; marker pairs and marker vs none must stay below HARD2 (>= 2 bits)
   when they carry minimal pairs.
Writes out/block_code{TAG}.json. Env: LIFTS, GAPS (sweeps), RAYON_NUM_THREADS (<= 4).
"""
import itertools
import json
import math
import os
import sys
from collections import defaultdict

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "out")
sys.path.insert(0, HERE)
import freq_blend                     # noqa: E402
import feature_params as FP           # noqa: E402
import human_reader as HR             # noqa: E402

TAG = os.environ.get("TAG", "")
ASPECT = .75
TICK, CARET_W = .22, .3
MED_H = float(os.environ.get("MED_H", 1.89 / 4.11))   # medial slot height (bits ratio) and width, letter heights
SLOT_W = float(os.environ.get("SLOT_W", .27))
LIFTS = [float(x) for x in os.environ.get("LIFTS", ".15,.3,.45").split(",")]
GAPS = [float(x) for x in os.environ.get("GAPS", ".08,.2").split(",")]
PX_H = [12, 9, 7]                                    # letter height in px: ~16, 12, 9 px/em
rng = np.random.default_rng(5)

fc = json.load(open(os.path.join(OUT, "feature_code.json"), encoding="utf8"))
FEAT = fc["features"]
LETTERS = [c for c in fc["letters"]]
LSET = {frozenset(FP.parse(c)): c for c in LETTERS}
BD = np.array(fc["bit_distance"])
LI = {c: i for i, c in enumerate(LETTERS)}


def letter_lines(code):
    return [[(x * ASPECT, y) for x, y in l] for l in FP.realize(code)]


def vowel_lines(v, lift, n=False):
    """Headline signs over the letter (headline_render.py): none = dash, i / e tick left / right, u / o caret."""
    y, w = -lift, ASPECT
    x0, x1 = w * .12, (w * .55 if n else w * .88)          # -n: sign ends at .55, dot at .95 (headline_render)
    out = []
    if v == "none":
        out.append([(x0, y), (x1, y)])
    elif v in ("i", "e"):
        out.append([(x0, y - TICK), (x0, y), (x1, y)] if v == "i" else [(x0, y), (x1, y), (x1, y - TICK)])
    elif v in ("u", "o"):
        left = v == "u"
        c = x0 + CARET_W / 2 if left else x1 - CARET_W / 2
        out.append([(x0, y)] * (not left) + [(c - CARET_W / 2, y), (c, y - TICK), (c + CARET_W / 2, y)]
                   + [(x1, y)] * left)
    if n:
        out.append([(w * .95, y)])
    return out


MARK = {"v": [(.5, 0.), (.5, 1.)], "h": [(0., 0.), (1., 0.)], "p": [(0., 1.), (1., 0.)], "n": [(0., 0.), (1., 1.)],
        "o": [(.5 + .5 * math.cos(t), .5 + .5 * math.sin(t)) for t in [k * math.pi / 12 for k in range(25)]],
        "d": [(.5, .5)]}


def medial_lines(code, gap, dy=0.):
    """A medial marker in the slot. Legacy marker tuples (audit: v h p n o d) or a feature code (feature_params, the
    same parameterized strokes on the slot's own frame; a square is drawn round when ROUND_MARKERS=1, the default:
    circles realize squares)."""
    x0 = ASPECT + gap
    if isinstance(code, tuple):
        ls = [MARK[m] for m in code]
    elif code == "dot":
        ls = [[(.5, .5)]]
    else:
        ls = FP.realize(code, {"round": float(os.environ.get("ROUND_MARKERS", "1") == "1")})
    return [[(x0 + x * SLOT_W, y * MED_H + dy) for x, y in l] for l in ls]


def unit_lines(ls, gap, dy=0.):
    """A medial sign given in the slot's unit box (saccade_info SIDE_MED style) placed in the slot, dy letter heights up/down."""
    return [[(ASPECT + gap + x * SLOT_W, y * MED_H + dy) for x, y in l] for l in ls]


def canon(code):
    """Translation-invariant shape of a marker: its strokes with the bounding box moved to the origin (user 2026-12-09:
    medials told apart only by height in the slot, e.g. a top bar vs a bottom bar, are the same shape)."""
    ls = [[tuple(p) for p in l] for l in (FP.realize(code, {"round": 1.}) if code not in ("dot",) else [[(.5, .5)]])]
    xs = [x for l in ls for x, _ in l]
    ys = [y for l in ls for _, y in l]
    x0, y0 = min(xs), min(ys)
    return tuple(sorted(tuple((round(x - x0, 3), round(y - y0, 3)) for x, y in l) for l in ls))


def canvas(lift, gap):
    return (0., -lift - TICK - .02, ASPECT + gap + SLOT_W, 1.)


def norm(ls, box):
    x0, y0, x1, y1 = box
    return [[((x - x0) / (x1 - x0), (y - y0) / (y1 - y0)) for x, y in l] for l in ls]


def likeness(blocks, box):
    """Reader likeness matrix of blocks (lists of polylines in letter heights) on one canvas, mean over sizes."""
    x0, y0, x1, y1 = box
    ls = [norm(b, box) for b in blocks]
    HR.Y_FRAC = 1. / (y1 - y0)                         # reader thresholds in letter heights, not canvas units
    out = []
    for h in PX_H:
        w_, h_ = max(4, round((x1 - x0) * h)), max(5, round((y1 - y0) * h))
        M = HR.confusion(ls, [(w_, h_)] * len(ls), w_, h_)
        M = (M + M.T) / 2
        d = np.sqrt(np.diag(M))
        out.append(M / np.outer(d, d))
    return np.mean(out, 0)


def pair_likeness(pairs, box):
    """Likeness of each (block a, block b) pair (a small matrix per pair batch)."""
    blocks, idx = [], []
    for a, b in pairs:
        idx.append((len(blocks), len(blocks) + 1))
        blocks += [a, b]
    res = np.zeros(len(pairs))
    B = 200                                            # batches keep the matrices small
    for s in range(0, len(blocks), B):
        Lk = likeness(blocks[s:s + B], box)
        for k, (i, j) in enumerate(idx):
            if s <= i < s + B:
                res[k] = Lk[i - s, j - s]
    return res


report = {"lifts": LIFTS, "gaps": GAPS}
# ---- 1. calibration on the block canvas (marks absent)
box0 = canvas(.3, .08)
iu = np.triu_indices(len(LETTERS), 1)
sel1 = [(a, b) for a, b in zip(*iu) if BD[a, b] == 1]
sel2 = [(a, b) for a, b in zip(*iu) if BD[a, b] == 2]
s1 = [sel1[i] for i in rng.choice(len(sel1), min(300, len(sel1)), replace=False)]
s2 = [sel2[i] for i in rng.choice(len(sel2), min(300, len(sel2)), replace=False)]
l1 = pair_likeness([(letter_lines(LETTERS[a]), letter_lines(LETTERS[b])) for a, b in s1], box0)
l2 = pair_likeness([(letter_lines(LETTERS[a]), letter_lines(LETTERS[b])) for a, b in s2], box0)
HARD1, HARD2 = float(np.median(l1)), float(np.median(l2))     # 1- and 2-bit levels: medians of sampled pairs
print(f"block canvas: 1-bit letter pairs likeness median {HARD1:.2e}, 2-bit {HARD2:.2e}", flush=True)
report.update({"hard1": HARD1, "hard2": HARD2})

# ---- 2. collision audit: letter X + f (no mark) vs letter X + mark m
base_letters = [c for c in LETTERS if c != "O"]
VOWEL_MARKS = ["none", "i", "e", "u", "o", "n-dot"]


def audit(lift, gap):
    res = {}
    for f in FEAT:
        xs = [c for c in base_letters if f not in FP.parse(c) and frozenset(FP.parse(c)) | {f} in LSET]
        if len(xs) > 25:
            xs = [xs[i] for i in rng.choice(len(xs), 25, replace=False)]
        if not xs:
            continue
        pairs, keys = [], []
        for x in xs:
            with_f = letter_lines(LSET[frozenset(FP.parse(x)) | {f}])
            for vm in VOWEL_MARKS:
                ml = vowel_lines("a", lift, n=True) if vm == "n-dot" else vowel_lines(vm, lift)
                pairs.append((with_f, letter_lines(x) + ml))
                keys.append(("vowel", vm))
            for mm in MARK:
                pairs.append((with_f, letter_lines(x) + medial_lines((mm,), gap)))
                keys.append(("medial", mm))
        lk = pair_likeness(pairs, canvas(lift, gap))
        acc = defaultdict(list)
        for k, v in zip(keys, lk):
            acc[k].append(v)
        for k, v in acc.items():
            res[(f, k[0], k[1])] = float(np.median(v))
    return res


audits = {}
if os.environ.get("SKIP_AUDIT") == "1":                 # reuse the last audit (medial step only)
    audits = json.load(open(os.path.join(OUT, f"block_code{TAG}.json"), encoding="utf8"))["audit"]
for lift in ([] if audits else LIFTS):
    for gap in GAPS:
        a = audit(lift, gap)
        hits = sorted(((v, f, s, m) for (f, s, m), v in a.items() if v >= HARD1), reverse=True)
        audits[f"lift {lift:g}, gap {gap:g}"] = {f"{f}|{s}|{m}": round(v, 4) for (f, s, m), v in a.items()}
        print(f"lift {lift:g}, gap {gap:g}: reserved bits (likeness >= 1-bit level): "
              + (", ".join(f"{s} {m} takes {f} ({v:.3f})" for v, f, s, m in hits) or "none"), flush=True)
report["audit"] = audits
json.dump(report, open(os.path.join(OUT, f"block_code{TAG}.json"), "w"), indent=1)

# ---- 3. medial markers
WMED = defaultdict(float)
weights = freq_blend.load()["weights"]
wl = pd.read_csv(os.path.join(ROOT, "word-list.csv"), usecols=["Word", "TranslationEng"])
names = {str(w).strip().lower() for w, t in zip(wl["Word"], wl["TranslationEng"]) if str(t).startswith("n: letter ")}
words = {w.strip().lower() for w in wl["Word"].dropna().astype(str) if w.strip().isalpha()} - names
CONS, VOW, MEDS = set("bcdfghjklmnprstvwxyz"), set("aeiou"), "rylw"
for w in words:
    for i in range(1, len(w) - 1):
        if w[i] in MEDS and w[i - 1] in CONS and w[i + 1] in VOW:
            pw = weights.get(w, 0.)
            o = w[:i] + w[i + 1:]                      # medial vs none
            if o in words:
                WMED[(w[i], "none")] += pw + weights.get(o, 0.) + 2e-5
            for m in MEDS:
                if m > w[i]:
                    o = w[:i] + m + w[i + 1:]
                    if o in words:
                        WMED[(w[i], m)] += pw + weights.get(o, 0.) + 2e-5
print("medial minimal-pair weights:", {f"{a}/{b}": f"{v:.1e}" for (a, b), v in sorted(WMED.items(), key=lambda x: -x[1])},
      flush=True)
BUDGET = {"r": 1, "y": 2, "l": 3, "w": 3}
# CX_COST (user, 2026-12-09: packing replaces Huffman as the default; glyphs are delimited in space, no prefix
# condition): packing = linear expected complexity, size x the medial's frequency relative to the mean medial
# (abugida_stats medial per 100 blocks), same weight per bit on average as the old hinge; huffman = the excess over
# BUDGET (older runs).
CX_COST = os.environ.get("CX_COST", "packing")
_mf = json.load(open(os.path.join(OUT, "abugida_stats.json"), encoding="utf8"))["text"]["medial"]["per_100_blocks"]
MED_REL = {m: _mf[m] / (sum(_mf[x] for x in "rylw") / 4) for m in "rylw"}


def cx_cost(m, bits):
    return MED_REL[m] * bits if CX_COST == "packing" else max(0, bits - BUDGET[m])


lift = float(os.environ.get("LIFT", .3))
gap = float(os.environ.get("GAP", FP.SLOT_SEP))     # letter -> medial: the slot separation (implicit crowding)
key = f"lift {lift:g}, gap {gap:g}"
if key not in audits:
    key = next(iter(audits))
aud = {tuple(k.split("|")): v for k, v in audits[key].items()}
_res_old = {m: max([v for (f, s_, mm), v in aud.items() if s_ == "medial" and mm == m] + [0.]) for m in MARK}
# the audit's marker strokes in feature terms: v = C, h = T, p = P, n = N, o = the (round) square
_OLD = {"C": "v", "T": "h", "P": "p", "N": "n"}
reserve_f = lambda code: max([_res_old["o"]] * FP.is_square(FP.parse(code))
                             + [_res_old.get(_OLD.get(f, ""), 0.) for f in FP.parse(code)] + [0.])

# markers = feature codes on the slot frame (user, 2026-12-08: features well parameterized; circles realize
# squares): 1-3 connected strokes, and the square (drawn round); a dot only with DOT_MARKER=1 (dots read as stroke
# ends and take letter bits, audit). With circles as squares, a ring + a side bar is just the square.
# the slot's own frame (implicit crowding, feature_params.slot_names): only the positions and diagonals the slot
# has room for
SLOT_F = FP.slot_names(SLOT_W, MED_H)
CAND = [FP.join(c) for k in (1, 2, 3) for c in itertools.combinations(SLOT_F, k) if k == 1 or FP.connected(c)]
if FP.is_square(SLOT_F):
    CAND += [FP.join([f for f in FP.NAMES if FP.CLASS_OF[f] == "side"])]
print(f"medial slot {MED_H:g} x {SLOT_W:g}: frame features {''.join(SLOT_F)}", flush=True)
CAND += ["dot"] * (os.environ.get("DOT_MARKER") == "1")
on_codes = [c for c in base_letters if 3 <= len(FP.parse(c)) <= 4]
if len(on_codes) < 8:                                # node-frame letters count pieces, not strokes
    on_codes = [c for c in base_letters if len(FP.parse(c)) >= 3] or list(base_letters)
on_codes = [on_codes[i] for i in rng.choice(len(on_codes), min(8, len(on_codes)), replace=False)]
blocks = [None] + list(CAND)
# JITTER (user 2026-12-09: height in a small slot is no reliable cue; a coda pushes the medial up): the likeness of two
# medials is the worst over vertical shifts of each (SHIFTS letter heights, 0 = the slot, negative = pushed up), and two
# markers that are translations of each other (canon) are one shape class: never together (SHAPE_RULE=1, default)
SH = [float(x) for x in os.environ.get("SHIFTS", "0,-.15,-.3").split(",")] if os.environ.get("JITTER", "1") == "1" else [0.]
ns = len(SH)
allb = []
for oc in on_codes:
    for si in SH:
        for c in blocks:
            allb.append(letter_lines(oc) + (medial_lines(c, gap, si) if c else []))
print(f"{len(CAND)} marker candidates x {len(on_codes)} onsets x {ns} shifts {SH}", flush=True)
Lk = likeness(allb, canvas(lift, gap))
nb = len(blocks)
ML = np.zeros((nb, nb))
for k in range(len(on_codes)):
    o = k * nb * ns
    sub = np.zeros((nb, nb))
    for a_ in range(ns):
        for b_ in range(ns):
            sub = np.maximum(sub, Lk[o + a_ * nb:o + (a_ + 1) * nb, o + b_ * nb:o + (b_ + 1) * nb])
    ML += sub
ML /= len(on_codes)
CANON = [None] + [canon(c) for c in CAND]
EQUIV = np.array([[CANON[i] is not None and CANON[i] == CANON[j] for j in range(nb)] for i in range(nb)])
SHAPE_RULE = os.environ.get("SHAPE_RULE", "1") == "1"
print(f"shape classes among {nb - 1} markers: {len(set(CANON[1:]))} (translation-equivalent pairs: {int(EQUIV.sum() - nb + 1) // 2})", flush=True)
names_b = ["none"] + CAND
size = np.array([0] + [len(FP.parse(c)) if c != "dot" else 1 for c in CAND])
print("marker vs none likeness (2-bit level %.2e): " % HARD2
      + ", ".join(f"{names_b[k]} {ML[0, k]:.2e}" for k in np.argsort(ML[0, 1:])[:12] + 1), flush=True)
# depth-first search, heaviest "vs none" medial first; cut when a minimal pair is < 2 bits apart or the bound passes
ORDER = sorted("rylw", key=lambda m: -WMED.get((m, "none"), 0.))
# crowding (user, 2026-12-08: "too crowded"; "the bitstream should account for crowding implicitly"): the slot frame
# (SLOT_F) decides what can be written; the explicit measures are only reported
_ca = os.environ.get("CODE_ASSIGN")
_ref = (list(json.load(open(_ca, encoding="utf8"))["results"][int(os.environ.get("CODE_ROW", 0))]["letters"].values())
        if _ca else base_letters)
GAP_MIN, DENS_MAX = FP.crowd_limits(_ref, ASPECT)
_rnd = {"round": float(os.environ.get("ROUND_MARKERS", "1") == "1")}
uncrowded = {k for k in range(1, nb) if names_b[k] == "dot" or
             (lambda g, d: g >= GAP_MIN and d <= DENS_MAX)(*FP.crowding(names_b[k], SLOT_W, MED_H, _rnd))}
print(f"crowding report (not a filter: the slot frame rules crowding out): gap >= {GAP_MIN:.3f} and density <= "
      f"{DENS_MAX:.2f} hold for {len(uncrowded)} of {nb - 1} markers", flush=True)
# MED_LEVEL=1 (user 2026-12-09: >= 1 coarse bit between any two medials; only competing pairs need separating)
HARD_M = HARD1 if os.environ.get("MED_LEVEL") == "1" else HARD2
far = [k for k in range(1, nb) if ML[0, k] < HARD_M]
solo = {m: {k: WMED.get((m, "none"), 0.) * ML[0, k] * 1e3 + cx_cost(m, size[k])
            + 10 * reserve_f(names_b[k]) for k in far} for m in "rylw"}
cand_sorted = {m: sorted(far, key=solo[m].get) for m in "rylw"}
lb_rest = {i: sum(min(solo[m].values()) if solo[m] else math.inf for m in ORDER[i:]) for i in range(5)}
report["crowding"] = {"gap_min": GAP_MIN, "density_max": DENS_MAX, "slot_features": SLOT_F}
best_ = [math.inf, None]


def dfs(i, chosen, cost):
    if cost + lb_rest[i] >= best_[0]:
        return
    if i == 4:
        best_[0], best_[1] = cost, dict(chosen)
        return
    m = ORDER[i]
    for k in cand_sorted[m]:
        add = solo[m][k]
        if cost + add + lb_rest[i + 1] >= best_[0]:
            break
        ok = True
        for m2, k2 in chosen.items():
            wv = WMED.get(tuple(sorted((m, m2))), 0.) or WMED.get((m, m2), 0.) or WMED.get((m2, m), 0.)
            if k == k2 or (wv and ML[k, k2] >= HARD_M) or (SHAPE_RULE and EQUIV[k, k2]):
                ok = False
                break
            add += wv * ML[k, k2] * 1e3
        if ok:
            chosen[m] = k
            dfs(i + 1, chosen, cost + add)
            del chosen[m]


dfs(0, {}, 0.)
if best_[1]:
    asg = {m: int(k) for m, k in best_[1].items()}
    asg["none"] = 0
    mis = sum(wv * ML[asg[a], asg[b]] for (a, b), wv in WMED.items())
    exc = sum(cx_cost(m, size[asg[m]]) for m in "rylw")
    col = sum(reserve_f(names_b[asg[m]]) for m in "rylw")
    print(f"medial markers (lift {lift:g}, gap {gap:g}; collision term from audit '{key}'): "
          + ", ".join(f"{m} = {names_b[asg[m]]}" for m in "rylw")
          + f"; misreads {mis:.2e}, {'Huffman excess' if CX_COST == 'huffman' else 'complexity cost'} {exc:g}, collision {col:.3f}", flush=True)
    report["medial_markers"] = {"layout": f"lift {lift:g}, gap {gap:g}", "audit_used": key, "med_h": MED_H,
                                "slot_w": SLOT_W, "gap": gap, "kind": "features",
                                "round": os.environ.get("ROUND_MARKERS", "1") == "1",
                                "markers": {m: names_b[asg[m]] for m in "rylw"}, "misreads": float(mis),
                                ("huffman_excess" if CX_COST == "huffman" else "complexity_cost"): float(exc), "cx_cost": CX_COST,
                                "collision": float(col),
                                "pair_likeness": {f"{a}/{b}": round(float(ML[asg[a], asg[b]]), 6) for (a, b) in WMED}}
else:
    print("medial markers: no assignment keeps every medial minimal pair >= 2 bits apart", flush=True)
report["medial_weights"] = {f"{a}/{b}": v for (a, b), v in WMED.items()}


def set_eval(name, ml):
    """Jittered pairwise likeness of a medial set (ml: {r|y|l|w: lines in the slot's unit box}) over the same onsets: the
    worst competing pair (WMED > 0) and every pair, in units of the 1-bit level; translation-equivalent pairs listed."""
    SHs = SH if len(SH) > 1 else [0., -.15, -.3]
    bl = []
    for oc in on_codes:
        for si in SHs:
            for m in "rylw":
                bl.append(letter_lines(oc) + unit_lines(ml[m], gap, si))
    L_ = likeness(bl, canvas(lift, gap))
    nbm, nsm = 4, len(SHs)
    out = {}
    for ai, a in enumerate("rylw"):
        for bi, b in enumerate("rylw"):
            if bi <= ai:
                continue
            v = 0.
            for k in range(len(on_codes)):
                o = k * nbm * nsm
                v += max(L_[o + x * nbm + ai, o + y * nbm + bi] for x in range(nsm) for y in range(nsm))
            out[a + b] = v / len(on_codes)
    canon_set = {m: tuple(sorted(tuple((round(x - min(p[0] for q in ml[m] for p in q), 3), round(y - min(p[1] for q in ml[m] for p in q), 3)) for x, y in l) for l in ml[m])) for m in "rylw"}
    eqv = [a + b for a in "rylw" for b in "rylw" if a < b and canon_set[a] == canon_set[b]]
    print(f"set {name}: pair likeness / 1-bit level " + ", ".join(f"{k} {v / HARD1:.2f}" for k, v in out.items())
          + f"; translation-equivalent pairs: {eqv or 'none'}", flush=True)
    return {"pairs": {k: float(v) for k, v in out.items()}, "equivalent": eqv}


SETS_EVAL = {"hand (r / , l \\, y chevron, w ring)": {"r": [[(.15, 1.), (.85, 0.)]], "l": [[(.15, 0.), (.85, 1.)]],
             "y": [[(0., 1.), (.5, 0.), (1., 1.)]], "w": [[(.5 + .5 * math.cos(t), .5 + .5 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 13)]]}}
_pn2 = os.path.join(OUT, "block_code_pn2.json")
if os.path.exists(_pn2):
    _mk = json.load(open(_pn2, encoding="utf8")).get("medial_markers", {}).get("markers", {})
    if _mk:
        SETS_EVAL["pn2 bars (" + ", ".join(f"{m}={c}" for m, c in _mk.items()) + ")"] = {
            m: [[(x, y) for x, y in l] for l in FP.realize(c, {"round": 1.})] for m, c in _mk.items()}
if best_[1]:
    SETS_EVAL["new (" + ", ".join(f"{m}={names_b[asg[m]]}" for m in "rylw") + ")"] = {
        m: [[(x, y) for x, y in l] for l in FP.realize(names_b[asg[m]], {"round": 1.})] for m in "rylw"}
report["set_eval"] = {k: set_eval(k, v) for k, v in SETS_EVAL.items()}
json.dump(report, open(os.path.join(OUT, f"block_code{TAG}.json"), "w"), indent=1)
print(f"wrote out/block_code{TAG}.json")
