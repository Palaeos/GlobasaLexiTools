"""Letters on the spirit's node frame, counted in pen strokes (user, 2026-12-08: "the grid should also be able to
replicate the Tejameskri letters"; "avoid unneeded complexity in the search space").

The node frame (feature_params FRAME=node) holds every v2 letter (v2_node_replica.py), but as sets of its 28 node
pieces the space explodes (18k letters of 4 pen strokes, 87k of 5). Complexity is therefore counted in pen strokes:
a stroke = a straight line between two nodes drawn in one go (36 on the frame: full and half stems / bars / centre
diagonals, short diagonals between edge midpoints, long diagonals from an edge midpoint to a far corner). A letter =
2..MAX_STROKES (default 3) strokes, no two on one line, in one connected piece, writable in all 8 orientations
(FP.valid: no two strokes close together, joints >= MIN_ANGLE, corner arcs clear), with any valid subset of curved
corners (fine features, 1/2 bit). The square with its corner variants is kept only for ∅'s ring (carrier_only).

Bits: per stroke class (type x length) and corners, from the reader by non-negative least squares on sampled pairs,
as feature_code.py; the unit stays the least salient full-length stroke (a stroke flip = 1 bit), other classes are
rounded to halves. Bit distance = shortest path over the pool where a step adds / removes a stroke (its bits), moves
a stroke one node step across its axis (1 bit), lengthens / shortens it between half and full (the bits between
them, >= 1/2) or flips a corner (1/2).
Writes out/stroke_code.json (+ out/stroke_code.npz: likeness, bit_distance) in feature_code.json's layout, plus
letter_bits per letter, for code_assign.py (FEATURE_CODE=out/stroke_code.json, FRAME=node).
"""
import itertools
import json
import math
import os
import sys

os.environ["FRAME"] = "node"
os.environ.setdefault("FINE_POS", "0")
import numpy as np
from scipy.optimize import nnls
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.stats import spearmanr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import feature_params as FP   # noqa: E402
import human_reader as HR     # noqa: E402

MAX_STROKES = int(os.environ.get("MAX_STROKES", 3))
SIZES = [(HR.CW, HR.CH), (7, 9), (5, 7)]
CAL_PAIRS = int(os.environ.get("CAL_PAIRS", 200000))
rng = np.random.default_rng(7)

PRIM = [f for f in FP.LETTER_NAMES if f not in FP.CORNER_OF]
CORN = list(FP.CORNER_OF)
NODE_OF = {xy: n for n, xy in FP.NODE.items()}


def _ends(f):
    return [NODE_OF[tuple(p)] for p in FP.FEATURES[f]["pts"]]


# ---- strokes: runs of collinear touching pieces
lines = {}
for f in PRIM:
    (x0, y0), (x1, y1) = FP.FEATURES[f]["pts"]
    dx, dy = x1 - x0, y1 - y0
    n_ = math.hypot(dx, dy)
    ux, uy = dx / n_, dy / n_
    if ux < -1e-9 or (abs(ux) < 1e-9 and uy < 0):
        ux, uy = -ux, -uy
    lines.setdefault((round(ux, 4), round(uy, 4), round(x0 * uy - y0 * ux, 4)), []).append(f)
STROKES = []                                           # (line key, frozenset of pieces)
for key, fs in lines.items():
    fs.sort(key=lambda f: min(FP.FEATURES[f]["pts"]))
    for i in range(len(fs)):
        for j in range(i, len(fs)):
            run = fs[i:j + 1]
            if all(set(_ends(a)) & set(_ends(b)) for a, b in zip(run, run[1:])):
                STROKES.append((key, frozenset(run)))
SI = {s[1]: k for k, s in enumerate(STROKES)}


def stroke_class(pieces):
    fs = sorted(pieces)
    ax = FP.FEATURES[fs[0]]["axis"]
    full = len(fs) == 2
    if ax in "vh":
        kind = "side" if FP.FEATURES[fs[0]]["pos"] in (0., 1.) else "centre"
    elif ax == "q":
        kind = "long"
    else:
        ends = {n for f in fs for n in _ends(f)}
        kind = "diagonal" if "e" in ends else "short"          # through the centre / between edge midpoints
    return kind + ("" if full or kind in ("long", "short") else "½")


