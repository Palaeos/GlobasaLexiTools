"""Candidate pruning for a finer quadrant-frame tier (2026-12-27; tier 2 = + half strokes, 490,080 letters: too many for the
dense matrices of quad_feature_code.py / code_assign.py). Streams the tier's stored reader data (quad_reader_build.py) once and
keeps, per onset letter, the codewords that could replace the incumbent's letter in a best-response move:
    cost_i(x) = sum_j W[i, j] LK(x, a_j) + lam freq_i bits(x) + 50 sum_j MP[i, j] (hinge(MIN_BITS - BD) + hinge(SHAPE_MIN - BD))
with a_j the incumbent set (CODE_ASSIGN), LK the reader likeness exactly as quad_feature_code.py computes it (6 transforms, 3 sizes,
symmetrised, diagonal-normalised), BD and bits from the frozen BIT_METRIC=reader maps (out/reader_metric_map.json), W / MP / freq /
budgets from code_assign DUMP_TERMS. Codewords over every non-null budget are dropped first (capacity budgets can only fall when a
tier adds shapes). Kept: the TOP_K best per onset plus every codeword cheaper than the incumbent's own. Crowding, naturalness and
width terms (weights <= .03 against misreads) are left out here, so the pool is generous (TOP_K); code_assign scores the full objective.
Env: TIER (default 2), CODE_ASSIGN (incumbent), TERMS (npz from DUMP_TERMS), TOP_K (default 200), BMAX (default: the largest
non-null budget), OUT (npz: kept masks + narrow flags + per-onset costs). Writes a summary line per onset."""
import json
import os
import sys

import numpy as np
from scipy.special import ndtr
from scipy.stats import norm

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ["FRAME"] = "quads"
import human_reader as HR                      # noqa: E402
import quad_code as QC                         # noqa: E402
import quad_frame as Q                         # noqa: E402
import quad_reader_build as RB                 # noqa: E402

TIER = int(os.environ.get("TIER", 2))
TOP_K = int(os.environ.get("TOP_K", 200))
DIR = RB.DIR
TW = np.array([w for _, w in HR.line_transforms([[(0., 0.), (1., 1.)]])], np.float64)
NOISE = HR.HUMAN_NOISE
rm = json.load(open(os.path.join(HERE, "out", "reader_metric_map.json"), encoding="utf8"))
tm = np.load(os.environ["TERMS"])
LET, freq, W, MP, budget = list(tm["LET"]), tm["freq"], tm["W"], tm["MP"], tm["budget"]
MIN_BITS, SHAPE_MIN, lam = float(tm["min_bits"]), float(tm["shape_min"]), float(tm["lambdas"][-1])
NL = len(LET)
BMAX = float(os.environ.get("BMAX", budget[1:].max()))
basis = RB.load_basis()
PIECES = [p["name"] for p in Q.PIECES]


def mask_of(code):
    return sum(1 << Q.IDX[f + "]"] for f in code.rstrip("~").split("]") if f)


def chunks(t):
    k = 0
    while os.path.exists(fp := os.path.join(DIR, f"tier{t}_{k:05d}.npz")):
        yield np.load(fp)
        k += 1


def bits_of(S):
    """S (n, 3, K) codes as is -> letter bits (frozen blank map), as quad_feature_code.py + code_assign BIT_METRIC=reader."""
    bl = np.zeros(len(S))
    for s, b in enumerate(basis):
        mu, V = b["mean"].astype(np.float64), b["V"].astype(np.float64)
        c = S[:, s].astype(np.float64)
        bl += np.sqrt(np.maximum(0., mu @ mu + 2 * c @ (V @ mu) + (c * c).sum(1))) / 3
    return np.round(2 * np.interp(bl, rm["blank_x"], rm["blank_y"])) / 2


def raw(SA, TB):
    """M[x, y] = sum_t TW[t] Phi(-|S_x - T_t(y)| / (2 noise)) per size: SA (n, 3, K), TB (m, 3, 6, K) -> (3, n, m)."""
    out = np.zeros((3, len(SA), len(TB)))
    for s in range(3):
        a2 = (SA[:, s] ** 2).sum(1)
        for t in range(6):
            Tt = TB[:, s, t]
            d2 = a2[:, None] + (Tt ** 2).sum(1)[None] - 2 * SA[:, s] @ Tt.T
            out[s] += TW[t] * ndtr(-np.sqrt(np.maximum(d2, 0)) / (2 * NOISE))
    return out


def self_raw(S, T):
    return np.stack([sum(TW[t] * ndtr(-np.linalg.norm(S[:, s] - T[:, s, t], axis=1) / (2 * NOISE)) for t in range(6))
                     for s in range(3)])                                              # (3, n)


