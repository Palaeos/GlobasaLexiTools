"""Reduced codas as fragments of their letters' codewords (user, 2026-12-08: reduced codas are not scaled letters and
must save more than a virama; marks and codas share the bitstream; simple forms via Huffman budgets).

For the letters of a code_assign.py result (CODE_ASSIGN json, CODE_ROW), each reduced coda c in l r m s gets a
codeword drawn in the coda slot (CODA_W of the letter width, full letter height): by default (FREE_CODA=1) any
feature set but its own whole letter, kept related to the letter by a soft term; FREE_CODA=0 = proper fragments of
the letter (<= RED_INK of its ink). Chosen jointly to minimise
  coda minimal-pair misreads (word list: words differing only in the coda among l r m s / none / n, freq_blend
  weights) x reader likeness on the block canvas (letter + coda slot)
  + fragments read as a full letter (likeness of the coda slot drawing to any letter drawn at full width)
  + Huffman excess over the coda budgets (given a reduced coda: bits of the codeword beyond Huffman - 1)
with every coda minimal pair >= 2 bits apart (likeness < the 2-bit level of block_code.json).
Writes out/coda_code{TAG}.json.
"""
import itertools
import json
import math
import os
import sys
from collections import defaultdict

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "out")
sys.path.insert(0, HERE)
import freq_blend                 # noqa: E402
import feature_params as FP       # noqa: E402
import human_reader as HR         # noqa: E402

TAG = os.environ.get("TAG", "")
ASPECT, CODA_W = .75, float(os.environ.get("CODA_W", 4 / 9))
CODA_H = float(os.environ.get("CODA_H", 1.))          # coda height (letter heights), standing on the baseline
RED_INK = float(os.environ.get("RED_INK", .7))
CODAS = "lrms"
INK = FP.INK
GAP = FP.SLOT_SEP                                    # letter -> coda: the slot separation (implicit crowding)
PX_H = [12, 9, 7]

# default: the current joint set (code_assign_block.json is stale: it predates the feature_params renames, 'O' ring code)
ca = json.load(open(os.environ.get("CODE_ASSIGN", os.path.join(OUT, "code_assign_nb2.json")), encoding="utf8"))
row = ca["results"][int(os.environ.get("CODE_ROW", 0))]
LETTERS = {c: FP.parse(v) for c, v in row["letters"].items()}
fc = json.load(open(os.path.join(OUT, "feature_code.json"), encoding="utf8"))
BITS = fc["bits"]
bc = json.load(open(os.path.join(OUT, "block_code.json"), encoding="utf8"))
HARD2 = bc["hard2"]


def huff(p):
    import heapq
    h = [(q, i, [k]) for i, (k, q) in enumerate(p.items())]
    heapq.heapify(h)
    ln, n = {k: 0 for k in p}, len(h)
    while len(h) > 1:
        a, b = heapq.heappop(h), heapq.heappop(h)
        for k in a[2] + b[2]:
            ln[k] += 1
        heapq.heappush(h, (a[0] + b[0], n, a[2] + b[2]))
        n += 1
    return ln


stats = json.load(open(os.path.join(OUT, "abugida_stats.json"), encoding="utf8"))["text"]["final_all"]["per_100_blocks"]
HUF = huff(stats)
BUDGET = {c: HUF[c] - 1 for c in CODAS}            # bits beyond "a reduced coda is here"
print("coda Huffman budgets (beyond presence):", BUDGET, flush=True)
# CX_COST (user, 2026-12-09: packing replaces Huffman as the default; glyphs are delimited in space, no prefix
# condition): packing = linear expected complexity, bits x the coda's frequency relative to the mean of l r m s
# (abugida_stats final_all per 100 blocks), same weight per bit on average as the old hinge; huffman = the excess over
# BUDGET (older runs).
CX_COST = os.environ.get("CX_COST", "packing")
CODA_REL = {c: stats[c] / (sum(stats[x] for x in CODAS) / len(CODAS)) for c in CODAS}


def cx_cost(c, bits):
    return CODA_REL[c] * bits if CX_COST == "packing" else max(0, bits - BUDGET[c])


# coda minimal pairs: words differing only in a syllable-final consonant (l r m s n) or its absence
weights = freq_blend.load()["weights"]
wl = pd.read_csv(os.path.join(ROOT, "word-list.csv"), usecols=["Word", "TranslationEng"])
names = {str(w).strip().lower() for w, t in zip(wl["Word"], wl["TranslationEng"]) if str(t).startswith("n: letter ")}
words = {w.strip().lower() for w in wl["Word"].dropna().astype(str) if w.strip().isalpha()} - names
VOW = set("aeiou")
WC = defaultdict(float)
for w in words:
    for i in range(1, len(w)):
        if w[i] in CODAS + "n" and w[i - 1] in VOW and (i == len(w) - 1 or w[i + 1] not in VOW):
            pw = weights.get(w, 0.)
            o = w[:i] + w[i + 1:]
            if o in words:
                WC[(w[i], "none")] += pw + weights.get(o, 0.) + 2e-5
            for c in CODAS + "n":
                if c > w[i]:
                    o = w[:i] + c + w[i + 1:]
                    if o in words:
                        WC[tuple(sorted((w[i], c)))] += pw + weights.get(o, 0.) + 2e-5