S_CLASS = [stroke_class(s[1]) for s in STROKES]
CLASSES = sorted(set(S_CLASS)) + ["corner"]
print(f"{len(STROKES)} strokes on {len(lines)} lines; classes: "
      + ", ".join(f"{c} {S_CLASS.count(c)}" for c in sorted(set(S_CLASS))), flush=True)

# ---- the pool: stroke sets, valid in all 8 orientations, + corner variants
turn = lambda fs, p: frozenset(p[f] for f in fs)


def ok_all(fs):
    return all(FP.valid(turn(fs, p)) for p in FP.SYM)


letters = {}                                           # frozenset(pieces + corners) -> (stroke ids, corners)
for k in range(2, MAX_STROKES + 1):
    for c in itertools.combinations(range(len(STROKES)), k):
        if len({STROKES[i][0] for i in c}) < k:
            continue
        pieces = frozenset().union(*[STROKES[i][1] for i in c])
        if not FP.connected(list(pieces)) or not ok_all(pieces):
            continue
        app = [x for x in CORN if set(FP.CORNER_OF[x][1]) <= pieces]
        for r in range(len(app) + 1):
            for cs in itertools.combinations(app, r):
                fs = pieces | set(cs)
                if not cs or ok_all(fs):
                    letters[frozenset(fs)] = (tuple(sorted(c)), cs)
# ∅'s carrier: the square (4 side strokes) and its corner variants, so the ring connects to the pool
_sq = [SI[frozenset(r)] for r in (("[ab]", "[bc]"), ("[cf]", "[fi]"), ("[gh]", "[hi]"), ("[ad]", "[dg]"))]
sq_pieces = frozenset().union(*[STROKES[i][1] for i in _sq])
carrier = set()
for r in range(5):
    for cs in itertools.combinations(CORN, r):
        fs = frozenset(sq_pieces | set(cs))
        if ok_all(fs):
            letters.setdefault(fs, (tuple(sorted(_sq)), cs))
            carrier.add(fs)
CODES = [FP.join(fs) for fs in letters]
KEYS = list(letters)
n = len(CODES)
print(f"{n} letters (2..{MAX_STROKES} strokes, valid in every orientation, with corner variants; "
      f"+ {len(carrier)} square / ring shapes for ∅ only)", flush=True)

# ---- reader likeness
lines_ = [FP.realize(c) for c in CODES]
LK = np.zeros((n, n), np.float32)
for w, h in SIZES:
    M_ = HR.confusion(lines_, [(w, h)] * n, w, h)
    M_ = (M_ + M_.T) / 2
    d = np.sqrt(np.diag(M_))
    LK += (M_ / np.outer(d, d)).astype(np.float32) / len(SIZES)
    del M_
print("reader likeness done", flush=True)

# ---- calibration on sampled pairs: symmetric difference counted per class
X = np.zeros((n, len(STROKES) + len(CORN)), np.float32)
for i, fs in enumerate(KEYS):
    st, cs = letters[fs]
    X[i, list(st)] = 1
    for c in cs:
        X[i, len(STROKES) + CORN.index(c)] = 1
cls_idx = [CLASSES.index(c) for c in S_CLASS] + [CLASSES.index("corner")] * len(CORN)
G = np.zeros((X.shape[1], len(CLASSES)), np.float32)
G[np.arange(X.shape[1]), cls_idx] = 1
a_ = rng.integers(0, n, CAL_PAIRS)
b_ = rng.integers(0, n, CAL_PAIRS)
keep = a_ != b_
a_, b_ = a_[keep], b_[keep]
A = np.abs(X[a_] - X[b_]) @ G
dist = -np.log(np.clip(LK[a_, b_], 1e-6, None))
wts, _ = nnls(A.astype(float), dist.astype(float))
full_cls = [c for c in CLASSES if not c.endswith("½") and c not in ("corner", "short", "long")]
unit = min(w for c, w in zip(CLASSES, wts) if c in full_cls and w > 0)
cls_bits = {c: (max(1., round(w / unit)) if c in full_cls else max(.5, round(2 * w / unit) / 2))
            for c, w in zip(CLASSES, wts)}
print("salience per class (-log likeness per flip) -> bits: "
      + ", ".join(f"{c} {w:.2f} -> {cls_bits[c]:g}" for c, w in zip(CLASSES, wts)), flush=True)
fbits = np.array([cls_bits[CLASSES[k]] for k in cls_idx])
letter_bits = X @ fbits

# ---- bit distance: shortest paths over the pool
idx = {fs: i for i, fs in enumerate(KEYS)}
rows, cols, vals = [], [], []


