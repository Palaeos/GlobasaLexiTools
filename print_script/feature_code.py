"""The letter space of the spirit as a bitstream (user, 2026-12-08):
  "each bit should be a feature and its variants cannot be used to distinguish minimal pairs"; "add the ring as a
  feature"; "this bitstream should encode the space of letters within a spirit with differences of 1 bit when the two
  letters are practically hard to tell apart"; bar position = "a 1 bit position step"; "symmetries should be bit
  permutations"; "a symmetry should be realized via the bitstream being invariant to a transformation"; "circles should
  be a way of realizing a square".

Features: feature_params.py (one definition for every script): a stroke given by discrete parameters (axis, frame
position, span) = the bits; FRAME=full (default): 8 full strokes L C R stems, T M B bars, P / and N \ diagonals;
FRAME=half: their halves (16). Variants are continuous parameters (trim, inset, slant, round: circles realize
squares), each checked here against the reader: it must stay below one bit of its plain drawing. Every symmetry of
the square is a permutation of the features (derived from the parameters), so a turned or mirrored letter is the same
codeword with its bits permuted; a letter is symmetric under a symmetry exactly when that permutation leaves its
codeword unchanged (sym_of). Orbits under SYM = one shape in its orientations.
A letter = a feature set with >= 2 features (featural onset rule) forming one connected piece (MAX_FEATS caps it).
Bit distance = cheapest path: flip a feature (its bits, from reader salience), or move a stem / bar one position
(L<->C<->R, T<->M<->B) into an empty slot (1 bit). Turning or mirroring is NOT a step (symmetries only permute bits);
how much the reader confuses a letter with its turned forms is reported per orbit (the reader compares turned and
mirrored letters, the b/d/p/q effect) and is in the assignment's misread cost.
Calibration: per-feature salience = non-negative least squares of -log reader likeness on the differing features;
features one symmetry maps onto each other share one weight (sides L R T B, centre lines C M, diagonals P N),
so the bits respect the symmetry; bits = salience / the least salient class, rounded.
Corners (user, 2026-12-08: "vary between curved and sharp corners as extra bits"): 4 corner features (FP.CORNER_OF),
each valid only with its two sides; their bits are calibrated like the stroke classes (class "corner").
Writes out/feature_code.json. Light (~400 letters; reader confusion in Rust at 3 cell sizes).
"""
import heapq
import itertools
import json
import math
import os
import sys

import numpy as np
from scipy.optimize import nnls
from scipy.stats import spearmanr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import human_reader as HR      # noqa: E402

import feature_params as FP   # noqa: E402  (the parameterized features: bits, variants, symmetries)

F = FP.NAMES
SIZES = [(HR.CW, HR.CH), (7, 9), (5, 7)]
SYM_NAMES, SYM = FP.SYM_NAMES, FP.SYM
realize = FP.realize
connected = FP.connected
MAX_FEATS = int(os.environ.get("MAX_FEATS", len(F)))   # cap on features per letter (FRAME=half: the space is 2^16)


# a letter: >= 2 strokes in one piece, writable (FP.valid: corners with their sides, parallel strokes >= GAP apart)
_strokes = lambda c: [f for f in c if f not in FP.CORNER_OF]
# pool cap (inner corners, 2026-12-08: 6571 letters overflowed the reader's memory): strokes count >= 1 bit and corners
# >= 1/2 after calibration, so strokes + corners / 2 is a lower bound on a letter's bits; above the largest complexity
# budget (code_assign: 6 bits, the ring) a letter can never be assigned: lossless. MAX_POOL_BITS=99 keeps all
MAX_POOL_BITS = float(os.environ.get("MAX_POOL_BITS", 6))
codes = [c for k in range(2, min(len(F), MAX_FEATS) + 1) for c in itertools.combinations(F, k)
         if len(_strokes(c)) >= 2 and len(_strokes(c)) + (len(c) - len(_strokes(c))) / 2 <= MAX_POOL_BITS
         and FP.valid(c) and connected(_strokes(c))]
n = len(codes)
order = {f: i for i, f in enumerate(F)}
canon_c = lambda s: tuple(sorted(s, key=order.get))
cidx = {frozenset(c): i for i, c in enumerate(codes)}
turned = lambda c, p: frozenset(p[f] for f in c)
orbit_of = [FP.join(min(canon_c(turned(c, p)) for p in SYM)) for c in codes]
# a letter's symmetries (user, 2026-12-08: "a symmetry should be realized via the bitstream being invariant to a
# transformation"): the symmetries whose bit permutation leaves its codeword unchanged
sym_of = [[nm for nm, p in zip(SYM_NAMES, SYM) if nm != "identity" and turned(c, p) == frozenset(c)] for c in codes]
print(f"{n} letters (>= 2 features, connected) of {2 ** len(F)} feature sets; "
      f"{len(set(orbit_of))} orbits under the 8 symmetries; symmetric letters (codeword invariant under some "
      f"symmetry): {sum(1 for x in sym_of if x)}, by number of symmetries: "
      + ", ".join(f"{k}: {sum(len(x) == k for x in sym_of)}" for k in range(8) if any(len(x) == k for x in sym_of)),
      flush=True)

