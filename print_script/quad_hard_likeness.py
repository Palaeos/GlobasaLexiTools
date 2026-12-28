"""Likeness of quadrant-frame letters under hard viewing (2026-12-28): the reader's confusion at noise x NOISE_M (default 2) and the
smallest reading size (5 x 7 px), symmetrised and diagonal-normalised, for the codewords of FEATURE_CODE in their order. The mean over
sizes at noise x 1 (quad_feature_code.py "likeness") is near-perfect viewing and does not predict saccades; this one does
(runs/validate_noise.py). Output: OUT (npy, float32)."""
import json
import os
import sys

import numpy as np
from scipy.special import ndtr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ["FRAME"] = "quads"
import human_reader as HR                      # noqa: E402
import quad_frame as Q                         # noqa: E402
import quad_reader_build as RB                 # noqa: E402

M = float(os.environ.get("NOISE_M", 2))
names = json.load(open(os.environ["FEATURE_CODE"], encoding="utf8"))["letters"]
want = {}
for i, c in enumerate(names):
    want.setdefault(sum(1 << Q.IDX[f + "]"] for f in c.rstrip("~").split("]") if f), []).append((i, c.endswith("~")))
X = None
for t in [int(v) for v in os.environ.get("TIERS", "1").split(",")]:
    k = 0
    while os.path.exists(fp := os.path.join(RB.DIR, f"tier{t}_{k:05d}.npz")):
        z = np.load(fp)
        nid = {int(i): j for j, i in enumerate(z["narrow_idx"])}
        D, Dn = z["D"][:, 2], z["Dn"][:, 2]
        if X is None:
            X, seen = np.zeros((len(names),) + D.shape[1:], np.float32), np.zeros(len(names), bool)
        for r, m in enumerate(z["masks"]):
            for i, nar in want.get(int(m), ()):
                X[i], seen[i] = Dn[nid[r]] if nar else D[r], True
        k += 1
assert seen.all(), "codewords without reader data"
TW = [w for _, w in HR.line_transforms([[(0., 0.), (1., 1.)]])]
n = len(names)
L = np.zeros((n, n), np.float32)
a2 = (X[:, 0] ** 2).sum(1)
for t, w in enumerate(TW):
    b2 = (X[:, t] ** 2).sum(1)
    for r in range(0, n, 1000):
        L[r:r + 1000] += w * ndtr(-np.sqrt(np.maximum(a2[r:r + 1000, None] + b2[None] - 2 * X[r:r + 1000, 0] @ X[:, t].T, 0)) / (2 * HR.HUMAN_NOISE * M))
L = (L + L.T) / 2
d = np.sqrt(np.diag(L))
L /= np.outer(d, d)
np.save(os.environ["OUT"], L)
print(f"wrote {os.environ['OUT']} {L.shape}, noise x {M:g}; median likeness {np.median(L):.4f}")
