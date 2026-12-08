"""Vowel and -n signs on the headline (user, 2026-12-08: "refine the vowel markers and anusvara mark"; "the vowel
markers should be very restricted in their shapes"): which vowel gets which sign of headline_signs' tiny inventory
(dash; one tick or caret at the left / centre / right end) and which -n sign (dot / tick / caret at the right end),
chosen exhaustively.

Reader: whole blocks (an onset letter of the adopted set + its signs) on one canvas (block_code's method, the human
reader at 12 / 9 / 7 px letter height), likeness averaged over a sample of onsets. Weights: block-level minimal pairs
of the Globasa word list (blockgram parses; freq_blend weights): vowel vs vowel (a = bare and zero = no vowel
included) and V vs V + -n. Cost = sum weight x likeness (with and without -n) + CX_W x frequency x sign ink + CROWD_W
x neighbour crowding (a right-end feature followed by a left-end feature in the next block, Doxo block bigrams).
Every pair with minimal pairs must stay >= 2 bits apart (likeness below the 2-bit letter level HARD2).
Env: CODE_ASSIGN (letter set, default out/code_assign_nox.json), CX_W, CROWD_W, TAG. Writes out/vowel_code{TAG}.json.
"""
import itertools
import json
import os
import re
import sys
from collections import Counter, defaultdict

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "out")
sys.path.insert(0, HERE)
import blockgram as B                 # noqa: E402
import feature_params as FP           # noqa: E402
import freq_blend                     # noqa: E402
import headline_signs as HS           # noqa: E402
import human_reader as HR             # noqa: E402

TAG = os.environ.get("TAG", "")
CX_W = float(os.environ.get("CX_W", 1e-3))
# sign size (tick height; caret width = 1.36 x tick, the hand ratio) swept: small signs on the line read alike
TICKS = [float(x) for x in os.environ.get("TICKS", ".22,.3,.38").split(",")]
CROWD_W = float(os.environ.get("CROWD_W", 1e-3))
PX_H = [12, 9, 7]
rng = np.random.default_rng(7)
VOW = ["a", "e", "i", "o", "u", "zero"]

# ---- minimal pairs at block level
parses = B.load_parses()
weights = freq_blend.load()["weights"]
wl = pd.read_csv(os.path.join(ROOT, "word-list.csv"), usecols=["Word", "TranslationEng"])
names = {str(w).strip().lower() for w, t in zip(wl["Word"], wl["TranslationEng"]) if str(t).startswith("n: letter ")}
words = {w.strip().lower() for w in wl["Word"].dropna().astype(str) if re.fullmatch(r"[a-z]+", w.strip())} - names


def blocks(w):
    """Blocks of a word as (onset, medial, vowel, final) with vowel 'zero' for a bare consonant."""
    out = []
    for e in B.word_elements(w, parses)[0]:
        if e[0] == "H":
            out.append((e[1], "", "zero", ""))
        elif e[0] == "B":
            out.append((e[1] or "∅", e[2], e[3], e[4]))
    return out


WV, WN = defaultdict(float), defaultdict(float)       # vowel pair -> weight; vowel -> V vs V+n weight
groups_v, groups_n = defaultdict(list), defaultdict(list)
for w in words:
    bl = blocks(w)
    for k, (on, med, v, fin) in enumerate(bl):
        groups_v[(tuple(bl[:k]), on, med, fin, tuple(bl[k + 1:]))].append((v, w))
        if fin in ("", "n"):
            groups_n[(tuple(bl[:k]), on, med, v, tuple(bl[k + 1:]))].append((fin, w))
for g in groups_v.values():
    for (v1, w1), (v2, w2) in itertools.combinations(g, 2):
        if v1 != v2:
            WV[tuple(sorted((v1, v2)))] += weights.get(w1, 0.) + weights.get(w2, 0.) + 2e-5
for key, g in groups_n.items():
    fins = {f for f, _ in g}
    if fins == {"", "n"}:
        WN[key[3]] += sum(weights.get(w_, 0.) for _, w_ in g) + 2e-5
