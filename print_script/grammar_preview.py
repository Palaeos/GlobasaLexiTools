# Quick previews of featural script grammars (user: back to the drawing board; letters must look like a
# script, from shared underlying principles as Latin and Kana have; quick previews to check the path).
# A grammar = a stroke inventory + joining rules + orientation and terminal habits (like Latin's stems,
# bowls and arches on shared lines, or the Eight Principles of Yong behind Kana and Han). Every letter is
# 1-2 strokes of its grammar on a node frame; vowels and signs come from a small mark sub-grammar in the same
# style. A FAST greedy pass (no optimisation): letters in order of frequency each take the simplest shape
# whose confusion with every more frequent letter stays under EPS_PAIR, judged by a human letter-
# identification reader (located features: lines, curves, terminations, intersections; see below), upright,
# turned and mirrored. Rendering checks keep letters legible at small sizes. Spirits (stroke inventory,
# frame, joining rules, layout family) are sampled and ranked; each row shows the alphabet, signs, syllable
# layouts and a sample line in a 2 px pixel font (early system fonts) next to Latin.
# Writes out/grammar_preview.png.
import json
import math
import os
import sys

import numpy as np
import scipy.ndimage
import scipy.stats
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blockgram as B
import pixel_lib as PL
import structures as S

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
stats = json.load(open(os.path.join(OUT, "block_stats.json"), encoding="utf8"))
# legibility at small sizes (user): the letter's topology must survive rendering at SMALL x the design size
# with a 1 px pen (early system fonts at small point sizes), and strokes must not merge (see views)
SMALL = .75
DESIGN_PX_PER_EM = 16                 # the 12 px consonant cell is about .75 em at 16 px/em
EPS_PAIR = .0025
CW, CH = 9, 12                 # consonant cell in screen pixels (about 16 px/em)
MW, MH = 9, 5                  # vowel / medial mark cell
PEN = 2                        # pen in pixels (early system fonts)
SS = 8                         # supersampling for rasterisation
NODES = [(x, y) for y in (0, .5, 1) for x in (0, .5, 1)]


# ---------------- stroke primitives (unit box, y down) ----------------
def line(a, b, n=11):                 # odd: the midpoint is sampled (T junctions)
    return [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for t in np.linspace(0, 1, n)]


def arc(a, b, side, n=14):
    """Half circle on chord a-b, bulging to `side` (+1 / -1 of the chord's left normal)."""
    cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    r = math.dist(a, b) / 2
    a0 = math.atan2(a[1] - cy, a[0] - cx)
    pts = [(cx + r * math.cos(a0 + side * t), cy + r * math.sin(a0 + side * t)) for t in np.linspace(0, math.pi, n)]
    return pts


