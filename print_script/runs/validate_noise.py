"""Which viewing condition makes letter mix-ups predict saccades? (2026-12-28.) For the scored tier-1 sets: pair cost
sum_ab W[a, b] C[a, b], C = the reader's confusion at noise x m and one reading size (the search used m = 1, mean of 3 sizes, normalised
by the diagonal: near-perfect viewing), W = word list (minimal pairs), ctx (text context) or look (doubt log / p05's own confusion).
Prints Pearson / Spearman with the relative saccade count (9 + 11 px, .95 + .99). Controls = shuffled sets included."""
import glob
import json
import os
import sys

import numpy as np
from scipy.special import ndtr
from scipy.stats import pearsonr, spearmanr

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.environ["FRAME"] = "quads"
import human_reader as HR                      # noqa: E402
import quad_frame as Q                         # noqa: E402
import quad_reader_build as RB                 # noqa: E402

OUT = os.path.join(HERE, "out")
SETS = "_q1b _p05 _p1 _p2 _r025 _r05o _r05s _i9n _q1a _q1c _i5a _i6a _i9b _i9a _x1 _x2".split()
TW = np.array([w for _, w in HR.line_transforms([[(0., 0.), (1., 1.)]])])
LET = json.load(open(f"{OUT}/code_assign_p05.json"))["results"][0]["letters"]
LETS = list(LET)
sets = {t: json.load(open(f"{OUT}/code_assign{'_q1a_ring' if t == '_q1a' else t}.json"))["results"][0]["letters"] for t in SETS}
mask = lambda c: sum(1 << Q.IDX[f + "]"] for f in c.rstrip("~").split("]") if f)
need = {c: (mask(c), c.endswith("~")) for s in sets.values() for c in s.values()}
code = {}
k = 0
while os.path.exists(fp := os.path.join(RB.DIR, f"tier1_{k:05d}.npz")):
    z = np.load(fp)
    at = {int(m): i for i, m in enumerate(z["masks"])}
    nid = {int(i): j for j, i in enumerate(z["narrow_idx"])}
    D, Dn = z["D"], z["Dn"]
    for c, (m, nar) in need.items():
        if m in at:
            code[c] = (Dn[nid[at[m]]] if nar else D[at[m]]).astype(float)      # (3 sizes, 6 transforms, K)
    k += 1
assert len(code) == len(need)


def conf(s, m, sizes):
    X = np.stack([code[s[c]] for c in LETS])
    M = 0
    for z_ in sizes:
        Mz = sum(TW[t] * ndtr(-np.linalg.norm(X[:, None, z_, 0] - X[None, :, z_, t], axis=-1) / (2 * HR.HUMAN_NOISE * m)) for t in range(6))
        Mz = (Mz + Mz.T) / 2
        d = np.sqrt(np.diag(Mz))
        M = M + Mz / np.outer(d, d) / len(sizes)
    return M


def onset_matrix(kind):
    S = np.zeros((21, 21))
    for f in sorted(glob.glob(f"{OUT}/doubt/p05_*.npz")):
        z = np.load(f)
        o = np.array([LETS.index(x) if x in LETS else -1 for x in z["onset"]])
        r = z["rest"]
        M = z[kind] * np.where(r[:, None] == r[None, :], 1., .5)
        ok = o >= 0
        P = np.zeros((len(o), 21))
        P[np.flatnonzero(ok), o[ok]] = 1
        S += P.T @ M @ P
    np.fill_diagonal(S, 0)
    return S + S.T


y = []
for t in SETS:
    y.append([r["saccades_per_100_words"] for r in json.load(open(f"{OUT}/saccade_info_sm{t}.json"))["saccades"]["derivative"]])
y = np.array(y)
y = (y / y.mean(0)).mean(1)
mp = np.loadtxt(f"{OUT}/minimal_pair_matrix.tsv", delimiter="\t", skiprows=1, usecols=range(1, 22), comments=None)
hdr = open(f"{OUT}/minimal_pair_matrix.tsv", encoding="utf8").readline().rstrip("\n").split("\t")[1:]
ix = [hdr.index(c) for c in LETS]
WL = mp[np.ix_(ix, ix)]
CTX, LOOK = onset_matrix("ctx"), onset_matrix("look")
real = np.array([not t.startswith("_x") for t in SETS])
print("size noise |  list        ctx         look        (Pearson/Spearman; look excludes p05-family bias by dividing by p05's confusion)")
for sizes in ((0, 1, 2), (0,), (2,)):
    for m in (1, 1.5, 2, 3, 4, 6):
        C = {t: conf(sets[t], m, sizes) for t in SETS}
        out = []
        for name, W in (("list", WL), ("ctx", CTX), ("look", LOOK / (C["_p05"] + .01 * np.median(C["_p05"])))):
            W = W / W.sum()
            x = np.array([(W * C[t]).sum() for t in SETS])
            out.append(f"{pearsonr(x, y)[0]:+.2f}/{spearmanr(x, y)[0]:+.2f}")
        print(f"{str(sizes):9s} {m:4g} | " + "  ".join(out))
