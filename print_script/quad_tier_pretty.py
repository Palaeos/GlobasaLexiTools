"""Pool of a finer quadrant tier for code_assign (2026-12-28): the 490,080 half-stroke letters (tier 2) filtered by looks instead of by
best responses under the old search cost (quad_tier_prune.py): kept = awkwardness (letter_beauty, wide or narrow drawing) <= AWK, or <= AWK_ANC
when the letter comes within ANC of an ancestral form of any sound (phoenician.py). Writes OUT (npz: masks, tier) for quad_feature_code.py
KEEP_FILE. Env: AWK 1.2, AWK_ANC 2.2, ANC .25, MAXP 9 (pieces), JOBS 4."""
import os
import sys
from multiprocessing import Pool

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ["FRAME"] = "quads"
import letter_beauty as LB         # noqa: E402
import phoenician as PH            # noqa: E402
import quad_frame as Q             # noqa: E402

E = lambda k, v: float(os.environ.get(k, v))
AWK, AWK_ANC, ANC, MAXP = E("AWK", 1.2), E("AWK_ANC", 2.2), E("ANC", .25), int(E("MAXP", 9))
ms = np.load("/media/paleos/Warehouse2/Language/Claude/quad_reader/letters_t2.npy")
ms = ms[np.array([bin(int(m)).count("1") <= MAXP for m in ms])]
ids = lambda m: [i for i in range(Q.NP) if int(m) >> i & 1]


def awk(m):
    return min(LB.cost(ids(m), .75)[0], LB.cost(ids(m), .45)[0])


if __name__ == "__main__":
    with Pool(int(E("JOBS", 4))) as p:
        a = np.array(p.map(awk, ms, chunksize=2000))
    near = np.where((a > AWK) & (a <= AWK_ANC))[0]
    codes = ["".join(Q.PIECES[i]["name"] for i in ids(ms[k])) for k in near]
    D = np.concatenate([PH.distance(codes[r:r + 4000], list(PH.FORMS))[0].min(0) for r in range(0, len(codes), 4000)])
    keep = np.concatenate([np.where(a <= AWK)[0], near[D <= ANC]])
    print(f"{len(ms)} letters with <= {MAXP} pieces; awkwardness <= {AWK}: {(a <= AWK).sum()}; <= {AWK_ANC} and close to an ancestor: {(D <= ANC).sum()}")
    print("letters by awkwardness limit:", {t: int((a <= t).sum()) for t in (.6, .8, 1., 1.2, 1.5, 2., 2.5)})
    np.savez(os.environ["OUT"], masks=ms[keep].astype(np.int64), tier=2)
