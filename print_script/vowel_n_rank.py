"""-n signs that do not crowd the vowel marks (user, 2026-12-10), searched jointly with the vowel signs (single and double marks).
Families (headline_signs.py): the controls tick / blob / caret / pen dot (-n above at x .9, vowel signs squeezed to .55), and the new
down (stroke hanging below the line), ring (hollow circle), chev (downward chevron), diag (short slanted stroke) and fused (-n
changes the vowel's own sign: ticks hang down, filled dots become rings, a + n = a down tick; no squeeze).
For every vowel code x family: whole blocks (onset letter + signs, human reader at 12 / 9 / 7 px, as vowel_code.py), likeness over ALL
21 onsets (worst and mean) for: (a) vowel vs vowel, without and with -n (minimal-pair weights WV); (b) each vowel with vs without
-n (WN); (c) a + n against every single vowel sign and the zero sign. HARD1 = median likeness of letter pairs exactly 1 bit apart on
the same canvas (the "1-bit level"): a pair at or above it is as confusable as a one-bit difference. Also the clear distance
between the -n mark and the nearest vowel mark on a wide (.75) and a narrow (.45) letter. Env: V_DOT2_R (default .07), TAG.
Writes out/vowel_n_rank{TAG}.json (new file)."""
import ast
import itertools
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
sys.path.insert(0, HERE)
os.environ.setdefault("V_DOT2_R", ".07")
os.environ.setdefault("V_DOT_R", ".14")
import headline_signs as HS                    # noqa: E402
HS.V_DOT_R = float(os.environ["V_DOT_R"])
import feature_params as FP                    # noqa: E402
import human_reader as HR                      # noqa: E402

src = open(os.path.join(HERE, "vowel_code.py"), encoding="utf8").read()
tree = ast.parse(src)
stop = next(n.lineno for n in tree.body if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "_ca" for t in n.targets))
ns = {"__name__": "vowel_code_part", "__file__": os.path.join(HERE, "vowel_code.py")}
for node in tree.body:
    if node.lineno < stop:
        exec(compile(ast.Module([node], []), "vowel_code.py", "exec"), ns)
WV, WN, FREQ, P_N = ns["WV"], ns["WN"], ns["FREQ"], ns["P_N"]
TAG = os.environ.get("TAG", "")
PX_H = [12, 9, 7]
LET = json.load(open(os.path.join(OUT, "code_assign_pn2.json"), encoding="utf8"))["results"][0]["letters"]
ONSETS = list(LET)
SIGNS = [None, "dash", "dot-L", "dot-R", "dot-LR", "tick-L", "tick-R", "tick-LR"]
FAMILIES = [None, "mid", "midring", "midchev", "middiag", "middown", "tick", "blob"]   # centre marks; squeezed tick / blob = controls
CONTROLS = {"tick", "blob"}
STATES = [(s, n) for s in SIGNS for n in FAMILIES]
SI = {st: k for k, st in enumerate(STATES)}
Y0 = -HS.LIFT - HS.TICK - .05


def block(code, v_sign, n_sign):
    w = FP.width_of(code)
    ls = [[(x * w, y) for x, y in l] for l in FP.realize(code)]
    return ls + [[(x * w, y) for x, y in l] for l in HS.sign_lines(v_sign, n_sign, w)]


def likeness(bls):
    x0, y0, x1, y1 = (-.05, Y0, FP.ASPECT + .05, 1.)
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


# the 1-bit level on this canvas
fc = json.load(open(os.path.join(OUT, "feature_code.json"), encoding="utf8"))
BD = np.array(fc["bit_distance"])
L_all = fc["letters"]
rng = np.random.default_rng(7)
p1 = [(a, b) for a, b in zip(*np.triu_indices(len(L_all), 1)) if BD[a, b] == 1 and not L_all[a].endswith("~") and not L_all[b].endswith("~")]
p1 = [p1[i] for i in rng.choice(len(p1), min(200, len(p1)), replace=False)]
l1 = []
for s in range(0, len(p1), 50):
    ch = p1[s:s + 50]
    Lk = likeness([block(L_all[i], None, None) for p in ch for i in p])
    l1 += [Lk[2 * k, 2 * k + 1] for k in range(len(ch))]
HARD1 = float(np.median(l1))
print(f"1-bit level on the block canvas: {HARD1:.3e}", flush=True)

SL = np.zeros((len(ONSETS), len(STATES), len(STATES)))
for k, oc in enumerate(ONSETS):
    SL[k] = likeness([block(LET[oc], s, n) for s, n in STATES])
    print("onset", oc, flush=True)


def _dist(A, B):
    """Clear distance between two sets of polylines (blobs = discs)."""
    def prim(l):
        if HR.is_blob(l):
            return [(l[0], l[0])], HR.blob_radius(l)
        return list(zip(l, l[1:])) or [(l[0], l[0])], 0.
    best = 9.
    for a in A:
        sa, ra = prim(a)
        for b in B:
            sb, rb = prim(b)
            for p in sa:
                for q in sb:
                    best = min(best, HR_seg(p[0], p[1], q[0], q[1]) - ra - rb)
    return best


def HR_seg(a, b, c, d):
    import feature_params as _f
    return _f._seg_dist(a, b, c, d)


