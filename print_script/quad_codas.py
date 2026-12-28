"""Codas l r m s of a quadrant letter set as simplified forms of their onsets (user, 2026-12-27), drawn in the coda box (y .4..1).
Candidates per coda: every codeword of the pool (tier 1; FEATURE_CODE + MIS_LK = another) made of some of the onset's own pieces (or all of them), at most 3 pen strokes. Joint
choice of the four: awkwardness (letter_beauty) + share of the onset left out + strokes, with the hard-viewing likeness of the pairs (and to
the -n bar) as a cost. usage: quad_codas.py qap_tag new_tag   (writes out/tejameskri_v3_qap{new_tag}.json)"""
import itertools
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("FRAME", "quads")
import feature_params as FP       # noqa: E402
import letter_beauty as LB        # noqa: E402
import quad_frame as Q            # noqa: E402

DROP_W, STROKE_W, LIKE_W = 1., .15, float(os.environ.get("LIKE_W", 40))
CODES = json.load(open(os.environ.get("FEATURE_CODE", f"{HERE}/out/feature_code_quad_t1.json")))["letters"]
LK = np.load(os.environ.get("MIS_LK", "/media/paleos/Warehouse2/Language/Claude/quad_hard_t1.npy"), mmap_mode="r")
ids = lambda c: frozenset(Q.IDX[f + "]"] for f in c.rstrip("~").split("]") if f)
IDS = [ids(c) for c in CODES]
WIDE = [i for i, c in enumerate(CODES) if not c.endswith("~")]
length = lambda s: sum(np.hypot((Q.PIECES[i]["pts"][0][0] - Q.PIECES[i]["pts"][-1][0]) * .75, Q.PIECES[i]["pts"][0][1] - Q.PIECES[i]["pts"][-1][1]) for i in s)
tag, new = sys.argv[1:3]
d = json.load(open(f"{HERE}/out/tejameskri_v3_qap{tag}.json"))
stem = frozenset((Q.IDX["[be]"], Q.IDX["[eh]"]))
bar = next((i for i in WIDE if IDS[i] == stem), None)
print("the -n bar in the pool:", bar is not None)
cand = {}
for c in "lrms":
    on = ids(d["assignment"][c])
    cand[c] = [(i, LB.cost(IDS[i], .55)[0] + DROP_W * (1 - length(IDS[i]) / length(on)) + STROKE_W * Q.pen_strokes(list(IDS[i])))
               for i in WIDE if IDS[i] <= on and IDS[i] != stem and Q.pen_strokes(list(IDS[i])) <= 3]
    if not cand[c]:
        sys.exit(f"no simplified form of {c} = {d['assignment'][c]} in the pool")
like = lambda i, j: LIKE_W * float(LK[i, j])
best = min(itertools.product(*cand.values()), key=lambda s: sum(x[1] for x in s) + sum(1e3 if a[0] == b[0] else like(a[0], b[0]) for a, b in itertools.combinations(s, 2))
           + (sum(like(a[0], bar) for a in s) if bar is not None else 0))
for c, (i, v) in zip("lrms", best):
    d["coda"]["forms"][c] = {"of_shape": CODES[i], "lines": [[[x, .4 + .6 * y] for x, y in l] for l in FP.realize(CODES[i])]}
    print(f"  -{c}: {CODES[i]} of onset {d['assignment'][c]} (cost {v:.2f}, {len(cand[c])} candidates)")
d["method"] += "; codas = simplified onsets (quad_codas.py)"
json.dump(d, open(f"{HERE}/out/tejameskri_v3_qap{new}.json", "w"), indent=1, ensure_ascii=False)
