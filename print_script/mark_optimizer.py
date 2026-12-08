# Mark optimiser (user, 2026-12-07): shapes and positions of the marks of the user's derivative of the Tejameskri
# v2 letter spirit (Tejameskri v2 is another author's script; the derivative is not called Tejameskri).
# Marks: vowels i e o u, the virama, the coda -n (user: for compaction, konsonan / sen / tohin; shape free, it
#   only has to stack well with the vowel marks), the diphthongs ay / aw as vowel marks (user: -y / -w marks only
#   work with an explicit a; oy ey ew stay on the line as glyphs), and the medials r l y w (optional).
#   l r m s codas are reduced glyphs on the line (user: as marks they would limit how small the vowel marks can be).
# Blocks (medial, vowel, coda) with frequencies from the Globasa Doxo text (blockgram); a block's mark state = the
#   sum of its marks' descriptors (the reader's descriptor is additive; the letter cancels out). Parts not marked
#   (medials, oy / ey / ew codas) are full glyphs on the line: they add line length, not marks.
# Cost at letter height h: frequency-weighted misreads among mark states (rongorongo reader: 180-degree turn
#   weighted 2, angle = curve, noise as tejameskri_v3_qap.py) + share of blocks whose mark merges with its letter
#   or vanishes (antialiased, Latin's stroke, actual onset letters); double dots also lost where the dots fuse.
# Classes: vowel marks (incl. ay aw), -n, medials co-occur, so marks of different classes need disjoint boxes with
#   at least the mark-letter gap between them on the same side (bug-394: boxes are 0.25 x scale / ASPECT letter
#   widths, > 1/3 from scale 1, so centre overlaps left and right; a test by position name let the -n caret
#   above-right merge with the e ring above-centre). The virama is alone in its block and exempt; marks of one
#   class never co-occur and may overlap. No stacking (it bought nothing and costs a zone).
# Layout: one side (all marks above; rongorongo turns every other line, so marks of a line pair face each other in
#   one gap: one mark zone per line on average) or both sides (two zones per line).
# Optical sizing (Source Serif 4: dots +15% of x-height at caption size): mark scale 1 / 1.25 / 1.5 per size.
# Bits per readable area vs Globasa in Latin (DejaVu Sans, 16 px/em, line pitch 1.2 em): the derivative's
#   advance (blockgram parse, l r m s reduced at RWF, unmarked parts as full glyphs) x its line pitch (0.78 em
#   per letter height x (1 + zones x mark zone) + the same 0.2 em leading as Latin) x its px/em squared.
# Legibility (same misreads per unit of text): letter misreads (out/tejameskri_v3_qap.json ladder, interpolated)
#   + mark misreads per block <= Latin's bar per letter x Latin letters per block.
# Variant TURN_EQUIV=1 (2026-12-08, not the default): on turned (180-degree) lines the onset letters keep the full
#   turn weight, but a mark misread under the turn costs only where the onset letters and the word cannot resolve it:
#   the 180-degree term of state pair (i, j) is weighted by the share of i-blocks in the Doxo text whose word, with
#   that block's marks read as j, is another real word (Doxo + word list) -- a word-collision proxy for the
#   conditional equivocation given onset and word. Pairs with the virama keep the full weight (a vowel read as no
#   vowel changes the block count; not modelled). Upright and the other transforms keep their weights.
# CONFIG_ONLY (comma-separated config names) limits the configs; TAG suffixes the output file.
# Writes out/mark_optimizer{TAG}.json.
import itertools
import json
import math
import os
import random
import re
import sys
from collections import Counter

import numpy as np
import scipy.special
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import human_reader as HR
import tejameskri_essence as TE
import tejameskri_extract as TX
import blockgram as B