print("vowel minimal-pair weights:", {f"{a}/{b}": f"{v:.1e}" for (a, b), v in sorted(WV.items(), key=lambda x: -x[1])})
print("V vs V+n weights:", {v: f"{x:.1e}" for v, x in sorted(WN.items(), key=lambda x: -x[1])}, flush=True)

# ---- vowel frequencies, -n share and block bigrams in running text (Doxo)
tmx = open(os.path.join(ROOT, "Doxo_passages.tmx"), encoding="utf8").read()
glb = re.sub(r"<[^>]+>", " ", " ".join(re.findall(r'xml:lang="glb">\s*<seg>(.*?)</seg>', tmx, re.S)).lower())
FREQ, BIG = Counter(), Counter()
n_with = 0
for w in B.WORD_RE.findall(glb):
    w = w.replace("-", "")
    if not re.fullmatch(r"[a-z]+", w):
        continue
    bl = blocks(w)
    for k, (on, med, v, fin) in enumerate(bl):
        FREQ[v] += 1
        n_with += fin == "n"
        if k:
            BIG[(bl[k - 1][2], v)] += 1
tot = sum(FREQ.values())
FREQ = {v: FREQ[v] / tot for v in VOW}
P_N = n_with / tot
BIG = {k: c / max(1, sum(BIG.values())) for k, c in BIG.items()}
print("vowel frequencies:", {v: round(f, 3) for v, f in FREQ.items()}, f"-n share {P_N:.3f}", flush=True)

# ---- onsets: a sample of the adopted letters
_ca = os.environ.get("CODE_ASSIGN", os.path.join(OUT, "code_assign_nox.json"))
LET = json.load(open(_ca, encoding="utf8"))["results"][0]["letters"]
on_codes = [LET[c] for c in sorted(LET, key=lambda c: FREQ.get(c, 0)) if c != "∅"]
on_codes = [on_codes[i] for i in rng.choice(len(on_codes), min(8, len(on_codes)), replace=False)]


def block(code, v_sign, n_sign):
    w = FP.width_of(code)
    ls = [[(x * w, y) for x, y in l] for l in FP.realize(code)]
    return ls + [[(x * w, y) for x, y in l] for l in HS.sign_lines(v_sign, n_sign, w)]


def likeness(bls):
    x0, y0, x1, y1 = (-.05, -HS.LIFT - max(TICKS) - .05, FP.ASPECT + .05, 1.)   # one canvas for every size
    HR.Y_FRAC = 1. / (y1 - y0)                         # reader thresholds in letter heights, not canvas units
    ls = [[[((x - x0) / (x1 - x0), (y - y0) / (y1 - y0)) for x, y in l] for l in b] for b in bls]
    out = []
    for h in PX_H:
        w_, h_ = max(4, round((x1 - x0) * h)), max(5, round((y1 - y0) * h))
        M = HR.confusion(ls, [(w_, h_)] * len(ls), w_, h_)
        M = (M + M.T) / 2
        d = np.sqrt(np.diag(M))
        out.append(M / np.outer(d, d))
    return np.mean(out, 0)


# calibration: the 2-bit level on this canvas = median likeness of letter pairs 2 bits apart (no signs)
fc = json.load(open(os.path.join(OUT, "feature_code.json"), encoding="utf8"))
BD = np.array(fc["bit_distance"])
L_all = fc["letters"]
pairs2 = [(a, b) for a, b in zip(*np.triu_indices(len(L_all), 1)) if BD[a, b] == 2 and not L_all[a].endswith("~")
          and not L_all[b].endswith("~")]
pairs2 = [pairs2[i] for i in rng.choice(len(pairs2), min(200, len(pairs2)), replace=False)]
l2 = []
for s in range(0, len(pairs2), 50):
    chunk = pairs2[s:s + 50]
    bl = [block(L_all[i], None, None) for p in chunk for i in p]
    Lk = likeness(bl)
    l2 += [Lk[2 * k, 2 * k + 1] for k in range(len(chunk))]
HARD2 = float(np.median(l2))
print(f"2-bit level on the block canvas: {HARD2:.2e}", flush=True)

