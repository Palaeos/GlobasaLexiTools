"""Ranks the vowel-sign codes that may use double dots and double ticks (user, 2026-12-10: "For the vowels, I seek to have
the option to have double dots and double ticks in the design space"; DECISIONS.md). Signs: {dot, tick} x {L, R, LR} = 6 for the
four marked vowels i e o u (a bare, zero sign = dash), every distinct assignment (6P4 = 360). Cost = vowel_code.py's
confusion x co-plausibility cost (whole blocks on one canvas, human reader at 12 / 9 / 7 px, minimal-pair weights of the word
list, ink, neighbour crowding), over ALL 21 onsets of the letter set (CODE_ASSIGN, default out/code_assign_pn2.json), no -n
sign above the line (the scored setup draws -n in the coda position); the worst pair over onsets is reported too. It only
prunes: the best distinct codes are scored by saccades. Single dots stay at V_DOT_R .14; double dots use V_DOT2_R (env, default
.07; run again with .05). Env: V_DOT2_R, TAG. Writes out/vowel_double_rank{TAG}.json (a new file; nothing is overwritten).
Assumption (ink only, CX_W 1e-3 weight): one dot 1, one tick 1.5 (dash + tick), a double tick 2, a double dot 2."""
import ast
import itertools
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
sys.path.insert(0, HERE)
os.environ.setdefault("V_DOT_R", ".14")
import headline_signs as HS                    # noqa: E402
HS.V_DOT_R = float(os.environ["V_DOT_R"])
import feature_params as FP                    # noqa: E402
import human_reader as HR                      # noqa: E402

# the weights, frequencies and bigrams of vowel_code.py (its top part, up to the onset sample), run once without its search
src = open(os.path.join(HERE, "vowel_code.py"), encoding="utf8").read()
tree = ast.parse(src)
stop = next(n.lineno for n in tree.body if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "_ca" for t in n.targets))
ns = {"__name__": "vowel_code_part", "__file__": os.path.join(HERE, "vowel_code.py")}
for node in tree.body:
    if node.lineno < stop:
        exec(compile(ast.Module([node], []), "vowel_code.py", "exec"), ns)
WV, FREQ, BIG, P_N, CX_W, CROWD_W = ns["WV"], ns["FREQ"], ns["BIG"], ns["P_N"], ns["CX_W"], ns["CROWD_W"]
TAG = os.environ.get("TAG", "")
PX_H = [12, 9, 7]
LET = json.load(open(os.environ.get("CODE_ASSIGN", os.path.join(OUT, "code_assign_pn2.json")), encoding="utf8"))["results"][0]["letters"]
ONSETS = [c for c in LET if c != "∅"] + ["∅"]
SIGNS = [None, "dash"] + ["dot-L", "dot-R", "dot-LR", "tick-L", "tick-R", "tick-LR"]


def block(code, v_sign):
    w = FP.width_of(code)
    ls = [[(x * w, y) for x, y in l] for l in FP.realize(code)]
    return ls + [[(x * w, y) for x, y in l] for l in HS.sign_lines(v_sign, None, w)]


def likeness(bls):
    x0, y0, x1, y1 = (-.05, -HS.LIFT - HS.TICK - .05, FP.ASPECT + .05, 1.)
    HR.Y_FRAC = 1. / (y1 - y0)
    ls = [[[((x - x0) / (x1 - x0), (y - y0) / (y1 - y0)) for x, y in l] for l in b] for b in bls]
    out = []
    for h in PX_H:
        w_, h_ = max(4, round((x1 - x0) * h)), max(5, round((y1 - y0) * h))
        M = HR.confusion(ls, [(w_, h_)] * len(ls), w_, h_)
        M = (M + M.T) / 2
        d = np.sqrt(np.diag(M))
        out.append(M / np.outer(d, d))
    return np.mean(out, 0)