HR.CURVE_TURN = math.inf
fast = HR._fast()
assert fast is not None, "needs the Rust reader (globasa_fast)"
OUT = os.path.join(HERE, "out")
EM_PER_H, ASPECT = .78, .75
BASE = .25                                    # mark box side in letter heights at scale 1
SCALES = [1., 1.25, 1.5]
LADDER = [16, 14, 13, 12, 11, 10]
RESTARTS = int(os.environ.get("RESTARTS", 12))
TAG = os.environ.get("TAG", "")
INCR_MIN_STATES = 40                               # incremental move scoring from this many mark states (break-even)
TURN_EQUIV = os.environ.get("TURN_EQUIV") == "1"
SS = 8
PAR = HR._params()
TW = [t for _, t in HR.line_transforms([[(0., 0.), (1., 1.)]])]
fnt = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 1000)
XH_EM = (fnt.getbbox("x")[3] - fnt.getbbox("x")[1]) / 1000
th = np.linspace(0, 2 * math.pi, 13)
SHAPES = {"dot": [[(.5, .5)]], "bar": [[(0., .5), (1., .5)]], "stem": [[(.5, 0.), (.5, 1.)]],
          "caret": [[(0., 1.), (.5, 0.), (1., 1.)]], "vee": [[(0., 0.), (.5, 1.), (1., 0.)]],
          "ring": [[(.5 + .5 * math.cos(t), .5 + .5 * math.sin(t)) for t in th]], "hook": [[(0., 0.), (0., 1.), (1., 1.)]],
          "dots2": [[(.1, .5)], [(.9, .5)]], "colon": [[(.5, .1)], [(.5, .9)]]}   # double dots (user), across / up
PARTS = {"dots2": 2, "colon": 2}                    # separate pieces a mark must keep; fused dots read as one blob
POS = [(v, hz) for v in ("above", "below") for hz in ("left", "centre", "right")]
VOWELS = ["i", "e", "o", "u", "zero"]
DIPH = ["ay", "aw"]
MEDIALS = ["r-", "l-", "y-", "w-"]
CLASS = {**{k: "V" for k in VOWELS + DIPH}, "-n": "C", **{k: "M" for k in MEDIALS}}
CONFIGS = {"vowels + -n": VOWELS + ["-n"], "+ ay aw": VOWELS + DIPH + ["-n"],
           "+ ay aw + medials": VOWELS + DIPH + ["-n"] + MEDIALS}
if os.environ.get("CONFIG_ONLY"):
    CONFIGS = {k: v for k, v in CONFIGS.items() if k in os.environ["CONFIG_ONLY"].split(",")}

# ---- blocks and their frequencies (Globasa Doxo text)
tmx = open(os.path.join(ROOT, "Doxo_passages.tmx"), encoding="utf8").read()
glb = re.sub(r"<[^>]+>", " ", " ".join(re.findall(r'xml:lang="glb">\s*<seg>(.*?)</seg>', tmx, re.S)).lower())
parses = B.load_parses()
RAW = Counter()
N_FULL = N_RED = 0
WORDS = B.WORD_RE.findall(glb)
for w in WORDS:
    els, _ = B.word_elements(w.replace("-", ""), parses)
    for e in els:
        if e[0] == "H":
            RAW[("", "zero", "")] += 1
            N_FULL += 1
        elif e[0] == "B":
            RAW[(e[2], e[3], e[4] if e[4] in ("n", "y", "w") else "")] += 1
            N_FULL += 1
            N_RED += e[4] in ("l", "r", "m", "s")
N_BLOCKS = sum(RAW.values())
DOXO_TYPES = Counter(w.replace("-", "") for w in WORDS)
WORDLIST = {w.strip().lower() for w in __import__("pandas").read_csv(os.path.join(ROOT, "word-list.csv"),
                                                                     usecols=["Word"])["Word"].dropna().astype(str)
            if w.strip().isalpha()}


def mark_state(raw, K):
    """Marks of a block under the mark set K, and the glyphs it needs on the line instead."""
    med, v, co = raw
    if v == "zero":
        return ("zero",), 0
    marks, extra = [], 0
    if co in ("y", "w"):
        if v == "a" and "a" + co in K:
            marks.append("a" + co)
        else:
            extra += 1
            if v != "a":
                marks.append(v)
    elif v != "a":
        marks.append(v)
    if co == "n":
        marks.append("-n")
    if med:
        if med + "-" in K:
            marks.append(med + "-")
        else:
            extra += 1
    return tuple(sorted(marks)), extra