# narrow drawings (FP.narrow_ok): appended after the base codes as code + "~"; the reader sees them at their width
narrow = [i for i, c in enumerate(codes) if FP.narrow_ok(c)]
base_of = list(range(n)) + narrow
names_all = [FP.join(c) for c in codes] + [FP.join(codes[i]) + "~" for i in narrow]
wids = [FP.ASPECT] * n + [FP.NARROW_W] * len(narrow)
print(f"narrow drawings (width {FP.NARROW_W:g} vs {FP.ASPECT:g}): {len(narrow)} of {n} codes fit", flush=True)
lines_all = [realize(codes[b]) for b in base_of]
N_ = len(names_all)
Ls = []
for w, h in SIZES:
    M_ = HR.confusion(lines_all, [(max(3, round(w * wd / FP.ASPECT)), h) for wd in wids], w, h)
    M_ = (M_ + M_.T) / 2
    d = np.sqrt(np.diag(M_))
    Ls.append(M_ / np.outer(d, d))
LK_ALL = np.mean(Ls, 0)
LK = LK_ALL[:n, :n]

X = np.array([[f in c for f in F] for c in codes], float)
iu = np.triu_indices(n, 1)
lk = LK[iu]
dist = -np.log(np.clip(lk, 1e-6, None))
A = np.abs(X[:, None] - X[None])[iu]
CLASSES = {k: [f for f in F if FP.CLASS_OF[f] == k] for k in ("side", "centre", "quarter", "diagonal", "corner", "inner") if any(FP.CLASS_OF[f] == k for f in F)}
A_cls = np.stack([A[:, [F.index(f) for f in fs]].sum(1) for fs in CLASSES.values()], 1)
wts, _ = nnls(A_cls, dist)
# the bit unit stays the least salient STROKE class (a stroke flip = 1 bit, as before corners existed); corner bits
# (user, 2026-12-08) are rounded to halves: a corner flip is about half as salient as a stroke flip, so the 2-bit
# minimal-pair rule and the Huffman budgets keep their meaning
unit = min(w for k, w in zip(CLASSES, wts) if w > 0 and k not in ("corner", "inner"))
cls_bits = {k: (max(.5, round(2 * w / unit) / 2) if k in ("corner", "inner") else max(1, int(round(w / unit))))
            for k, w in zip(CLASSES, wts)}
bits = {f: cls_bits[k] for k, fs in CLASSES.items() for f in fs}
print("salience per feature class (-log likeness per flip) -> bits:",
      ", ".join(f"{k} {w:.2f} -> {cls_bits[k]}" for k, w in zip(CLASSES, wts)), flush=True)

# bit distance: flips + one-position moves of stems / bars (FP.MOVES: same axis and span, next position)
ALL = [frozenset(c) for k in range(min(len(F), MAX_FEATS + 1) + 1) for c in itertools.combinations(F, k)
       if FP.valid(c)]                                    # paths only through valid sets: a corner goes before its side
AI = {s_: i for i, s_ in enumerate(ALL)}


def steps(s_):
    for f in F:
        t = s_ ^ {f}
        if t in AI:
            yield t, bits[f]
    for f in s_:
        for g in FP.MOVES.get(f, []):
            if g not in s_:
                t = (s_ - {f}) | {g}
                if t in AI:
                    yield t, FP.MOVE_BITS[(f, g)]


def dijkstra(src):
    d = {src: 0}
    pq = [(0, AI[src], src)]
    while pq:
        du, _, u = heapq.heappop(pq)
        if du > d[u]:
            continue
        for v, wv in steps(u):
            if du + wv < d.get(v, 1e9):
                d[v] = du + wv
                heapq.heappush(pq, (du + wv, AI[v], v))
    return d


# all sources at once in scipy (C): inner corners (user, 2026-12-08) make the state graph too big for heapq per code
from scipy.sparse import csr_matrix                      # noqa: E402
from scipy.sparse.csgraph import dijkstra as _sp_dijkstra   # noqa: E402
_r, _c, _w = [], [], []
for _i, _s in enumerate(ALL):
    for _t, _wt in steps(_s):
        _r.append(_i)
        _c.append(AI[_t])
        _w.append(_wt)
