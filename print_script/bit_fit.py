"""Design the letter bitstream's distance so that it predicts the reader (user, 2026-12-08: "the bits should be designed
so that bit distance predicts reader distance well. The goal is to encode simple letters with few bits"; "mere run
length encoding could be the wrong metric due to biases from how the letters are encoded as bitstreams").

Why not Hamming: the human reader (human_reader.py) confuses glyphs as Phi(-|dS| / 2 sigma), dS the difference of
descriptors that are SUMS of per-feature blobs in orientation / curve / end / junction channels. So its squared
distance is a quadratic form in the signed feature difference delta (+1 only in a, -1 only in b):
    d^2(a, b) = delta^T G delta        (G: feature-by-feature overlap; Hamming keeps only G's diagonal)
Features that land in the same channel near each other partly cancel (a shoulder changing sides, a side jumping
across), which no per-feature bit count can express. Measured on the pool (2026-12-08), rank agreement with the
reader on pairs with likeness > 1e-3 (the ones that can be confused), held out: stored bit distance 0.16, class bits
modulo symmetry 0.55, best additive fit (+ moves, junction or skeleton-count terms) 0.57-0.58, quadratic form 0.69.

The bitstream keeps its features (bits = which features a letter has); its DISTANCE becomes
    bits(a, b) = min over symmetries s of  delta(a, s(b))^T G delta(a, s(b)) + c_s      (c_s >= 0: that turn's cost)
in units where the least salient full stroke alone = 1 bit, and a letter's bits = its distance from the blank
(a^T G a): simple letters keep few bits. G is fitted (least squares, alternating with each pair's best symmetry) on
reader d^2 of the confusable pairs (likeness > NEAR) and projected to positive semidefinite (a true squared distance).
METRIC=additive: the per-feature (Hamming) fit, for comparison. Writes out/bit_fit.json (code_assign BIT_METRIC=fit).
"""
import json
import os
import sys

import numpy as np
import scipy.optimize
import scipy.stats

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
sys.path.insert(0, HERE)
import feature_params as FP           # noqa: E402

NEAR = float(os.environ.get("NEAR", 1e-3))          # pairs that can be confused: likeness above this
METRIC = os.environ.get("METRIC", "quad")
ITERS = 8
rng = np.random.default_rng(5)

fc = json.load(open(os.environ.get("FEATURE_CODE", os.path.join(OUT, "feature_code.json")), encoding="utf8"))   # FEATURE_CODE: another candidate file
L_all, F = fc["letters"], list(fc["features"])
keep = [i for i, c in enumerate(L_all) if not c.endswith("~")]      # narrow drawings: a width choice, not bits
codes = [L_all[i] for i in keep]
fi = {f: k for k, f in enumerate(F)}
NF = len(F)
A = np.zeros((len(codes), NF), np.float32)
for i, c in enumerate(codes):
    for f in FP.parse(c):
        A[i, fi[f]] = 1.
SYM_NAMES = list(fc["symmetries"])
SYM = [np.array([fi[p[f]] for f in F]) for p in fc["symmetries"].values()]
NS = len(SYM)
if "matrices" in fc:                                  # quadrant-frame letter spaces keep their matrices in an npz (quad_feature_code.py)
    _mz = np.load(fc["matrices"] if os.path.isabs(fc["matrices"]) else os.path.join(os.path.dirname(os.environ.get("FEATURE_CODE", "")), fc["matrices"]))
    _LKa, _BDa = _mz["likeness"], _mz["bit_distance"]
else:
    _LKa, _BDa = np.array(fc["likeness"], float), np.array(fc["bit_distance"], float)
LK = np.clip(_LKa[np.ix_(keep, keep)].astype(float), 1e-12, 1.)
D = -2 * scipy.stats.norm.ppf(LK / 2)                 # the reader's own distance (noise units)
BD = _BDa[np.ix_(keep, keep)].astype(float)

iu = np.triu_indices(len(codes), 1)
near = LK[iu] > NEAR
ni, nj = iu[0][near], iu[1][near]
MAX_PAIRS = int(os.environ.get("MAX_PAIRS", 0))      # quadrant frames: millions of confusable pairs; a random subset of this many (0 = all)
if MAX_PAIRS and len(ni) > MAX_PAIRS:
    _s = np.sort(rng.choice(len(ni), MAX_PAIRS, replace=False))
    ni, nj = ni[_s], nj[_s]
perm = rng.permutation(len(ni))
half = len(ni) // 2
fit_i, fit_j, te_i, te_j = ni[perm[:half]], nj[perm[:half]], ni[perm[half:]], nj[perm[half:]]
del iu, near
print(f"{len(codes)} letters, {NF} features, {len(ni)} confusable pairs (likeness > {NEAR:g}): half fit, half test",
      flush=True)
QA, QB = np.triu_indices(NF)
QM = np.where(QA == QB, 1., 2.).astype(np.float32)


def cols(a, b, k, metric):
    """Design rows for pairs (a, b) under symmetry k: quadratic (or |delta|) terms + symmetry one-hot."""
    dl = A[a] - A[b][:, SYM[k]]
    T = dl[:, QA] * dl[:, QB] * QM if metric == "quad" else np.abs(dl)
    S = np.zeros((len(a), NS - 1), np.float32)
    if k:
        S[:, k - 1] = 1.
    return np.concatenate([T, S], 1)