SL = np.zeros((len(ONSETS), len(SIGNS), len(SIGNS)))
for k, oc in enumerate(ONSETS):
    SL[k] = likeness([block(LET[oc], s) for s in SIGNS])
    print("onset", oc, flush=True)
MEAN, WORST = SL.mean(0), SL.max(0)
si = {s: k for k, s in enumerate(SIGNS)}
INK = {None: 0., "dash": 1., "dot-L": 1., "dot-R": 1., "dot-LR": 2., "tick-L": 1.5, "tick-R": 1.5, "tick-LR": 2.}
# the 2-bit level on this canvas as vowel_code.py: calibrated there; here the worst pair is reported in absolute likeness and
# as a multiple of the c4 code's own worst pair
PAIRS = [(a, b) for (a, b) in WV if a in "aeiou" and b in "aeiou" or "zero" in (a, b)]


def evaluate(sign):
    mis = 0.
    worst = 0.
    for (v1, v2), wv in WV.items():
        if v1 not in sign or v2 not in sign:
            continue
        mis += wv * MEAN[si[sign[v1]], si[sign[v2]]]
        worst = max(worst, WORST[si[sign[v1]], si[sign[v2]]])
    ink = sum(FREQ[v] * INK[s] for v, s in sign.items() if v in FREQ)
    crowd = sum(f for (v1, v2), f in BIG.items() if v1 in sign and v2 in sign
                and "R" in HS.positions(sign[v1]) and "L" in HS.positions(sign[v2]))
    return mis * 1e3 + CX_W * 1e3 * ink + CROWD_W * 1e3 * crowd, mis, worst, crowd


M6 = SIGNS[2:]
rows = []
for perm in itertools.permutations(M6, 4):
    sign = {"a": None, "zero": "dash", **dict(zip("ieou", perm))}
    c, mis, worst, crowd = evaluate(sign)
    rows.append({"signs": {v: sign[v] for v in "ieou"}, "cost": c, "misreads": mis, "worst_pair_likeness": worst, "crowd": crowd,
                 "double_dot": any(s == "dot-LR" for s in perm), "double_tick": any(s == "tick-LR" for s in perm)})
rows.sort(key=lambda r: r["cost"])
c4 = {"i": "dot-R", "e": "tick-R", "o": "dot-L", "u": "tick-L"}
c4c = evaluate({"a": None, "zero": "dash", **c4})
c4row = {"signs": c4, "cost": c4c[0], "misreads": c4c[1], "worst_pair_likeness": c4c[2], "crowd": c4c[3]}
rank_c4 = 1 + sum(r["cost"] < c4row["cost"] for r in rows)
groups = {"singles only (the 4 single signs)": [r for r in rows if not r["double_dot"] and not r["double_tick"]],
          "double ticks only": [r for r in rows if r["double_tick"] and not r["double_dot"]],
          "double dots only": [r for r in rows if r["double_dot"] and not r["double_tick"]],
          "double dots and double ticks": [r for r in rows if r["double_dot"] and r["double_tick"]]}
print(f"{len(rows)} assignments; c4 cost {c4row['cost']:.4f} worst pair {c4row['worst_pair_likeness']:.2e}, rank {rank_c4}")
for g, rs in groups.items():
    if rs:
        print(f"{g}: {len(rs)} codes, best cost {rs[0]['cost']:.4f}: {rs[0]['signs']} worst pair {rs[0]['worst_pair_likeness']:.2e}")
json.dump({"v_dot_r": HS.V_DOT_R, "v_dot2_r": HS.V_DOT2_R, "onsets": ONSETS, "c4": c4row, "c4_rank": rank_c4,
           "groups": {g: rs[:10] for g, rs in groups.items()}, "all": rows},
          open(os.path.join(OUT, f"vowel_double_rank{TAG}.json"), "w", encoding="utf8"), indent=1, default=float)
print(f"wrote out/vowel_double_rank{TAG}.json")
