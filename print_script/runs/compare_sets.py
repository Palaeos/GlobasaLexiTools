"""Paired comparison of letter sets by saccades. compare_sets.py PREFIX BASE SET...: out/saccade_info{PREFIX}{SET}.json; bootstrap over passages."""
import json
import os
import sys

import numpy as np

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out")
pre, base, sets = sys.argv[1], sys.argv[2], sys.argv[3:]
R = {}
for t in [base] + sets:
    for r in json.load(open(f"{OUT}/saccade_info{pre}{t}.json"))["saccades"]["derivative"]:
        R[t, r["h"], r["crit"]] = (r["saccades_per_100_words"], np.array(r["per_passage_by_seed"]).mean(0))
conds = sorted({k[1:] for k in R})
for t in [base] + sets:
    cells, ds = [], []
    for h, c in conds:
        v, x = R[t, h, c]
        ds.append((x - R[base, h, c][1]) / R[base, h, c][1].mean())
        cells.append(f"{h}px/{c}: {v:.1f} ({100 * ds[-1].mean():+.1f}%)")
    d = np.mean(ds, 0)
    g = np.random.default_rng(0)
    bs = [d[g.integers(0, len(d), len(d))].mean() for _ in range(2000)]
    print(f"{t:7s} " + "  ".join(cells) + f"  | mean {100 * d.mean():+.1f}% ({100 * np.percentile(bs, 2.5):+.1f}..{100 * np.percentile(bs, 97.5):+.1f})")
