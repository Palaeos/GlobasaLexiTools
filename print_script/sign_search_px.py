"""Vowel signs chosen by misread words (user, 2026-12-28: "Have the search ... refine the vowel signs"). sign_search.py weighs pairs by minimal
pairs and co-plausibility and so gives "no vowel" next to no weight, yet two dots (i) against the short bar (no vowel) are two thirds of all
misreads at y1g2's smallest comfortable size. Here every candidate stands in every real block of the corpus texts and is judged by the pixel
observer of compactness.py (eye blur, noise fixed on Latin): misread blocks per word, blocks weighing as often as they occur.
  1. tables: misreads for every pair (value a with sign k, value b with sign l), summed over all their blocks, at SIZES px letter height (GPU)
  2. exact search over the five signs under the rules of DECISIONS.md: kinds differ, e is round, a has none, no shape of the shared pool that
     is taken (upright stroke = -n, T / rise / V / ring = medials), at most MAX_W wide; small prices for strokes and for uneven ink as before
NOTE 2026-12-29: NOW below is still the old set f1, but the viewer page has the default since then (letters n50x, signs h1: i one dot, o two, u arch).
Before the next search put h1 into NOW and the candidates. Needs out/corpus_viewer.html and its dump in cache/ (corpus_viewer.py). Output: out/sign_px.json (best sets) + a printed list.
Usage: sign_search_px.py   (env: HEIGHTS=0 = every sign at the height it has now; MAX_W; TOP;
FINE=1 = only the present kinds, in finer steps of size and height, white of at least .07 between two bars; -> out/sign_px_fine.json)"""
import ast
import glob
import hashlib
import itertools
import json
import math
import os
import pickle
import re
import sys
import time
from collections import Counter, defaultdict

import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
SCALE, SIZES, LIFT = 8, (8., 9.5, 11.), .3
PEN = .115 * 1.1                                   # the sturdier weight for small sizes (typography.SMALL_W)
MAX_W, TOP = float(os.environ.get("MAX_W", .60)), int(os.environ.get("TOP", 12))
FINE = os.environ.get("FINE") == "1"
DEV = "cuda" if torch.cuda.is_available() else "cpu"
if DEV == "cpu":
    print("(fallback: no GPU, slow)")
cfg = json.load(open(f"{HERE}/out/script_sizes.json"))
NOISE, EYE = cfg["noise_sd"], cfg["eye_sigma_px"]
VALS = ["i", "e", "o", "u", "zero"]

