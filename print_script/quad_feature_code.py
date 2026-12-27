"""feature_code.py for the quadrant-frame letters of one tier (step 6 of the 2026-12-10 plan): the letter space code_assign.py
searches, built from the stored reader data (quad_reader_build.py) instead of drawing every letter again.
Letters: the sharp letters of TIERS (default 1) read from letters_t{t}.npy, plus their narrow drawings (code + "~", FP.narrow_ok).
Likeness: the reader's confusion from the stored 128-dimensional codes, as human_reader.confusion computes it
(sum over the 6 transforms of weight x Phi(-|S_i - D_t(j)| / (2 noise)); symmetrised, normalised by the diagonal, mean of the
3 reading sizes). Bits: calibrated like feature_code.py (NNLS of -log likeness on the feature classes that differ, unit = a full side stem = 1 bit; classes in half bits); bit distance = class bits of the symmetric difference (no moves: the quad frame has none, and in
BIT_METRIC=fit mode only the coarse rule uses it). Writes out/feature_code_quad{TAG}.json and the matrices to READER_DIR.
Env: TIERS, TAG (default _t1), READER_DIR, CHECK (letters compared with the exact reader, default 120). FRAME=quads is set here."""
import json
import os
import sys

import numpy as np
from scipy.optimize import nnls
from scipy.special import ndtr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ["FRAME"] = "quads"
import feature_params as FP                    # noqa: E402
import human_reader as HR                      # noqa: E402
import quad_code as QC                         # noqa: E402
import quad_frame as Q                         # noqa: E402
import quad_reader_build as RB                 # noqa: E402

TIERS = [int(x) for x in os.environ.get("TIERS", "1").split(",")]
TAG = os.environ.get("TAG", "_t1")
DIR = RB.DIR
PIECES = [p["name"] for p in Q.PIECES]
FEATS = PIECES + (["@"] if 4 in TIERS else [])
TW = np.array([w for _, w in HR.line_transforms([[(0., 0.), (1., 1.)]])], np.float64)

# KEEP_FILE (2026-12-27, quad_tier_prune.py): for the tiers in its "tier" field only the kept letters enter (a letter enters with
# both drawings if either was kept); the other tiers enter whole
KEEP = np.load(os.environ["KEEP_FILE"]) if os.environ.get("KEEP_FILE") else None
KEEP_T = {int(KEEP["tier"])} if KEEP is not None else set()
KEEP_M = set(int(m) for m in KEEP["masks"]) if KEEP is not None else set()
masks, D, Dn, nidx_all = [], [], [], []
for t in TIERS:
    lp = os.path.join(DIR, f"letters_t{t}.npy")
    ms = np.load(lp)
    k, n_t = 0, 0
    while os.path.exists(fp := os.path.join(DIR, f"tier{t}_{k:05d}.npz")):
        z = np.load(fp)
        k += 1
        n_t += len(z["masks"])
        sel = np.array([t not in KEEP_T or int(m) in KEEP_M for m in z["masks"]], bool)
        if not sel.any():
            continue
        newpos = np.cumsum(sel) - 1
        off = len(masks)
        masks += [int(x) for x in z["masks"][sel]]
        D.append(z["D"][sel])
        nsel = np.array([sel[int(i)] for i in z["narrow_idx"]], bool)
        Dn.append(z["Dn"][nsel] if len(nsel) else z["Dn"])
        nidx_all += [off + int(newpos[int(i)]) for i, s_ in zip(z["narrow_idx"], nsel) if s_]
    assert n_t == len(ms), f"tier {t} incomplete"
    print(f"tier {t}: {n_t} letters, {sum(1 for _ in ms) if t not in KEEP_T else len(KEEP_M)} entering", flush=True)
