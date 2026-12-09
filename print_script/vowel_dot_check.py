"""Can the vowel signs (line bit x side bit; free dots = line absent) and the -n dot (coda position, bottom right) be told
apart for every onset? Reader likeness (human_reader, as block_code.py) of the same onset carrying two different signs,
on one canvas, mean over 12 / 9 / 7 px letter heights; reported against the 1-bit and 2-bit levels of block_code_pn2.json
(likeness >= the 1-bit level = practically hard to tell apart). Per category the worst onset.
  python vowel_dot_check.py CODE_ASSIGN_JSON [V_DOT_R]"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("INNER_CORNERS", "0")
import feature_params as FP  # noqa: E402
import headline_signs as HS  # noqa: E402
import human_reader as HR    # noqa: E402

ASPECT, PX_H = .75, [12, 9, 7]
ca = json.load(open(sys.argv[1], encoding="utf8"))["results"][0]["letters"]
bc = json.load(open(os.path.join(HERE, "out", "block_code_pn2.json"), encoding="utf8"))
H1, H2 = bc["hard1"], bc["hard2"]
R = HS.V_DOT_R
box = (0., -HS.LIFT - HS.TICK - .02, ASPECT + .45, 1.)
NR, NGAP = float(os.environ.get('N_DOT_R', .05)), .15


def letter(code):
    return [[(x * ASPECT, y) for x, y in l] for l in FP.realize(code)]


NKIND = os.environ.get("HS_N", "dot")                # the -n sign above the line (headline_signs: dot / blob / tick / caret)


def sign(kind, n=False):
    return [[(x * ASPECT, y) for x, y in l] for l in HS.sign_lines(kind, NKIND if n else None, ASPECT)] if (kind or n) else []


def ndot():                                         # the -n dot in the coda position (bottom right): a solid blob
    return [[(ASPECT + NGAP + NR / ASPECT * ASPECT * 0 + NR, .78)] * (round(NR * 100) + 2)]


def likeness(blocks):
    x0, y0, x1, y1 = box
    ls = [[[((x - x0) / (x1 - x0), (y - y0) / (y1 - y0)) for x, y in l] for l in b] for b in blocks]
    HR.Y_FRAC = 1. / (y1 - y0)
    out = []
    for h in PX_H:
        w_, h_ = max(4, round((x1 - x0) * h)), max(5, round((y1 - y0) * h))
        M = HR.confusion(ls, [(w_, h_)] * len(ls), w_, h_)
        M = (M + M.T) / 2
        d = np.sqrt(np.diag(M))
        out.append(M / np.outer(d, d))
    return np.mean(out, 0)


KINDS = {"none": None, "dash": "dash", "tick-L": "tick-L", "tick-R": "tick-R", "dot-L": "dot-L", "dot-R": "dot-R"}
CATS = {"dot vs no mark (a)": [("dot-L", "none"), ("dot-R", "none")],
        "line bit (dot vs tick, same side)": [("dot-L", "tick-L"), ("dot-R", "tick-R")],
        "side bit (dot-L vs dot-R)": [("dot-L", "dot-R"), ("tick-L", "tick-R")],
        "both bits (dot-L vs tick-R, dot-R vs tick-L)": [("dot-L", "tick-R"), ("dot-R", "tick-L")],
        "tick vs no mark": [("tick-L", "none"), ("tick-R", "none")],
        "vowel dot-R vs -n dot (coda position, a-less block)": [("dot-R", "NDOT")]}
if os.environ.get("SKIP_CODA_N") == "1":
    CATS.pop("vowel dot-R vs -n dot (coda position, a-less block)")
# -n ABOVE (own position, clearance from the vowel marks): the block "k+n" = vowel sign k with the -n sign
for _k in list(KINDS):
    CATS.setdefault("-n above vs each vowel mark (a+n vs mark)", []).append(("none+n", _k)) if _k != "none" else None
CATS["-n + vowel vs another vowel, no -n"] = [(f"{a}+n", b) for a in KINDS for b in KINDS if a != b and b != "none" or (b == "none" and a != "none")]
res = {}
for c, code in ca.items():
    base = letter(code)
    names = list(KINDS) + ["NDOT"] + [f"{k}+n" for k in KINDS]
    blocks = [base + (ndot() if k == "NDOT" else sign(KINDS[k[:-2]], True) if k.endswith("+n") else sign(KINDS[k])) for k in names]
    Lk = likeness(blocks)
    ix = {k: i for i, k in enumerate(names)}
    res[c] = {cat: max(Lk[ix[a], ix[b]] for a, b in pr) for cat, pr in CATS.items()}
print(f"1-bit level {H1:.2e}, 2-bit level {H2:.2e}; vowel dot radius {R:g} letter heights; -n dot r {NR} gap {NGAP}")
out = {}
for cat in CATS:
    worst = max(res, key=lambda c: res[c][cat])
    nbad = sum(res[c][cat] >= H1 for c in res)
    nmid = sum(H2 <= res[c][cat] < H1 for c in res)
    print(f"{cat}: worst onset {worst} {res[worst][cat]:.2e} ({'>= 1-bit level: hard to tell apart' if res[worst][cat] >= H1 else '>= 2-bit level' if res[worst][cat] >= H2 else 'below the 2-bit level'}); "
          f"{nbad} onsets >= 1-bit, {nmid} between")
    out[cat] = {"worst_onset": worst, "worst": float(res[worst][cat]), "n_ge_1bit": nbad, "n_between": nmid}
json.dump({"radius": R, "per_onset": res, "summary": out}, open(os.path.join(HERE, "out", f"vowel_dot_check_r{R:g}_n{NKIND}_x{os.environ.get('HS_N_END', '.55')}.json"), "w"), indent=1, default=float)

tb = [c for c in res if any(f in ca[c] for f in "TB")]          # onsets with a top or bottom bar
print(f"onsets with a T or B bar ({len(tb)}): worst per category")
for cat in CATS:
    w_ = max(tb, key=lambda c: res[c][cat])
    print(f"  {cat}: {w_} ({ca[w_]}) {res[w_][cat]:.2e}")

for cat in ("-n above vs each vowel mark (a+n vs mark)", "-n + vowel vs another vowel, no -n"):
    if cat in CATS:                                      # the worst pair on the worst onset
        w_ = max(res, key=lambda c: res[c][cat])
        base = letter(ca[w_])
        nm = list(KINDS) + ["NDOT"] + [f"{k}+n" for k in KINDS]
        bl = [base + (ndot() if k == "NDOT" else sign(KINDS[k[:-2]], True) if k.endswith("+n") else sign(KINDS[k])) for k in nm]
        Lk = likeness(bl)
        ix_ = {k: i for i, k in enumerate(nm)}
        top = sorted(((Lk[ix_[a], ix_[b]], a, b) for a, b in CATS[cat]), reverse=True)[:4]
        print(f"  worst pairs on {w_}: " + "; ".join(f"{a} vs {b} {v:.2e}" for v, a, b in top))