def states_of(K):
    c, extra = Counter(), 0
    for r, n in RAW.items():
        st, x = mark_state(r, K)
        c[st] += n
        extra += x * n
    S = sorted(c, key=lambda s_: -c[s_])
    F = np.array([c[s_] for s_ in S], float)
    return S, F / F.sum(), extra


def respell(e, j, K):
    """Block element e = ("B", onset, medial, vowel, coda) with its marks read as mark state j; None if j cannot
    sit on this block (it would read as a non-word spelling, so the context resolves it)."""
    _, on, med, v, co = e
    v2 = next((m_ for m_ in j if m_ in ("i", "e", "o", "u")), None)
    dip = next((m_ for m_ in j if m_ in DIPH), None)
    co_marked = co == "n" or (co in ("y", "w") and v == "a" and "a" + co in K)
    co2 = "" if co_marked else co
    if "-n" in j or dip:
        if co2:
            return None
        co2 = "n" if "-n" in j else dip[1]
    if dip and v2:
        return None
    v2 = v2 or "a"
    med_marked = bool(med) and med + "-" in K
    m2 = next((m_[0] for m_ in j if m_ in MEDIALS), None)
    if m2 and med and not med_marked:
        return None
    med2 = m2 or ("" if med_marked else med)
    return on + med2 + v2 + co2


def turn_weights(K, S, tw):
    """Transform weights with the 180-degree term per state pair x the word-collision share (TURN_EQUIV)."""
    lex = set(DOXO_TYPES) | WORDLIST
    si = {s_: k for k, s_ in enumerate(S)}
    hit, tot = np.zeros((len(S), len(S))), np.zeros(len(S))
    for w, n in DOXO_TYPES.items():
        els, _ = B.word_elements(w, parses)
        sp = ["".join(e[1:]) if e[0] == "B" else (e[1] if e[0] == "H" else "") for e in els]
        for x_, e in enumerate(els):
            if e[0] != "B":
                continue
            i = si[mark_state((e[2], e[3], e[4] if e[4] in ("n", "y", "w") else ""), K)[0]]
            tot[i] += n
            for j, st in enumerate(S):
                if j == i or "zero" in st:
                    continue
                r = respell(e, st, K)
                if r is not None:
                    w2 = "".join(sp[:x_]) + r + "".join(sp[x_ + 1:])
                    if w2 != w and w2 in lex:
                        hit[i, j] += n
    R = hit / np.maximum(tot, 1)[:, None]
    R = (R + R.T) / 2
    for k, s_ in enumerate(S):
        if "zero" in s_:
            R[k, :] = R[:, k] = 1.
    out = list(tw)
    out[1] = tw[1] * R
    return out, R


qap = json.load(open(os.path.join(OUT, "tejameskri_v3_qap.json"), encoding="utf8"))
ORIENT = {"": "r0", "turned 90° right": "r90", "turned 180°": "r180", "turned 90° left": "r270", "mirrored": "m0",
          "mirrored + 90°": "m90", "flipped": "m180", "mirrored + 270°": "m270"}
OMAP = {"r0": lambda x, y: (x, y), "r90": lambda x, y: (1 - y, x), "r180": lambda x, y: (1 - x, 1 - y),
        "r270": lambda x, y: (y, 1 - x), "m0": lambda x, y: (1 - x, y), "m90": lambda x, y: (y, x),
        "m180": lambda x, y: (x, 1 - y), "m270": lambda x, y: (1 - y, 1 - x)}
ES = TE.load()


def shape_lines(name):
    m = re.match(r"(?:old )?(vowel [a-z]|[a-z<])(?: \((.*)\))?$", name)
    base, o = m[1], ORIENT[m[2] or ""]
    ls = [[(1., 0.), (0., .5), (1., 1.)]] if base == "<" else \
        ES[("vowel_" + base[-1]) if base.startswith("vowel") else "consonant_" + base]["lines"]
    return [[OMAP[o](x, y) for x, y in l] for l in ls]