D = np.concatenate(D).astype(np.float32)               # (n, 3, 6, K)
Dn = np.concatenate(Dn).astype(np.float32)
# BMAX (2026-12-27): letters whose drawings are all over BMAX bits (frozen BIT_METRIC=reader blank map) leave the space, the ring stays;
# code_assign's budgets (<= the largest non-null budget) never admit them, and the dense matrices stay small
if os.environ.get("BMAX"):
    _rm = json.load(open(os.path.join(HERE, "out", "reader_metric_map.json"), encoding="utf8"))
    _bas = RB.load_basis()

    def _bits(Sx):
        bl = np.zeros(len(Sx))
        for s_, b in enumerate(_bas):
            mu, V = b["mean"].astype(np.float64), b["V"].astype(np.float64)
            c = Sx[:, s_].astype(np.float64)
            bl += np.sqrt(np.maximum(0., mu @ mu + 2 * c @ (V @ mu) + (c * c).sum(1))) / 3
        return np.round(2 * np.interp(bl, _rm["blank_x"], _rm["blank_y"])) / 2

    _bm = float(os.environ["BMAX"])
    _sq = sum(1 << PIECES.index(x) for x in ("[ab]", "[bc]", "[ad]", "[dg]", "[cf]", "[fi]", "[gh]", "[hi]"))
    _ok = (_bits(D[:, :, 0]) <= _bm + 1e-9) | (np.array(masks) == _sq)
    _okn = _bits(Dn[:, :, 0]) <= _bm + 1e-9
    for k_, i in enumerate(nidx_all):
        _ok[i] |= _okn[k_]
    _new = np.cumsum(_ok) - 1
    _nk = [k_ for k_, i in enumerate(nidx_all) if _ok[i]]
    print(f"BMAX {_bm:g}: {int(_ok.sum())} of {len(masks)} letters keep a drawing within it", flush=True)
    masks = [m for m, o in zip(masks, _ok) if o]
    D = D[_ok]
    Dn = Dn[_nk]
    nidx_all = [int(_new[nidx_all[k_]]) for k_ in _nk]
n = len(masks)
base_of = list(range(n)) + nidx_all
codes = [FP.join([PIECES[i] for i in QC.bits(m)]) for m in masks]
names = codes + [codes[i] + "~" for i in nidx_all]
wids = [FP.ASPECT] * n + [FP.NARROW_W] * len(nidx_all)
N = len(names)
print(f"{n} letters + {len(nidx_all)} narrow drawings = {N} codewords", flush=True)

# descriptors per codeword: S (as is) and T (6 transforms) for the 3 sizes
S = np.concatenate([D[:, :, 0], Dn[:, :, 0]]).astype(np.float32)     # (N, 3, K)
T = np.concatenate([D, Dn]).astype(np.float32)                        # (N, 3, 6, K)
LK = np.zeros((N, N), np.float32)
noise = HR.HUMAN_NOISE
for s in range(3):
    Ms = np.zeros((N, N), np.float32)
    a2 = (S[:, s] ** 2).sum(1)
    for t in range(6):
        Tt = T[:, s, t]
        b2 = (Tt ** 2).sum(1)
        for r in range(0, N, 1000):
            d2 = a2[r:r + 1000, None] + b2[None] - 2 * S[r:r + 1000, s] @ Tt.T
            Ms[r:r + 1000] += TW[t] * ndtr(-np.sqrt(np.maximum(d2, 0)) / (2 * noise))
    Ms = (Ms + Ms.T) / 2
    dg = np.sqrt(np.diag(Ms))
    LK += Ms / np.outer(dg, dg) / 3
print("likeness done", flush=True)

# check against the exact reader (Rust, full descriptors) on a sample: the streamed (projected) values vs the dense ones
rng = np.random.default_rng(1)
chk = rng.choice(n, min(int(os.environ.get("CHECK", 120)), n), replace=False)
ex = np.zeros((len(chk), len(chk)))
for w, h in RB.SIZES:
    ls = [Q.realize(QC.bits(masks[i]), False) for i in chk]
    ls = [[[tuple(p) for p in l] for l in g] for g in ls]
    M_ = HR.confusion(ls, [(w, h)] * len(ls), w, h)
    M_ = (M_ + M_.T) / 2
    d = np.sqrt(np.diag(M_))
    ex += M_ / np.outer(d, d) / 3
st = LK[np.ix_(chk, chk)]
off = ~np.eye(len(chk), dtype=bool)
print(f"streamed vs dense likeness on {len(chk)} letters: max abs diff {np.abs(st - ex)[off].max():.2e}, "
      f"max relative on pairs > 1e-3 {(np.abs(st - ex) / np.maximum(ex, 1e-9))[off & (ex > 1e-3)].max():.2e}", flush=True)

# bits: classes of the pieces
fi = {f: k for k, f in enumerate(FEATS)}
X = np.zeros((n, len(FEATS)), np.float32)
for i, m in enumerate(masks):
    for b in QC.bits(m):
        X[i, b] = 1.