def clear(sign, fam, w):
    if fam == "fused" or sign in (None, "dash") and False:
        return None
    nm = HS.sign_lines(None, fam, w)
    vs = [l for l in HS.sign_lines(sign, fam, w) if l not in nm]
    if not vs:
        return None
    return round(_dist([[(x * w, y) for x, y in l] for l in vs], [[(x * w, y) for x, y in l] for l in nm]), 3)


sel = json.load(open(os.environ.get("SELECTION", os.path.join(OUT, "vowel_codes_selection.json"))))
CFG = {"HS_X0": HS.X0, "HS_X1": HS.X1, "V_DOT_R": HS.V_DOT_R, "V_DOT2_R": HS.V_DOT2_R, "HS_ROW_W": HS.ROW_W}
print("config", CFG, flush=True)
res = {"hard1": HARD1, "onsets": ONSETS, "families": {}, "codes": sel, "config": CFG}
for cname, code in sel.items():
    sign = {"a": None, "zero": "dash", **code}
    for fam in FAMILIES[1:]:
        worst, wsum, wtot = {}, 0., 0.
        parts = {"vowel_vs_vowel": [], "vowel_n_vs_none": [], "a_n_vs_single": [], "single_n_vs_double_or_other": []}
        noN = []
        for (v1, v2), wv in WV.items():
            if v1 not in sign or v2 not in sign:
                continue
            for n_, share in ((None, 1 - P_N), (fam, P_N)):
                if n_ and "zero" in (v1, v2):
                    continue
                l_ = SL[:, SI[(sign[v1], n_)], SI[(sign[v2], n_)]]
                if n_:                                       # with -n: only what -n adds over the same pair without it counts
                    l0 = SL[:, SI[(sign[v1], None)], SI[(sign[v2], None)]]
                    l_ = np.maximum(l_ - l0, 0.)
                    parts["vowel_vs_vowel"].append((l_.max(), l_.mean(), wv * share, f"{v1}/{v2}+n (increase)"))
                else:
                    noN.append((float(l_.max()), f"{v1}/{v2}"))
        for v, wn in WN.items():
            if v in sign and v != "zero":
                l_ = SL[:, SI[(sign[v], None)], SI[(sign[v], fam)]]
                parts["vowel_n_vs_none"].append((l_.max(), l_.mean(), wn, f"{v} vs {v}+n"))
        for v in ["e", "i", "o", "u", "zero"]:
            l_ = SL[:, SI[(None, fam)], SI[(sign[v], None)]]
            parts["a_n_vs_single"].append((l_.max(), l_.mean(), 1., f"a+n vs {v}"))
        # explicit checks (user, 2026-12-10): (single vowel + n) against every other vowel's plain sign, doubles included
        for v1, v2 in itertools.permutations("ieou", 2):
            l_ = SL[:, SI[(sign[v1], fam)], SI[(sign[v2], None)]]
            parts["single_n_vs_double_or_other"].append((l_.max(), l_.mean(), 1., f"{v1}+n ({sign[v1]}) vs {v2} ({sign[v2]})"))
        row = {"vowel_vs_vowel_without_n_info": max(noN) if noN else None}
        allw = []
        for pk, ps in parts.items():
            if ps:
                mx = max(ps, key=lambda t: t[0])
                wm = sum(t[1] * t[2] for t in ps) / max(1e-12, sum(t[2] for t in ps))
                row[pk] = {"worst": float(mx[0]), "worst_pair": mx[3], "weighted_mean": float(wm), "worst_x_1bit": float(mx[0] / HARD1)}
                allw.append(mx[0])
        row["worst_overall_x_1bit"] = float(max(allw) / HARD1)
        row["survives"] = bool(max(allw) < HARD1)
        row["control"] = fam in CONTROLS
        row["clear_wide"] = {s: clear(s, fam, .75) for s in set(code.values())}
        row["clear_narrow"] = {s: clear(s, fam, .45) for s in set(code.values())}
        res["families"].setdefault(cname, {})[fam] = row
    best = sorted(((k, v) for k, v in res["families"][cname].items()), key=lambda kv: kv[1]["worst_overall_x_1bit"])
    best = sorted(res["families"][cname].items(), key=lambda kv: kv[1]["worst_overall_x_1bit"])
    print(cname, code, "| best families by worst pair x 1-bit level:", ", ".join(f"{k} {v['worst_overall_x_1bit']:.2f}" for k, v in best[:5]), flush=True)
def overhang(sign, fam, w):
    ls = HS.sign_lines(sign, fam, w)
    xs = [x * w for l in ls for x, _ in l]
    r = [HR.blob_radius(l) if HR.is_blob(l) else 0. for l in ls]
    lo = min(x * w - rr for l, rr in zip(ls, r) for x, _ in l)
    hi = max(x * w + rr for l, rr in zip(ls, r) for x, _ in l)
    return max(0., -lo), max(0., hi - w)


oh = {}
for cname, code in sel.items():
    for fam in (None, "mid"):
        for lab, w in (("wide", .75), ("narrow", .45)):
            oh[f"{cname}|{fam}|{lab}"] = {sg: overhang(sg, fam, w) for sg in set(code.values())}
res["overhang_L_R"] = oh
json.dump(res, open(os.path.join(OUT, f"vowel_n_rank{TAG}.json"), "w"), indent=1, default=float)
print(f"wrote out/vowel_n_rank{TAG}.json")