LET = {c: shape_lines(n) for c, n in qap["assignment"].items()}
onset_f = qap.get("onset_freq") or None
on_cnt = Counter()
for w in B.WORD_RE.findall(glb):
    els, _ = B.word_elements(w.replace("-", ""), parses)
    for e in els:
        if e[0] == "B":
            on_cnt[e[1] or "∅"] += 1
        elif e[0] == "H":
            on_cnt[e[1]] += 1
LETTERS = [c for c in LET if on_cnt[c]]
FL = np.array([on_cnt[c] for c in LETTERS], float)
FL /= FL.sum()


def geometry(h, scale):
    """Mark box side and gap in letter heights; zone height above / below the letter."""
    em = h / EM_PER_H
    pen = TX.LATIN_STROKE * XH_EM * em
    m = BASE * scale
    gap = max(pen / h * 1.5, .06)                  # >= 1.5 strokes (rounding-safe), >= 0.06 letter heights
    return m, gap, m + gap


def place(shape, p, h, scale, tier=0):
    """Mark lines in letter units (letter = unit box, x by its width); tier 1 = stacked one place further out."""
    m, gap, _ = geometry(h, scale)
    mw = m / ASPECT                                 # box width in letter-width units (square in px)
    v, hz = p
    x0 = {"left": 0., "centre": .5 - mw / 2, "right": 1. - mw}[hz]
    out = tier * (m + gap)
    y0 = -gap - m - out if v == "above" else 1. + gap + out
    return [[(x0 + x * mw, y0 + y * m) for x, y in l] for l in SHAPES[shape]]


def zone(h, scale):
    """Canvas zone above and below the letter (one tier)."""
    m, gap, _ = geometry(h, scale)
    return m + gap


CANDS = [(sh, p, 0) for sh in SHAPES for p in POS]
CI = {c: k for k, c in enumerate(CANDS)}


def descs(h, scale):
    """Descriptor of every (shape, position, tier) and of its 6 reader transforms, on the block canvas."""
    w, z = h * ASPECT, zone(h, scale)
    gh = h * (1 + 2 * z)
    to = lambda ls: [[(x, (y + z) / (1 + 2 * z)) for x, y in l] for l in ls]
    D = {}
    for c in CANDS:
        g = to(place(c[0], c[1], h, scale, c[2]))
        tr = [g, [[(1 - x, 1 - y) for x, y in l] for l in g], [[(1 - y, x) for x, y in l] for l in g],
              [[(y, 1 - x) for x, y in l] for l in g], [[(1 - x, y) for x, y in l] for l in g],
              [[(x, 1 - y) for x, y in l] for l in g]]
        D[c] = np.stack([np.asarray(fast.reader_desc(HR._tuples(t), w, gh, w, gh, PAR), float) for t in tr])
    return D


def lost_share(h, scale):
    """Per (shape, position) of the inner tier: frequency share of onset letters with which the mark merges or
    vanishes (drawn antialiased with Latin's stroke); outer-tier marks only vanish (they keep a gap to the inner)."""
    em = h / EM_PER_H
    pen = TX.LATIN_STROKE * XH_EM * em
    w = h * ASPECT
    z = zone(h, scale)
    W_, H_ = int(math.ceil(w + 2 * pen)) + 2, int(math.ceil(h * (1 + 2 * z) + 2 * pen)) + 2

    def raster(ls):
        img = Image.new("L", (W_ * SS, H_ * SS), 0)
        d = ImageDraw.Draw(img)
        for l in ls:
            pts = [((pen + 1 + x * w) * SS, (pen + 1 + (y + z) * h) * SS) for x, y in l]
            if len(pts) > 1:
                d.line(pts, fill=255, width=max(1, int(round(pen * SS))))
            for px, py in pts:
                r = pen * SS / 2
                d.ellipse([px - r, py - r, px + r, py + r], fill=255)
        return np.asarray(img.resize((W_, H_), Image.BOX)) > 127
    lets = {c: raster(LET[c]) for c in LETTERS}
    kl = {c: ndimage.label(a, np.ones((3, 3)))[1] for c, a in lets.items()}
    out = {}
    for c in CANDS:
        M_ = raster(place(c[0], c[1], h, scale, c[2]))
        if not M_.any():
            out[c] = 1.
            continue
        km = ndimage.label(M_, np.ones((3, 3)))[1]
        if km < PARTS.get(c[0], 1):                 # double dots fused at this size
            out[c] = 1.
            continue
        if c[2]:
            out[c] = 0.
            continue
        out[c] = float(sum(f for ch, f in zip(LETTERS, FL)
                           if ndimage.label(lets[ch] | M_, np.ones((3, 3)))[1] < kl[ch] + km))
    return out


