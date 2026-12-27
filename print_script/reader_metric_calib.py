"""Calibrate BIT_METRIC=reader ONCE on the Full-frame pool where the fitted metric is in use (coordinator, 2026-12-10).
Maps (monotone, isotonic on quantile bins, frozen in out/reader_metric_map.json, never recalibrated per tier):
  pair_x -> pair_y   reader distance D = -2 Phi^-1(likeness / 2) (noise units)  ->  the fitted metric's class-equivalent bit distance
  blank_x -> blank_y a letter's mean descriptor norm over the 3 reading sizes   ->  the fitted metric's class-equivalent letter bits
Input: the fitted metric of the old pool dumped by code_assign (DUMP_METRIC=file BIT_METRIC=fit INNER_CORNERS=0, FRAME full).
Reports the scatter around each map and how many pairs change side at 1.5 bits (and 1, 2).
Env: OLD_METRIC (the dump), INNER_CORNERS=0 (as the fit). Also writes out/feature_code_blank.npz (old pool blank distances)."""
import json
import os
import sys

import numpy as np
from scipy.stats import norm, spearmanr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import feature_params as FP          # noqa: E402
import human_reader as HR            # noqa: E402

OUT = os.path.join(HERE, "out")
fc = json.load(open(os.path.join(OUT, "feature_code.json"), encoding="utf8"))
dump = np.load(os.environ["OLD_METRIC"])
BDf, cb = dump["BD"].astype(float), dump["cbits"].astype(float)
codes = fc["letters"]
assert list(dump["codes"]) == codes
LK = np.array(fc["likeness"], float)
N = len(codes)
SIZES = [(HR.CW, HR.CH), (7, 9), (5, 7)]
fast = HR._fast()
params = HR._params()


def blank_distance(code, wd):
    base = code.rstrip("~")
    lines = FP.realize(FP.parse(base))
    out = []
    for w, h in SIZES:
        wz = max(3, round(w * wd / FP.ASPECT))
        d = HR.desc_with_blobs(fast, lines, float(wz), float(h), float(w), float(h), params)
        out.append(float(np.linalg.norm(d)))
    return float(np.mean(out))


blank = np.array([blank_distance(c, w) for c, w in zip(codes, fc["widths"])])
np.savez(os.path.join(OUT, "feature_code_blank.npz"), blank=blank, codes=np.array(codes))
iu = np.triu_indices(N, 1)
NEAR = float(os.environ.get("NEAR", 1e-3))      # the pairs the fit was made for (bit_fit.py NEAR): far pairs would dominate the map
D = -2 * norm.ppf(np.clip(LK[iu] / 2, 1e-300, .5))
Y = BDf[iu]


def iso(x, y, bins, fine_below=None):
    """Monotone (non-decreasing) map: medians on quantile bins, then pool adjacent violators on the bins. fine_below: the bins
    are quantiles of the pairs below that x (the confusable range, `bins` of them) plus 60 over the far pairs, so the near
    range is not coarsened by the far pairs and the far range is not clamped."""
    if fine_below is None:
        q = np.unique(np.quantile(x, np.linspace(0, 1, bins + 1)))
    else:
        lo = x[x <= fine_below]
        hi = x[x > fine_below]
        q = np.unique(np.concatenate([np.quantile(lo, np.linspace(0, 1, bins + 1)), np.quantile(hi, np.linspace(0, 1, 61))[1:]]))
    k = np.clip(np.searchsorted(q, x, side="right") - 1, 0, len(q) - 2)
    xs = np.array([np.median(x[k == i]) for i in range(len(q) - 1) if (k == i).any()])
    ys = np.array([np.median(y[k == i]) for i in range(len(q) - 1) if (k == i).any()])
    # PAVA on the bins (equal weights)
    vals, wts, xs_ = list(ys), [1.] * len(ys), list(xs)
    i = 0
    blocks = [[v, 1., [x]] for v, x in zip(ys, xs)]
    out = []
    for b in blocks:
        out.append(b)
        while len(out) > 1 and out[-2][0] > out[-1][0]:
            b2, b1 = out.pop(), out.pop()
            w = b1[1] + b2[1]
            out.append([(b1[0] * b1[1] + b2[0] * b2[1]) / w, w, b1[2] + b2[2]])
    X, Yv = [], []
    for v, w, xl in out:
        X += xl
        Yv += [v] * len(xl)
    return np.array(X), np.array(Yv)


DN = float(-2 * norm.ppf(NEAR / 2))                 # reader distance at the NEAR likeness
px, py = iso(D, Y, 300, fine_below=DN)
mp = np.interp(D, px, py)
res = Y - mp
print(f"pair map: {len(px)} knots over D {D.min():.2f}..{D.max():.2f}; Spearman(D, fitted bits) {spearmanr(D, Y)[0]:.3f}")
print(f"residual fitted - mapped: median abs {np.median(np.abs(res)):.2f}, p10/p90 {np.percentile(res, 10):.2f}/{np.percentile(res, 90):.2f} bits")
rep = {"pairs": int(len(Y)), "spearman": float(spearmanr(D, Y)[0]), "resid_mad": float(np.median(np.abs(res))), "sides": {}}
for th in (1., 1.5, 2.):
    a, b = Y < th, mp < th
    rep["sides"][str(th)] = {"fitted_below": int(a.sum()), "mapped_below": int(b.sum()), "change_side": int((a != b).sum()),
                             "fit_below_map_above": int((a & ~b).sum()), "fit_above_map_below": int((~a & b).sum())}
    nr = D <= DN
    rep["sides"][str(th)]["confusable_change_side"] = int(((Y < th) != (mp < th))[nr].sum())
    rep["sides"][str(th)]["confusable_pairs"] = int(nr.sum())
    print(f"   confusable pairs only: {int(((Y < th) != (mp < th))[nr].sum())} of {int(nr.sum())} change side")
    print(f"threshold {th:g} bits: fitted below {int(a.sum())}, mapped below {int(b.sum())}; pairs changing side {int((a != b).sum())} "
          f"({int((a & ~b).sum())} fitted-below now above, {int((~a & b).sum())} fitted-above now below) of {len(Y)}")
near = D <= DN
print(f"confusable pairs (likeness > {NEAR:g}): {int(near.sum())}, residual median abs {np.median(np.abs(res[near])):.2f}, p10/p90 {np.percentile(res[near], 10):.2f}/{np.percentile(res[near], 90):.2f}")
bx, by = iso(blank, cb, 60)
mb = np.round(2 * np.interp(blank, bx, by)) / 2
print(f"letter map: Spearman(blank distance, class-equivalent bits) {spearmanr(blank, cb)[0]:.3f}; mapped bits equal {int((mb == cb).sum())} of {N}, "
      f"within .5 {int((np.abs(mb - cb) <= .5).sum())}, within 1 {int((np.abs(mb - cb) <= 1).sum())}, max |diff| {np.abs(mb - cb).max():g}")
rep["letters"] = {"spearman": float(spearmanr(blank, cb)[0]), "equal": int((mb == cb).sum()), "within1": int((np.abs(mb - cb) <= 1).sum()), "n": N}
json.dump({"pair_x": px.tolist(), "pair_y": py.tolist(), "blank_x": bx.tolist(), "blank_y": by.tolist(), "report": rep,
           "source": "reader_metric_calib.py on out/feature_code.json (Full frame, INNER_CORNERS=0) vs bit_fit.json"},
          open(os.path.join(OUT, "reader_metric_map.json"), "w"), indent=1)
print("wrote out/reader_metric_map.json")