WC = {k: v for k, v in WC.items() if all(x in CODAS or x == "none" for x in k)}   # n has its own sign
print("coda minimal-pair weights:", {f"{a}/{b}": f"{v:.1e}" for (a, b), v in sorted(WC.items(), key=lambda x: -x[1])},
      flush=True)


def frags(code):
    ink0 = sum(INK[f] for f in code)
    out = []
    for k in range(1, len(code)):
        for sub in itertools.combinations(code, k):
            if sum(INK[f] for f in sub) <= RED_INK * ink0 + 1e-9:
                out.append(sub)
    return out


# the coda slot is its own small alphabet (FREE_CODA=1, default): any feature set drawn in the narrow slot (the
# feature_code letters + single strokes), never the coda's whole letter; a soft RELATE_W term keeps it related to its
# letter (share of its features that are not in the letter). FREE_CODA=0: fragments of the letter only (the first
# version; infeasible when a frequent letter has a 2-feature codeword: its fragments are single strokes, ~1 bit from
# "no coda").
FREE = os.environ.get("FREE_CODA", "1") == "1"
RELATE_W = float(os.environ.get("RELATE_W", .3))
# the coda slot's own frame (implicit crowding, feature_params.slot_names): only what the narrow slot has room for
SLOT_F = FP.slot_names(ASPECT * CODA_W, CODA_H)
print(f"coda slot {CODA_W:.3f} of the letter width x {CODA_H:g} high: frame features {''.join(SLOT_F)}", flush=True)
POOL = ([c for c in [tuple(FP.parse(x)) for x in fc["letters"]] + [(f,) for f in fc["features"]]
         if set(c) <= set(SLOT_F)] if FREE else None)
CAND = {c: ([f for f in POOL if set(f) != set(LETTERS[c])] if FREE else frags(LETTERS[c])) for c in CODAS}
print("candidates per coda:", {c: len(v) for c, v in CAND.items()}, flush=True)
host = [LETTERS[c] for c in ("t", "k", "p", "d")]                     # onsets to write the blocks with
box = (0., 0., ASPECT + GAP + ASPECT * CODA_W, 1.)


def block(onset, frag):
    out = [[(x * ASPECT, y) for x, y in l] for l in FP.realize(onset)]
    if frag:
        x0 = ASPECT + GAP
        out += [[(x0 + x * ASPECT * CODA_W, 1 - CODA_H + y * CODA_H) for x, y in l] for l in FP.realize(frag)]
    return out


def likeness(blocks):
    x0, y0, x1, y1 = box
    ls = [[[((x - x0) / (x1 - x0), (y - y0) / (y1 - y0)) for x, y in l] for l in b] for b in blocks]
    acc = []
    for h in PX_H:
        w_, h_ = max(4, round((x1 - x0) * h)), h
        M = HR.confusion(ls, [(w_, h_)] * len(ls), w_, h_)
        M = (M + M.T) / 2
        d = np.sqrt(np.diag(M))
        acc.append(M / np.outer(d, d))
    return np.mean(acc, 0)


if FREE:
    items = [("none", None)] + [("pool", f) for f in POOL]
else:
    items = [("none", None)] + [(c, f) for c in CODAS for f in CAND[c]]
NI = len(items)
LK = np.zeros((NI, NI))
for on in host:
    LK += likeness([block(on, f) for _, f in items])
LK /= len(host)
# a fragment read as a full letter after the onset (two letters vs letter + coda): block with the fragment vs the
# onset followed by the nearest full letter at full width (drawn as two blocks' worth on the same canvas is not
# comparable, so the stand-alone fragment is compared with the letters at the coda's width)
full = list(LETTERS.values())
x_lk = np.zeros(NI)
for k, (_, f) in enumerate(items):
    if f:
        bl = [FP.realize(f)] + [FP.realize(code) for code in full]
        acc = []
        for h in PX_H:
            w_ = max(3, round(ASPECT * CODA_W * h))
            M = HR.confusion(bl, [(w_, h)] * len(bl), w_, h)
            M = (M + M.T) / 2
            d = np.sqrt(np.diag(M))
            acc.append((M / np.outer(d, d))[0, 1:].max())
        x_lk[k] = np.mean(acc)
print(f"2-bit level {HARD2:.2e}; candidates 2 bits from 'no coda': {int((LK[0, 1:] < HARD2).sum())} of {NI - 1}; "
      f"least like 'no coda': " + ", ".join(f"{FP.join(items[k][1])} {LK[0, k]:.1e}" for k in np.argsort(LK[0, 1:])[:6] + 1),
      flush=True)