def grams(D):
    """Inner products of mark descriptors: G0[t][a, b] = <upright a, transform t of b>, GT[t][a, b] = <t a, t b>.
    A block state is a sum of marks, so every distance follows from these (descriptors are additive)."""
    U = np.stack([D[c][0] for c in CANDS])
    T = np.stack([np.stack([D[c][t] for c in CANDS]) for t in range(6)])
    return U @ U.T, np.einsum("ad,tbd->tab", U, T), np.einsum("tad,tbd->tab", T, T)


def cost_batch(assigns, S, F, G, lost, noise, tw):
    """assigns: list of {mark: (shape, pos)}. Misreads per block among mark states S (frequencies F) + lost share."""
    G00, G0, GT = G
    nb, ns = len(assigns), len(S)
    X = np.zeros((nb, ns, len(CANDS)))
    lost_b = np.zeros((nb, ns))
    for b, assign in enumerate(assigns):
        for k, st in enumerate(S):
            for mk in st:
                c = (*assign[mk], 0)
                X[b, k, CI[c]] += 1
                lost_b[b, k] = max(lost_b[b, k], lost[c])
    uu = np.einsum("zia,ab,zib->zi", X, G00, X, optimize=True)
    M = np.zeros((nb, ns, ns))
    for t in range(6):
        if np.ndim(tw[t]) == 0 and not tw[t]:
            continue
        vv = np.einsum("zja,ab,zjb->zj", X, GT[t], X, optimize=True)
        uv = np.einsum("zia,ab,zjb->zij", X, G0[t], X, optimize=True)
        d = np.sqrt(np.maximum(uu[:, :, None] + vv[:, None, :] - 2 * uv, 0))
        M += tw[t] * scipy.special.ndtr(-d / (2 * noise))
    M = (M + M.transpose(0, 2, 1)) / 2
    M[:, np.arange(ns), np.arange(ns)] = 0
    return (F[None, :, None] * M).sum((1, 2)) + (lost_b * F[None, :]).sum(1)


def state_x(assign, S):
    """One-hot candidate counts of every mark state under one assignment, and each state's lost share key."""
    X = np.zeros((len(S), len(CANDS)))
    for k, st in enumerate(S):
        for mk in st:
            X[k, CI[(*assign[mk], 0)]] += 1
    return X


def pair_m(Xr, Xc, G, noise, tw, ri, ci):
    """M[z, i, j] = weighted misread of row state i (upright) as column state j (reader transforms), unsymmetrised;
    ri, ci: the state indices of the rows and columns (for per-pair transform weights)."""
    G00, G0, GT = G
    uu = np.einsum("zia,ab,zib->zi", Xr, G00, Xr, optimize=True)
    M = np.zeros((Xr.shape[0], Xr.shape[1], Xc.shape[1]))
    for t in range(6):
        if np.ndim(tw[t]) == 0 and not tw[t]:
            continue
        wt = tw[t][np.ix_(ri, ci)] if np.ndim(tw[t]) else tw[t]
        vv = np.einsum("zja,ab,zjb->zj", Xc, GT[t], Xc, optimize=True)
        uv = np.einsum("zia,ab,zjb->zij", Xr, G0[t], Xc, optimize=True)
        M += wt * scipy.special.ndtr(-np.sqrt(np.maximum(uu[:, :, None] + vv[:, None, :] - 2 * uv, 0))
                                          / (2 * noise))
    return M


