"""Does a search cost rank the scored letter sets like their saccade counts? (2026-12-28, step "check first" of the running-text
misread cost.) Usage: validate_cost.py eval1.json [eval2.json ...]: code_assign EVAL_FROM outputs over the same sets.
Saccades: out/saccade_info_sm{set}.json (9 and 11 px, .95 / .99, 2 seeds, scoring chunks), averaged after dividing by each
condition's mean. Prints Spearman / Pearson per cost term, with and without the two shuffled control sets, and leave-one-out range."""
import json
import os
import re
import sys

import numpy as np
from scipy.stats import pearsonr, spearmanr

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out")


def saccades(tag):
    d = json.load(open(f"{OUT}/saccade_info_sm{tag}.json"))["saccades"]["derivative"]
    return {(r["h"], r["crit"]): r["saccades_per_100_words"] for r in d}


for path in sys.argv[1:]:
    ev = json.load(open(path))
    tags = [re.search(r"code_assign(.*)\.json", e["spec"]).group(1) for e in ev]
    tags = ["_q1a" if t == "_q1a_ring" else t for t in tags]
    S = [saccades(t) for t in tags]
    keys = sorted(S[0])
    y = np.mean([[s[k] for s in S] / np.mean([s[k] for s in S]) for k in keys], 0)
    real = np.array([not t.startswith("_x") for t in tags])
    obj = np.array([e["objective"] - 50 * e["violations"] for e in ev])
    print(f"== {os.path.basename(path)}: {len(ev)} sets")
    for name, x in [("whole cost", obj)] + [(k, np.array([e[k] for e in ev])) for k in ("pair_misreads", "crowding", "complexity", "width", "nat")]:
        loo = [spearmanr(np.delete(x, i), np.delete(y, i))[0] for i in range(len(x))]
        print(f"  {name:14s} Spearman {spearmanr(x, y)[0]:+.2f} (leave-one-out {min(loo):+.2f}..{max(loo):+.2f}), Pearson {pearsonr(x, y)[0]:+.2f}; "
              f"without controls {spearmanr(x[real], y[real])[0]:+.2f} / {pearsonr(x[real], y[real])[0]:+.2f}")
    if path == sys.argv[1]:
        print("  saccades (relative): " + " ".join(f"{t}{v:.3f}" for v, t in sorted(zip(y, tags))))