def edge(i, fs, w):
    j = idx.get(frozenset(fs))
    if j is not None and j != i:
        rows.append(i)
        cols.append(j)
        vals.append(w)


line_strokes = {}
for k, (key, pcs) in enumerate(STROKES):
    line_strokes.setdefault(key, []).append(k)
for i, fs in enumerate(KEYS):
    st, cs = letters[fs]
    base = set(fs)
    for c in CORN:                                       # corner flip
        edge(i, base ^ {c}, cls_bits["corner"])
    for s in st:                                         # remove a stroke
        edge(i, base - STROKES[s][1], cls_bits[S_CLASS[s]])
    for s in range(len(STROKES)):                        # add a stroke
        if s not in st:
            edge(i, base | STROKES[s][1], cls_bits[S_CLASS[s]])
    for s in st:                                         # move / lengthen / shorten one stroke
        rest = base - STROKES[s][1]
        for t in range(len(STROKES)):
            if t == s or t in st:
                continue
            if STROKES[t][0] == STROKES[s][0]:          # same line: half <-> full
                if STROKES[t][1] & STROKES[s][1]:
                    edge(i, rest | STROKES[t][1], max(.5, abs(cls_bits[S_CLASS[t]] - cls_bits[S_CLASS[s]])))
            elif S_CLASS[t] == S_CLASS[s]:              # parallel, one node step across: a move
                (ux, uy, c0), (vx, vy, c1) = STROKES[s][0], STROKES[t][0]
                if (ux, uy) == (vx, vy) and abs(abs(c0 - c1) - .5) < 1e-6:
                    edge(i, rest | STROKES[t][1], 1.)
GR = csr_matrix((vals, (rows, cols)), shape=(n, n))
BD = dijkstra(GR, directed=False)
far = np.isinf(BD)
if far.any():
    BD[far] = letter_bits[:, None] + letter_bits[None, :]
    print(f"{int(far.sum()) // 2} pairs not connected through the pool: distance = both letters' bits", flush=True)
for p in FP.SYM:                                       # symmetries are bit permutations
    q = [idx[turn(fs, p)] for fs in KEYS]
    assert np.allclose(BD[np.ix_(q, q)], BD), "bit distance not invariant under a symmetry"
iu = np.triu_indices(n, 1)
samp = rng.choice(len(iu[0]), min(len(iu[0]), 400000), replace=False)
sa, sb = iu[0][samp], iu[1][samp]
lk_s, bd_s = LK[sa, sb], BD[sa, sb]
r_bd = spearmanr(bd_s, -np.log(np.clip(lk_s, 1e-6, None))).correlation
HARD = float(np.median(lk_s[np.abs(bd_s - 1) < 1e-9])) if (np.abs(bd_s - 1) < 1e-9).any() else float("nan")
print(f"rank correlation bit distance ~ reader distance: {r_bd:.3f}; 1-bit likeness median {HARD:.3f}", flush=True)

orbit_of = [FP.join(min((sorted(turn(fs, p)) for p in FP.SYM), key=lambda s: FP.join(s))) for fs in KEYS]
sym_of = [[nm for nm, p in zip(FP.SYM_NAMES, FP.SYM) if nm != "identity" and turn(fs, p) == fs] for fs in KEYS]
np.savez_compressed(os.path.join(HERE, "out", "stroke_code.npz"), likeness=LK, bit_distance=BD.astype(np.float32))
out = {"frame": "node", "max_strokes": MAX_STROKES, "features": FP.LETTER_NAMES,
       "strokes": [{"pieces": sorted(s[1]), "class": c} for s, c in zip(STROKES, S_CLASS)],
       "symmetries": dict(zip(FP.SYM_NAMES, FP.SYM)), "sizes": SIZES, "letters": CODES,
       "letter_bits": letter_bits.tolist(), "carrier_only": [FP.join(fs) for fs in carrier],
       "orbit": orbit_of, "symmetric_under": sym_of, "salience": dict(zip(CLASSES, map(float, wts))),
       "class_bits": cls_bits, "bits": {**{f: cls_bits["corner"] for f in CORN}}, "spearman": r_bd,
       "hard_likeness": HARD, "matrices": "stroke_code.npz"}
json.dump(out, open(os.path.join(HERE, "out", "stroke_code.json"), "w"), indent=1, ensure_ascii=False)
print("wrote out/stroke_code.json, out/stroke_code.npz", flush=True)