# the incumbent set: its codewords' stored data (tier 1)
inc = json.load(open(os.environ["CODE_ASSIGN"], encoding="utf8"))["results"][0]["letters"]
want = {c: (mask_of(v), v.endswith("~")) for c, v in inc.items()}
IS, IT = [None] * NL, [None] * NL
for z in chunks(1):
    ms = [int(m) for m in z["masks"]]
    nid = {int(i): k for k, i in enumerate(z["narrow_idx"])}
    for c, (m, nar) in want.items():
        if m in ms:
            i = ms.index(m)
            src = z["Dn"][nid[i]] if nar else z["D"][i]
            IS[LET.index(c)], IT[LET.index(c)] = src[:, 0].astype(np.float64), src.astype(np.float64)
assert all(x is not None for x in IS), "incumbent letters not all in tier 1"
IS, IT = np.stack(IS), np.stack(IT)                       # (NL, 3, K), (NL, 3, 6, K)
Idg = self_raw(IS, IT)                                    # (3, NL)
Ibits = bits_of(IS)


def lk_to_inc(S, T):
    """LK(x, a_j) for codewords (S, T) against the incumbents: symmetrised, diagonal-normalised, mean of 3 sizes."""
    M = (raw(S, IT) + raw(IS, T).transpose(0, 2, 1)) / 2              # (3, n, NL)
    dg = self_raw(S, T)                                                  # (3, n)
    return (M / np.sqrt(dg[:, :, None] * Idg[:, None, :])).mean(0)


def cost(L, b):
    """cost_i(x) for every onset i (rows) and codeword x (cols); +inf where the budget excludes it."""
    BD = np.interp(-2 * norm.ppf(np.clip(L / 2, 1e-300, .5)), rm["pair_x"], rm["pair_y"])          # (n, NL)
    hinge = np.maximum(0., MIN_BITS - BD) + np.maximum(0., SHAPE_MIN - BD)
    Wz, MPz = W.copy(), MP.astype(float)
    np.fill_diagonal(Wz, 0.)
    np.fill_diagonal(MPz, 0.)
    C = Wz @ L.T + lam * freq[:, None] * b[None] + 50. * (MPz @ hinge.T)
    C[b[None] > budget[:, None] + 1e-9] = np.inf
    C[0] = np.inf                                                     # the null onset keeps its ring
    return C


L_inc = lk_to_inc(IS, IT)
own = np.array([cost(L_inc[i:i + 1], Ibits[i:i + 1])[i, 0] for i in range(NL)])
print("incumbent own cost per onset: " + " ".join(f"{c} {v:.5f}" for c, v in zip(LET, own) if np.isfinite(v)), flush=True)

best = [[] for _ in range(NL)]                      # per onset: (cost, mask, narrow)
n_seen = n_bits = 0
for z in chunks(TIER):
    ms = np.array(z["masks"], np.int64)
    for nar, D, idx in ((False, z["D"], np.arange(len(ms))), (True, z["Dn"], np.array(z["narrow_idx"], int))):
        if len(idx) == 0:
            continue
        S = D[:, :, 0].astype(np.float64)
        b = bits_of(S)
        n_seen += len(b)
        ok = b <= BMAX + 1e-9
        n_bits += int(ok.sum())
        if not ok.any():
            continue
        L = lk_to_inc(S[ok], D[ok].astype(np.float64))
        C = cost(L, b[ok])
        mk = ms[idx[ok]]
        for i in range(1, NL):
            fin = np.isfinite(C[i])
            if not fin.any():
                continue
            k = min(TOP_K, int(fin.sum()))
            sel = np.argpartition(C[i], k - 1)[:k] if k < len(C[i]) else np.arange(len(C[i]))
            sel = sel[np.isfinite(C[i][sel])]
            best[i] = sorted(best[i] + [(float(C[i][j]), int(mk[j]), nar) for j in sel])[:max(TOP_K, sum(1 for c_, _, _ in best[i] if c_ < own[i]))]
    n_chunks = globals().get("n_chunks", 0) + 1
    if n_chunks % 50 == 1:
        print(f"  chunk {n_chunks}: {n_seen} codewords, {n_bits} within {BMAX:g} bits", flush=True)

keep = {}
for i in range(1, NL):
    beat = sum(1 for c_, _, _ in best[i] if c_ < own[i])
    print(f"{LET[i]}: own {own[i]:.5f}, best tier-{TIER} {best[i][0][0] if best[i] else float('nan'):.5f}, cheaper than own {beat}", flush=True)
    for c_, m, nar in best[i]:
        keep[(m, nar)] = min(keep.get((m, nar), np.inf), c_)
print(f"tier {TIER}: {n_seen} codewords streamed, {n_bits} within {BMAX:g} bits, kept {len(keep)} "
      f"({len({m for m, _ in keep})} letters)", flush=True)
km = np.array([m for m, _ in keep], np.int64)
kn = np.array([n for _, n in keep], bool)
np.savez(os.environ["OUT"], masks=km, narrow=kn, cost=np.array(list(keep.values())), tier=TIER, top_k=TOP_K,
         incumbent=os.environ["CODE_ASSIGN"])
print(f"wrote {os.environ['OUT']}")