def touched_cost(X, A, F, G, noise, tw):
    """Part of the misread cost that involves states A (rows or columns): sum of (F_i + F_j) / 2 x M_ij over pairs
    i != j with i or j in A (cost_batch's symmetrised sum, written on the unsymmetrised M). X: (nb, ns, C)."""
    ns = X.shape[1]
    inA = np.zeros(ns, bool)
    inA[A] = True
    rest = np.flatnonzero(~inA)
    W_ = (F[:, None] + F[None, :]) / 2
    R = pair_m(X[:, A], X, G, noise, tw, A, np.arange(ns))       # rows in A, all columns
    R[:, np.arange(len(A)), A] = 0                               # i == j
    out = (W_[A][None] * R).sum((1, 2))
    if len(rest):
        Cc = pair_m(X[:, rest], X[:, A], G, noise, tw, rest, A)  # rows outside A, columns in A
        out += (W_[np.ix_(rest, A)][None] * Cc).sum((1, 2))
    return out


def replace_costs(a, cur, mk, opts, S, F, G, lost, noise, tw, X0, MS):
    """Exact costs of moving mark mk to each of opts, by recomputing only the states that contain mk (MS[mk])."""
    A = MS[mk]
    if not len(A):
        return np.full(len(opts), cur)
    Xb = np.repeat(X0[None], len(opts), 0)
    lost_old = np.array([max(lost[(*a[m_], 0)] for m_ in S[k]) for k in A])
    lost_new = np.zeros((len(opts), len(A)))
    for b, c in enumerate(opts):
        b_ = {**a, mk: c}
        for r, k in enumerate(A):
            Xb[b, k] = 0
            for m_ in S[k]:
                Xb[b, k, CI[(*b_[m_], 0)]] += 1
            lost_new[b, r] = max(lost[(*b_[m_], 0)] for m_ in S[k])
    old = touched_cost(X0[None], A, F, G, noise, tw)[0]
    new = touched_cost(Xb, A, F, G, noise, tw)
    return cur - old + new + ((lost_new - lost_old[None]) * F[A][None]).sum(1)


def clashes(h, scale):
    """Position pairs whose mark boxes overlap or come closer than the mark-letter gap (same side only)."""
    m, gap, _ = geometry(h, scale)
    mw, gx = m / ASPECT, gap / ASPECT               # box width and gap in letter widths
    x0 = {"left": 0., "centre": .5 - mw / 2, "right": 1. - mw}
    return {(p, q) for p in POS for q in POS
            if p[0] == q[0] and max(x0[p[1]], x0[q[1]]) - min(x0[p[1]], x0[q[1]]) < mw + gx - 1e-12}


def feasible(a, clash):
    if len(set(a.values())) < len(a):              # every mark its own (shape, position)
        return False
    ms = [(CLASS[mk], p) for mk, (_, p) in a.items() if mk != "zero"]   # the virama is alone in its block
    return not any(c1 != c2 and (p1, p2) in clash  # co-occurring classes: disjoint boxes + gap
                   for (c1, p1), (c2, p2) in itertools.combinations(ms, 2))


def random_start(K, pos, clash, rng):
    """Random feasible assignment: each class claims positions clear of the other classes', then its marks pick
    distinct (shape, position) pairs there; None if the draw leaves a class without room."""
    classes = sorted({CLASS[mk] for mk in K if mk != "zero"})
    rng.shuffle(classes)
    own = {}
    for c in classes:
        free = [p for p in pos if not any((p, q) in clash for c2, qs in own.items() for q in qs)]
        if not free:
            return None
        own[c] = rng.sample(free, rng.randint(1, len(free)))
    a, used = {}, set()
    for mk in K:
        opts = [(s_, p_) for s_ in SHAPES for p_ in (pos if mk == "zero" else own[CLASS[mk]])
                if (s_, p_) not in used]
        if not opts:
            return None
        a[mk] = rng.choice(opts)
        used.add(a[mk])
    return a