_G = csr_matrix((_w, (_r, _c)), shape=(len(ALL), len(ALL)))
_src = [AI[frozenset(c)] for c in codes]
BD = _sp_dijkstra(_G, directed=True, indices=_src)[:, _src]
print(f"bit distances: {len(ALL)} valid feature sets, {len(_w)} steps", flush=True)
for p in SYM:                                         # symmetries are bit permutations: distances are invariant
    q = [cidx[turned(c, p)] for c in codes]
    assert np.array_equal(BD[np.ix_(q, q)], BD)
dbd = BD[iu]
HARD = float(np.median(lk[dbd == 1]))
hard = lk >= HARD
r_bd = spearmanr(dbd, dist).correlation
print(f"rank correlation bit distance ~ reader distance: {r_bd:.3f}", flush=True)
print("likeness by bit distance (median, p90): " + "; ".join(
    f"{k:g}: {np.median(lk[dbd == k]):.3f}, {np.percentile(lk[dbd == k], 90):.3f}" for k in sorted(set(dbd))[:6]))
print(f"hard-to-tell-apart pairs (likeness >= {HARD:.3f}, the 1-bit median) by bit distance: "
      + ", ".join(f"{k:g}: {int((hard & (dbd == k)).sum())}" for k in sorted(set(dbd[hard]))), flush=True)
# variants (continuous parameters, FP.VARIANT_TEST): each drawing of a letter vs its plain drawing, against the
# 1-bit level; a variant must stay below one bit (likeness >= HARD) or it could separate letters. round only
# applies to letters with all four sides (circles realize squares)
var_res = {}
for vn, mag in FP.VARIANT_TEST.items():
    idx_v = [i for i, c in enumerate(codes) if vn != "round" or FP.is_square(c)]
    if len(idx_v) > 120:
        idx_v = list(np.random.default_rng(3).choice(idx_v, 120, replace=False))
    vl = []
    for w, h in SIZES:
        ls = [realize(codes[i]) for i in idx_v] + [realize(codes[i], {vn: mag}) for i in idx_v]
        M_ = HR.confusion(ls, [(w, h)] * len(ls), w, h)
        M_ = (M_ + M_.T) / 2
        d = np.sqrt(np.diag(M_))
        k = len(idx_v)
        vl.append(np.array([M_[i, k + i] / (d[i] * d[k + i]) for i in range(k)]))
    vl = np.mean(vl, 0)
    var_res[vn] = {"magnitude": mag, "letters": len(idx_v), "median": float(np.median(vl)), "min": float(vl.min()),
                   "below_one_bit": bool(np.median(vl) >= HARD)}
    print(f"variant {vn} {mag:g} ({len(idx_v)} letters): likeness to the plain drawing median {np.median(vl):.3f}, "
          f"min {vl.min():.3f} vs the 1-bit level {HARD:.3f} -> "
          f"{'a variant (below one bit)' if np.median(vl) >= HARD else 'ABOVE one bit: not a free variant'}", flush=True)
name = FP.join
sym_pair = np.array([orbit_of[a] == orbit_of[b] for a, b in zip(*iu)])
print(f"pairs within one orbit (a letter and its turned / mirrored form): {int(sym_pair.sum())}, likeness median "
      f"{np.median(lk[sym_pair]):.3f} vs {np.median(lk[~sym_pair]):.4f} across orbits; their bit distance median "
      f"{np.median(dbd[sym_pair]):g}", flush=True)
bad = sorted(((lk[p], dbd[p], name(codes[iu[0][p]]), name(codes[iu[1][p]]), sym_pair[p]) for p in range(len(lk))
              if dbd[p] >= 3 and lk[p] >= HARD), reverse=True)
print(f"misencoded (>= 3 bits apart, still hard to tell apart): {len(bad)}, of them within an orbit "
      f"{sum(b[4] for b in bad)}; top:", [f"{a}/{b} {k:g}b {l:.2f}{' sym' * bool(s)}" for l, k, a, b, s in bad[:12]])

out = {"features": F, "feature_params": {f: {k: v for k, v in d.items()} for f, d in FP.FEATURES.items()}, "classes": CLASSES, "symmetries": dict(zip(SYM_NAMES, SYM)), "sizes": SIZES,
       "frame": FP.FRAME, "variants": var_res,
       "letters": names_all, "widths": wids, "orbit": [orbit_of[b] for b in base_of],
       "symmetric_under": [sym_of[b] for b in base_of],
       "salience": dict(zip(CLASSES, map(float, wts))), "bits": bits, "spearman": r_bd, "hard_likeness": HARD,
       "misencoded": [{"pair": f"{a}/{b}", "bits": float(k), "likeness": round(float(l), 3), "same_orbit": bool(s)}
                      for l, k, a, b, s in bad[:40]],
       "likeness": np.round(LK_ALL, 4).tolist(), "bit_distance": BD[np.ix_(base_of, base_of)].tolist()}
json.dump(out, open(os.path.join(HERE, "out", "feature_code.json"), "w"), indent=1)
print("wrote out/feature_code.json")