def curve(a, b, bow, n=12):
    """Quadratic curve a-b bowed sideways by `bow` (fraction of length): Kana sweeps."""
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    dx, dy = b[0] - a[0], b[1] - a[1]
    c = (mx - dy * bow, my + dx * bow)
    return [((1 - t) ** 2 * a[0] + 2 * (1 - t) * t * c[0] + t ** 2 * b[0],
             (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * c[1] + t ** 2 * b[1]) for t in np.linspace(0, 1, n)]


def hook(a, b, side):
    """Line a-b ending in a short flick (Kana/Han hook)."""
    pts = line(a, b)
    ex, ey = b
    return pts + [(ex + side * .12, ey - .05), (ex + side * .2, ey - .16)]


def inside(pts):
    return all(-1e-6 <= x <= 1 + 1e-6 and -1e-6 <= y <= 1 + 1e-6 for x, y in pts)


def kind_of(a, b):
    if a[0] == b[0]:
        return "vertical"
    if a[1] == b[1]:
        return "horizontal"
    return "diagonal"


def strokes(grammar):
    """All single strokes of a grammar: (name, polyline, curved?)."""
    out = []
    nodes = grammar.get("nodes", NODES)
    pairs = [(a, b) for i, a in enumerate(nodes) for b in nodes[i + 1:]]
    for a, b in pairs:
        k = kind_of(a, b)
        if k in grammar["lines"]:
            out.append((f"{k}{a}{b}", line(a, b), False))
        if "bowl" in grammar["arcs"] and k in ("vertical", "horizontal") and math.dist(a, b) >= .3:
            for side in (1, -1):
                p = arc(a, b, side)
                if inside(p):
                    out.append((f"arc{a}{b}{side}", p, True))
        if "sweep" in grammar["arcs"] and k == "diagonal":
            for bow in (.18, -.18):
                p = curve(a, b, bow)
                if inside(p):
                    out.append((f"sweep{a}{b}{bow}", p, True))
        if grammar.get("hooks") and k == "vertical":
            top, bot = (a, b) if a[1] < b[1] else (b, a)
            for side in (1, -1):
                p = hook(top, bot, side)
                if inside(p):
                    out.append((f"hook{a}{b}{side}", p, True))
    if "circle" in grammar["arcs"]:                                       # closed loops (Hangul ieung, Brahmic loops)
        for cx in (.25, .5, .75):
            for cy in (.25, .5, .75):
                for r in (.25,):
                    p = [(cx + r * math.cos(t), cy + r * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 17)]
                    if inside(p):
                        out.append((f"circle({cx},{cy})", p, True))
    return out


def length(p):
    return sum(math.dist(p[i], p[i + 1]) for i in range(len(p) - 1))


def touch(p, q, tol=.04, cross=True):
    """Strokes meet (and do not run along each other); with cross=False only at an end of one of them
    (L and T junctions, no X)."""
    P, Q = np.array(p), np.array(q)
    d = np.sqrt(((P[:, None] - Q[None]) ** 2).sum(-1))
    if d.min() > tol:
        return False
    if (d.min(1) < .03).mean() >= .3:                                     # running along each other
        return False
    if not cross:
        i, j = np.unravel_index(d.argmin(), d.shape)
        if 1 < i < len(P) - 2 and 1 < j < len(Q) - 2:
            return False
    return True


def letters(grammar):
    """Candidate consonants: 1-2 strokes of the grammar that touch, spanning the body height."""
    st = strokes(grammar)
    cands = []
    cc, c2 = grammar.get("curve_cost", .3), grammar.get("second_cost", .6)
    for name, p, cv in st:
        cands.append(([p], length(p) + cc * cv, [name]))
    for i in range(len(st)):
        for j in range(i + 1, len(st)):
            p, q = st[i][1], st[j][1]
            if grammar.get("no_mixing") and ({"diagonal" in st[i][0], "diagonal" in st[j][0]} == {True, False}):
                continue
            if touch(p, q, cross=grammar.get("cross", True)):
                cands.append(([p, q], length(p) + length(q) + c2 + cc * (st[i][2] + st[j][2]), [st[i][0], st[j][0]]))
    out = []
    head = line((0, 0), (1, 0))
    for lines, cost, names in cands:
        ys = [y for l in lines for _, y in l]
        xs = [x for l in lines for x, _ in l]
        if grammar.get("headline"):
            # Brahmic: the letter hangs from the headline (touches it), reaches the line below; the headline
            # itself is shared by all letters and not counted as a stroke
            if any(n.startswith("horizontal(0, 0)") or n.startswith("horizontal(0.5, 0)") for n in names):
                continue
            if not any(touch(l, head) for l in lines) or max(ys) < .9:
                continue
            out.append(([head] + lines, cost, names))
            continue
        if max(ys) - min(ys) >= .9 and max(xs) - min(xs) >= .4:            # stand on the line, body height
            out.append((lines, cost, names))
    return out


def marks(grammar):
    """Mark sub-grammar in the grammar's style (vowel, reduced medial and coda signs). Reduced markers must be
    easy to tell apart by shape or position (user): every small shape is offered at the left, centre and
    right of its band (position is part of the mark; the readers compare marks in the full band frame), and
    a few band-wide shapes are offered centred."""
    small = [([[(.5, .5)]], .05, "dot"), ([line((.2, .5), (.8, .5))], .4, "short bar")]
    wide = [([line((.05, .5), (.95, .5))], .7, "long bar"), ([[(.2, .5)], [(.8, .5)]], .3, "two dots")]
    L_, A_ = grammar["lines"], grammar["arcs"]
    if "vertical" in L_:
        small.append(([line((.5, .05), (.5, .95))], .5, "tick"))
    if "diagonal" in L_:
        small += [([line((.25, .05), (.75, .95))], .6, "slash"), ([line((.75, .05), (.25, .95))], .6, "backslash"),
                  ([line((.1, .95), (.5, .05)), line((.5, .05), (.9, .95))], 1.2, "caret"),
                  ([line((.1, .05), (.5, .95)), line((.5, .95), (.9, .05))], 1.2, "vee")]
    if "bowl" in A_:
        small += [([arc((.1, .3), (.9, .3), 1)], .8, "cup"), ([arc((.1, .7), (.9, .7), -1)], .8, "cap")]
    if "sweep" in A_:
        small += [([curve((.9, .05), (.1, .95), .2)], .7, "falling"), ([curve((.1, .05), (.9, .95), -.2)], .7, "rising")]
    if "circle" in A_:
        small.append(([[(.5 + .4 * math.cos(t), .5 + .4 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 13)]], .9, "ring"))
    if grammar.get("hooks"):
        small.append(([hook((.5, .05), (.5, .8), -1)], .7, "hooklet"))
    if L_ >= {"vertical", "horizontal"}:
        for nm, pts in (("corner L", [(.15, .05), (.15, .95), (.85, .95)]), ("corner J", [(.85, .05), (.85, .95), (.15, .95)]),
                        ("corner r", [(.15, .95), (.15, .05), (.85, .05)]), ("corner 7", [(.15, .05), (.85, .05), (.85, .95)])):
            small.append(([line(pts[0], pts[1]), line(pts[1], pts[2])], 1.0, nm))
        small += [([line((.05, .95), (.95, .95)), line((.5, .95), (.5, .1))], 1.0, "tee up"),
                  ([line((.05, .05), (.95, .05)), line((.5, .05), (.5, .9))], 1.0, "tee down")]
    out = []
    for lines, cost, name in small:
        for pos, off in (("left", 0.), ("centre", .275), ("right", .55)):
            placed = [[(off + x * .45, y) for x, y in l] for l in lines]
            out.append((placed, cost + (0 if pos == "centre" else .05), [f"{name} {pos}"]))
    out += [(lines, cost, [name]) for lines, cost, name in wide]
    return out


# ---------------- pixel font ----------------
def raster(lines, w, h, pen=PEN):
    """Binary pixels (early system font): strokes with a round pen of `pen` px, supersampled, thresholded."""
    img = Image.new("L", (w * SS, h * SS), 0)
    d = ImageDraw.Draw(img)
    r = pen * SS / 2
    for l in lines:
        pts = [(r + x * (w * SS - 2 * r), r + y * (h * SS - 2 * r)) for x, y in l]
        if len(pts) == 1:
            x, y = pts[0]
            d.ellipse([x - r * 1.1, y - r * 1.1, x + r * 1.1, y + r * 1.1], fill=255)
            continue
        d.line(pts, fill=255, width=int(2 * r), joint="curve")
        for x, y in (pts[0], pts[-1]):
            d.ellipse([x - r, y - r, x + r, y + r], fill=255)
    a = np.asarray(img, dtype=np.float32).reshape(h, SS, w, SS).mean((1, 3)) / 255
    return (a > .5).astype(np.float32)


def topo(img):
    _, parts = scipy.ndimage.label(img > .5, structure=np.ones((3, 3)))
    bg, nb = scipy.ndimage.label(img <= .5)
    edge = set(np.unique(np.concatenate([bg[0], bg[-1], bg[:, 0], bg[:, -1]])))
    return parts, sum(1 for i in range(1, nb + 1) if i not in edge)


def views(lines, w, h):
    """Rendering checks (human acuity limits, not letter identification): the letter at the design size
    (2 px pen) and at SMALL x the size (1 px pen) must show the same topology (no counter fills in, no strokes
    merge), and strokes must not merge into a thicker spot (no solid 3 x 3 / 2 x 2 block)."""
    big = raster(lines, w, h)
    small = raster(lines, max(3, round(w * SMALL)), max(3, round(h * SMALL)), pen=1)
    thick = bool(scipy.ndimage.minimum_filter(big, 3, mode="constant").any()
                 or scipy.ndimage.minimum_filter(small, 2, mode="constant").any())
    return {"design": big, "small": small, "topology_ok": topo(small) == topo(big) and not thick}


# ---------------- the human letter-identification reader: human_reader.py ----------------
from human_reader import (FEATURE_W, CURVE_TURN, GRID_PX, GRID_SIGMA, MIRROR_W, HUMAN_NOISE, struct_desc,  # noqa: E402
                          line_transforms, struct_conf, latin_skeleton_lines, distinct_lines)



CHARACTERISTIC = ("arc", "sweep", "hook", "circle")


def tier(names):
    """0: only the spirit's plain strokes; 1: uses a characteristic stroke (bowl, sweep, hook, circle)."""
    return int(any(n.startswith(CHARACTERISTIC) for n in names))


def greedy(cands, order, w, h, load=None, against=None):
    """Letters in order of frequency take the simplest candidate distinct from those already placed.
    The spirit's characteristic strokes are a FALLBACK (user): plain shapes first; a characteristic stroke
    only when no plain shape keeps the letter distinct from the more common letters, preferring a more
    common one-stroke letter plus one characteristic stroke (the featural pattern of Hangul ㄱ -> ㅋ).
    Similarity is the human feature reader's; candidates' descriptors are computed once, and when a letter
    is placed the confusion of ALL candidates with it is computed at once and kept as a running worst."""
    vs = [views(c[0], w, h) for c in cands]
    imgs = [v["design"] for v in vs]
    C = len(cands)
    S_st = np.stack([struct_desc(c[0], w, h) for c in cands])            # human feature descriptors

    def conf_with(k):
        return struct_conf(S_st, cands[k][0], w, h)
    worst = np.zeros(C)
    per_letter = {}                     # confusion of every candidate with each placed letter (pair limits)
    for j, lines in enumerate(against or []):                             # signs already sharing the band
        cv = struct_conf(S_st, lines, w, h)
        per_letter[f"_band{j}"] = cv
        worst = np.maximum(worst, cv)
    admissible = np.array([im.any() and v["topology_ok"] for im, v in zip(imgs, vs)])
    used = np.zeros(C, dtype=bool)
    names_of = [c[2] if isinstance(c[2], list) else [c[2]] for c in cands]
    T = np.array([tier(n) for n in names_of])
    cost = np.array([c[1] for c in cands])
    chosen = {}
    # shared strokes (user): if two letters share a stroke, the other stroke of each must be distinct
    # enough on its own; a one-stroke letter inside a two-stroke one leaves the added stroke to be distinct
    # from nothing (a stroke always has features, so that holds unless it is degenerate)
    poly = {}
    for c, nm in zip(cands, names_of):
        for n, l in zip(nm, c[0][-len(nm):]):
            poly.setdefault(n, l)
    singles = list(poly)
    s_index = {n: i for i, n in enumerate(singles)}
    S_single = np.stack([struct_desc([poly[n]], w, h) for n in singles])
    sets = [set(n) for n in names_of]

    def shared_stroke_conf(k):
        """(C,) residual confusion with the newly placed letter k for candidates sharing a stroke with it."""
        out = np.zeros(C)
        Nk = sets[k]
        cache = {}
        for c in range(C):
            sh = sets[c] & Nk
            if not sh or c == k:
                continue
            oc, ok_ = sets[c] - sh, Nk - sh
            if len(oc) != 1 or len(ok_) != 1:
                continue                                                  # whole-letter test covers the rest
            jc, jk = s_index[next(iter(oc))], s_index[next(iter(ok_))]
            if jk not in cache:
                cache[jk] = struct_conf(S_single, [poly[singles[jk]]], w, h)
            out[c] = cache[jk][jc]
        return out
    for x in order:
        placed_single = {names_of[k][0] for k in chosen.values() if len(names_of[k]) == 1}
        share = np.array([0 if T[k] and len(names_of[k]) == 2 and placed_single & set(names_of[k]) else 1
                          for k in range(C)])
        rank = np.lexsort((cost, share, T))
        if load:                                                          # context-conditioned pair limits
            worst = np.zeros(C)
            for y_, cv in per_letter.items():
                worst = np.maximum(worst, cv * load.get((x, y_), 1.))
        ok = admissible & ~used & (worst <= EPS_PAIR)
        hits = rank[ok[rank]]
        if len(hits):
            pick = int(hits[0])
        elif used.all():                                                  # grammar exhausted
            print(f"    {x}: (fallback: the grammar has fewer shapes than letters; left blank)", flush=True)
            continue
        else:                                                             # closest, labelled
            pool = np.nonzero(~used & admissible)[0]
            pool = pool if len(pool) else np.nonzero(~used)[0]
            pick = int(pool[np.argmin(worst[pool])])
            print(f"    {x}: (fallback: no candidate distinct enough; closest)", flush=True)
        chosen[x] = pick
        used[pick] = True
        cv = np.maximum(conf_with(pick), shared_stroke_conf(pick))
        per_letter[x] = cv
        worst = np.maximum(worst, cv)
    return {x: (cands[k], imgs[k]) for x, k in chosen.items()}, [x for x in order if x not in chosen]


GRAMMARS = {
    "Latin-like: stems, bowls, arches": {"lines": {"vertical", "horizontal"}, "arcs": {"bowl"}},
    "Kana-like: Yong strokes, sweeps, hooks": {"lines": {"horizontal", "vertical"}, "arcs": {"sweep"}, "hooks": True},
    "Square: cardinal lines only": {"lines": {"vertical", "horizontal"}, "arcs": set()},
    "Runic: stems and diagonals": {"lines": {"vertical", "diagonal"}, "arcs": set(), "no_mixing": False},
    "Hangul-like: jamo strokes, circle": {"lines": {"vertical", "horizontal", "diagonal"}, "arcs": {"circle"},
                                          "cross": False},
    "Brahmic-like: headline, stems, bowls, loops": {"lines": {"vertical", "horizontal"}, "arcs": {"bowl", "circle"},
                                                    "headline": True},
    "Hangul-like block: jamo strokes, circle, vowel beside": {"lines": {"vertical", "horizontal", "diagonal"},
                                                              "arcs": {"circle"}, "cross": False,
                                                              "block": {"kind": "block-side", "bw": 15, "bh": 17,
                                                                        "v": 5, "ch": 5}},
}


def ranked(part):
    r = stats["rates_per_block"][part]
    return [s for s, _ in sorted(r.items(), key=lambda kv: -kv[1]) if s not in ("∅", "q")]


consonants = ranked("onset")
# the absence of a vowel after a consonant counts as a vowel (user): a dummy vowel sign (virama), used for
# the half blocks (clusters outside native phonotactics), ranked by its frequency among the vowel signs
VIRAMA = "∅"
_vr = dict(stats["rates_per_block"]["vowel"])
_vr[VIRAMA] = sum(v for k, v in stats["rates_per_block"]["half"].items())
vowels = [k for k, _ in sorted(_vr.items(), key=lambda kv: -kv[1])]
VIRAMA_RATE = _vr[VIRAMA]
# inherent vowel (user): the most common of the vowels and the virama gets the BLANK sign (a bare consonant
# reads with it, as in Brahmic scripts); the others get signs, distinct from the blank
INHERENT = vowels[0]

# reduced signs (user): codas (and medials) frequent in COMMON words get a reduced sign, by frequency: the
# most frequent ones covering REDUCED_COVERAGE of coda (medial) uses in the COMMON_N most frequent Doxo words
# (token-weighted); the rarer ones keep the full forms (coda allomorph; subjoined consonant)
import collections
import re as _re
COMMON_N, REDUCED_COVERAGE = 500, .9
_tmx = open(os.path.join(B.ROOT, "Doxo_passages.tmx"), encoding="utf8").read()
_words = collections.Counter(w for seg in _re.findall(r'xml:lang="glb">\s*<seg>(.*?)</seg>', _tmx, _re.S)
                             for w in B.WORD_RE.findall(_re.sub(r"<[^>]+>", " ", seg).lower()))
_parses = B.load_parses()
_coda, _medial = collections.Counter(), collections.Counter()
for w, n in _words.most_common(COMMON_N):
    for e in B.word_elements(w, _parses)[0]:
        if e[0] == "B":
            if e[4]:
                _coda[e[4]] += n
            if e[2]:
                _medial[e[2]] += n


def reduced_set(counts):
    total, acc, out = sum(counts.values()), 0, []
    for k, v in counts.most_common():
        if acc >= REDUCED_COVERAGE * total:
            break
        out.append(k)
        acc += v
    return out


REDUCED_CODAS, REDUCED_MEDIALS = reduced_set(_coda), reduced_set(_medial)

# 2-gram sound statistics (user: relevant for assigning reduced forms): a reduced sign competes only with the
# signs that occur in the same sound context. Context of a coda = (preceding vowel, following consonant or
# word end); of a medial = (preceding consonant, following vowel); token-weighted over the Doxo texts.
# Competition of x and y = sum over contexts of P(ctx) min(P(x|ctx), P(y|ctx)) (how often they are real
# alternatives in the same slot; context-conditioned functional load, after Surendran & Niyogi 2006). Each
# pair's confusion limit is scaled by its competition over the mean, clipped to [1/4, 4].
_ctx_coda, _ctx_med = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
for w, n in _words.items():
    els = [e for e in B.word_elements(w, _parses)[0] if e[0] in "BH"]
    for i, e in enumerate(els):
        if e[0] != "B":
            continue
        nxt = els[i + 1][1] if i + 1 < len(els) else "#"
        if e[4]:
            _ctx_coda[(e[3], nxt or "V")][e[4]] += n
        if e[2]:
            _ctx_med[(e[1], e[3])][e[2]] += n


def competition_load(ctx):
    tot = sum(sum(c.values()) for c in ctx.values())
    syms = sorted({s_ for c in ctx.values() for s_ in c})
    O = {}
    for a_ in syms:
        for b_ in syms:
            if a_ < b_:
                o = sum(sum(c.values()) / tot * min(c[a_], c[b_]) / sum(c.values()) for c in ctx.values())
                O[(a_, b_)] = O[(b_, a_)] = o
    mean = np.mean(list(O.values())) if O else 1.
    return {k: float(np.clip(v / mean, .25, 4)) for k, v in O.items()}


CODA_LOAD, MEDIAL_LOAD = competition_load(_ctx_coda), competition_load(_ctx_med)
print("coda pairs competing most:", sorted(CODA_LOAD.items(), key=lambda kv: -kv[1])[:6:2],
      "| least:", sorted(CODA_LOAD.items(), key=lambda kv: kv[1])[:6:2], flush=True)
CODAS = ranked("final")
print("reduced codas", REDUCED_CODAS, dict(_coda), "| reduced medials", REDUCED_MEDIALS, dict(_medial), flush=True)
passage = S.passage_text()
parses = B.load_parses()
sample_words = passage.split()[:14]

# ---------------- sampling the design space of letter spirits (user) ----------------
# A spirit = stroke inventory x node frame x joining rule x mixing rule x style costs x cell proportions.
# PREVIEW_SAMPLES spirits are drawn at random (seeded); each builds its alphabet greedily and is scored:
#   misses      letters left without a distinct shape (fallbacks), the dominant term
#   simplicity  frequency-weighted stroke cost of consonants and vowel signs
#   coherence   description length of the alphabet in stroke types (sum over letters of log2 of the number
#               of stroke types the alphabet uses): fewer shared parts = more spirit (Letter Spirit)
#   width       cell width (passage area)
# The best PREVIEW_SHOW go on the sheet with their parameters; the four hand-made grammars are included.
SAMPLES = int(os.environ.get("PREVIEW_SAMPLES", 40))
SHOW = int(os.environ.get("PREVIEW_SHOW", 5))
rng = np.random.default_rng(int(os.environ.get("PREVIEW_SEED", 7)))
INVENTORY = ["vertical", "horizontal", "diagonal", "bowl", "sweep", "hook", "circle"]
FRAMES = {"3x3": [(x, y) for y in (0, .5, 1) for x in (0, .5, 1)],
          "2x3": [(x, y) for y in (0, .5, 1) for x in (0, 1)],
          "3x4": [(x, y) for y in (0, 1 / 3, 2 / 3, 1) for x in (0, .5, 1)]}


def sample_spirit():
    while True:
        inv = {k for k in INVENTORY if rng.random() < .5}
        if inv & {"vertical", "diagonal", "sweep", "bowl", "hook", "circle"} and len(inv) >= 2:
            break
    frame = str(rng.choice(list(FRAMES)))
    return {"lines": inv & {"vertical", "horizontal", "diagonal"}, "arcs": inv & {"bowl", "sweep", "circle"},
            "headline": bool(rng.random() < .3),
            "hooks": "hook" in inv, "frame": frame, "nodes": FRAMES[frame],
            "cross": bool(rng.random() < .5), "no_mixing": bool(rng.random() < .5),
            "curve_cost": float(rng.choice([0., .3, .8])), "second_cost": float(rng.choice([.3, .6, 1.2])),
            "cw": int(rng.choice([7, 9, 11])), "mh": int(rng.choice([4, 5, 6])),
            "block": ({"kind": str(rng.choice(["block-side", "block-stack"])), "bw": int(rng.choice([11, 13, 15])),
                       "bh": int(rng.choice([13, 15, 17])), "v": int(rng.choice([4, 5, 6])), "ch": int(rng.choice([4, 5]))}
                      if rng.random() < .5 else None),
            "layout": {"vowel": str(rng.choice(["above", "below"])), "medial": str(rng.choice(["below", "above"])),
                       "coda_sign": str(rng.choice(["above", "below"])),     # shares a band (user: no lone coda zone)
                       "coda_form": str(rng.choice(["beside", "below"]))}}


def describe(g):
    inv = sorted(g["lines"] | g["arcs"] | ({"hook"} if g.get("hooks") else set()))
    if g.get("block"):
        B_ = g["block"]
        return (f"{'+'.join(inv)} | frame {g.get('frame', '3x3')} | {B_['kind']} {B_['bw']}x{B_['bh']} px, vowel "
                f"{B_['v']} px, coda row {B_['ch']} px")
    return (f"{'+'.join(inv)}{' | headline' if g.get('headline') else ''} | frame {g.get('frame', '3x3')} | {'crossings' if g.get('cross', True) else 'no crossings'}"
            f" | {'no mixing' if g.get('no_mixing') else 'mixing'} | curve {g.get('curve_cost', .3)} second "
            f"{g.get('second_cost', .6)} | cell {g.get('cw', CW)}x{CH}, marks {g.get('mh', MH)} px | layout: vowel "
            f"{g.get('layout', DEFAULT_LAYOUT)['vowel']}, medial {g.get('layout', DEFAULT_LAYOUT)['medial']}, coda sign "
            f"{g.get('layout', DEFAULT_LAYOUT)['coda_sign']}, coda form {g.get('layout', DEFAULT_LAYOUT)['coda_form']}")


def ink_crop(img):
    """Columns that carry ink (signs and coda forms take only their own width)."""
    cols = np.nonzero(img.any(0))[0]
    return img[:, cols[0]:cols[-1] + 1] if len(cols) else img[:, :1]


def sample_line(cons, vow, g=None):
    """Sample text as a pixel image (Brahmic structure): vowel sign above the consonant; a frequent medial as
    its reduced sign below, a rare one as the subjoined consonant; a frequent coda as its reduced sign beside
    the consonant, a rare one as its coda allomorph; a cluster consonant with the virama (dummy vowel)."""
    global CW, MH
    if g:
        CW, MH = g.get("cw", 9), g.get("mh", 5)
    top, body, low = MH + 1, CH, MH + 1
    H = top + body + low
    cols = []
    for word in sample_words:
        cols += word_cols(word, cons, vow, g, H, top, body) + [np.zeros((H, 5))]
    return np.concatenate(cols, 1)


def word_cols(word, cons, vow, g, H, top, body):
    """Pixel columns of one word in the Brahmic structure (see sample_line), or in a block layout."""
    if g.get("block"):
        cols = block_word_cols(word, cons, vow, g)
        return [np.pad(c, ((0, max(0, H - c.shape[0])), (0, 0)))[:max(H, c.shape[0])] for c in cols]
    cols = []
    for e in B.word_elements(word.lower().strip('.,;:!?"'), parses)[0]:
        if e[0] == "|":
            cols.append(np.zeros((H, 1)))
            continue
        L = g.get("_type_layout", {}).get(type_key(e, g), g.get("_layout", DEFAULT_LAYOUT))
        cols += [syllable_cell(e, cons, vow, g, L, H, top, body)[0], np.zeros((H, 1))]
    return cols[:-1] if cols else [np.zeros((H, 1))]


def type_key(e, g):
    """Syllable type: vowel sign or not; medial none / reduced / full; coda none / reduced / full."""
    onset, med, vw, fin = (e[1], "", VIRAMA, "") if e[0] == "H" else e[1:]
    m = "" if not med else "r" if med in REDUCED_MEDIALS else "f"
    c = "" if not fin else "r" if fin in REDUCED_CODAS else "f"
    return (vw != INHERENT, m, c)


def syllable_cell(e, cons, vow, g, L, H, top, body):
    """One syllable in the Brahmic family under arrangement L, and the zones it uses [(x0, y0, x1, y1, part)]:
    vowel sign, reduced medial sign and reduced coda sign go to the band above or below the consonant (a sign
    that would touch another one moves to the other band, then beside: fallback), a reduced coda may also go
    beside; a full coda allomorph goes beside or stacked below as a conjunct (when the lower band is free); a
    rare medial is the subjoined consonant; parts placed beside take only their ink width."""
    onset, med, vw, fin = (e[1], "", VIRAMA, "") if e[0] == "H" else e[1:]
    bands = {"above": np.zeros((MH, CW)), "below": np.zeros((MH, CW))}
    used = set()

    def put(bname, img):
        if (scipy.ndimage.binary_dilation(bands[bname] > 0) & (img > 0)).any():
            return False
        bands[bname] = np.maximum(bands[bname], img)
        used.add(bname)
        return True
    if vw in vow and vow[vw][1].any():
        put(L["vowel"], vow[vw][1])
    if med and med in g["_red_med"]:
        if not put(L["medial"], g["_red_med"][med][1]):
            put("below" if L["medial"] == "above" else "above", g["_red_med"][med][1])
    elif med and med in cons:
        bands["below"] = np.maximum(bands["below"], raster(cons[med][0][0], CW, MH))
        used.add("below")
    beside = None
    if fin and fin in g["_red_coda"]:
        ci = g["_red_coda"][fin][1]
        order = [L["coda_sign"], "above", "below"] if L["coda_sign"] != "beside" else []
        if not any(put(bn, ci) for bn in order if bn in bands):
            beside, centre = ink_crop(ci), True
    elif fin and fin in cons:
        if L["coda_form"] == "below" and "below" not in used:
            bands["below"] = raster(cons[fin][0][0], CW, MH)
            used.add("below")
        elif fin in g["_coda_forms"]:
            beside, centre = ink_crop(g["_coda_forms"][fin]), False
    w = CW + (beside.shape[1] + 1 if beside is not None else 0)
    cell = np.zeros((H, w))
    if onset in cons:
        cell[top:top + body, :CW] = cons[onset][1]
    elif not onset and vw:
        cell[top + body // 2 - 1: top + body // 2 + 1, CW // 2 - 1: CW // 2 + 1] = 1   # lone-vowel carrier
    cell[:MH, :CW] = np.maximum(cell[:MH, :CW], bands["above"])
    band = top + body + 1
    cell[band:band + MH, :CW] = np.maximum(cell[band:band + MH, :CW], bands["below"][:H - band])
    zones = [(0, top, CW, top + body, "consonant")]
    zones += [(0, 0, CW, MH, "band")] if "above" in used else []
    zones += [(0, band, CW, band + MH, "band")] if "below" in used else []
    if beside is not None:
        ch_, cw_ = beside.shape
        y0 = top + (body - ch_) // 2 if centre else top
        cell[y0:y0 + ch_, CW + 1:CW + 1 + cw_] = beside
        zones.append((CW + 1, y0, CW + 1 + cw_, y0 + ch_, "coda"))
    return cell, zones


WASTE_COL_W = 1.                # wasted area, in columns of a Latin line's height, counted like width


def syllable_cost(cell, zones):
    """Eye movement and wasted space of one syllable: width + VERT_W x ink height beyond a Latin line +
    the area of its zones' bounding box that no zone fills (a lone small sign in a tall column), in columns."""
    rows_ = np.nonzero(cell.any(1))[0]
    ink_h = rows_[-1] - rows_[0] + 1 if len(rows_) else 0
    x0, y0 = min(z[0] for z in zones), min(z[1] for z in zones)
    x1, y1 = max(z[2] for z in zones), max(z[3] for z in zones)
    m = np.zeros((y1 - y0, x1 - x0), dtype=bool)
    for zx0, zy0, zx1, zy1, _ in zones:
        m[zy0 - y0:zy1 - y0, zx0 - x0:zx1 - x0] = True
    waste = (~m).sum()
    return cell.shape[1] + 1 + VERT_W * max(0, ink_h - LATIN_LINE_PX) + WASTE_COL_W * waste / LATIN_LINE_PX, waste, m.size


def type_syllables(g):
    global TYPE_SYLLABLES
    if TYPE_SYLLABLES is None:
        acc = collections.defaultdict(collections.Counter)
        for w_, n in COMMON_WORDS:
            for e in B.word_elements(w_, parses)[0]:
                if e[0] in "BH":
                    acc[type_key(e, g)][e] += n
        TYPE_SYLLABLES = {k: v.most_common(40) for k, v in acc.items()}
    return TYPE_SYLLABLES


def optimise_layouts(cons, vow, g, H, top, body):
    """The arrangement of each syllable type (user: efficient layouts chosen by the optimisation, varying with
    the syllable): every arrangement laid out on the real syllables of that type in the common words, the
    cheapest (syllable_cost, token-weighted) kept."""
    out = {}
    for key, sylls in type_syllables(g).items():
        has_v, m, c = key
        opts = []
        for vp in (["above", "below"] if has_v else ["above"]):
            for mp in (["above", "below"] if m == "r" else ["below"]):
                for cs in (["above", "below", "beside"] if c == "r" else ["above"]):
                    for cf in (["beside", "below"] if c == "f" else ["beside"]):
                        opts.append({"vowel": vp, "medial": mp, "coda_sign": cs, "coda_form": cf})
        best = None
        for L in opts:
            cost = sum(n * syllable_cost(*syllable_cell(e, cons, vow, g, L, H, top, body))[0] for e, n in sylls)
            if best is None or cost < best[0]:
                best = (cost, L)
        out[key] = best[1]
    return out


TYPE_SYLLABLES = None           # {syllable type: [(element, count)]} of the common words, built lazily
CODA_W = 5                      # half-width coda forms
DEFAULT_LAYOUT = {"vowel": "above", "medial": "below", "coda_sign": "above", "coda_form": "beside"}
# block layouts (user: explore block layouts): every syllable one fixed block, Hangul-like. "block-side":
# consonant top left, vowel a vertical part at its right (like ㅏ); "block-stack": consonant on top, vowel a
# horizontal part below it (like ㅗ); both: a bottom row with the medial sign (left half) and the coda (right
# half: reduced sign, or the coda consonant squashed into it). Each part is designed at its zone's real size.


def block_zones(B_):
    """Zone sizes (w, h) in pixels of a block layout: onset, vowel, medial, coda, and the block."""
    bw, bh, v, ch = B_["bw"], B_["bh"], B_["v"], B_["ch"]
    if B_["kind"] == "block-side":
        return {"onset": (bw - v - 1, bh - ch - 1), "vowel": (v, bh - ch - 1),
                "medial": (bw // 2 - 1, ch), "coda": (bw - bw // 2, ch), "block": (bw, bh)}
    return {"onset": (bw, bh - v - ch - 2), "vowel": (bw, v),
            "medial": (bw // 2 - 1, ch), "coda": (bw - bw // 2, ch), "block": (bw, bh)}


def transposed(cands):
    """Marks turned into a tall zone (x and y swapped), for vertical vowel parts."""
    return [([[(y, x) for x, y in l] for l in c[0]], c[1], c[2]) for c in cands]


WASTE_W = 3.                    # weight of wasted space in the spirit ranking


def syllable_waste(e, g):
    """(reserved area left empty, area kept) of one syllable element: block layouts reserve the vowel,
    medial and coda zones (an empty vowel column at the block's right edge is dropped, so it is not waste);
    the Brahmic layout reserves the bands above and below the consonant."""
    onset, med, vw, fin = (e[1], "", VIRAMA, "") if e[0] == "H" else e[1:]
    has_v = vw != INHERENT
    if g.get("block"):
        Z_ = block_zones(g["block"])
        bw, bh = Z_["block"]
        area = lambda z: Z_[z][0] * Z_[z][1]
        kept = bw * bh
        empty = (0 if med else area("medial")) + (0 if fin else area("coda"))
        if not has_v:
            if g["block"]["kind"] == "block-side":
                kept -= (Z_["vowel"][0] + 1) * Z_["vowel"][1]               # dropped, not waste
            else:
                empty += area("vowel")
        return empty, kept
    if "_cons" in g:                                                      # zones of the optimised arrangement
        L = g.get("_type_layout", {}).get(type_key(e, g), g.get("_layout", DEFAULT_LAYOUT))
        _, waste, kept = syllable_cost(*syllable_cell(e, g["_cons"], g["_vow"], g, L, MH + 1 + CH + MH + 1, MH + 1, CH))
        return waste, kept
    L = g.get("layout", DEFAULT_LAYOUT)
    used = {"above": False, "below": False}
    if has_v:
        used[L["vowel"]] = True
    if med:
        used[L["medial"] if med in g.get("_red_med", {}) else "below"] = True
    if fin and fin in g.get("_red_coda", {}) and L["coda_sign"] in used:
        used[L["coda_sign"]] = True
    band = CW * (MH + 1)
    return sum(band for k, v in used.items() if not v), CW * (CH + 2 * (MH + 1))


def waste_of(g):
    tot_e = tot_k = 0.
    for w_, n in COMMON_WORDS:
        for e in B.word_elements(w_, parses)[0]:
            if e[0] in "BH":
                em, kp = syllable_waste(e, g)
                tot_e += n * em
                tot_k += n * kp
    return tot_e / max(tot_k, 1)


def block_word_cols(word, cons, vow, g):
    """Pixel columns of one word in a block layout: one block per syllable (a cluster consonant with the
    virama as its vowel part)."""
    B_ = g["block"]
    Z_ = block_zones(B_)
    bw, bh = Z_["block"]
    cols = []
    for e in B.word_elements(word.lower().strip('.,;:!?"'), parses)[0]:
        if e[0] == "|":
            cols.append(np.zeros((bh, 1)))
            continue
        onset, med, vw, fin = (e[1], "", VIRAMA, "") if e[0] == "H" else e[1:]
        blk = np.zeros((bh, bw))
        ow, oh = Z_["onset"]
        if onset in cons:
            blk[:oh, :ow] = cons[onset][1]
        elif not onset and vw:
            blk[oh // 2 - 1:oh // 2 + 1, ow // 2 - 1:ow // 2 + 1] = 1          # lone-vowel carrier
        if vw in vow and vow[vw][1].any():
            vi = vow[vw][1]
            if B_["kind"] == "block-side":
                blk[:vi.shape[0], bw - vi.shape[1]:] = vi
            else:
                blk[oh + 1:oh + 1 + vi.shape[0], :vi.shape[1]] = vi
        y0 = bh - Z_["coda"][1]
        if med and med in g["_red_med"]:
            mi = g["_red_med"][med][1]
            blk[y0:y0 + mi.shape[0], :mi.shape[1]] = mi
        elif med and med in cons:
            blk[y0:, :Z_["medial"][0]] = raster(cons[med][0][0], *Z_["medial"])
        if fin and fin in g["_red_coda"]:
            ci = g["_red_coda"][fin][1]
            blk[y0:y0 + ci.shape[0], bw - ci.shape[1]:] = ci
        elif fin and fin in cons:
            cw_, ch_ = Z_["coda"]
            blk[y0:y0 + ch_, bw - cw_:] = raster(cons[fin][0][0], cw_, ch_)
        # no wasted space (user: unlike the fixed block gait of the old Musa font): a block keeps only up to
        # its last column of ink, so an absent vowel part (the inherent vowel) costs no width
        ink_cols = np.nonzero(blk.any(0))[0]
        if len(ink_cols):
            blk = blk[:, :ink_cols[-1] + 1]
        cols += [blk, np.zeros((bh, 1))]
    return cols[:-1] if cols else [np.zeros((bh, 1))]
EYE_W = 5.                      # weight of the eye-movement ratio in the spirit ranking
VERT_W = float(os.environ.get("PREVIEW_VERT_W", 4.))   # px of width per px of height beyond a Latin line
COMMON_WORDS = _words.most_common(COMMON_N)
_latin_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 16 * 8)
_asc, _desc = _latin_font.getmetrics()
LATIN_LINE_PX = (_asc + _desc) / 8                       # Latin ascender-to-descender at 16 px/em
LATIN_WORD_PX = sum(n * _latin_font.getlength(w_) / 8 for w_, n in COMMON_WORDS) / sum(n for _, n in COMMON_WORDS)


def coda_allomorphs(cons):
    """Coda allomorphs of the native codas, derived from each consonant by ONE rule (user: a set of coda
    allomorphs): squash the whole letter to half width, or keep its first stroke; the rule leaving the codas
    most distinct (fewest confusable pairs, then simplest) is chosen."""
    best = None
    for rule in ("squash", "first stroke"):
        forms = {}
        for x in CODAS:
            if x not in cons:
                continue
            lines = cons[x][0][0]
            if rule == "first stroke":
                body = [l for l in lines if l[0][1] > 0 or l[-1][1] > 0] or lines   # not the headline
                lines = body[-1:] if len(body) > 1 else body
            forms[x] = lines
        names_ = list(forms)
        clash = sum(distinct_lines(forms[a], forms[b], CODA_W, CH) > EPS_PAIR for i, a in enumerate(names_) for b in names_[i + 1:])
        imgs_ = {k: raster(v, CODA_W, CH) for k, v in forms.items()}
        ink = sum(v.sum() for v in imgs_.values())
        if best is None or (clash, ink) < best[0]:
            best = ((clash, ink), imgs_, rule)
    return best[1], f"{best[2]} ({best[0][0]} confusable pairs)"


MIN_ONSET_ZONE = (6, 8)          # a consonant zone smaller than this (w, h px) cannot hold letters


def build_block(g, cands):
    """A block-layout spirit: consonants at the onset zone's size, vowels as parts in the vowel zone (tall:
    transposed marks), reduced medial and coda signs in the bottom row's halves; scored like build()."""
    Z_ = block_zones(g["block"])
    if Z_["onset"][0] < MIN_ONSET_ZONE[0] or Z_["onset"][1] < MIN_ONSET_ZONE[1]:
        return None                                                       # degenerate block, sample skipped
    cons, _ = greedy(cands, consonants, *Z_["onset"])
    vz = Z_["vowel"]
    vmarks = transposed(marks(g)) if vz[1] > vz[0] else marks(g)
    vow, _ = greedy(vmarks, vowels[1:], *vz)
    vow[INHERENT] = (([], 0., ["blank"]), np.zeros((vz[1], vz[0]), dtype=np.float32))
    g["_red_coda"], _ = greedy(marks(g), REDUCED_CODAS, *Z_["coda"], CODA_LOAD)
    g["_red_med"], _ = greedy(marks(g), REDUCED_MEDIALS, *Z_["medial"], MEDIAL_LOAD)
    g["_coda_forms"], g["_coda_rule"], g["_layout"] = {}, "squash into the coda zone", dict(DEFAULT_LAYOUT)
    rc, rv = stats["rates_per_block"]["onset"], _vr
    simp = sum(rc[x] * cons[x][0][1] for x in cons) / sum(rc[x] for x in cons) \
        + sum(rv[x] * vow[x][0][1] for x in vow) / sum(rv[x] for x in vow)
    types = {n.split("(")[0] for x in cons for n in cons[x][0][2]}
    tot = sum(n for _, n in COMMON_WORDS)
    cost = 0.
    for w_, n in COMMON_WORDS:
        img = np.concatenate(block_word_cols(w_, cons, vow, g), 1)
        rows_, cols_ = np.nonzero(img.any(1))[0], np.nonzero(img.any(0))[0]
        if len(rows_):
            cost += n * ((cols_[-1] - cols_[0] + 1) + VERT_W * max(0, (rows_[-1] - rows_[0] + 1) - LATIN_LINE_PX))
    width = cost / tot
    score = {"misses": FALLBACKS.pop(id(g), 0), "simplicity": round(simp, 2),
             "coherence_bits": round(len(cons) * math.log2(max(2, len(types))), 1),
             "eye_movement_vs_latin": round(width / LATIN_WORD_PX, 3), "word_px": round(width, 1),
             "layout": g["block"], "wasted_space": round(waste_of(g), 3)}
    return cons, vow, score


def build(g):
    global CW, MH
    CW, MH = g.get("cw", 9), g.get("mh", 5)
    cands = letters(g)
    if len(cands) < 5:
        return None
    cons, miss_c = greedy(cands, consonants, CW, CH)
    if g.get("block"):
        return build_block(g, cands)
    L = g.setdefault("layout", dict(DEFAULT_LAYOUT))
    vow, miss_v = greedy(marks(g), vowels[1:], CW, MH)
    vow[INHERENT] = (([], 0., ["blank"]), np.zeros((MH, CW), dtype=np.float32))
    g["_coda_forms"], g["_coda_rule"] = coda_allomorphs(cons)
    # signs sharing a band must be told apart across kinds (by shape or position): each kind is chosen with
    # the signs already in its band as fixed competitors
    vow_lines = [v[0][0] for x, v in vow.items() if x != INHERENT]
    # per-type layouts may put any sign in either band, so each sign kind is chosen distinct from the others
    g["_red_coda"], _ = greedy(marks(g), REDUCED_CODAS, CW, MH, CODA_LOAD, vow_lines)
    coda_lines = [v[0][0] for v in g["_red_coda"].values()]
    g["_red_med"], _ = greedy(marks(g), REDUCED_MEDIALS, CW, MH, MEDIAL_LOAD, vow_lines + coda_lines)
    g["_layout"] = L
    g["_type_layout"] = optimise_layouts(cons, vow, g, MH + 1 + CH + MH + 1, MH + 1, CH)
    g["_cons"], g["_vow"] = cons, vow
    rc, rv = stats["rates_per_block"]["onset"], _vr
    simp = sum(rc[x] * cons[x][0][1] for x in cons) / sum(rc[x] for x in cons) \
        + sum(rv[x] * vow[x][0][1] for x in vow) / sum(rv[x] for x in vow)
    types = {n.split("(")[0] for x in cons for n in cons[x][0][2]}
    coherence = len(cons) * math.log2(max(2, len(types)))
    fallbacks = sum(1 for x in consonants if x not in cons) + len(miss_c) + len(miss_v)
    # least eye movement to scan a word (user): the fixations a word needs grow with its extent at reading
    # size. The perceptual span is wide along the line (about 3-4 letters left, 14-15 right: McConkie &
    # Rayner) but takes in little beyond the line vertically (Pollatsek et al. 1993), so stacking helps only
    # while the word stays within a line's height (user: too much stacking means up-and-down movement).
    # Cost of a word = ink width + VERT_W x ink height beyond the Latin line (ascender to descender at
    # 16 px/em); token-weighted over the COMMON_N most frequent words, over the same words in Latin letters.
    # each spirit has its own layout (user), sampled with it; the ranking's eye-movement term favours the
    # layouts that need the least eye movement
    top, body = MH + 1, CH
    H = top + body + MH + 1
    tot = sum(n for _, n in COMMON_WORDS)
    cost = 0.
    for w_, n in COMMON_WORDS:
        img = np.concatenate(word_cols(w_, cons, vow, g, H, top, body), 1)
        rows_, cols_ = np.nonzero(img.any(1))[0], np.nonzero(img.any(0))[0]
        if len(rows_):
            ink_h, ink_w = rows_[-1] - rows_[0] + 1, cols_[-1] - cols_[0] + 1
            cost += n * (ink_w + VERT_W * max(0, ink_h - LATIN_LINE_PX))
    width = cost / tot
    score = {"misses": fallbacks + FALLBACKS.pop(id(g), 0), "simplicity": round(simp, 2),
             "coherence_bits": round(coherence, 1), "eye_movement_vs_latin": round(width / LATIN_WORD_PX, 3),
             "word_px": round(width, 1), "layout": g["_layout"], "wasted_space": round(waste_of(g), 3)}
    return cons, vow, score


FALLBACKS = {}
_greedy = greedy


def greedy(cands, order, w, h, load=None, against=None):                   # count closest-fallbacks per spirit
    import contextlib, io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        res = _greedy(cands, order, w, h, load, against)
    n = buf.getvalue().count("fallback")
    FALLBACKS[CURRENT[0]] = FALLBACKS.get(CURRENT[0], 0) + n
    return res


CURRENT = [None]
spirits = [(name, dict(g, cw=9, mh=5)) for name, g in GRAMMARS.items()] + \
          [(f"sampled spirit {k + 1}", sample_spirit()) for k in range(SAMPLES)]
results = []
for name, g in spirits:
    CURRENT[0] = id(g)
    out = build(g)
    if out is None:
        continue
    cons, vow, score = out
    total = 10 * score["misses"] + score["simplicity"] + .02 * score["coherence_bits"] + EYE_W * score["eye_movement_vs_latin"] \
        + WASTE_W * score["wasted_space"]
    results.append((total, name, g, cons, vow, score))
    print(f"{name:34} {score}  -> {total:.2f}   {describe(g)}", flush=True)
results.sort(key=lambda r: r[0])
with open(os.path.join(OUT, "grammar_preview.json"), "w", encoding="utf8") as fh:
    json.dump([{"name": n, "total": t, "score": sc, "spirit": describe(g)} for t, n, g, _, _, sc in results],
              fh, ensure_ascii=False, indent=1)
Z = 4                                                                      # magnification of the key rows
font = ImageFont.load_default(size=14)
rows = []
ALWAYS = ("Hangul-like block", "Brahmic-like")                    # always shown next to the best sampled spirits
shown = results[:SHOW - len(ALWAYS)]
shown += [r for r in results if r[1].startswith(ALWAYS) and r not in shown]
for total, name, g, cons, vow, score in shown:
    rows.append((f"{name}: {describe(g)}  | misses {score['misses']}, simplicity {score['simplicity']}, "
                 f"coherence {score['coherence_bits']} bits, eye movement {score['eye_movement_vs_latin']}x Latin, "
                 f"wasted space {score['wasted_space']:.0%}",
                 g, cons, vow))


def glyph_pixels(lines, w, h):
    return raster(lines, w, h)


samples = [sample_line(c, v, g) for _, g, c, v in rows]
width = max(120 + len(consonants) * (11 + 3) * Z, 120 + max(s.shape[1] for s in samples) * 2, 1400) + 340
row_h = (CH + 22) * Z * 2 + (6 + 20) * Z * 3 + 3 * (6 * 2 + CH + 2) + 200
sheet = Image.new("RGB", (width, row_h * len(rows) + 160), (252, 250, 245))
d = ImageDraw.Draw(sheet)


ZONE_COLOURS = {"consonant": (205, 205, 200), "vowel": (180, 205, 235), "medial": (190, 225, 190),
                "coda": (245, 210, 170)}


def draw_layout(d, x0, y0, g, sc=7):
    """The spirit's syllable layout (user): its zones at their real pixel proportions, labelled."""
    small_f = ImageFont.load_default(size=11)

    def zone(x, y, w, h, kind, label):
        d.rectangle([x0 + x * sc, y0 + y * sc, x0 + (x + w) * sc - 1, y0 + (y + h) * sc - 1],
                    fill=ZONE_COLOURS[kind], outline=(120, 120, 120))
        d.text((x0 + x * sc + 3, y0 + y * sc + 2), label, fill=(40, 40, 40), font=small_f)
    d.text((x0 + 120, y0 - 14), "syllable layout", fill=(110, 110, 110), font=small_f)
    if g.get("block"):
        B_ = g["block"]
        Z_ = block_zones(B_)
        bw, bh = Z_["block"]
        ow, oh = Z_["onset"]
        zone(0, 0, ow, oh, "consonant", "consonant")
        if B_["kind"] == "block-side":
            zone(bw - Z_["vowel"][0], 0, *Z_["vowel"], "vowel", "V")
        else:
            zone(0, oh + 1, *Z_["vowel"], "vowel", "vowel")
        zone(0, bh - Z_["medial"][1], *Z_["medial"], "medial", "medial")
        zone(bw - Z_["coda"][0], bh - Z_["coda"][1], *Z_["coda"], "coda", "coda")
        d.text((x0, y0 + bh * sc + 4), f"{B_['kind']}: one {bw}x{bh} px block per syllable\n(blocks end at their last ink column)",
               fill=(110, 110, 110), font=small_f)
        return
    # per syllable type (optimised): the four most frequent types, each drawn from its most frequent syllable
    types = sorted(type_syllables(g).items(), key=lambda kv: -sum(n for _, n in kv[1]))[:4]
    H_, top_ = MH + 1 + CH + MH + 1, MH + 1
    X = 0
    for key, sylls in types:
        e = sylls[0][0]
        L = g.get("_type_layout", {}).get(key, DEFAULT_LAYOUT)
        cell, zones = syllable_cell(e, g["_cons"], g["_vow"], g, L, H_, top_, CH)
        s_ = 4
        for zx0, zy0, zx1, zy1, part in zones:
            col = ZONE_COLOURS["consonant" if part == "consonant" else "coda" if part == "coda" else "vowel"]
            d.rectangle([x0 + X + zx0 * s_, y0 + zy0 * s_, x0 + X + zx1 * s_ - 1, y0 + zy1 * s_ - 1], fill=col,
                        outline=(150, 150, 150))
        for yy, xx in zip(*np.nonzero(cell)):
            d.rectangle([x0 + X + xx * s_, y0 + yy * s_, x0 + X + xx * s_ + s_ - 1, y0 + yy * s_ + s_ - 1], fill=(20, 20, 20))
        has_v, m, c = key
        label = "C" + {"r": "m", "f": "M"}.get(m, "") + ("V" if has_v else "a") + {"r": "c", "f": "C"}.get(c, "")
        syl = "".join(e[1:]) if e[0] == "B" else e[1]
        d.text((x0 + X, y0 + H_ * s_ + 3), f"{label}\n'{syl}'", fill=(110, 110, 110), font=small_f)
        X += (cell.shape[1] + 3) * s_
    d.text((x0, y0 + H_ * 4 + 32), "per syllable type, chosen by eye movement + waste\n(m/c reduced medial/coda sign, M/C full form)",
           fill=(110, 110, 110), font=small_f)


def paste_pixels(img, x0, y0, z):
    for yy, xx in zip(*np.nonzero(img)):
        d.rectangle([x0 + xx * z, y0 + yy * z, x0 + xx * z + z - 1, y0 + yy * z + z - 1], fill=(20, 20, 20))


y = 10
# the sample passage in Latin letters (user), DejaVu Sans at 16 px/em, magnified x2 and at actual size, for
# comparison with the scripts' sample lines below
_lf = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 16)
_text = " ".join(sample_words)
_asc, _desc = _lf.getmetrics()
_lat = Image.new("L", (int(_lf.getlength(_text)) + 4, _asc + _desc + 2), 252)
ImageDraw.Draw(_lat).text((2, 1), _text, fill=20, font=_lf)
d.text((10, y), "Latin letters (DejaVu Sans, 16 px/em) for the same passage", fill=(20, 20, 20), font=font)
y += 22
d.text((10, y), "Latin x2", fill=(110, 110, 110), font=font)
sheet.paste(_lat.resize((_lat.width * 2, _lat.height * 2), Image.NEAREST).convert("RGB"), (120, y))
y += _lat.height * 2 + 6
d.text((10, y), "actual size", fill=(110, 110, 110), font=font)
sheet.paste(_lat.convert("RGB"), (120, y))
y += _lat.height + 30
for (gname, g, cons, vow), sample in zip(rows, samples):
    CW, MH = g.get("cw", 9), g.get("mh", 5)
    d.text((10, y), gname, fill=(20, 20, 20), font=font)
    draw_layout(d, width - 320, y + 24, g)
    y += 22
    for i, x in enumerate(consonants):
        X = 120 + i * (CW + 3) * Z
        d.rectangle([X - 1, y - 1, X + CW * Z, y + CH * Z], outline=(225, 220, 210))
        if x in cons:
            paste_pixels(cons[x][1], X, y, Z)
        d.text((X + CW * Z // 2 - 4, y + CH * Z + 2), x, fill=(150, 40, 40), font=font)
    d.text((10, y + 10), "consonants\nby frequency", fill=(110, 110, 110), font=font)
    y += CH * Z + 22
    vh, vw_ = next(iter(vow.values()))[1].shape                           # vowel zone (tall in block layouts)
    for i, x in enumerate(vowels):
        X = 120 + i * (max(vw_, CW) + 3) * Z
        d.rectangle([X - 1, y - 1, X + vw_ * Z, y + vh * Z], outline=(225, 220, 210))
        if x in vow:
            paste_pixels(vow[x][1], X, y, Z)
        d.text((X + vw_ * Z // 2 - 4, y + vh * Z + 2), "vir" if x == VIRAMA else x, fill=(150, 40, 40), font=font)
    d.text((10, y), f"vowel signs\n({INHERENT} = blank, inherent)", fill=(110, 110, 110), font=font)
    y += vh * Z + 22
    X = 120
    d.text((10, y), "coda forms\n" + g["_coda_rule"].split(" (")[0], fill=(110, 110, 110), font=font)
    for x in CODAS:
        if x in g["_coda_forms"]:
            img = g["_coda_forms"][x]
            paste_pixels(img, X, y, Z)
            d.text((X + 4, y + CH * Z + 2), x, fill=(150, 40, 40), font=font)
            X += (CODA_W + 3) * Z
    X += 40
    d.text((X, y), "reduced coda signs", fill=(110, 110, 110), font=font)
    X += 150
    for x in REDUCED_CODAS:
        if x in g["_red_coda"]:
            paste_pixels(g["_red_coda"][x][1], X, y, Z)
            d.rectangle([X - 1, y - 1, X + CW * Z, y + MH * Z], outline=(225, 220, 210))
            d.text((X + 4, y + MH * Z + 2), x, fill=(150, 40, 40), font=font)
            X += (CW + 2) * Z
    X += 40
    d.text((X, y), "reduced medial signs", fill=(110, 110, 110), font=font)
    X += 160
    for x in REDUCED_MEDIALS:
        if x in g["_red_med"]:
            paste_pixels(g["_red_med"][x][1], X, y, Z)
            d.text((X + 4, y + MH * Z + 2), x, fill=(150, 40, 40), font=font)
            X += (CW + 3) * Z
    y += CH * Z + 26
    d.text((10, y), "sample x2", fill=(110, 110, 110), font=font)
    paste_pixels(sample, 120, y, 2)
    y += sample.shape[0] * 2 + 6
    d.text((10, y), "actual size", fill=(110, 110, 110), font=font)
    paste_pixels(sample, 120, y, 1)
    y += sample.shape[0] + 30
sheet = sheet.crop((0, 0, width, y))
sheet.save(os.path.join(OUT, "grammar_preview.png"))
print("wrote", os.path.join(OUT, "grammar_preview.png"), "| sample:", " ".join(sample_words))