def search(K, pos, S, F, G, lost, noise, tw, rng, clash, seeds=()):
    cands = [(s_, p_) for s_ in SHAPES for p_ in pos]
    best = (math.inf, None)
    starts = [dict(sd) for sd in seeds if feasible(sd, clash)]
    for _ in range(50 * RESTARTS):
        if len(starts) >= RESTARTS:
            break
        a = random_start(K, pos, clash, rng)
        if a is not None and feasible(a, clash):
            starts.append(a)
    if not starts:                                 # e.g. one side at x1.5: two classes cannot fit side by side
        return best
    MS = {mk: np.array([k for k, st in enumerate(S) if mk in st], int) for mk in K}   # states holding each mark
    for a in starts:
        cur = float(cost_batch([a], S, F, G, lost, noise, tw)[0])
        while True:
            # with many mark states, replacement moves are scored incrementally (only the states holding the moved
            # mark change; exact, checked to 1e-15); with few, one batch is faster (numpy call overhead)
            X0 = state_x(a, S) if len(S) >= INCR_MIN_STATES else None
            moves, vals, batch = [], [], []
            for mk in K:
                opts = [c for c in cands if c != a[mk] and feasible({**a, mk: c}, clash)]
                if not opts:
                    continue
                if X0 is None:
                    batch += [{**a, mk: c} for c in opts]
                else:
                    moves += [{**a, mk: c} for c in opts]
                    vals.append(replace_costs(a, cur, mk, opts, S, F, G, lost, noise, tw, X0, MS))
            sw = [{**a, m1: a[m2], m2: a[m1]} for m1, m2 in itertools.combinations(K, 2)]
            batch += [m for m in sw if feasible(m, clash)]
            if batch:
                moves += batch
                vals.append(cost_batch(batch, S, F, G, lost, noise, tw))
            vals = np.concatenate(vals)
            k = int(np.argmin(vals))
            if vals[k] < cur - 1e-12:
                a = moves[k]
                cur = float(cost_batch([a], S, F, G, lost, noise, tw)[0])   # re-anchor: no drift of the deltas
            else:
                break
        if cur < best[0]:
            best = (cur, dict(a))
    return best


# ---- line length, pitch and bits per readable area vs Globasa in Latin
FNT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 1000)
SPACE = FNT.getlength(" ") / 1000
GLB_LATIN_EM = sum(FNT.getlength(w) / 1000 for w in WORDS) + SPACE * (len(WORDS) - 1)
LATIN_LETTERS_PER_BLOCK = sum(len(w.replace("-", "")) for w in WORDS) / N_BLOCKS
W_EM = EM_PER_H * ASPECT
RWF = 5 / 9                                        # reduced coda width / letter width (tejameskri_v3_qap.py)
LATIN_PITCH, LEADING = 1.2, .2


def density(h, extra, zones, scale):
    m, gap, _ = geometry(h, scale)
    adv = (N_FULL + extra) * W_EM + N_RED * W_EM * RWF + SPACE * (len(WORDS) - 1)
    pitch = EM_PER_H * (1 + zones * (m + gap)) + LEADING
    ppem = h / EM_PER_H
    return 256 * GLB_LATIN_EM * LATIN_PITCH / (ppem ** 2 * adv * pitch), pitch


QAPL = {int(k): v for k, v in qap["chosen_error_by_height"].items()}


def letter_err(h):
    ks = sorted(QAPL)
    return float(np.interp(h, ks, [QAPL[k] for k in ks]))


LATIN_BAR = .0325                                  # Latin lowercase, 16 px/em, same reader (tejameskri_v3_qap.py)
BLOCK_BAR = LATIN_BAR * LATIN_LETTERS_PER_BLOCK
SIDES = {"one side": [p for p in POS if p[0] == "above"], "both sides": POS}
rng = random.Random(7)
res = {"method": "see header of print_script/mark_optimizer.py", "turn_equiv": TURN_EQUIV, "latin_bar_per_letter": LATIN_BAR,
       "latin_letters_per_block": round(LATIN_LETTERS_PER_BLOCK, 3), "block_bar": round(BLOCK_BAR, 4),
       "letter_error_ladder": QAPL, "runs": []}