res = {"hard2": HARD2, "weights_v": {f"{a}/{b}": v for (a, b), v in WV.items()}, "weights_n": dict(WN),
       "freq": FREQ, "p_n": P_N, "onsets": on_codes, "cx_w": CX_W, "crowd_w": CROWD_W, "sizes": {}}
for TK in TICKS:
    HS.TICK, HS.CARET_W = TK, 1.36 * TK
    # ---- likeness of every (vowel sign, -n sign) block state, averaged over onsets
    VS = [None] + HS.VOWEL_SIGNS                           # None = a (bare)
    NS = [None] + HS.N_SIGNS
    STATES = [(v, n) for v in VS for n in NS]
    SL = np.zeros((len(STATES), len(STATES)))
    for oc in on_codes:
        SL += likeness([block(oc, v, n) for v, n in STATES])
    SL /= len(on_codes)
    si = {s: k for k, s in enumerate(STATES)}
    lk = lambda a, b: SL[si[a], si[b]]


    def evaluate(sign, nsg):
        """Cost and parts of an assignment: sign {vowel: sign code or None}, nsg = -n sign."""
        mis = viol = 0.
        for (v1, v2), wv in WV.items():
            if v1 not in sign or v2 not in sign:
                continue
            for n_, share in ((None, 1 - P_N), (nsg, P_N)):
                if n_ is not None and "zero" in (v1, v2):
                    continue                                 # a bare consonant takes no -n
                l_ = lk((sign[v1], n_), (sign[v2], n_))
                mis += wv * share * l_
                viol += max(0., l_ - HARD2) * (wv > 0)
        for v, wn in WN.items():
            if v in sign and v != "zero":
                l_ = lk((sign[v], None), (sign[v], nsg))
                mis += wn * l_
                viol += max(0., l_ - HARD2)
        ink = sum(FREQ[v] * (0 if s is None else 1 + ("caret" in s) * 1. + ("tick" in s) * .5) for v, s in sign.items())
        ink += P_N * (1. if nsg == "dot" else 1.5 if nsg == "tick" else 2.)
        crowd = sum(f for (v1, v2), f in BIG.items() if v1 in sign and v2 in sign
                    and "R" in HS.positions(sign[v1]) and "L" in HS.positions(sign[v2]))
        return mis * 1e3 + CX_W * 1e3 * ink + CROWD_W * 1e3 * crowd, {"misreads": mis, "ink": ink, "crowd": crowd,
                                                                        "violation": viol}


    hand = {"a": None, **HS.HAND["signs"]}
    hc, hp = evaluate(hand, HS.HAND["n"])
    best = None
    for perm in itertools.permutations(HS.VOWEL_SIGNS, 5):
        sign = {"a": None, **dict(zip(["e", "i", "o", "u", "zero"], perm))}
        for nsg in HS.N_SIGNS:
            c, p = evaluate(sign, nsg)
            if best is None or c < best[0]:
                best = (c, sign, nsg, p)
    c, sign, nsg, p = best
    worst = sorted(((float(lk((sign[a], None), (sign[b], None)) / HARD2), f"{a}/{b}") for (a, b) in WV
                    if a in sign and b in sign), reverse=True)[:3]
    print(f"tick {TK:g}: hand cost {hc:.3f} (misreads {hp['misreads']:.2e}); best {', '.join(f'{v} {sign[v]}' for v in VOW)}, "
          f"-n {nsg}; cost {c:.3f} (misreads {p['misreads']:.2e}, crowd {p['crowd']:.3f}); worst pairs x 2-bit level: "
          + ", ".join(f"{k} {v:.1f}" for v, k in worst), flush=True)
    res["sizes"][f"{TK:g}"] = {"hand": {"cost": hc, **hp}, "best": {"signs": sign, "n": nsg, "cost": c, **p},
                               "worst_x_2bit": {k: v for v, k in worst}}
json.dump(res, open(os.path.join(OUT, f"vowel_code{TAG}.json"), "w", encoding="utf8"), indent=1, ensure_ascii=False,
          default=float)
print(f"wrote out/vowel_code{TAG}.json", flush=True)