bits_of = lambda f: sum(BITS[g] for g in f)
unrel = lambda c, f: sum(g not in LETTERS[c] for g in f) / len(f)
# not crowded (user, 2026-12-08): ink density in the coda slot <= the onset letters' median, gaps >= .8 of their
# smallest gap (feature_params.crowd_limits on the assigned letters)
GAP_MIN, DENS_MAX = FP.crowd_limits(list(LETTERS.values()), ASPECT)
ok_crowd = {k for k, (_, f) in enumerate(items) if f and
            (lambda g, d: g >= GAP_MIN and d <= DENS_MAX)(*FP.crowding(f, ASPECT * CODA_W, CODA_H))}
print(f"crowding report (not a filter: the slot frame rules crowding out): gap >= {GAP_MIN:.3f} and density <= "
      f"{DENS_MAX:.2f} hold for {len(ok_crowd)} of {NI - 1} candidates", flush=True)
if FREE:                                             # per coda: every candidate 2 bits from "no coda", not its letter
    idx_all = {c: [k for k, (_, f) in enumerate(items) if f and set(f) != set(LETTERS[c]) and LK[0, k] < HARD2]
               for c in CODAS}
else:
    idx_all = {c: [k for k, (cc, _) in enumerate(items) if cc == c and LK[0, k] < HARD2] for c in CODAS}
idx = idx_all
for c in CODAS:
    print(f"  -{c}: {len(idx[c])} candidates", flush=True)
_far = [k for k in range(1, NI) if LK[0, k] < HARD2]
if _far:
    _sub = LK[np.ix_(_far, _far)]
    np.fill_diagonal(_sub, 1.)
    print(f"  among those, pairs below the 2-bit level: {int((_sub < HARD2).sum() / 2)} of {len(_far) * (len(_far) - 1) // 2}",
          flush=True)
# depth-first search over the codas (heaviest "no coda" pairs first) with every candidate 2 bits from "no coda";
# a branch is cut when two chosen codas with minimal pairs are < 2 bits apart or its cost bound passes the best
ORDER = sorted(CODAS, key=lambda c: -WC.get((c, "none"), 0.))
solo = {c: {k: WC.get((c, "none"), 0.) * LK[0, k] * 1e3 + .2 * cx_cost(c, bits_of(items[k][1])) + x_lk[k]
            + RELATE_W * unrel(c, items[k][1]) for k in idx_all[c]} for c in CODAS}
cand_sorted = {c: sorted(idx_all[c], key=solo[c].get) for c in CODAS}
lb_rest = {i: sum(min(solo[c].values()) for c in ORDER[i:]) for i in range(len(ORDER) + 1)}
best = [math.inf, None]


def dfs(i, chosen, cost):
    if cost + lb_rest[i] >= best[0]:
        return
    if i == len(ORDER):
        best[0], best[1] = cost, dict(chosen)
        return
    c = ORDER[i]
    for k in cand_sorted[c]:
        add = solo[c][k]
        if cost + add + lb_rest[i + 1] >= best[0]:
            break
        ok = True
        for c2, k2 in chosen.items():
            wv = WC.get(tuple(sorted((c, c2))), 0.)
            if k == k2 or (wv and LK[k, k2] >= HARD2):
                ok = False
                break
            add += wv * LK[k, k2] * 1e3
        if ok:
            chosen[c] = k
            dfs(i + 1, chosen, cost + add)
            del chosen[c]


dfs(0, {}, 0.)
if best[1]:
    asg = dict(best[1])
    asg["none"] = 0
    mis = sum(wv * LK[asg[a_], asg[b_]] for (a_, b_), wv in WC.items())
    exc = sum(cx_cost(c, bits_of(items[asg[c]][1])) for c in CODAS)
    xl = sum(x_lk[asg[c]] for c in CODAS)
    best = (best[0], asg, mis, exc, xl)
else:
    best = None
res = {"crowding": {"gap_min": GAP_MIN, "density_max": DENS_MAX, "slot_features": SLOT_F}, "coda_w": CODA_W, "coda_h": CODA_H, "letters": {c: FP.join(v) for c, v in LETTERS.items()}, "budgets": BUDGET, "weights": {f"{a}/{b}": v for (a, b), v in WC.items()}}
if best:
    cost, asg, mis, exc, xl = best
    res.update({"codas": {c: FP.join(items[asg[c]][1]) for c in CODAS}, "misreads": float(mis),
                ("huffman_excess" if CX_COST == "huffman" else "complexity_cost"): float(exc), "cx_cost": CX_COST,
                "reads_as_letter": float(xl),
                "pair_likeness": {f"{a}/{b}": float(LK[asg[a], asg[b]]) for (a, b) in WC}})
    print("codas: " + ", ".join(f"-{c} = {FP.join(items[asg[c]][1])} (of {FP.join(LETTERS[c])})" for c in CODAS)
          + f"; misreads {mis:.2e}, {'Huffman excess' if CX_COST == 'huffman' else 'complexity cost'} {exc:g}, reads-as-letter {xl:.3f}", flush=True)
else:
    print("codas: no fragment set keeps every coda minimal pair >= 2 bits apart", flush=True)
json.dump(res, open(os.path.join(OUT, f"coda_code{TAG}.json"), "w"), indent=1, ensure_ascii=False)
print(f"wrote out/coda_code{TAG}.json")
