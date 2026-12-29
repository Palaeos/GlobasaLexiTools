"""Assign feature codewords to Globasa onset letters (user, 2026-12-08: letters as a bitstream of features; a
feature's variants never separate minimal pairs; 1 bit = practically hard to tell apart; bar position = a 1-bit
step; symmetries are bit permutations). Reads out/feature_code.json (feature_code.py: 495 connected letters of 9
stroke features + the bare ring, reader likeness, bit distance with salience-weighted features and 1-bit moves).
SHAPE_MIN (env, default 0): minimal pairs also this many bits apart modulo symmetry. TAG names the outputs.

Letters: the 20 consonants + the null onset ∅ (only ∅ may take the bare square, whose round realization is v2's
vowel carrier ring; circles realize squares, feature_code.py).
Hard rule: two letters with any minimal pair (word list, letter names excluded) are >= MIN_BITS (default 2) bits
apart; every letter has its own codeword.
Cost = expected misreads (sum over letter pairs of minimal-pair weight x reader likeness of their codewords)
     + LAMBDA x Huffman excess (user, 2026-12-08: "simple letters should be encouraged via Huffman codes"): each
       letter's binary Huffman code length H (from its onset frequency) is its bit budget; a codeword's bits = the sum
       of its features' bits (feature_code.py: sides 1, diagonals 1, centre lines 2); cost = sum of frequency x
       bits beyond H, so frequent letters get the few-feature codewords
Complexity budget (CX_MIN, CX_SLOPE, CX_CAP): a hard per-letter cap on codeword bits that grows slowly with rarity.
Search: simulated annealing over codeword moves and swaps, several restarts (single thread, light).
Writes out/code_assign.json and out/code_assign.png (the chosen letters, most frequent first).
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
import feature_params as FP                         # noqa: E402
sys.path.insert(0, ROOT)
from fast_ext import fast                           # noqa: E402  (Rust globasa_fast, or None)
import freq_blend                                   # noqa: E402

MIN_BITS = float(os.environ.get("MIN_BITS", 2))
LAMBDAS = [float(x) for x in os.environ.get("LAMBDAS", "0,.3,1").split(",")]
# search (user, 2026-12-08: "use smarter methods than annealing"): FAQ_STARTS starts of the FAQ relaxation
# (Frank-Wolfe, FAQ_ITERS steps, each an exact linear assignment), rounded, then a deterministic local search
# (Rust: robust tabu search, TABU_ITERS steps, tenure TENURE, then a descent over single moves, swaps and joint
# two-letter moves over PAIR_TOP candidates each)
FAQ_STARTS, FAQ_ITERS = int(os.environ.get("FAQ_STARTS", 0)), int(os.environ.get("FAQ_ITERS", 40))
PAIR_TOP = int(os.environ.get("PAIR_TOP", 150))
CAP_STARTS = int(os.environ.get("CAP_STARTS", 6))
LNS_K, LNS_SWEEPS = int(os.environ.get("LNS_K", 3)), int(os.environ.get("LNS_SWEEPS", 20))   # exact k-letter repairs   # feasible starts from the capacity integer program
# narrow letters (user: "could common onsets also be narrower"): WIDTH_W x frequency x drawn width (letter widths)
WIDTH_W = float(os.environ.get("WIDTH_W", 0))
# natural letters (user, 2026-12-08: "how could the letters feel more natural?" -> "do 1+2+4"; naturalness.py): unary
# costs x frequency, measured on the skeleton like 15 real scripts: PEN_W x pen strokes above the scripts' mean,
# JUNC_W x Poisson -log likelihood of the ends / L / T / X counts under the scripts' rates (X crossings are rare in
# real scripts), INK_W x squared z of ink (even texture). Weights chosen by information per fixation
PEN_W, JUNC_W, INK_W = (float(os.environ.get(k, 0)) for k in ("PEN_W", "JUNC_W", "INK_W"))
# stronger crossing cost (user, 2026-12-08): X_W x frequency x X crossings of the skeleton (real scripts: .15 a letter)
X_W = float(os.environ.get("X_W", 0))
# good looks (user, 2026-12-28: "I would desire more aesthetically pleasing letters"; letter_beauty.py): AES_W x the letter's awkwardness,
# averaged half by frequency (the look of running text) and half over the letters (the look of the alphabet). FRAME=quads only
AES_W = float(os.environ.get("AES_W", 0))
# descent look (user, 2026-12-28, a TIE-BREAKER: "look like it descends from the Phoenician script", Aramaic branch included; phoenician.py):
# ANC_W x distance from the sound's ancestral forms, averaged like AES_W; per letter, so a unary table
ANC_W = float(os.environ.get("ANC_W", 0))
# ANC_WRONG (user, 2026-12-29: "Add the small penalty"): x likeness to ANOTHER sound's letter (c = H, x = I), added to that distance; .3 in
# runs/search_width.sh, 0 = the runs before
ANC_WRONG = float(os.environ.get("ANC_WRONG", 0))
TABU_ITERS, TENURE = int(os.environ.get("TABU_ITERS", 2000)), int(os.environ.get("TENURE", 40))   # robust tabu search
FLOOR, START_W = 2e-5, 2.

# FEATURE_CODE: the letter space (default out/feature_code.json; out/stroke_code.json = node frame in pen strokes,
# run with FRAME=node; its matrices sit in an .npz and its letters carry their own bits)
_fcp = os.environ.get("FEATURE_CODE", os.path.join(OUT, "feature_code.json"))
fc = json.load(open(_fcp, encoding="utf8"))
CODES, F, BITS = fc["letters"], fc["features"], fc["bits"]
if "matrices" in fc:
    _mz = np.load(os.path.join(os.path.dirname(_fcp), fc["matrices"]))
    LK, BD = _mz["likeness"].astype(float), _mz["bit_distance"].astype(float)
else:
    LK = np.array(fc["likeness"])
    BD = np.array(fc["bit_distance"], float)
NC = len(CODES)
assert LK.shape == (NC, NC) and BD.shape == (NC, NC), "rerun feature_code.py"
INK = FP.INK
# shape distance: bits apart after the best symmetry (symmetries are bit permutations, feature_code.py); SHAPE_MIN > 0
# also keeps minimal pairs that many bits apart modulo turning / mirroring (no turned twins on minimal pairs)
SHAPE_MIN = float(os.environ.get("SHAPE_MIN", 0))
# circles for squares (the old variant "round"): on when the frame has no corner bits, as before (round = not CORNER_OF).
# The quadrant frames (FRAME=quad / quads) have no corner bits either but round through their bit @, so the switch is explicit:
# ROUND_SQUARES=0 / 1 overrides, and it defaults to 0 there (FP.realize ignores it in those frames anyway)
ROUND_SQUARES = float(os.environ.get("ROUND_SQUARES", 0. if FP.FRAME in FP.QUAD_FRAMES else float(not FP.CORNER_OF)))
_ci = {frozenset(FP.parse(c)): i for i, c in enumerate(CODES)}
# a turned / mirrored twin missing from the pool (quadrant frames: a letter valid upright and turned 180 need not be valid quarter-turned) maps to
# the letter itself: that symmetry then adds nothing to the minimum
_tw = [[_ci.get(frozenset(p[f] for f in FP.parse(c)), i) for i, c in enumerate(CODES)] for p in fc["symmetries"].values()]
BDS = np.min([BD[:, q] for q in _tw], 0)
# letters are not distinguished on fine features alone (user, 2026-12-08): fine features (quarter steps of a stroke's
# position, curved corners: 1/2 bit each) give letters more ways to differ, but every pair of letters needs
# >= COARSE_MIN (default 1) bits, so a single fine step or corner never separates two letters; minimal pairs need
# MIN_BITS / SHAPE_MIN as before. Crowded forms ("two bars close together") are not letters at all (FP.valid)
COARSE_MIN = float(os.environ.get("COARSE_MIN", 1))
# measured on the strokes alone (user, 2026-12-08: "the aleph letter and v letter are too similar": LRTM + 4 corners
# vs LRTM + 2 corners were 2 corner-bits apart): corners are stripped before the distance, so two letters with the
# same strokes are 0 apart and never both letters, however many corners differ
_strip = [_ci.get(frozenset(f for f in FP.parse(c) if f not in FP.CORNER_OF), -1) for c in CODES]
_sx = np.array(_strip)
BDC = np.where((_sx[:, None] >= 0) & (_sx[None, :] >= 0), BD[np.ix_(np.maximum(_sx, 0), np.maximum(_sx, 0))], 99.)
print(f"coarse rule on strokes alone: {int((BDC < COARSE_MIN).sum() - len(CODES))} ordered codeword pairs below "
      f"{COARSE_MIN:g} bit (same strokes)", flush=True)
ink = np.array([sum(INK[f] for f in FP.parse(c)) for c in CODES])
cbits = (np.array(fc["letter_bits"], float) if "letter_bits" in fc
         else np.array([sum(BITS[f] for f in FP.parse(c)) for c in CODES], float))
# BIT_METRIC=fit (user, 2026-12-08: "the bits should be designed so that bit distance predicts reader distance well.
# The goal is to encode simple letters with few bits"): bit distance = bit_fit.py's quadratic form on the feature
# difference, min over symmetries + the symmetry's cost (held-out rank agreement with the reader on confusable pairs
# .69 vs .55 for class bits mod symmetry, .16 for the stored distance); a letter's bits = its distance from the blank.
# BD = BDS = that distance (the reader reads turned forms, so symmetry is part of the distance, at its fitted cost);
# the coarse rule (BDC, strokes alone) stays on the feature bits: a design rule, not a measure
BIT_METRIC = os.environ.get("BIT_METRIC", "class")
if BIT_METRIC == "fit":
    _bf = json.load(open(os.environ.get("BIT_FIT", os.path.join(OUT, "bit_fit.json")), encoding="utf8"))   # BIT_FIT: another fit file (never overwrite the one in use)
    assert _bf["features"] == list(F), "rerun bit_fit.py (feature list changed)"
    _G = np.array(_bf["G"]) / _bf["unit"]
    _A = np.zeros((NC, len(F)))
    for _i, _c in enumerate(CODES):
        for _f in FP.parse(_c):
            _A[_i, F.index(_f)] = 1.
    _q = np.einsum("if,fg,ig->i", _A, _G, _A)
    _BDf = None
    for _k, _p in enumerate(fc["symmetries"].values()):
        _As = _A[:, [F.index(_p[f]) for f in F]]
        _d = _q[:, None] + np.einsum("if,fg,ig->i", _As, _G, _As)[None, :] - 2 * _A @ _G @ _As.T \
            + _bf["symmetry_cost"][_k] / _bf["unit"]
        _BDf = _d if _BDf is None else np.minimum(_BDf, _d)
    _BDf = np.maximum(_BDf, 0.)
    np.fill_diagonal(_BDf, 0.)
    _BDf = (_BDf + _BDf.T) / 2
    # class-equivalent units: the fitted metric is tighter on both sides (class sym-min 2 apart = 1.65 fitted; a
    # class-6 letter = 11.9 fitted), so MIN_BITS / SHAPE_MIN / budgets / Huffman would change meaning. Monotone maps
    # through the medians at each class level (letters: class bits; pairs: class bits mod symmetry) keep the fitted
    # ORDER and the old thresholds' meaning
    _base = np.array([not c.endswith("~") for c in CODES])
    _cl_d = None
    for _p in fc["symmetries"].values():
        _As = _A[:, [F.index(_p[f]) for f in F]]
        _o = np.abs(_A[_base][:, None, :] - _As[_base][None, :, :]) @ np.array([BITS[f] for f in F], float)
        _cl_d = _o if _cl_d is None else np.minimum(_cl_d, _o)
    _iu = np.triu_indices(int(_base.sum()), 1)
    _fo, _oo = _BDf[np.ix_(_base, _base)][_iu], _cl_d[_iu]
    _lv = sorted({float(x) for x in _oo if (_oo == x).sum() >= 50})
    _xd = np.maximum.accumulate([0.] + [float(np.median(_fo[_oo == x])) for x in _lv])
    BD = BDS = np.interp(_BDf, _xd, [0.] + _lv)       # beyond the last level: clamped (only far pairs)
    _cb = cbits.copy()
    _lq = sorted({float(x) for x in _cb[_base] if (_cb[_base] == x).sum() >= 10})
    _xq = np.maximum.accumulate([float(np.median(_q[_base][_cb[_base] == x])) for x in _lq])
    _cq = np.interp(_q, _xq, _lq)
    _lo = _q < _xq[0]                                   # below the lowest level: proportional
    _cq[_lo] = _lq[0] * _q[_lo].clip(0) / max(_xq[0], 1e-9)
    cbits = np.round(2 * _cq) / 2
    _hi = _q > _xq[-1]                                  # past the top level: linear in the last segment's slope
    cbits[_hi] = np.round(2 * (_lq[-1] + (_q[_hi] - _xq[-1]) * (_lq[-1] - _lq[-2]) / max(_xq[-1] - _xq[-2], 1e-9))) / 2
    print(f"BIT_METRIC=fit: bit distance from bit_fit.json (quadratic form + symmetry costs); letter bits "
          f"{cbits.min():g}..{cbits.max():g}", flush=True)
if os.environ.get("DUMP_METRIC"):                    # reader_metric_calib.py: the fitted metric in class-equivalent bits, for calibrating BIT_METRIC=reader
    np.savez(os.environ["DUMP_METRIC"], BD=BD.astype(np.float32), cbits=cbits, codes=np.array(CODES))
    sys.exit(0)
# BIT_METRIC=reader (coordinator, 2026-12-10, working choice to be confirmed by the user: the quadrant frames' feature fit predicts the
# reader poorly, held-out rank .45 | .55 against .71 | .80 in the Full frame): bit distance = a FROZEN monotone map of the reader's own
# distance (the stored likeness, symmetries already in the reader's transforms: D = -2 Phi^-1(L / 2), noise units), a letter's bits =
# a frozen map of its descriptor distance from the blank. Both maps are calibrated once on the Full-frame pool against the fitted
# metric's class-equivalent bits (reader_metric_calib.py, out/reader_metric_map.json) so MIN_BITS / SHAPE_MIN / CX_TOP keep their
# meaning; never recalibrated per tier. The coarse rule BDC stays on the strokes.
if BIT_METRIC == "reader":
    from scipy.stats import norm as _nm
    _rm = json.load(open(os.environ.get("READER_MAP", os.path.join(OUT, "reader_metric_map.json")), encoding="utf8"))
    _Dr = -2 * _nm.ppf(np.clip(LK / 2, 1e-300, .5))
    BD = BDS = np.interp(_Dr, _rm["pair_x"], _rm["pair_y"])
    np.fill_diagonal(BD, 0.)
    BD = BDS = (BD + BD.T) / 2
    _bl = np.load(os.path.join(os.path.dirname(_fcp), fc["matrices"]) if "matrices" in fc else os.environ["READER_BLANK"])["blank"].astype(float)
    cbits = np.round(2 * np.interp(_bl, _rm["blank_x"], _rm["blank_y"])) / 2
    print(f"BIT_METRIC=reader: bit distance from the reader distance (frozen map), letter bits {cbits.min():g}..{cbits.max():g}", flush=True)
# COSET=1 (packing mode, user 2026-12-08): a letter is a CLUSTER of drawings, not one codeword: every drawing with the
# same strokes (corner roundings, shoulders, the narrow width) realizes it, so any member may be drawn (allographs:
# against crowding, for ligatures) and carries no information. Separation and likeness are taken between clusters:
# bit distance = the CLOSEST pair of members, likeness = the most alike pair; complexity stays the chosen codeword's
# (its cheapest drawing is the default). Two letters in one cluster are 0 apart: the coarse rule already forbids it
COSET = os.environ.get("COSET", "0") == "1"
if COSET:
    _cl = np.where(_sx >= 0, _sx, np.arange(NC))
    _order = np.argsort(_cl, kind="stable")
    _ids, _start = np.unique(_cl[_order], return_index=True)

    def _cluster_reduce(M, fn):
        R = fn.reduceat(M[_order], _start, axis=0)               # clusters x codes
        R = fn.reduceat(R[:, _order], _start, axis=1)            # clusters x clusters
        k = np.searchsorted(_ids, _cl)
        return R[np.ix_(k, k)]
    _same = _cl[:, None] == _cl[None, :]
    BD = np.where(_same, BD, _cluster_reduce(BD, np.minimum))
    BDS = np.where(_same, BDS, _cluster_reduce(BDS, np.minimum))
    LK = np.where(_same, LK, _cluster_reduce(LK, np.maximum))
    print(f"COSET: {len(_ids)} clusters of drawings over {NC} codewords (same strokes = one letter); "
          f"separation = closest members, likeness = most alike members", flush=True)
# ∅'s ring (v2's vowel carrier): the square with all four corners curved when corner bits exist, else the square
# (drawn round as a variant)
RING = CODES.index(fc["ring"]) if "ring" in fc else CODES.index(FP.join([f for f in FP.LETTER_NAMES if FP.CLASS_OF[f] in ("side", "corner")
                            and (FP.FEATURES[f]["span"] in (None, (0., 1.)) or f.startswith("["))]))
CARRIER = [CODES.index(c) for c in fc.get("carrier_only", [])]   # ∅'s square / ring shapes, no other letter
# letter-likeness (v2 letters rarely cross strokes in mid-air): full crossings at the centre (C, M, P, N all pass
# through it; each crossing pair counts) cost CROSS_W bits each in the Huffman budget
CROSS_W = float(os.environ.get("CROSS_W", .5))
_CENTRE = [f for f in FP.NAMES if FP.CLASS_OF[f] != "side" and (0., 1.) == FP.FEATURES[f]["span"]]
cross = np.array([sum(1 for a_, b_ in itertools.combinations([f for f in FP.parse(c) if f in _CENTRE], 2))
                  for c in CODES], float)
# reserved bits (block_code.py audit: a mark reads as the letter's own stroke, the i/j case): RESERVED = "f:q,..."
# with q = the mark's share of blocks; a letter using f pays q x RES_W misread-scale cost per occurrence
RESERVED = {kv.split(":")[0]: float(kv.split(":")[1]) for kv in os.environ.get("RESERVED", "").split(",") if kv}
RES_W = float(os.environ.get("RES_W", 1e-3))
res_cost = np.array([sum(RESERVED.get(f, 0.) for f in FP.parse(c)) for c in CODES])

stats = json.load(open(os.path.join(OUT, "abugida_stats.json"), encoding="utf8"))["text"]["onset_all"]["share_pct"]
LET = ["∅"] + sorted("bcdfghjklmnprstvwxyz", key=lambda c: -stats.get(c, 0))
NL = len(LET)
pos = {c: i for i, c in enumerate(LET)}
freq = np.array([stats.get(c, 0.) / 100 for c in LET])


def huffman_lengths(p):
    import heapq
    h = [(q, i, [i]) for i, q in enumerate(p)]
    heapq.heapify(h)
    ln = np.zeros(len(p))
    k = len(p)
    while len(h) > 1:
        a, b = heapq.heappop(h), heapq.heappop(h)
        for i in a[2] + b[2]:
            ln[i] += 1
        heapq.heappush(h, (a[0] + b[0], k, a[2] + b[2]))
        k += 1
    return ln


HUF = huffman_lengths(freq / freq.sum())
print("Huffman bit budgets:", " ".join(f"{c} {int(h)}" for c, h in zip(LET, HUF)), flush=True)
# CX_COST (user, 2026-12-08: "given that there are multiple ways to realize a simple shape, what would be a better
# alternative to Huffman code"; "add this mode"): Huffman lengths assume prefix-free strings in a binary tree, but
# glyphs are delimited in space (no Kraft constraint) and the shapes at each complexity are fixed by geometry and the
# reader. CX_COST=packing: the capacity program's nested budgets (letter of frequency rank r gets the lowest level
# that still leaves a separated set: N^-1(r)) + a LINEAR expected-complexity cost lambda x sum p x bits, instead of
# the excess over Huffman lengths. Use with CX_MODE=capacity; COSET=1 adds letters as clusters of drawings (below).
# Default packing since 2026-12-09 (user: "change those defaults", after the audit found glyphs violate Kraft, sums
# 1.54 / 1.25 > 1, which is allowed without a prefix condition); CX_COST=huffman reproduces the older runs.
CX_COST = os.environ.get("CX_COST", "packing")


def cx_term(b, h):
    return np.maximum(0., b - h) if CX_COST == "huffman" else b



weights = freq_blend.load()["weights"]
wl = pd.read_csv(os.path.join(ROOT, "word-list.csv"), usecols=["Word", "TranslationEng"])
names = {str(w).strip().lower() for w, t in zip(wl["Word"], wl["TranslationEng"]) if str(t).startswith("n: letter ")}
words = {w.strip().lower() for w in wl["Word"].dropna().astype(str) if w.strip().isalpha()} - names
# WHOLE_LIST (user, 2026-12-28: "The minimal pairs should be aware of the whole word list"; default in info mode): also the entries
# that are not one plain word: the words of phrases, hyphenated words written solid, and the affixes. An affix competes only
# with affixes on the same side (never with a free word: suffix -mo against the word no alone made m/n a full-distance pair, prefix ri- against ji r/j);
# its weight = the summed weight of the listed words it forms (what is left is itself a listed word). Words without corpus
# frequency count with FLOOR, as before
# MP_BY=list (user, 2026-12-28: "The minimal pair weighting should account for the whole wordlist, not what occurs in the corpus";
# default in info mode): every minimal pair of the list counts the same (word-initial ones x START_W), whatever its words'
# corpus frequency; also in the word part of W_MODE=coplaus. MP_BY=corpus: the freq_blend weights (older runs)
MP_BY = os.environ.get("MP_BY", "list" if os.environ.get("CX_MODE") in ("info", "price") else "corpus")
LEXICA = [(words, weights)]
if os.environ.get("WHOLE_LIST", str(int(os.environ.get("CX_MODE") in ("info", "price")))) == "1":
    _n0, _pre, _suf = len(words), set(), set()
    for _w in wl["Word"].dropna().astype(str):
        for _x in _w.strip().lower().split():
            _y = "".join(c for c in _x if c.isalpha())
            if not _y or _x.isalpha() and _w.strip().isalpha():
                continue
            (_pre if _x.endswith("-") else _suf if _x.startswith("-") else words).add(_y)
    words -= names
    LEXICA += [(_pre, {a: sum(weights.get(w, 0.) for w in words if w.startswith(a) and w[len(a):] in words) for a in _pre}),
               (_suf, {a: sum(weights.get(w, 0.) for w in words if w.endswith(a) and w[:-len(a)] in words) for a in _suf})]
    print(f"minimal pairs from the whole word list: {_n0} plain words + {len(words) - _n0} from phrases and hyphenated entries, "
          f"{len(_pre)} prefixes, {len(_suf)} suffixes", flush=True)
CONS, VOW = set("bcdfghjklmnprstvwxyz"), set("aeiou")
Wd, npairs = defaultdict(float), defaultdict(int)
_floor = FLOOR
if MP_BY == "list":
    LEXICA, _floor = [(lx, {}) for lx, _ in LEXICA], 1.
for _lex, _wt in LEXICA:
    for w in _lex:
        for i, ch in enumerate(w):
            if ch not in CONS:
                continue
            pw = _wt.get(w, 0.)
            for b in CONS:
                if b != ch:
                    o = w[:i] + b + w[i + 1:]
                    if o in _lex:
                        k = tuple(sorted((ch, b)))
                        Wd[k] += (pw + _wt.get(o, 0.) + _floor) * (START_W if i == 0 else 1.) / 2   # seen from both
                        npairs[k] += .5
            if i == 0 or w[i - 1] in VOW:
                o = w[:i] + w[i + 1:]
                if o in _lex:
                    Wd[("∅", ch)] += (pw + _wt.get(o, 0.) + _floor) * (START_W if i == 0 else 1.)
                    npairs[("∅", ch)] += 1
W = np.zeros((NL, NL))
MP = np.zeros((NL, NL), bool)
for (a, b), v in Wd.items():
    W[pos[a], pos[b]] = W[pos[b], pos[a]] = v
    MP[pos[a], pos[b]] = MP[pos[b], pos[a]] = npairs[(a, b)] > 0
W /= W.sum() / 2
_W_mp = W.copy()
iu = np.triu_indices(NL, 1)
# MP_GRADED (user, 2026-12-28: "A matrix of minimal pairs is also relevant so that penalty for letters resembling each other is
# less when minimal pairs are less common for those sounds"; default in info mode): the required distance follows the
# minimal-pair weight M (see MP_BY; word-initial x START_W): the commonest pairs that together hold MP_FULL of all weight
# keep the full MIN_BITS / SHAPE_MIN; below that weight M_ref the share falls with M / M_ref (its square root for the skewed corpus weights) to 2/3, in sixths (1.5, 1.25,
# 1 bits at 1.5). Only the banned minimal pairs (TWINS) may be one coarse stroke apart (user, 2026-12-28: "The one-stroke minimum
# should only apply to explicitly banned minimal pairs"); every other pair, with or without minimal pairs, needs COARSE_OTHER
# coarse bits. (Reader bits alone do not say that: one-stroke pairs of <= 3.5-bit shapes span .7-2.3.) Grading the penalty instead of the distance would do nothing: 50 per bit is a ban even at 1/50. MP_SHARE = the matrix of shares (0/1 when not graded)
MP_GRADED = os.environ.get("MP_GRADED", str(int(os.environ.get("CX_MODE") in ("info", "price")))) == "1"
MP_FULL = float(os.environ.get("MP_FULL", .8))
MP_SHARE = MP.astype(float)
TWINS = [("s", "z"), ("w", "v")]                     # the banned ("never") minimal pairs
CMIN = np.full((NL, NL), COARSE_MIN)
if MP_GRADED:
    CMIN[:] = float(os.environ.get("COARSE_OTHER", 2))
    for a_, b_ in TWINS:
        CMIN[pos[a_], pos[b_]] = CMIN[pos[b_], pos[a_]] = COARSE_MIN
if MP_GRADED:
    _ws = np.sort(_W_mp[iu])[::-1]
    _mref = _ws[int((np.cumsum(_ws) < MP_FULL * _ws.sum()).sum())]
    MP_SHARE = np.round(6 * (2 + np.minimum(1., (_W_mp / _mref) ** (1. if MP_BY == "list" else .5))) / 3) / 6
    for a_, b_ in TWINS:
        MP_SHARE[pos[a_], pos[b_]] = MP_SHARE[pos[b_], pos[a_]] = 0.
    print(f"minimal pairs graded (full distance from weight {_mref:.5f}): pairs at share " + ", ".join(
        f"{v:.2f}: {int((MP_SHARE[iu] == v).sum())}" for v in np.unique(MP_SHARE[iu])[::-1]), flush=True)
    pd.DataFrame(_W_mp, index=LET, columns=LET).round(6).to_csv(os.path.join(OUT, "minimal_pair_matrix.tsv"), sep="\t")
print(f"{NL} letters, {NC} codewords; {int(MP[iu].sum())} of {len(iu[0])} letter pairs have minimal pairs "
      f"(must be >= {MIN_BITS:g} bits apart)", flush=True)

# complexity budget (user, 2026-12-08: "parameterize the design space to not get that complicated that fast at rare
# sounds"): frequency-weighted costs let rare letters pile on features almost for free, so each letter has a hard
# bit budget that grows slowly with rarity and is capped:
#   budget = CX_MIN + CX_SLOPE x (Huffman length - shortest Huffman length), at most CX_CAP   (bits of the codeword)
# codewords over a letter's budget are outside its design space
CX_MIN = float(os.environ.get("CX_MIN", HUF.min()))
CX_SLOPE = float(os.environ.get("CX_SLOPE", .5))
CX_CAP = float(os.environ.get("CX_CAP", 5))
BUDGET_CX = np.minimum(CX_CAP, CX_MIN + CX_SLOPE * (HUF - HUF.min()))
# CX_MODE=capacity (default): the linear budget cannot be met: shapes that stay >= 2 bits apart modulo symmetry
# keep one parity (codewords 1 bit apart cannot both be letters), e.g. within 6 bits 3 of 2 bits + 9 of 4 + 11 of 6,
# so the budget rises only when the shape space runs out. Down the frequency list (∅ = the ring), each letter gets
# the lowest bit level that still leaves a feasible nested set: an integer program picks orbits pairwise >=
# max(MIN_BITS, SHAPE_MIN) bits apart modulo symmetry and from the ring, with >= (letters budgeted <= L) of them at
# <= L bits for every level L (CX_TOP = the most any letter may get); then + CX_SLACK
# X_MAX (user, 2026-12-08: "have a stronger crossing cost"): codewords whose skeleton has more than X_MAX crossings
# (naturalness.py) are no letters at all, so the budgets are planned without them (with shapes >= 2 bits apart modulo
# symmetry, the 2-bit level holds LT, LP, CM (+), PN (x): only two of them crossing-free). Unset: no limit
X_MAX = os.environ.get("X_MAX")
X_OUT = np.zeros(NC, bool)
if X_MAX is not None:
    import naturalness as _NATx
    _nref = _NATx.reference()
    _xp = os.path.join(OUT, "naturalness_codes.json")
    _xc = json.load(open(_xp, encoding="utf8")) if os.path.exists(_xp) else {}
    _xcodes = _xc.get("codes", {}) if _xc.get("key") == _nref["key"] else {}
    X_OUT = np.array([(_xcodes.get(c) or _NATx.measure_lines(FP.realize(c), FP.width_of(c)))["X"] > float(X_MAX)
                      for c in CODES])
    X_OUT[RING] = False
    print(f"X_MAX {X_MAX}: {int(X_OUT.sum())} of {NC} codewords cross more often: no letters", flush=True)
CX_MODE = os.environ.get("CX_MODE", "capacity")
CX_SLACK = float(os.environ.get("CX_SLACK", 0))
CX_TOP = float(os.environ.get("CX_TOP", 6))
# CX_MODE=info (user, 2026-12-27: "budgets by relative frequency, not rank", read from -log2 p): budget = the simplest
# level + CX_INFO_SLOPE x (-log2 p - the commonest letter's -log2 p), rounded to half bits, so near-equal frequencies share
# a budget. The integer program only checks that the levels can be met. CX_INFO_SLOPE unset: the smallest slope on a .05
# grid (from 0) that is feasible and gives letters less than CX_TIE bits apart in -log2 p (default .07 = 5% in frequency)
# the same budget; CX_INFO_BASE unset: the lowest level any letter shape has
# TWINS_FREE (default in info mode): the "never" minimal pairs s/z and v/w may resemble each other (user, 2026-12-07 / 12-09,
# again 2026-12-28: "The ban on minimal pairs allows z to resemble the s letter"): no confusion cost between them and no
# shape of its own reserved for the rarer twin in the feasibility check. The coarse rule (>= 1 coarse bit apart) stays
TWINS_FREE = os.environ.get("TWINS_FREE", str(int(CX_MODE in ("info", "price")))) == "1"
# CX_MODE=price (user, 2026-12-28: "Switch to this approach"): complexity comes from the need to tell letters apart, not from a
# level per letter. The minimal-pair distances (MP_GRADED) set the need, frequency x bits x LAMBDAS sets the price, and the
# price is chosen on the saccade count. No ceilings, no ORDER. CX_TOP only bounds the pool: no letter should end up at it
if CX_MODE in ("capacity", "info", "price"):
    from scipy.optimize import milp, LinearConstraint, Bounds
    _sep = max(MIN_BITS, SHAPE_MIN)
    _rep = {}
    for _i, _o in enumerate(fc["orbit"]):
        if _i != RING and cbits[_i] <= CX_TOP and BDS[_i, RING] >= _sep and not X_OUT[_i]:
            # info mode: the wide and the narrow drawing of an orbit are both candidates (narrow ones are up to a bit lighter)
            _rep.setdefault((_o, CODES[_i].endswith("~")) if CX_MODE in ("info", "price") else _o, _i)
    _R = list(_rep.values())
    _n = len(_R)
    _A = [np.eye(_n)[a_] + np.eye(_n)[b_] for a_ in range(_n) for b_ in range(a_ + 1, _n)
          if BDS[_R[a_], _R[b_]] < _sep or (COSET and _cl[_R[a_]] == _cl[_R[b_]])]   # one cluster = one letter
    _levels = sorted({float(cbits[i]) for i in _R})

    def _feasible_set(budgets, obj=None):
        """Orbit representatives pairwise >= _sep apart (and from the ring) covering the nested budgets, or None."""
        A, lb = list(_A), [0.] * len(_A)
        lvs = sorted(set(_levels) | set(budgets))           # a budget between two shape levels counts at its own level
        for lv in lvs:
            A.append((cbits[_R] <= lv).astype(float))
            lb.append(sum(1 for x in budgets if x <= lv))
        ub = [1.] * len(_A) + [np.inf] * len(lvs)
        r_ = milp(np.zeros(_n) if obj is None else obj, constraints=LinearConstraint(np.array(A), lb, ub),
                  integrality=np.ones(_n), bounds=Bounds(0, 1))
        return [_R[k] for k in range(_n) if r_.x[k] > .5] if r_.status == 0 else None

    _plan = [k for k in range(NL - 1) if not (TWINS_FREE and LET[1 + k] in {b for _, b in TWINS})]
    _feasible = lambda budgets: _feasible_set([budgets[k] for k in _plan]) is not None

    budgets = []
    INFO = -np.log2(freq[1:] / freq.sum())
    if CX_MODE == "price":
        budgets = [CX_TOP] * (NL - 1)
    if CX_MODE == "info":
        _base = float(os.environ.get("CX_INFO_BASE", _levels[0]))

        def _info_budgets(sl):
            return [float(b) for b in np.minimum(CX_TOP, np.floor(2 * (_base + sl * (INFO - INFO.min())) + .5) / 2)]

        if os.environ.get("CX_INFO_SLOPE"):
            _slope = float(os.environ["CX_INFO_SLOPE"])
            if not _feasible(_info_budgets(_slope)):
                raise SystemExit(f"CX_MODE=info: slope {_slope:g} from {_base:g} bits leaves no feasible shape set")
        else:
            _tie = float(os.environ.get("CX_TIE", .07))
            _ties = [k for k in range(NL - 2) if INFO[k + 1] - INFO[k] < _tie]
            _slope = None
            for k in range(0, 121):
                b_ = _info_budgets(k * .05)
                split = [LET[1 + i] + "/" + LET[2 + i] for i in _ties if b_[i] != b_[i + 1]]
                ok_ = _feasible(b_)
                if ok_:
                    print(f"  slope {k * .05:.2f}: feasible, " + (f"splits near-ties {split}" if split else "no near-tie split"), flush=True)
                if ok_ and not split:
                    _slope = k * .05
                    break
            if _slope is None:
                raise SystemExit("CX_MODE=info: no slope up to 6 is feasible without splitting near-ties")
        budgets = _info_budgets(_slope)
        print(f"budgets from -log2 p: base {_base:g} bits, slope {_slope:g}; shapes per level (orbits): "
              + " ".join(f"<={lv:g}:{int((cbits[_R] <= lv).sum())}" for lv in _levels), flush=True)
    for k in range(1, NL) if CX_MODE == "capacity" else ():
        rest = [CX_TOP] * (NL - 1 - k)
        lv = next((lv for lv in _levels if (not budgets or lv >= budgets[-1]) and _feasible(budgets + [lv] + rest)), None)
        if lv is None:
            raise SystemExit(f"no feasible nested shape set within {CX_TOP:g} bits: raise CX_TOP")
        budgets.append(lv)
    BUDGET_CX = np.array([cbits[RING]] + budgets) + CX_SLACK
print("complexity budgets (bits): " + " ".join(f"{c} {b:g}" for c, b in zip(LET, BUDGET_CX))
      + (f"  (capacity, slack {CX_SLACK:g})" if CX_MODE == "capacity" else f"  (price: pool bound only, no ceilings)" if CX_MODE == "price" else f"  (info, slope {_slope:g}, slack {CX_SLACK:g})" if CX_MODE == "info" else f"  (min {CX_MIN:g}, slope {CX_SLOPE:g}, cap {CX_CAP:g})"), flush=True)
allowed = cbits[None, :] <= BUDGET_CX[:, None] + 1e-9
allowed[1:, RING] = False                            # the bare square / ring: ∅ only
allowed[0, RING] = True                              # ∅ = the ring whatever its bits
allowed[1:, CARRIER] = False
if os.environ.get("NULL_RING") == "1":               # the null onset keeps its ring (user; step 6): no other codeword for it
    allowed[0] = False
    allowed[0, RING] = True
FREE_NULL = os.environ.get("FREE_NULL") == "1"       # the vowel carrier's shape is searched too (user, 2026-12-29: "free up the vowel initial
_ringn = CODES.index(CODES[RING] + "~") if CODES[RING] + "~" in CODES else RING           # onset for the search"); ring, wide or narrow, in its pool
if FREE_NULL:
    assert os.environ.get("NULL_RING") != "1", "FREE_NULL and NULL_RING exclude each other"
    allowed[0, _ringn] = True
    allowed[1:, _ringn] = False                      # the ring stays the carrier's (and the medial w's) alone
allowed[:, X_OUT] = False
if os.environ.get("POOL_FROM"):                      # only the shapes of an earlier set, dealt out anew (the swap test of the price
    _pf = set(json.load(open(os.environ["POOL_FROM"], encoding="utf8"))["results"][0]["letters"].values())   # approach, with ORDER=1)
    allowed &= np.array([c in _pf for c in CODES])[None, :]
if os.environ.get("FORBID"):                         # one-pool rule (user, 2026-12-27): shapes taken by the medials or the -n bar, no onset
    allowed[:] &= ~np.isin(np.char.rstrip(np.array(CODES), "~"), os.environ["FORBID"].split(","))[None, :]
if os.environ.get("WIDE_ONLY") == "1":               # no narrow drawings (width floor: every onset at least about as wide as the average Latin letter,
    allowed &= ~np.char.endswith(np.array(CODES), "~")[None, :]          # user 2026-12-28; the narrow .45 letters are 70% of it, runs/width_yardstick.py)
print("codewords within budget per letter: " + " ".join(f"{c} {int(allowed[i].sum())}" for i, c in enumerate(LET)),
      flush=True)
if os.environ.get("DUMP_TERMS"):                     # quad_tier_prune.py: the letter-level terms of the objective, then stop
    np.savez(os.environ["DUMP_TERMS"], LET=np.array(LET), W_mp=_W_mp,
             n_pairs=np.array([[npairs.get((x, y), npairs.get((y, x), 0)) for y in LET] for x in LET], float), freq=freq, W=W, MP=MP, budget=BUDGET_CX, min_bits=MIN_BITS,
             shape_min=SHAPE_MIN, lambdas=np.array(LAMBDAS))
    print(f"wrote {os.environ['DUMP_TERMS']}", flush=True)
    sys.exit(0)


# crowding of frequent sequences (user, 2026-12-08: "crowding for frequent sequences should be penalized"):
# BG[i, j] = weight of letter i written directly before letter j at the letter gap (word list, freq_blend weights;
# a morph boundary, a medial or a reduced coda between them leaves a wider gap, so no adjacency); CRM[c1, c2] =
# crowding of codeword c1 followed by c2 at LET_GAP: per pair of strokes (one from each letter) max(0, GAP - d) / GAP.
# Cost SEQ_W x sum BGn x CRM (BGn normalised to 1: the average crowding per written adjacency)
import blockgram as B                                # noqa: E402
SEQ_W = float(os.environ.get("SEQ_W", 1e-3))
LET_GAP = float(os.environ.get("LET_GAP", .12 / .78))  # headline_render: .12 em, letter height .78 em
ASPECT = .75
REDUCED = set("lrms")
BG = np.zeros((NL, NL))
_parses = B.load_parses()
for w in words:
    els, _ = B.word_elements(w, _parses)
    pw, prev = weights.get(w, 0.) + FLOOR, None
    for e in els:
        if e[0] == "|":
            prev = None
            continue
        cur = e[1] if e[0] == "H" else (e[1] or "∅")
        if prev is not None:
            BG[pos[prev], pos[cur]] += pw
        if e[0] == "H":
            prev = cur
            continue
        med, fin = e[2], e[4]
        if fin in REDUCED or med:
            prev = None
        elif fin in ("y", "w"):
            prev = fin
        else:
            prev = cur
BGn = BG / BG.sum()
# W_MODE=coplaus (user, 2026-12-09: search objective = context-conditional confusion cost): the pair weight is the
# co-plausibility C[a, b] = sum_ctx p(ctx) p(a | ctx) p(b | ctx) of two onsets in the same context, instead of the
# minimal-pair weight. Contexts: the word with this onset slot masked (lexicon, freq_blend weights: what a reader who
# has the rest of the word still has to tell apart; nonzero only for minimal pairs) mixed COPL_LOCAL with a local
# context (word-initial or not, the block's medial + vowel + final, the previous element's last letter): the rest of
# the word is read noisily too. Default minpair keeps the old weights.
W_MODE = os.environ.get("W_MODE", "minpair")
COPL_LOCAL = float(os.environ.get("COPL_LOCAL", .2))
LKM = LK
if W_MODE == "coplaus":
    _cw, _cl = defaultdict(lambda: defaultdict(float)), defaultdict(lambda: defaultdict(float))
    for w in words:
        try:
            els, _ = B.word_elements(w, _parses)
        except Exception:
            continue
        pw = weights.get(w, 0.) + FLOOR
        els = [tuple(e) for e in els]
        for k, e in enumerate(els):
            if e[0] not in ("B", "H"):
                continue
            on = e[1] or "∅"
            if on not in pos:
                continue
            masked = tuple(x if i != k else (x[0], "?") + tuple(x[2:]) for i, x in enumerate(els))
            prev = els[k - 1] if k and els[k - 1][0] != "|" else None
            last = "" if prev is None else ((prev[4] or prev[3]) if prev[0] == "B" else prev[1])
            _cw[masked][on] += pw
            _cl[(prev is None, tuple(e[2:]), last)][on] += pw

    def _coplaus(ctxs):
        C = np.zeros((NL, NL))
        for d in ctxs.values():
            tot = sum(d.values())
            ks = [pos[c] for c in d]
            v = np.array(list(d.values()))
            C[np.ix_(ks, ks)] += np.outer(v, v) / tot
        np.fill_diagonal(C, 0.)
        return C / (C.sum() / 2)
    _Cw, _Cl = _W_mp if MP_BY == "list" else _coplaus(_cw), _coplaus(_cl)   # both sum to 1 over the pairs
    W = (1 - COPL_LOCAL) * _Cw + COPL_LOCAL * _Cl
    _top = sorted(((W[i, j], LET[i] + "/" + LET[j]) for i, j in zip(*iu)), reverse=True)[:10]
    # MIS_FROM (user, 2026-12-28: "Build this": the word list sets the minimum distances only, running text sets the misread cost):
    # glob of doubt logs (rational_reader.doubt_log via saccade_info SAC_LOG, training chunks only) of the letter set in
    # MIS_SET (code_assign json). MIS_KIND=look: S[a, b] = share of the further looks at which the reader is torn between onsets a
    # and b with THAT set's shapes; the cost of new shapes is S x likeness_new / likeness_old, so W = S / (likeness_old +
    # MIS_EPS) (the EPS keeps pairs the old shapes never confuse from dominating). MIS_KIND=ctx: the context alone, no shapes.
    # MIS_LK: likeness under hard viewing for the misread cost (quad_hard_likeness.py; the distance rules keep LK); MIS_SCALE: the
    # predicted relative saccade change per unit of the pair term (fit of 2026-12-28), so the whole cost is in saccades
    if os.environ.get("MIS_LK"):
        LKM = np.load(os.environ["MIS_LK"]).astype(LK.dtype)
        assert LKM.shape == LK.shape
    if os.environ.get("MIS_FROM"):
        import glob
        _kind = os.environ.get("MIS_KIND", "look")
        _globs, _msets = os.environ["MIS_FROM"].split(";"), os.environ.get("MIS_SET", "").split(";")     # several letter sets: ";"
        _S, _nf = np.zeros((NL, NL)), 0
        for _k, _g in enumerate(_globs):                 # one normalised weight matrix per logged set, averaged
            _files = sorted(glob.glob(_g))
            assert _files, f"no doubt logs at {_g}"
            _nf += len(_files)
            _s1 = np.zeros((NL, NL))
            for _f in _files:
                _z = np.load(_f)
                _o = np.array([pos.get(x or "∅", -1) for x in _z["onset"]])
                _r = _z["rest"]
                _M = _z[_kind] * np.where(_r[:, None] == _r[None, :], 1., .5) / float(_z["words"])      # other slots differ too: half
                _P = np.zeros((len(_o), NL))
                _P[np.flatnonzero(_o >= 0), _o[_o >= 0]] = 1.
                _s1 += _P.T @ _M @ _P / len(_files)
            np.fill_diagonal(_s1, 0.)
            _s1 = _s1 + _s1.T
            if _kind == "look":
                _ms = json.load(open(_msets[_k], encoding="utf8"))["results"][0]["letters"]
                _mi = [CODES.index(_ms[c]) for c in LET]
                _L0 = LKM[np.ix_(_mi, _mi)]
                _s1 = _s1 / (_L0 + float(os.environ.get("MIS_EPS", .01)) * np.median(_L0))
                np.fill_diagonal(_s1, 0.)
            _s1 /= _s1.sum() / 2
            if _k:
                print(f"   weights of log {_k} vs log 0: Spearman {__import__('scipy.stats').stats.spearmanr(_s1[iu], _s0[iu])[0]:.2f}", flush=True)
            else:
                _s0 = _s1
            _S += _s1 / len(_globs)
        W = _S / (_S.sum() / 2)
        print(f"MIS_FROM {_kind}, {_nf} logs of {len(_globs)} letter sets", flush=True)
    if TWINS_FREE:
        print("twins: confusion cost dropped for " + ", ".join(f"{a}/{b} (was {W[pos[a], pos[b]]:.5f})" for a, b in TWINS), flush=True)
        for a, b in TWINS:
            W[pos[a], pos[b]] = W[pos[b], pos[a]] = 0.
    W = W * float(os.environ.get("MIS_SCALE", 1))
    print(f"W_MODE=coplaus (local share {COPL_LOCAL:g}): heaviest pairs " + ", ".join(f"{s} {v:.3f}" for v, s in _top)
          + f"; rank agreement with the minimal-pair weights {__import__('scipy.stats').stats.spearmanr(W[iu], _W_mp[iu])[0]:.2f}",
          flush=True)
WID = np.array(fc.get("widths") or [FP.width_of(c) for c in CODES], float)   # drawn widths (narrow letters, user)
_lines = [[[(x * w_, y) for x, y in l] for l in FP.realize(c, {"round": ROUND_SQUARES})]
          for c, w_ in zip(CODES, WID)]
import naturalness as NAT                                  # noqa: E402
_nat_ref = NAT.reference()
_nw = "" if FP.NARROW_W == .45 else f"_n{FP.NARROW_W:g}"   # the cache names letters by code only: another narrow width, another file
_nat_path = os.path.join(OUT, f"naturalness_codes{_nw}.json")    # cache: code (with ~) -> stats, under the reference key
_nat_c = json.load(open(_nat_path, encoding="utf8")) if os.path.exists(_nat_path) else {}
if _nat_c.get("key") != _nat_ref["key"]:
    _nat_c = {"key": _nat_ref["key"], "codes": {}}
_new = 0
for c, w_ in zip(CODES, WID):
    if c not in _nat_c["codes"]:
        _nat_c["codes"][c] = NAT.measure_lines(FP.realize(c, {"round": ROUND_SQUARES}), w_)
        _new += 1
if _new:
    json.dump(_nat_c, open(_nat_path, "w", encoding="utf8"))
_ms = [_nat_c["codes"][c] for c in CODES]
NAT_M = {k: np.array([m[k] for m in _ms], float) for k in NAT.KINDS + ("pen", "ink")}
_nc = np.array([NAT.costs(m, _nat_ref) for m in _ms])     # (pen, junction, ink) per codeword
NAT_COST = PEN_W * _nc[:, 0] + JUNC_W * (_nc[:, 1] - _nc[:, 1].min()) + INK_W * _nc[:, 2] + X_W * NAT_M["X"]
AES = np.zeros(NC)
if AES_W:
    import letter_beauty as LB                              # noqa: E402
    AES = np.array([LB.of_code(c, FP.ASPECT, float(WID[np.char.endswith(CODES, "~")].min())) [0] for c in CODES])
    if FREE_NULL:                                       # drawn as a circle, not as the box of its code: one stroke, symmetric
        AES[[RING, _ringn]] = 0.
print(f"naturalness: {_new} codewords measured; pen/junction/ink weights {PEN_W:g}/{JUNC_W:g}/{INK_W:g}", flush=True)


def _crowd(l1, l2, w1=ASPECT):
    s = 0.
    dx = w1 + LET_GAP
    for p in l1:
        if max(x for x, _ in p) < w1 - FP.GAP:
            continue
        for q in l2:
            if min(x for x, _ in q) > FP.GAP:
                continue
            q2 = [(x + dx, y) for x, y in q]
            d = min(FP._seg_dist(a, b, c, e) for a, b in zip(p, p[1:]) for c, e in zip(q2, q2[1:]))
            s += max(0., FP.GAP - d) / FP.GAP
    return s


# measured even at SEQ_W 0 (reported); only usable codewords; Rust globasa_fast.crowd_matrix (same as _crowd)
_use = np.where(allowed.any(0))[0]
if fast is not None and hasattr(fast, "crowd_matrix"):
    CRM = np.asarray(fast.crowd_matrix([[list(map(tuple, l)) for l in g] for g in _lines], _use.tolist(),
                                       WID.tolist(), LET_GAP, FP.GAP))
else:
    print("(fallback: globasa_fast.crowd_matrix not built) sequence crowding in Python, slow", flush=True)
    CRM = np.zeros((NC, NC))
    for _a in _use:
        for _b in _use:
            CRM[_a, _b] = _crowd(_lines[_a], _lines[_b], WID[_a])
_top = sorted(((BGn[i, j], LET[i] + LET[j]) for i in range(NL) for j in range(NL)), reverse=True)[:10]
print(f"sequence crowding (weight {SEQ_W:g}, letter gap {LET_GAP:.3f}): {int((BG > 0).sum())} adjacent letter pairs; "
      "most frequent: " + ", ".join(f"{s} {v:.3f}" for v, s in _top), flush=True)


# BLOCK_CROWD=1 (user report 2026-12-09: the 1-D letter chain ignores the block structure): crowding counted on the
# glyph stream saccade_info reads (its element_glyphs, read from saccade_info.py, one definition): a medial is a full
# letter after its onset (the onset then carries the virama), -y/-w outside ay/aw full letters, l r m s codas reduced
# glyphs in their RWF column (forms from CODA_CODE), every glyph with its mark state drawn from the mark layout
# (MARK_LAYOUT "config|side|scale" of out/mark_optimizer.json at h MARK_H). Neighbouring glyphs stand BLOCK_GAP
# letter heights apart (saccade_info: .1 em = .128 h, no extra bearing). Crowding of two drawings = sum over stroke
# pairs of max(0, GAP - d) / GAP (as _crowd). Pair terms: letter strokes of two neighbouring glyphs (CRM at
# BLOCK_GAP); unary terms (the other side is fixed): a letter with its own marks, with the coda after it, with the
# previous glyph's marks / coda and the next glyph's marks. Normalised per written glyph adjacency, like BGn.
BLOCK_CROWD = os.environ.get("BLOCK_CROWD", "0") == "1"
BLOCK_GAP = float(os.environ.get("BLOCK_GAP", .1 / .78))


def _crowd_off(l1, l2, dx, dy=0.):
    """Crowding between two drawings (letter-height units), l2 shifted by (dx, dy)."""
    s = 0.
    for p in l1:
        for q in l2:
            q2 = [(x + dx, y + dy) for x, y in q]
            if len(p) < 2 or len(q2) < 2:
                continue
            d = min(FP._seg_dist(a, b, c, e) for a, b in zip(p, p[1:]) for c, e in zip(q2, q2[1:]))
            s += max(0., FP.GAP - d) / FP.GAP
    return s


if BLOCK_CROWD:
    import ast as _ast
    import math as _math
    from PIL import ImageFont as _IF
    import tejameskri_extract as _TX
    _fnt = _IF.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 1000)
    _XH = (_fnt.getbbox("x")[3] - _fnt.getbbox("x")[1]) / 1000
    _ns = {"math": _math, "np": np, "TX": _TX, "XH_EM": _XH, "EM_PER_H": .78, "ASPECT": ASPECT}
    for _node in _ast.parse(open(os.path.join(HERE, "mark_optimizer.py"), encoding="utf8").read()).body:
        _nm = [t.id for t in _node.targets if isinstance(t, _ast.Name)] if isinstance(_node, _ast.Assign) else []
        if (isinstance(_node, _ast.FunctionDef) and _node.name in ("geometry", "place", "zone", "mark_state")) or \
                set(_nm) & {"BASE", "th", "SHAPES", "VOWELS", "DIPH", "MEDIALS", "CONFIGS"}:
            exec(compile(_ast.Module([_node], []), "mark_optimizer.py", "exec"), _ns)
    _cfg, _side, _scale = os.environ.get("MARK_LAYOUT", "vowels + -n|both sides|1.0").split("|")
    _mh = int(os.environ.get("MARK_H", 13))
    _row = next(r for r in json.load(open(os.path.join(OUT, "mark_optimizer.json"), encoding="utf8"))["runs"]
                if r.get("feasible", True) and r["config"] == _cfg and r["side"] == _side
                and r["scale"] == float(_scale) and r["h"] == _mh)
    _MK = {mk: (v.split()[0], tuple(v.split()[1].split("-"))) for mk, v in _row["marks"].items()}
    _K = _ns["CONFIGS"][_cfg]
    _cc = json.load(open(os.environ["CODA_CODE"], encoding="utf8"))
    _ch, _cwf = float(_cc.get("coda_h", 1.)), float(_cc.get("coda_w", 5 / 9))
    _cf = {c: (v if isinstance(v, str) else v.get("code")) for c, v in (_cc.get("codas") or _cc.get("assignment")).items()}
    # the codas come from the Full-frame stage (stems L C R T M B, diagonals P N); the quadrant frames draw the same strokes from their pieces
    _LEG = {"L": "[ad][dg]", "C": "[be][eh]", "R": "[cf][fi]", "T": "[ab][bc]", "M": "[de][ef]", "B": "[gh][hi]", "P": "[ce][eg]", "N": "[ae][ei]"}
    _cd = (lambda v: "".join(_LEG[ch] for ch in v if ch in _LEG)) if FP.FRAME in FP.QUAD_FRAMES else (lambda v: v)
    CODA_L = {c: [[(x * ASPECT * _cwf, 1 - _ch + y * _ch) for x, y in l] for l in FP.realize(_cd(v))] for c, v in _cf.items()}
    _sg = {"mark_state": _ns["mark_state"], "CODA": CODA_L, "N_CODA": False, "N_OVERLAP": False, "STACK": False}   # code_assign: -n stays a mark, medials are letters (no stacked layout modelled here)
    for _node in _ast.parse(open(os.path.join(HERE, "saccade_info.py"), encoding="utf8").read()).body:
        if isinstance(_node, _ast.FunctionDef) and _node.name == "element_glyphs":
            exec(compile(_ast.Module([_node], []), "saccade_info.py", "exec"), _sg)
    _MKL = {mk: [[(x, y) for x, y in l] for l in _ns["place"](*_MK[mk], _mh, float(_scale), 0)] for mk in _MK}
    marks_of = lambda ms: [l for mk in ms if mk in _MKL for l in _MKL[mk]]
    # glyph stream statistics: pair weights between letters, and unary contexts per letter
    BGb = np.zeros((NL, NL))
    # BAR_N=1 (coordinator, 2026-12-10, step 6): the -n bar | beside its onsets. N_THIN_W = the bar's slot width / (RWF x ASPECT) as in saccade_info
    BAR_N = os.environ.get("BAR_N", "0") == "1"
    NTW = float(os.environ.get("N_THIN_W", .2))
    BAR_SLOT = NTW * (5 / 9) * ASPECT
    BAR_L = [[(0., .4), (0., 1.)]]
    BARF = [np.zeros(NL), np.zeros(NL)]          # weight of each onset followed / preceded by a bar
    _un = defaultdict(float)            # (letter, kind, key) -> weight; kinds: own marks, coda after, prev/next ctx
    _tot = 0.
    for w in words:
        try:
            els, _ = B.word_elements(w, _parses)
        except Exception:
            continue
        pw = weights.get(w, 0.) + FLOOR
        gs = _sg["element_glyphs"]([e for e in els if e[0] != "|"], _K)
        if BAR_N:                       # -n as a bar | in the coda slot of a block without a medial: after its onset, before the next block's onset
            _ee = [e for e in els if e[0] != "|"]
            for k, e in enumerate(_ee):
                if e[0] == "B" and e[4] == "n" and not e[2] and (e[1] or "∅") in pos:
                    _un[(e[1] or "∅", "barafter", ())] += pw
                    BARF[0][pos[e[1] or "∅"]] += pw
                    if k + 1 < len(_ee) and _ee[k + 1][0] == "B" and (_ee[k + 1][1] or "∅") in pos:
                        _un[(_ee[k + 1][1] or "∅", "barbefore", ())] += pw
                        BARF[1][pos[_ee[k + 1][1] or "∅"]] += pw
        for k, (kind, t, _) in enumerate(gs):
            if kind == "full":
                on, ms = t
                if on in pos:
                    _un[(on, "own", ms)] += pw
            if k + 1 < len(gs):
                _tot += pw
                k2, t2, _ = gs[k + 1]
                if kind == "full" and k2 == "full" and t[0] in pos and t2[0] in pos:
                    BG_ = (pos[t[0]], pos[t2[0]])
                    BGb[BG_] += pw
                    _un[(t2[0], "prevmarks", t[1])] += pw          # previous glyph's marks next to this letter
                    _un[(t[0], "nextmarks", t2[1])] += pw          # next glyph's marks next to this letter
                elif kind == "full" and k2 == "coda" and t[0] in pos:
                    _un[(t[0], "codaafter", t2)] += pw
                elif kind == "coda" and k2 == "full" and t2[0] in pos:
                    _un[(t2[0], "codabefore", t)] += pw
    UB = np.zeros((NL, NC))
    _wd = WID                                                       # drawn letter widths (letter heights)
    _cache = {}
    for (c, kind, key), v in _un.items():
        i = pos[c]
        ck = (kind, key)
        if ck not in _cache:
            col = np.zeros(NC)
            for cw in _use:
                L_ = _lines[cw]
                if kind == "own":
                    col[cw] = _crowd_off(L_, marks_of(key), 0.)          # marks are in letter units already
                elif kind == "codaafter":
                    col[cw] = _crowd_off(L_, CODA_L[key], _wd[cw] + BLOCK_GAP)
                elif kind == "barafter":       # the bar's stem stands in the middle of its slot, a letter gap after the letter
                    col[cw] = _crowd_off(L_, BAR_L, _wd[cw] + BLOCK_GAP + BAR_SLOT / 2)
                elif kind == "barbefore":
                    col[cw] = _crowd_off(BAR_L, L_, BAR_SLOT / 2 + BLOCK_GAP)
                elif kind == "codabefore":
                    col[cw] = _crowd_off(CODA_L[key], L_, ASPECT * _cwf + BLOCK_GAP)
                elif kind == "prevmarks":       # marks of the previous glyph (a standard-width letter box) on the left
                    col[cw] = _crowd_off(marks_of(key), L_, ASPECT + BLOCK_GAP)
                else:                           # nextmarks: marks of the next glyph on the right
                    col[cw] = _crowd_off(L_, marks_of(key), _wd[cw] + BLOCK_GAP)
            _cache[ck] = col
        UB[i] += v * _cache[ck]
    if fast is not None and hasattr(fast, "crowd_matrix"):
        CRMb = np.asarray(fast.crowd_matrix([[list(map(tuple, l)) for l in g] for g in _lines], _use.tolist(),
                                            WID.tolist(), BLOCK_GAP, FP.GAP))
    else:
        print("(fallback: globasa_fast.crowd_matrix not built) block crowding in Python, slow", flush=True)
        CRMb = np.zeros((NC, NC))
        for _a in _use:
            for _b in _use:
                CRMb[_a, _b] = _crowd_off(_lines[_a], _lines[_b], WID[_a] + BLOCK_GAP)
    BGb /= _tot
    UB /= _tot
    print(f"BLOCK_CROWD: glyph stream of {_cfg}, {_side}, x{_scale} (h {_mh}); letter-letter share of adjacencies "
          f"{BGb.sum():.2f}; {len(_cache)} unary contexts (own marks, codas, neighbours' marks)", flush=True)


def seq_crowd_1d(a):
    return (BGn * CRM[np.ix_(a, a)]).sum()


def seq_crowd_block(a):
    return (BGb * CRMb[np.ix_(a, a)]).sum() + UB[np.arange(NL), a].sum()


def seq_crowd(a):
    return seq_crowd_block(a) if BLOCK_CROWD else seq_crowd_1d(a)


# ORDER=1 (user, 2026-12-28: "the info level is a ceiling, not a target. Letters should still get the simplest shapes with
# letters with less bits having priority in being simple"): hard rule, no letter is simpler than a commoner one (pairs
# at least CX_TIE bits apart in -log2 p; the null onset's ring is exempt). Violation = the bits by which it is broken
ORDER = os.environ.get("ORDER", "0") == "1"
ORD = np.zeros((NL, NL))
if ORDER:
    _inf = -np.log2(freq / freq.sum())
    ORD[1:, 1:] = _inf[None, 1:] - _inf[1:, None] >= float(os.environ.get("CX_TIE", .07)) - 1e-9    # [i, j]: i clearly commoner than j


ANC = np.zeros((len(freq), NC))
if ANC_W:
    import phoenician as PH                                 # noqa: E402
    ANC = PH.distance(CODES, LET)[0]
    if ANC_WRONG:                                           # look-alikes from other sounds, in units of the ancestral distance
        ANC = ANC + ANC_WRONG * PH.wrong(CODES, LET)[0]


def parts(a):
    mis = (W[iu] * LKM[a[iu[0]], a[iu[1]]]).sum() + SEQ_W * seq_crowd(a)
    cx = (freq * cx_term(cbits[a] + CROSS_W * cross[a], HUF)).sum()          # complexity cost (+ crossings)
    mis = mis + RES_W * (freq * res_cost[a]).sum()                            # reserved bits used by letters
    mis = mis + WIDTH_W * (freq * WID[a] / ASPECT).sum()                       # text width (narrow letters)
    mis = mis + (freq * NAT_COST[a]).sum()                                     # natural letters
    mis = mis + ANC_W * ((freq / freq.sum() + 1 / len(a)) / 2 * ANC[np.arange(len(a)), a]).sum()      # descent look
    mis = mis + AES_W * ((freq / freq.sum() + 1 / len(a)) / 2 * AES[a]).sum()      # good looks
    viol = np.maximum(0., MP_SHARE[iu] * MIN_BITS - BD[a[iu[0]], a[iu[1]]]).sum() \
        + np.maximum(0., MP_SHARE[iu] * SHAPE_MIN - BDS[a[iu[0]], a[iu[1]]]).sum() \
        + np.maximum(0., CMIN[iu] - BDC[a[iu[0]], a[iu[1]]]).sum() \
        + (ORD * np.maximum(0., cbits[a][:, None] - cbits[a][None, :])).sum()
    return mis, cx, viol


def terms(lam):
    """The objective as pair terms (W: letters x letters over ordered pairs, Tab: codewords x codewords) and a unary
    table U (letters x codewords); cost(a) = sum_t sum_ij W_t[i, j] Tab_t[a_i, a_j] + sum_i U[i, a_i] = the same
    value as cost() from parts()."""
    up = lambda M: np.triu(M, 1)
    # one hinge table per required distance (share of MIN_BITS / SHAPE_MIN)
    T = [(up(W), LKM)] + [(50. * up((MP_SHARE == sh).astype(float)), np.maximum(0., sh * MIN_BITS - BD) + np.maximum(0., sh * SHAPE_MIN - BDS))
                         for sh in np.unique(MP_SHARE[iu]) if sh > 0] + [(50. * up((CMIN == cm).astype(float)), np.maximum(0., cm - BDC)) for cm in np.unique(CMIN[iu])]
    if SEQ_W:
        T.append((SEQ_W * BGb, CRMb) if BLOCK_CROWD else (SEQ_W * BGn, CRM))
    if ORDER:
        T.append((50. * ORD, np.maximum(0., cbits[:, None] - cbits[None, :])))
    U = (SEQ_W * UB if BLOCK_CROWD and SEQ_W else 0.) + lam * freq[:, None] * cx_term(cbits[None, :] + CROSS_W * cross[None, :], HUF[:, None]) \
        + RES_W * freq[:, None] * res_cost[None, :] + WIDTH_W * freq[:, None] * (WID / ASPECT)[None, :] \
        + freq[:, None] * NAT_COST[None, :] + AES_W * (freq / freq.sum() + 1 / len(freq))[:, None] / 2 * AES[None, :] \
        + ANC_W * (freq / freq.sum() + 1 / len(freq))[:, None] / 2 * ANC
    return T, U


def faq(T, U, P0, iters):
    """Frank-Wolfe on the relaxation (rows sum to 1, columns <= 1, disallowed cells 0), exact line search on the
    quadratic; returns the rounded assignment (nearest permutation by linear assignment)."""
    from scipy.optimize import linear_sum_assignment
    BIG = 1e9
    P = P0
    f = lambda P: sum((Wt * (P @ Tt @ P.T)).sum() for Wt, Tt in T) + (U * P).sum()
    for _ in range(iters):
        G = U + sum(Wt @ P @ Tt.T + Wt.T @ P @ Tt for Wt, Tt in T)
        r, c = linear_sum_assignment(np.where(allowed, G, BIG))
        Q = np.zeros_like(P)
        Q[r, c] = 1.
        D = Q - P
        b_ = (G * D).sum()
        if b_ > -1e-12:
            break
        c2 = sum((Wt * (D @ Tt @ D.T)).sum() for Wt, Tt in T)
        alpha = 1. if c2 <= 0 else min(1., -b_ / (2 * c2))
        P = P + alpha * D
    r, c = linear_sum_assignment(np.where(allowed, -P, BIG))
    a = np.empty(NL, int)
    a[r] = c
    return a, f(P)


def cost_of(a, lam):
    m, c, v = parts(a)
    return m + lam * c + 50. * v


def search(lam):
    """FAQ starts (the barycentre + FAQ_STARTS - 1 perturbed ones, fixed seeds), each rounded and descended."""
    T, U = terms(lam)
    rng = np.random.default_rng(int(os.environ.get("SEARCH_SEED", 11)))   # SEARCH_SEED: other random starts (default 11 = the older runs)
    bary = allowed / allowed.sum(1, keepdims=True)
    starts = []
    if os.environ.get("START_FROM"):                 # an earlier result as one more start (comparisons)
        _r = json.load(open(os.environ["START_FROM"], encoding="utf8"))["results"][0]["letters"]
        _a0 = np.array([CODES.index(_r[c]) for c in LET])
        print(f"   START_FROM objective {cost_of(_a0, lam):.6f}", flush=True)
        # letters over this run's budgets (2026-12-28: the older sets had other budgets) move to the cheapest free codeword
        for i in np.flatnonzero(~allowed[np.arange(NL), _a0]):
            free = [c for c in np.flatnonzero(allowed[i]) if c not in set(_a0.tolist())]
            costs = []
            for c in free:
                b_ = _a0.copy()
                b_[i] = c
                m_, c_, v_ = parts(b_)
                costs.append(m_ + lam * c_ + 50. * v_)
            print(f"   START_FROM {LET[i]}: {CODES[_a0[i]]} outside its budget -> {CODES[free[int(np.argmin(costs))]]}", flush=True)
            _a0[i] = free[int(np.argmin(costs))]
        starts_extra = [_a0]
    else:
        starts_extra = []
    if os.environ.get("SEARCH_SKIP") == "1" and starts_extra:        # CERTIFY only: START_FROM is the incumbent
        _c = (lambda m, c_, v: m + lam * c_ + 50. * v)(*parts(starts_extra[0]))
        return [(starts_extra[0], _c)]
    for k in range(FAQ_STARTS):
        P0 = bary if k == 0 else bary * rng.gamma(1., 1., bary.shape)
        P0 = P0 / P0.sum(1, keepdims=True)
        starts.append(faq(T, U, P0, FAQ_ITERS)[0])
    starts += starts_extra
    if CX_MODE in ("capacity", "info", "price"):    # feasible starts from the capacity program (user: no annealing)
        from scipy.optimize import linear_sum_assignment
        for k in range(CAP_STARTS):
            obj = cbits[_R] if k == 0 else rng.random(len(_R))
            sel = _feasible_set(list(BUDGET_CX[1:] - CX_SLACK), obj)
            C_ = np.array([[U[i, c] if allowed[i, c] else 1e9 for c in sel] for i in range(1, NL)])
            r, c = linear_sum_assignment(C_)
            a = np.empty(NL, int)
            a[0] = RING
            a[1 + r] = np.array(sel)[c]
            starts.append(a)
    cost = lambda a: (lambda m, c, v: m + lam * c + 50. * v)(*parts(a))
    if fast is not None and hasattr(fast, "code_local_search"):
        f64 = lambda M: np.ascontiguousarray(M, dtype=np.float64)
        out = fast.code_local_search([f64(Wt) for Wt, _ in T], [f64(Tt) for _, Tt in T], f64(U),
                                     np.ascontiguousarray(allowed), [list(map(int, a)) for a in starts], PAIR_TOP,
                                     TABU_ITERS, TENURE, LNS_K, LNS_SWEEPS)
        runs = [(np.array(a), c) for a, c in out]
    else:
        print("(fallback: globasa_fast.code_local_search not built) Python descent, singles and swaps only",
              flush=True)
        runs = [polish(a, cost) for a in starts]
    print("   per start: " + " ".join(f"{c:.6f}" for _, c in runs), flush=True)
    for a, c in runs:                                   # the Rust objective must equal the Python one
        assert abs(cost(a) - c) < 1e-6 * max(1., abs(c)), (cost(a), c)
    return runs


def polish(a, cost):
    """Steepest descent over every single move (letter -> unused codeword) and swap, to a local optimum."""
    cur = cost(a)
    while True:
        used = set(a.tolist())
        best_d, best_b = 0., None
        for i in range(NL):
            for c in range(NC):
                if c in used or not allowed[i, c]:
                    continue
                b = a.copy()
                b[i] = c
                d = cost(b) - cur
                if d < best_d - 1e-12:
                    best_d, best_b = d, b
        for i, j in itertools.combinations(range(NL), 2):
            if allowed[i, a[j]] and allowed[j, a[i]]:
                b = a.copy()
                b[i], b[j] = b[j], b[i]
                d = cost(b) - cur
                if d < best_d - 1e-12:
                    best_d, best_b = d, b
        if best_b is None:
            return a, cur
        a, cur = best_b, cur + best_d


# EVAL_FROM (audit 2026-12-09: does the search objective rank alphabets like the saccade count?): score given
# alphabets ("path.json:row,..." of code_assign outputs) under this run's objective at LAMBDAS[0]; no search
if os.environ.get("EVAL_FROM"):
    lam = LAMBDAS[0] * 2e-3
    ev = []
    for spec in os.environ["EVAL_FROM"].split(","):
        path, row = spec.rsplit(":", 1)
        lt = json.load(open(path, encoding="utf8"))["results"][int(row)]["letters"]
        if any(lt[c] not in CODES for c in LET):
            print(f"  {spec}: codeword outside this letter space, skipped", flush=True)
            continue
        a = np.array([CODES.index(lt[c]) for c in LET])
        mis, cx, viol = parts(a)
        _bad = [(LET[i], LET[j], round(float(BD[a[i], a[j]]), 2), round(float(BDS[a[i], a[j]]), 2)) for i, j in zip(*iu)
                if BD[a[i], a[j]] < MP_SHARE[i, j] * MIN_BITS - 1e-9 or BDS[a[i], a[j]] < MP_SHARE[i, j] * SHAPE_MIN - 1e-9]
        _bc = [(LET[i], LET[j], round(float(BDC[a[i], a[j]]), 2)) for i, j in zip(*iu) if BDC[a[i], a[j]] < CMIN[i, j] - 1e-9]
        print(f"  {spec}: minimal pairs under MIN_BITS {MIN_BITS:g} / SHAPE_MIN {SHAPE_MIN:g} (letter, letter, bits, bits mod symmetry): {_bad}; "
              f"coarse-rule pairs: {_bc}", flush=True)
        cr1 = float(seq_crowd_1d(a))
        crb = float(seq_crowd_block(a)) if BLOCK_CROWD else None
        print(f"  {spec}: crowding per adjacency, 1-D chain {cr1:.3f}" + (f", block-aware {crb:.3f}" if BLOCK_CROWD else ""),
              flush=True)
        ev.append({"spec": spec, "crowd_1d": cr1, "crowd_block": crb,
                   "objective": float(mis + lam * cx + 50. * viol), "misreads": float(mis),
                   "crowding": float(seq_crowd(a)), "width": float((freq * WID[a]).sum()), "nat": float((freq * NAT_COST[a]).sum()), "awkward": float(AES[a].mean()),
                   "pair_misreads": float((W[iu] * LKM[a[iu[0]], a[iu[1]]]).sum()), "complexity": float(cx), "violations": float(viol)})
        for c in os.environ.get("SCAN_LETTER", "").split():       # every codeword for one letter, the others fixed
            i = LET.index(c)
            T_, U_ = terms(lam)
            v = U_[i].copy()
            for w_, t_ in T_:
                for j in range(len(LET)):
                    if j != i:
                        v += w_[i, j] * t_[:, a[j]] + w_[j, i] * t_[a[j], :]
            for k in np.argsort(v)[:int(os.environ.get("SCAN_TOP", 24))]:
                print(f"  SCAN {c} {v[k] - v[a[i]]:+.5f} {CODES[k]} awkward {AES[k]:.2f} descent {ANC[i, k]:.2f} bits {cbits[k]:.1f}", flush=True)
        print(f"  {spec}: objective {ev[-1]['objective']:.6f} (misreads {mis:.5f}, complexity {cx:.3f}, "
              f"violations {viol:g})", flush=True)
    json.dump(ev, open(os.path.join(OUT, f"code_assign_eval{os.environ.get('TAG', '')}.json"), "w"), indent=1)
    sys.exit(0)
def glb(lam):
    """Gilmore-Lawler lower bound of the objective (terms(lam)): every pair term split half to each letter; for each
    letter i and codeword c, the cheapest injective placement of the other letters given c (one linear assignment),
    then a linear assignment of letters to codewords over those bounds. Valid for any assignment, so best - GLB is
    the largest possible optimality gap."""
    from scipy.optimize import linear_sum_assignment
    T, U = terms(lam)
    BIG = 1e6
    Ws = [Wt + Wt.T for Wt, _ in T]
    Ts = [Tt for _, Tt in T]
    B_ = np.full((NL, NC), BIG)
    for i in range(NL):
        cs = np.flatnonzero(allowed[i])
        others = [j for j in range(NL) if j != i]
        H = sum(.5 * Wt[i, others][None, :, None] * Tt[cs][:, None, :] for Wt, Tt in zip(Ws, Ts))   # (c, j, d)
        H = np.where(allowed[others][None, :, :], H, BIG)
        for k, c in enumerate(cs):
            h = H[k].copy()
            h[:, c] = BIG
            r, cc = linear_sum_assignment(h)
            B_[i, c] = U[i, c] + h[r, cc].sum()
    r, c = linear_sum_assignment(B_)
    return float(B_[r, c].sum())


results = []
GLB = os.environ.get("GLB") == "1"
for lam_rel in LAMBDAS:
    lam = lam_rel * 2e-3                                # excess ~1 bit per letter, misreads ~1e-3..1e-2: one scale
    runs = search(lam)
    best, bc = min(runs, key=lambda r: r[1])
    assert allowed[np.arange(NL), best].all(), "best set breaks a budget"
    mis, cx, viol = parts(best)
    agree = sum(np.array_equal(r[0], best) for r in runs)
    bound = glb(lam) if GLB else None
    if os.environ.get("CERTIFY") == "1":          # certified gap: dominance pruning + sparsified CP-SAT (code_certify.py)
        import code_certify
        _T, _U = terms(lam)
        cert = code_certify.certify(_T, _U, allowed, best, time_limit=float(os.environ.get("CERT_TIME", 300)),
                                    workers=int(os.environ.get("CERT_WORKERS", 2)))
        json.dump(cert, open(os.path.join(OUT, f"code_certify{os.environ.get('TAG', '')}.json"), "w"), indent=1)
        if cert["best_cost"] < bc - 1e-9:
            print(f"   CERTIFY improved the incumbent {bc:.6f} -> {cert['best_cost']:.6f}", flush=True)
            best, bc = np.array(cert["best"]), cert["best_cost"]
    if GLB:
        print(f"   Gilmore-Lawler bound {bound:.6f}: gap <= {bc - bound:.6f} ({(bc - bound) / max(bc, 1e-12):.1%})",
              flush=True)
    print(f"lambda {lam_rel:g}: objective {bc:.6f}, misreads {mis:.5f}, {'Huffman excess' if CX_COST == 'huffman' else 'complexity cost'} {cx / freq.sum():.2f} bits/letter, mean bits {(freq * cbits[best]).sum() / freq.sum():.2f} (Huffman {(freq * HUF).sum() / freq.sum():.2f}), rule violations {viol:g}, sequence crowding {seq_crowd(best):.3f}/adjacency; "
          f"starts reaching the best {agree}/{len(runs)}", flush=True)
    print("   " + "  ".join(f"{c}={CODES[best[i]]}" for i, c in enumerate(LET)), flush=True)
    d = BD[best][:, best]
    ds = BDS[best][:, best]
    print("   minimal pairs that are turned twins (0 bits apart modulo symmetry):",
          [f"{LET[i]}/{LET[j]}" for i, j in zip(*iu) if MP[i, j] and ds[i, j] == 0], flush=True)
    tight = sorted(((W[i, j], LET[i], LET[j], d[i, j]) for i, j in zip(*iu) if MP[i, j] and d[i, j] <= MIN_BITS),
                   reverse=True)[:8]
    print("   heaviest pairs at the minimum distance:", [f"{a}/{b} {k:g}b" for w, a, b, k in tight], flush=True)
    if os.environ.get("EARN_TEST") == "1":           # steps 3 and 4 of the price approach: candidate sets for the saccade count
        # simpler: per letter the simpler free codeword that keeps every rule and adds the least misread cost; swap: a rarer,
        # simpler letter trades shapes with a commoner one. With SEARCH_SKIP=1 START_FROM=set; RUN = index of the candidate
        _m0, _, _v0 = parts(best)
        _inf2 = -np.log2(freq / freq.sum())
        cands = [{"what": "as is", "mis": 0., "a": best}]
        for i in range(1, NL):
            cs = [c for c in np.flatnonzero(allowed[i] & (cbits < cbits[best[i]])) if c not in set(best.tolist())]
            ok = []
            for c in cs:
                b_ = best.copy()
                b_[i] = c
                m_, _, v_ = parts(b_)
                if v_ <= _v0 + 1e-9:
                    ok.append((m_ - _m0, int(c)))
            if ok:
                dm, c = min(ok)
                b_ = best.copy()
                b_[i] = c
                cands.append({"what": f"simpler {LET[i]} {cbits[best[i]]:g}->{cbits[c]:g}", "mis": dm, "a": b_})
        for i in range(1, NL):
            for j in range(i + 1, NL):
                if _inf2[j] - _inf2[i] >= .07 and cbits[best[j]] < cbits[best[i]]:
                    b_ = best.copy()
                    b_[i], b_[j] = best[j], best[i]
                    m_, _, v_ = parts(b_)
                    if v_ <= _v0 + 1e-9:
                        cands.append({"what": f"swap {LET[i]}/{LET[j]}", "mis": m_ - _m0, "a": b_})
        cands.sort(key=lambda x: (x["what"] != "as is", x["mis"]))
        for k, x in enumerate(cands):
            print(f"   EARN {k}: {x['what']}, misread cost {x['mis']:+.6f}", flush=True)
        runs = [(x["a"], cost_of(x["a"], lam)) for x in cands]
    _i2 = -np.log2(freq / freq.sum())                  # a check, not an input: do bits follow the information content?
    print(f"   bits vs -log2 p: Spearman {__import__('scipy.stats').stats.spearmanr(_i2[1:], cbits[best][1:])[0]:.2f}; rarer but simpler: "
          + " ".join(f"{LET[j]}<{LET[i]}" for i in range(1, NL) for j in range(i + 1, NL)
                     if _i2[j] - _i2[i] >= .07 and cbits[best[j]] < cbits[best[i]]), flush=True)
    results.append({"cx_budget": {c: float(b) for c, b in zip(LET, BUDGET_CX)},
                    "cx_params": {"mode": CX_MODE, "cost": CX_COST, "coset": COSET, "bit_metric": BIT_METRIC, "w_mode": W_MODE, "copl_local": COPL_LOCAL, "block_crowd": BLOCK_CROWD,
                                  "coda_code": os.environ.get("CODA_CODE"), "slack": CX_SLACK, "order": ORDER, "mp_by": MP_BY, "mis_from": os.environ.get("MIS_FROM"), "mis_kind": os.environ.get("MIS_KIND", "look") if os.environ.get("MIS_FROM") else None, "mp_graded": MP_FULL if MP_GRADED else None, "twins_free": TWINS_FREE, "coarse_min_others": float(CMIN.max()), "info_slope": _slope if CX_MODE == "info" else None, "min": CX_MIN, "slope": CX_SLOPE, "cap": CX_CAP}, "lambda": lam_rel, "objective": float(bc), "width_w": WIDTH_W,
                    "mean_width": float((freq * WID[best]).sum() / freq.sum()),
                    "nat_w": {"pen": PEN_W, "junc": JUNC_W, "ink": INK_W, "x": X_W},
                    "naturalness": {k: float((freq * NAT_M[k][best]).sum() / freq.sum()) for k in NAT_M}, "misreads": mis, "seq_crowding": float(seq_crowd(best)), "seq_w": SEQ_W, "huffman_excess": cx / freq.sum(), "bits": {c: float(cbits[best[i]]) for i, c in enumerate(LET)},
                    "huffman": {c: int(h) for c, h in zip(LET, HUF)}, "violations": viol,
                    "agree": agree, "glb": bound, "runs": [float(c) for _, c in runs], "all_runs": [{"cost": float(c), "letters": {l_: CODES[a[i_]] for i_, l_ in enumerate(LET)}} for a, c in runs], "letters": {c: CODES[best[i]] for i, c in enumerate(LET)}})
TAGA = os.environ.get("TAG", "")
json.dump({"min_bits": MIN_BITS, "shape_min": SHAPE_MIN, "results": results},
          open(os.path.join(OUT, f"code_assign{TAGA}.json"), "w"),
          indent=1, ensure_ascii=False)

# sheet: one row per lambda, letters in frequency order
from PIL import Image, ImageDraw, ImageFont          # noqa: E402

cell, gw, gh, pen = 64, 30, 40, 4
font = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf", 15)
img = Image.new("L", (cell * (NL + 1), (cell + 30) * len(results) + 10), 255)
d = ImageDraw.Draw(img)
for r, res in enumerate(results):
    y0 = r * (cell + 30) + 10
    d.text((4, y0 + 20), f"λ {res['lambda']:g}", fill=0, font=font)
    for i, c in enumerate(LET):
        x0 = (i + 1) * cell + (cell - gw) // 2
        d.text((x0 + 8, y0), c, fill=0, font=font)
        for l in FP.realize(res["letters"][c]):
            pts = [(x0 + x * gw, y0 + 24 + y * gh) for x, y in l]
            d.line(pts, fill=0, width=pen, joint="curve")
img.save(os.path.join(OUT, f"code_assign{TAGA}.png"))
print(f"wrote out/code_assign{TAGA}.json, .png")
