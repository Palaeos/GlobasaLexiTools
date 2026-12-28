import json, sys, numpy as np
def rows(tag):
    d = json.load(open(f"out/saccade_info{tag}.json"))["saccades"]["derivative"]
    return {r["crit"]: np.array(r["per_passage_by_seed"]) for r in d if r["h"] == 13}
a, b = rows(sys.argv[1]), rows(sys.argv[2])
for c in sorted(a):
    k = min(len(a[c]), len(b[c]))
    A, B = a[c][:k], b[c][:k]                 # seeds x passages (counts per passage)
    d = (A - B).mean(0)                        # per-passage diff averaged over seeds
    # bootstrap over passages, scaled to per-100-words via the ratio of means
    sa, sb = A.mean(), B.mean()
    rng = np.random.default_rng(0); n = d.size
    bs = [d[rng.integers(0, n, n)].mean() for _ in range(2000)]
    print(f"{sys.argv[1]} - {sys.argv[2]} crit {c}: mean per-passage diff {d.mean():+.3f} (95% {np.percentile(bs,2.5):+.3f}..{np.percentile(bs,97.5):+.3f}); relative {100*d.mean()/sb:+.1f}% ; seeds {k}")