def dist(a, b, v, metric, chunk=200000):
    out, arg = [], []
    for s in range(0, len(a), chunk):
        ds = np.stack([cols(a[s:s + chunk], b[s:s + chunk], k, metric) @ v for k in range(NS)])
        out.append(ds.min(0))
        arg.append(ds.argmin(0))
    return np.concatenate(out), np.concatenate(arg)


y = (D[fit_i, fit_j] ** 2).astype(np.float64)
arg = np.zeros(len(fit_i), int)
for it in range(ITERS):
    Z = np.concatenate([cols(fit_i[arg == k], fit_j[arg == k], k, METRIC) for k in range(NS)]).astype(np.float64)
    yy = np.concatenate([y[arg == k] for k in range(NS)])
    v = np.linalg.lstsq(Z, yy, rcond=None)[0] if METRIC == "quad" else scipy.optimize.nnls(Z, yy)[0]
    del Z
    _, arg = dist(fit_i, fit_j, v, METRIC)
nq = len(QA) if METRIC == "quad" else NF
if METRIC == "quad":
    G = np.zeros((NF, NF))
    G[QA, QB] = v[:nq]
    G = G + G.T - np.diag(np.diag(G))
    ev, V = np.linalg.eigh(G)
    print(f"G eigenvalues {ev.min():.2f} .. {ev.max():.2f}: projected to positive semidefinite", flush=True)
    G = (V * np.maximum(ev, 0)) @ V.T
    v[:nq] = G[QA, QB]
else:
    G = np.diag(v[:NF])
sc = np.concatenate([[0.], np.maximum(0., v[nq:])])
v[nq:] = sc[1:]
unit = min(G[fi[f], fi[f]] for f in F if FP.CLASS_OF[f] not in ("corner", "inner"))    # least salient full stroke
if FP.FRAME in FP.QUAD_FRAMES:        # the pieces are halves: a full side stem (two side pieces) = 1 bit, as in the other frames
    unit = 2 * float(np.mean([G[fi[f], fi[f]] for f in F if FP.CLASS_OF[f] == "side"]))


def rank(p, a, b):
    lk = LK[a, b]
    return (float(scipy.stats.spearmanr(p, -np.log(lk))[0]),
            float(scipy.stats.spearmanr(p[lk > 1e-2], -np.log(lk[lk > 1e-2]))[0]))


cls = np.concatenate([[fc["bits"][f] for f in F], np.zeros(NS - 1)])
r_cls = rank(dist(te_i, te_j, cls, "additive")[0], te_i, te_j)
r_bd = rank(BD[te_i, te_j], te_i, te_j)
r_fit = rank(dist(te_i, te_j, v, METRIC)[0], te_i, te_j)
print(f"held-out rank agreement with the reader (likeness > {NEAR:g} | > 1e-2):\n"
      f"  stored bit distance          {r_bd[0]:.3f} | {r_bd[1]:.3f}\n"
      f"  class bits mod symmetry      {r_cls[0]:.3f} | {r_cls[1]:.3f}\n"
      f"  fitted ({METRIC:8})           {r_fit[0]:.3f} | {r_fit[1]:.3f}", flush=True)
bits_blank = {c: float(A[i] @ G @ A[i] / unit) for i, c in enumerate(codes)}
own = {f: round(float(G[k, k] / unit), 3) for k, f in enumerate(F)}
dg = np.sqrt(np.maximum(np.diag(G), 1e-12))
C = G / np.outer(dg, dg)
ov = sorted(((float(C[a, b]), F[a], F[b]) for a in range(NF) for b in range(a + 1, NF)), key=lambda t: -abs(t[0]))[:10]
print("a feature alone (bits): " + "  ".join(f"{f} {b:g}" for f, b in sorted(own.items(), key=lambda t: -t[1])), flush=True)
print("largest overlaps (+: they partly cancel when one replaces the other): "
      + ", ".join(f"{a}/{b} {c:+.2f}" for c, a, b in ov), flush=True)
print("symmetry costs (bits): " + "  ".join(f"{n} {c / unit:.2f}" for n, c in zip(SYM_NAMES, sc)), flush=True)
_sb = sorted(bits_blank.items(), key=lambda t: t[1])
print("simplest letters (bits): " + "  ".join(f"{c} {b:.2f}" for c, b in _sb[:12]), flush=True)
res = {"metric": METRIC, "near": NEAR, "features": F, "G": G.tolist(), "symmetries": SYM_NAMES,
       "symmetry_cost": sc.tolist(), "unit": float(unit), "feature_bits": own,
       "held_out": {"stored_bit_distance": r_bd, "class_bits_mod_symmetry": r_cls, "fitted": r_fit},
       "n_pairs": int(len(ni))}
_tag = "" if METRIC == "quad" else "_" + METRIC
_outp = os.environ.get("BIT_FIT_OUT", os.path.join(OUT, f"bit_fit{_tag}.json"))   # BIT_FIT_OUT: write elsewhere (never overwrite the fit in use)
json.dump(res, open(_outp, "w", encoding="utf8"), indent=1)
print(f"wrote {_outp}", flush=True)