# ---- the blocks of the corpus: body without the vowel sign, weight per word
s = open(f"{HERE}/out/corpus_viewer.html", encoding="utf8").read()
D, _ = json.JSONDecoder().raw_decode(s[s.index("const D = ") + 10:])
SMALL = D["V"]["flat_small"]
words = Counter(w.lower() for t in D["texts"] for g, _ in t["units"] for w in re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", g) if w.lower() in SMALL["w"])
dump = json.load(open(max(glob.glob(f"{HERE}/cache/viewer_dump_*.json"), key=os.path.getmtime)))
key, width = {}, {o["onset"]: o["adv"] for o in dump["onsets"]}
for b in dump["blocks"]:
    for t in b["tokens"]:
        row = SMALL["w"].get(t["latin"])
        if row and len(row) // 2 == len(t["glyphs"]):
            key.update({g: x["key"] for g, x in zip(row[:-1:2], t["glyphs"])})
use = Counter()
for w, n in words.items():
    for g in SMALL["w"][w][:-1:2]:
        use[g] += n
del dump


def pieces(g):
    """Polygons and dots of a glyph, thousandths of a letter height."""
    for m in re.finditer(r"M(-?\d+) (-?\d+)([la])([^z]*)z", "".join(D["paths"][i] for i in D["glyphs"][g])):
        x, y, rest = int(m[1]), int(m[2]), m[4]
        if m[3] == "a":
            r = int(rest.split()[0])
            yield [(x + r + r * math.cos(a), y + r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 20)]
        else:
            v = [int(q) for q in re.findall(r"-?\d+", rest)]
            yield list(itertools.accumulate(zip(v[::2], v[1::2]), lambda p, q: (p[0] + q[0], p[1] + q[1]), initial=(x, y)))


BLOCKS = defaultdict(list)                         # value -> [(weight, body pieces, ink width, x of the sign's middle)]
for g, n in use.items():
    k = ast.literal_eval(key[g])
    P = list(pieces(g))
    adv = max(x for p in P for x, _ in p)
    if isinstance(k, str):
        BLOCKS["coda"].append((n, P, adv, None))
        continue
    v = next((m for m in k[1] if m in VALS), "a")
    sign = [p for p in P if max(y for _, y in p) < -120 and np.mean([x for x, _ in p]) < 1000 * width[k[0]]]
    assert (v == "a") == (not sign), (k, len(sign))
    xs = [x for p in sign for x, _ in p] or [0]
    BLOCKS[v].append((n, [p for p in P if p not in sign], max(x for p in P if p not in sign for x, _ in p), (min(xs) + max(xs)) / 2))
N_WORDS = sum(words.values())
print({v: len(b) for v, b in BLOCKS.items()}, "blocks per value;", f"{sum(use.values()) / N_WORDS:.2f} blocks per word, {DEV}", flush=True)


# ---- candidates: name -> (kind, lines (dots = a point and a radius), strokes); y up from the sign line, letter heights
def candidates():
    c = {}
    arc = lambda w, d, y0, n=16: [(-w / 2 * math.cos(math.pi * k / n), y0 + d * math.sin(math.pi * k / n)) for k in range(n + 1)]
    for r in (.10, .12, .14, .16, .18):
        c[f"dot{r:.2f}"] = ("dot", [(0, 0, r)], 1)
    for r, d in itertools.product((.08, .09, .10, .11, .12), (.13, .146, .16)):
        if d - r >= .045 and d <= .155:
            c[f"dots{r:.2f}/{d:.2f}"] = ("dots", [(-d, 0, r), (d, 0, r)], 2)
    for r, d in itertools.product((.08, .09, .10, .11, .12), (.12, .135, .15)):
        if d - r >= .035:                          # one above the other
            c[f"colon{r:.2f}/{d:.2f}"] = ("colon", [(0, -.06 - d, r), (0, -.06 + d, r)], 2)
    for r, d in itertools.product((.08, .09, .10), (.10, .12)):
        c[f"slope{r:.2f}/{d:.2f}"] = ("slope", [(-d, -.06 + d, r), (d, -.06 - d, r)], 2)
    for r, d in itertools.product((.08, .09), (.13, .145)):
        c[f"three{r:.2f}/{d:.2f}"] = ("three", [(-d, .02, r), (d, .02, r), (0, .02 - 1.6 * d, r)], 3)
    for w, d in itertools.product((.36, .42, .47), (.20, .24, .29)):
        c[f"cup{w:.2f}x{d:.2f}"] = ("cup", [arc(w, d, .06 - d)], 1)
        c[f"arch{w:.2f}x{d:.2f}"] = ("arch", [arc(w, -d, .06)], 1)
    for r in (.10, .13, .15):
        c[f"loop{r:.2f}"] = ("loop", [[(r * math.cos(2 * math.pi * k / 16), -.06 + r * math.sin(2 * math.pi * k / 16)) for k in range(17)]], 1)
    for w in (.16, .20, .26, .30, .36, .42, .47):
        c[f"dash{w:.2f}"] = ("dash", [[(-w / 2, 0), (w / 2, 0)]], 1)
    for w, t in itertools.product((.30, .40, .46), (.18, .22, .26)):
        c[f"dashes{w:.2f}/{t:.2f}"] = ("dashes", [[(-w / 2, .02), (w / 2, .02)], [(-w / 2, .02 - t), (w / 2, .02 - t)]], 2)
    for w, t in itertools.product((.30, .40), (.20, .26)):
        c[f"tick{w:.2f}x{t:.2f}"] = ("tick", [[(-w / 2, .03), (w / 2, .03)], [(0, .03), (0, .03 - t)]], 2)
        c[f"caret{w:.2f}x{t:.2f}"] = ("caret", [[(-w / 2, .03), (0, .03 - t), (w / 2, .03)]], 2)
    for w in (.40, .47):
        c[f"wave{w:.2f}"] = ("wave", [[(-w / 2 + w * k / 16, -.06 - .08 * math.sin(2 * math.pi * k / 16)) for k in range(17)]], 1)
    if FINE:                                       # the present kinds only
        c = {f"dots{r:.2f}/{d:.3f}": ("dots", [(-d, 0, r), (d, 0, r)], 2) for r in (.09, .10, .11) for d in (.145, .155)}
        c |= {f"dot{r:.2f}": ("dot", [(0, 0, r)], 1) for r in (.14, .16, .18, .20)}
        c |= {f"cup{w:.2f}x{d:.2f}": ("cup", [arc(w, d, .06 - d)], 1) for w in (.42, .47) for d in (.24, .29, .32)}
        c |= {f"dash{w:.2f}": ("dash", [[(-w / 2, 0), (w / 2, 0)]], 1) for w in (.36, .42, .47)}
        c |= {f"dashes{w:.2f}/{t:.2f}": ("dashes", [[(-w / 2, .02), (w / 2, .02)], [(-w / 2, .02 - t), (w / 2, .02 - t)]], 2) for w in (.40, .47) for t in (.19, .21, .23, .26)}
    out = {}
    for n, (k, ls, st) in c.items():
        ys = [y for l in ls for y in ((l[1] - l[2], l[1] + l[2]) if isinstance(l, tuple) else (min(p[1] for p in l) - PEN / 2, max(p[1] for p in l) + PEN / 2))]
        xs = [abs(x) for l in ls for x in ((l[0] - l[2], l[0] + l[2]) if isinstance(l, tuple) else [q for p in l for q in (p[0] - PEN / 2, p[0] + PEN / 2)])]
        if 2 * max(xs) > MAX_W + .03:
            continue
        # the row of signs reaches from .30 above to .16 under the sign line (white of .08 to the letter); shifted copies are one kind, so
        # height is only ever an extra difference between two kinds, never the difference itself (DECISIONS: not by position alone)
        for h in ({f"@{-dy:+.2f}": dy for dy in (.06, .03, -.04, -.08, -.12, -.16, -.20)} | {"": 0.} if FINE else {"": 0.} if os.environ.get("HEIGHTS") == "0" else {"": 0., "^": -.08, "^^": -.16, "_": .05}).items():
            if min(ys) + h[1] >= -.31 and max(ys) + h[1] <= .165:
                out[n + h[0]] = (k, [(l[0], l[1] + h[1], l[2]) if isinstance(l, tuple) else [(x, y + h[1]) for x, y in l] for l in ls], st)
    return out


CAND = candidates()
NAMES = list(CAND)
NOW = {"i": "dots0.09/0.15", "e": "cup0.47x0.29", "o": "dot0.16", "u": "dashes0.40/0.20", "zero": "dash0.36"}
CAND.setdefault("dots0.09/0.15", ("dots", [(-.146, 0, .09), (.146, 0, .09)], 2))
CAND["dashes0.40/0.20"] = ("dashes", [[(-.2, .02), (.2, .02)], [(-.2, -.18), (.2, -.18)]], 2)
NAMES = list(CAND)
assert all(v in CAND for v in NOW.values()), [v for v in NOW.values() if v not in CAND]
kind = np.array([CAND[n][0] for n in NAMES])
print(len(NAMES), "signs of", len(set(kind)), "kinds", flush=True)
SAME = {"colon": "dots", "slope": "dots"}         # two dots are two dots however they stand (DECISIONS: kind and number, never position only)
cls = np.array([SAME.get(k, k) for k in kind])
low = np.array([n[-1] in "^_" or "@" in n for n in NAMES])     # signs moved off their present height
ROUND = {"cup", "arch", "loop", "wave"}
ALLOW = {v: [i for i, n in enumerate(NAMES) if (kind[i] in ROUND) == (v == "e") or n == NOW[v]] for v in VALS}
if FINE:
    ALLOW = {v: [i for i, n in enumerate(NAMES) if kind[i] == CAND[NOW[v]][0]] for v in VALS}
for v in VALS:                                     # a wave is a bent bar, not a round shape for another vowel; three dots only for a vowel
    ALLOW[v] = [i for i in ALLOW[v] if not (v == "zero" and kind[i] in ("three", "dashes"))]


# ---- pictures (GPU): bodies drawn once per block, signs once per candidate, moved to each block's place in eighths of a pixel
from PIL import Image, ImageDraw                   # noqa: E402

_r = int(4 * EYE + .5)
_g = torch.exp(-torch.arange(-_r, _r + 1, device=DEV).float() ** 2 / (2 * EYE ** 2))
_g = _g / _g.sum()


def small(x):
    """[n, H * 8, W * 8] ink -> [n, H * W] blurred pixels."""
    x = torch.nn.functional.avg_pool2d(x[:, None], SCALE)
    x = torch.nn.functional.conv2d(torch.nn.functional.pad(x, (_r, _r, 0, 0)), _g[None, None, None])
    return torch.nn.functional.conv2d(torch.nn.functional.pad(x, (0, 0, _r, _r)), _g[None, None, :, None])[:, 0].flatten(1)


def tables(h):
    """{(a, b): misreads per word for sign k on value a, sign l on value b}, {a: misreads inside a}; four pixel positions averaged."""
    k = h * SCALE / 1000
    W = int(max(a for bs in BLOCKS.values() for _, _, a, _ in bs) / 1000 * h) + 7
    H = int(h * 2.2) + 7
    img = np.zeros((len(NAMES), H * SCALE, W * SCALE), np.float32)
    for i, n in enumerate(NAMES):                  # sign drawn with its middle at the picture's middle
        im = Image.new("L", (W * SCALE, H * SCALE))
        d = ImageDraw.Draw(im)
        q = lambda x, y: (W * SCALE / 2 + x * h * SCALE, (H * .4 + (y - LIFT) * h) * SCALE)
        for l in CAND[n][1]:
            if isinstance(l, tuple):
                x, y = q(l[0], l[1])
                r = l[2] * h * SCALE
                d.ellipse((x - r, y - r, x + r, y + r), fill=255)
            else:
                pts, w = [q(*p) for p in l], PEN * (.9 if CAND[n][0] in ("dash", "dashes") else 1) * h * SCALE
                d.line(pts, fill=255, width=max(1, round(w)), joint="curve")
        img[i] = np.asarray(im) / 255.
    sign = torch.from_numpy(img).to(DEV)
    T, own = defaultdict(float), defaultdict(float)
    for fx, fy in ((0, 0), (.5, 0), (0, .5), (.5, .5)):
        X, wt = {}, {}
        for v, bs in BLOCKS.items():
            body = np.zeros((len(bs), H * SCALE, W * SCALE), np.float32)
            for j, (_, P, adv, _) in enumerate(bs):
                im = Image.new("L", (W * SCALE, H * SCALE))
                d = ImageDraw.Draw(im)
                ox, oy = (W / 2 + fx) * SCALE - adv * k / 2, (H * .4 + fy) * SCALE
                for p in P:
                    d.polygon([(ox + a * k, oy + b * k) for a, b in p], fill=255)
                body[j] = np.asarray(im) / 255.
            B_ = small(torch.from_numpy(body).to(DEV))
            wt[v] = torch.tensor([n / N_WORDS for n, *_ in bs], device=DEV)
            if v not in VALS:
                X[v] = B_[None]                    # [1 sign, blocks, pixels]
                continue
            place = [round((sx - adv / 2) * k + fx * SCALE) for _, _, adv, sx in bs]
            S = {p: small(torch.roll(sign[ALLOW[v]], (round(fy * SCALE), p), (1, 2))) for p in set(place)}
            X[v] = torch.stack([S[p] for p in place], 1) + B_[None]      # signs never touch the body: ink adds
        vs = list(X)
        for a, b in itertools.combinations_with_replacement(vs, 2):
            A, Bb = X[a], X[b]
            nb, sb = (Bb ** 2).sum(2), Bb.flatten(0, 1).T
            rows = []
            for x in A:                            # one sign of a against all signs of b
                if a == b:
                    d2 = torch.cdist(x[None], x[None])[0] ** 2
                    p = torch.special.ndtr(-d2.clamp_min(0).sqrt() / (2 * NOISE)) * (1 - torch.eye(len(x), device=DEV))
                    rows.append((p.sum(1) * wt[a]).sum())
                else:
                    d2 = (x ** 2).sum(1)[:, None] + nb.flatten()[None] - 2 * x @ sb
                    p = torch.special.ndtr(-d2.clamp_min(0).sqrt() / (2 * NOISE)).view(len(x), *nb.shape)       # [blocks a, signs b, blocks b]
                    rows.append(torch.einsum("ikj,i->k", p, wt[a]) + torch.einsum("ikj,j->k", p, wt[b]))
            r = torch.stack(rows).cpu().numpy() / 4
            if a == b:
                own[a] = own[a] + r
            else:
                T[a, b] = T[a, b] + r
    return T, own


t0 = time.time()
torch.set_num_threads(4)
_cache = f"{HERE}/cache/sign_px_{hashlib.md5(repr((CAND, ALLOW, SIZES, PEN, NOISE, EYE, [(v, b) for v, b in BLOCKS.items()])).encode()).hexdigest()[:12]}.pkl"
if os.path.exists(_cache):
    TAB = pickle.load(open(_cache, "rb"))
else:
    TAB = {h: tables(h) for h in SIZES}
    pickle.dump({h: (dict(a), dict(b)) for h, (a, b) in TAB.items()}, open(_cache, "wb"))
print(f"tables: {time.time() - t0:.0f} s", flush=True)


def ink(n):
    return sum(math.pi * l[2] ** 2 if isinstance(l, tuple) else PEN * sum(map(math.dist, l, l[1:])) for l in CAND[n][1])


strokes, area = np.array([CAND[n][2] for n in NAMES]), np.array([ink(n) for n in NAMES])
FREQ = {"i": .2, "e": .23, "o": .15, "u": .11, "zero": .08}
FIX = [v for v in BLOCKS if v not in VALS]


def unary(h, v):
    """Misreads that depend on one sign only: inside its value, and against the blocks without a sign."""
    T, own = TAB[h]
    u = np.array(own[v], float)
    for f in FIX:
        u = u + (T[v, f][:, 0] if (v, f) in T else T[f, v][0])
    return u


def pair(h, a, b):
    T, _ = TAB[h]
    return T[a, b] if (a, b) in T else T[b, a].T


FLOOR = {h: sum(float(TAB[h][1][f][0]) for f in FIX) + sum(float(v[0, 0]) for (a, b), v in TAB[h][0].items() if a in FIX and b in FIX) for h in SIZES}


def errors(names):
    """Misreads per word at each size for a set {value: sign}."""
    ix = {v: ALLOW[v].index(NAMES.index(n)) for v, n in names.items()}
    return [FLOOR[h] + sum(unary(h, v)[ix[v]] for v in VALS) + sum(pair(h, a, b)[ix[a], ix[b]] for a, b in itertools.combinations(VALS, 2)) for h in SIZES]


# one cost: log-size scale would need all sizes at once, so the sizes are averaged relative to the present signs
base = errors(NOW)
print("present signs, misreads per word:", dict(zip(SIZES, np.round(base, 4))), " floor without signs' own errors", {h: round(f, 4) for h, f in FLOOR.items()})
for h, b in zip(SIZES, base):
    ix = {v: ALLOW[v].index(NAMES.index(n)) for v, n in NOW.items()}
    ps = sorted(((pair(h, x, y)[ix[x], ix[y]], f"{x}/{y}") for x, y in itertools.combinations(VALS, 2)), reverse=True)[:4]
    print(f"  {h:g} px: " + ", ".join(f"{n} {v / b:.0%}" for v, n in ps) + "; against blocks without a sign " + ", ".join(f"{v} {unary(h, v)[ix[v]] / b:.0%}" for v in VALS))
U = {v: sum(unary(h, v) / b for h, b in zip(SIZES, base)) / len(SIZES) + .02 * FREQ[v] * strokes[ALLOW[v]] for v in VALS}
P2 = {(a, b): sum(pair(h, a, b) / e for h, e in zip(SIZES, base)) / len(SIZES) + 9. * (cls[ALLOW[a]][:, None] == cls[ALLOW[b]][None]) for a, b in itertools.combinations(VALS, 2)}


def search(groups, top, level=lambda v, n: True):
    """Best sets for {value: allowed kinds}: exact over the kinds, each combination of kinds solved by going through i, zero, u and the best e, o."""
    best = {}
    C = {v: [j for j, i in enumerate(ALLOW[v]) if kind[i] in groups[v] and level(v, NAMES[i])] for v in VALS}
    if not all(C.values()):
        return best
    t = lambda x: torch.tensor(np.asarray(x), device=DEV, dtype=torch.float32)
    u = {v: t(U[v][C[v]]) for v in VALS}
    p = {(a, b): t(P2[a, b][np.ix_(C[a], C[b])]) for a, b in P2}
    ks = {v: kind[ALLOW[v]][C[v]] for v in VALS}
    for z in range(len(C["zero"])):                # values i, e, o, u in full for every zero sign
        w = {v: u[v] + p[v, "zero"][:, z] for v in "ieou"}
        for i in range(len(C["i"])):
            e, o, q = w["e"] + p["i", "e"][i], w["o"] + p["i", "o"][i], w["u"] + p["i", "u"][i]
            c = w["i"][i] + u["zero"][z] + e[:, None, None] + o[None, :, None] + q[None, None] + p["e", "o"][:, :, None] + p["e", "u"][:, None] + p["o", "u"][None]
            m, at = c.flatten().topk(min(60, c.numel()), largest=False)
            for mm, a in zip(m.tolist(), at.tolist()):
                if mm > 5:
                    break
                ie, io, iu = np.unravel_index(a, c.shape)
                kk = (i, ie, io, iu, z) if FINE else (ks["i"][i], ks["e"][ie], ks["o"][io], ks["u"][iu], ks["zero"][z])
                if kk not in best or mm < best[kk][0]:
                    best[kk] = (mm, {v: NAMES[ALLOW[v][C[v][j]]] for v, j in zip(VALS, (i, ie, io, iu, z))})
    return dict(sorted(best.items(), key=lambda t: t[1][0])[:top])


kinds_now = {v: {CAND[n][0]} for v, n in NOW.items()}
every = set(kind)
runs = {"same kinds, other sizes": kinds_now,
        "same kinds, only i free": dict(kinds_now, i=every),
        "same kinds, only no vowel free": dict(kinds_now, zero=every),
        "i and no vowel free": dict(kinds_now, i=every, zero=every),
        "all free, e round": {v: every for v in VALS}}
out = {"now": {"signs": NOW, "errors": base}, "sizes": SIZES, "sets": []}
if FINE:
    runs = {"same kinds, other sizes": kinds_now}
runs = {**{k + ", present heights": (g, lambda v, n: not low[NAMES.index(n)]) for k, g in runs.items() if k[0] in "sa"}, **{k: (g, lambda v, n: True) for k, g in runs.items()}}
if FINE:
    up = lambda n: float(n.split("@")[1]) if "@" in n else 0.
    runs |= {"same kinds, dots of i low": (kinds_now, lambda v, n: v != "i" or up(n) <= 0),
             "same kinds, moved .08 at most": (kinds_now, lambda v, n: abs(up(n)) <= .08),
             "same kinds, dots of i low, moved .08 at most": (kinds_now, lambda v, n: abs(up(n)) <= .08 and (v != "i" or up(n) <= 0))}
for lab, (g, level) in runs.items():
    print(f"\n{lab}")
    for kk, (c, names) in search(g, 1 if not FINE and lab.startswith("same kinds, other") else TOP, level).items():
        e = errors(names)
        out["sets"].append({"run": lab, "signs": names, "errors": e, "lines": {v: CAND[n][1] for v, n in names.items()}})
        print(f"  {c:.3f} | misreads " + " ".join(f"{x / b - 1:+.0%}" for x, b in zip(e, base)) + " | " + " ".join(f"{v}={n}" for v, n in names.items()), flush=True)
json.dump(out, open(f"{HERE}/out/sign_px{'_fine' * FINE}.json", "w"), indent=1)
print(f"{time.time() - t0:.0f} s, wrote out/sign_px{'_fine' * FINE}.json")