CL = sorted({FP.CLASS_OF[f] for f in PIECES})
colcls = np.array([CL.index(FP.CLASS_OF[f]) if f in PIECES else -1 for f in FEATS])
pi = rng.integers(0, n, (400000, 2))
pi = pi[pi[:, 0] != pi[:, 1]]
dist = -np.log(np.clip(LK[pi[:, 0], pi[:, 1]], 1e-6, None))
Ad = np.abs(X[pi[:, 0]] - X[pi[:, 1]])
A_cls = np.stack([Ad[:, colcls == c].sum(1) for c in range(len(CL))], 1)
wts, _ = nnls(A_cls, dist)
unit = 2 * wts[CL.index("side")]          # a full side stem (two halves) = 1 bit, as in feature_code.py, so MIN_BITS / CX_TOP keep their meaning
cls_bits = {c: max(.5, round(2 * w / unit) / 2) for c, w in zip(CL, wts)}
bits = {f: (cls_bits[FP.CLASS_OF[f]] if f in PIECES else 0) for f in FEATS}
if os.environ.get("BITS_FROM"):          # 2026-12-27: later tiers keep tier 1's class bits (coarse rule), no refit per tier
    _bf = json.load(open(os.environ["BITS_FROM"], encoding="utf8"))["bits"]
    print("class bits from", os.environ["BITS_FROM"], "(refit would give:", {c: cls_bits[c] for c in CL}, ")", flush=True)
    bits = {f: _bf.get(f, 0) for f in FEATS}
print("salience per class -> bits:", ", ".join(f"{c} {w:.2f} -> {cls_bits[c]}" for c, w in zip(CL, wts)), flush=True)
bv = np.array([bits[f] for f in FEATS], np.float32)
BDm = np.zeros((N, N), np.float32)
Xb = np.concatenate([X, X[nidx_all]])
for r in range(0, N, 500):
    BDm[r:r + 500] = (np.abs(Xb[r:r + 500, None, :] - Xb[None]) * bv).sum(2)
sym = {nm: {f: (p[f] if f in FEATS else f) for f in FEATS} for nm, p in zip(FP.SYM_NAMES, FP.SYM)}
orb = {}
orbit = []
for i in range(n):
    fs = frozenset(PIECES[b] for b in QC.bits(masks[i]))
    key = min(tuple(sorted(FEATS.index(p[f]) for f in fs)) for p in sym.values())
    orbit.append(orb.setdefault(key, len(orb)))
orbit = orbit + [orbit[i] for i in nidx_all]
sq = sum(1 << PIECES.index(x) for x in ("[ab]", "[bc]", "[ad]", "[dg]", "[cf]", "[fi]", "[gh]", "[hi]"))
assert sq in set(masks)
ring = FP.join([PIECES[i] for i in QC.bits(sq)])
mp = os.path.join(DIR, f"matrices_quad{TAG}.npz")
# distance of each codeword's descriptor from the blank canvas (BIT_METRIC=reader letter bits): |mean + V^T c| from the stored code c
basis = RB.load_basis()
blank = np.zeros(N)
for s_, b in enumerate(basis):
    mu, V = b["mean"].astype(np.float64), b["V"].astype(np.float64)
    c = S[:, s_].astype(np.float64)
    blank += np.sqrt(np.maximum(0., mu @ mu + 2 * c @ (V @ mu) + (c * c).sum(1))) / 3
exact = []
for i in chk[:40]:
    g = RB.glyph(masks[i])
    exact.append(np.mean([np.linalg.norm(np.asarray(RB.fast.reader_descs([g], [(float(w), float(h))], float(w), float(h), RB.PARAMS, 1)[0], np.float64)) for w, h in RB.SIZES]))
print(f"blank distance from the stored codes vs exact on 40 letters: max rel diff {np.max(np.abs(blank[chk[:40]] - exact) / np.array(exact)):.2e}", flush=True)
np.savez(mp, likeness=LK, bit_distance=BDm, blank=blank)
out = {"features": FEATS, "classes": {c: [f for f in PIECES if FP.CLASS_OF[f] == c] for c in CL}, "symmetries": sym, "sizes": RB.SIZES,
       "frame": "quads", "letters": names, "widths": wids, "orbit": orbit, "bits": bits, "carrier_only": [ring], "ring": ring,
       "matrices": mp, "source": f"quad_feature_code.py, tiers {TIERS}, reader data {DIR}"}
json.dump(out, open(os.path.join(HERE, "out", f"feature_code_quad{TAG}.json"), "w"), indent=1)
print(f"wrote out/feature_code_quad{TAG}.json, {mp}; ring {ring}; orbits {len(set(orbit))}")