print(f"Latin letters per block {LATIN_LETTERS_PER_BLOCK:.3f}: block bar {BLOCK_BAR:.4f} (letters + marks)", flush=True)
CFG = {}
for name, K in CONFIGS.items():
    S, F, extra = states_of(K)
    tw_c, R = turn_weights(K, S, TW) if TURN_EQUIV else (TW, None)
    CFG[name] = (K, S, F, extra, tw_c)
    print(f"{name}: {len(S)} mark states, {100 * extra / N_FULL:.2f} extra glyphs per 100", flush=True)
    if R is not None:
        nz = [(R[i, j], S[i], S[j]) for i in range(len(S)) for j in range(i + 1, len(S))
              if "zero" not in S[i] + S[j]]
        print(f"  TURN_EQUIV: 180-degree weight x word-collision share, mean {np.mean([r for r, _, _ in nz]):.3f}; "
              f"top " + ", ".join(f"{'+'.join(a_) or 'a'}/{'+'.join(b_) or 'a'} {r:.3f}"
                                  for r, a_, b_ in sorted(nz, reverse=True)[:6]), flush=True)
        res.setdefault("turn_equiv_collision_share", {})[name] = {
            f"{'+'.join(S[i]) or 'a'} / {'+'.join(S[j]) or 'a'}": round(float(R[i, j]), 4)
            for i in range(len(S)) for j in range(i + 1, len(S)) if "zero" not in S[i] + S[j]}
prev = {}
for h in LADDER:
    for sc in SCALES:
        G = grams(descs(h, sc))
        lost = lost_share(h, sc)
        clash = clashes(h, sc)
        for name, (K, S, F, extra, tw_c) in CFG.items():
            for side, pos in SIDES.items():
                seeds = [prev[k] for k in ((name, side),) if k in prev]
                c, a = search(K, pos, S, F, G, lost, HR.HUMAN_NOISE, tw_c, rng, clash, seeds)
                if a is None:
                    res["runs"].append({"h": h, "scale": sc, "config": name, "side": side, "feasible": False})
                    print(f"h {h:2} x{sc:.2f} {name[:17]:17} {side[:4]}: no feasible layout (boxes overlap)",
                          flush=True)
                    continue
                prev[(name, side)] = a
                zones = len({p[0] for _, p in a.values()})
                dens, pitch = density(h, extra, zones, sc)
                tot = c + letter_err(h)
                row = {"h": h, "scale": sc, "config": name, "side": side, "mark_misreads_per_block": round(c, 5),
                       "letter_misreads": round(letter_err(h), 5), "total_per_block": round(tot, 5),
                       "legible": tot <= BLOCK_BAR, "zones": zones, "line_pitch_em": round(pitch, 3),
                       "info_per_area_vs_globasa_latin": round(dens, 3),
                       "marks": {mk: f"{s_} {p_[0]}-{p_[1]}" for mk, (s_, p_) in a.items()}}
                res["runs"].append(row)
                print(f"h {h:2} x{sc:.2f} {name[:17]:17} {side[:4]}: marks {c:.4f} + letters {letter_err(h):.4f} "
                      f"= {tot:.4f} {'LEGIBLE' if tot <= BLOCK_BAR else '       '} pitch {pitch:.2f} em, "
                      f"{dens:.2f}x Globasa-in-Latin; " + ", ".join(f"{mk}={s_} {p_[0][:2]}-{p_[1][:1]}"
                                                                 for mk, (s_, p_) in a.items()), flush=True)
        with open(os.path.join(OUT, f"mark_optimizer{TAG}.json"), "w", encoding="utf8") as fh:
            json.dump(res, fh, ensure_ascii=False, indent=1)
