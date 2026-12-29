"""Vowel signs and medials by the pipeline of the onset letters (user, 2026-12-28: "Apply the pipeline to refine the medials and vowel signs"):
candidate signs -> likeness under hard viewing, drawn inside the real blocks -> weighted by which signs compete -> plus prices for strokes and
looks -> every assignment scored. Finalists go to the saccade score (runs/sac2.sh with SIGN_SET=out/sign_set_NAME.json).
  sign_search.py like vowels|medials reader|pixel OUT.npz DUMP.json     (FEAT_INTER = corner weight of the reader, human_reader.py)
  sign_search.py search vowels|medials LIKE.npz[,LIKE2.npz...]          (the likenesses are averaged)
Rules (docs/print_script/DECISIONS.md): vowels differ in kind and number, never only in position; e is round; a has no sign; medials differ in shape, not
by a shift; the simplest shapes are one pool for all slots (no vertical stroke while -n is |, no horizontal bar while no vowel = bar, no plain dot
while i = dot, no cup while e = cup, no tick on a line while u = that), and no copy of another sound's letter (x = t, + = k, 7 = v, caret = m, ring = the
vowel carrier, gamma = p); a medial may look like its own onset. Signs at most MAX_W wide (ink): rows of narrow letters are .55 apart."""
import csv
import itertools
import json
import math
import os
import sys
from collections import Counter, defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
PEN, LIFT, Z = .115, .3, .7
SIZES, NOISE_M = (7, 9), 2.
disc = lambda x, y, r: [(x, y)] * (round(r * 100) + 2)
arc = lambda w, d, y0, n=16: [(-w / 2 * math.cos(math.pi * k / n), y0 + d * math.sin(math.pi * k / n)) for k in range(n + 1)]
circ = lambda r, y0=-.05, n=16: [(r * math.cos(2 * math.pi * k / n), y0 + r * math.sin(2 * math.pi * k / n)) for k in range(n + 1)]


def vowel_candidates():
    """{name: (kind, lines, pen strokes)}; x from the row's centre, y from the headline (up = negative), letter heights."""
    c = {}
    for r in (.10, .12, .14, .16):
        c[f"dot{r:.2f}"] = ("dot", [disc(0, 0, r)], 1)
    for r, s in itertools.product((.08, .09, .10, .11, .12), (.146, .17, .20, .23)):
        if 2 * s - 2 * r >= .1 and s + r <= .335:
            c[f"dots{r:.2f}/{s:.2f}"] = ("dots", [disc(-s, 0, r), disc(s, 0, r)], 2)
    for w, d in itertools.product((.40, .47, .54, .62), (.16, .20, .24, .29)):
        c[f"cup{w:.2f}x{d:.2f}"] = ("cup", [arc(w, d, .06 - d)], 1)
    for w, d in ((.47, .2), (.54, .24), (.62, .29)):
        c[f"arch{w:.2f}x{d:.2f}"] = ("arch", [arc(w, -d, .06)], 1)
    for r in (.10, .13, .16):
        c[f"ring{r:.2f}"] = ("ring", [circ(r)], 1)
    for a, t in itertools.product((.15, .19, .236, .29), (.16, .22, .28)):
        c[f"tick{2 * a:.2f}x{t:.2f}"] = ("tick", [[(-a, 0), (a, 0)], [(0, 0), (0, -t)]], 2)
    for a, t in ((.19, .22), (.236, .22)):
        c[f"tee{2 * a:.2f}x{t:.2f}"] = ("tee", [[(-a, -t + .03), (a, -t + .03)], [(0, -t + .03), (0, .03)]], 2)
    for a in (.13, .18, .236, .29):
        c[f"dash{2 * a:.2f}"] = ("dash", [[(-a, 0), (a, 0)]], 1)
    for t in (.22, .30):
        c[f"stroke{t:.2f}"] = ("stroke", [[(0, .04), (0, .04 - t)]], 1)
        c[f"rise{t:.2f}"] = ("rise", [[(-t / 2, .04), (t / 2, .04 - t)]], 1)
    c["strokes.22"] = ("strokes", [[(-.12, .04), (-.12, -.18)], [(.12, .04), (.12, -.18)]], 2)
    c["dashes.40"] = ("dashes", [[(-.2, .02), (.2, .02)], [(-.2, -.18), (.2, -.18)]], 2)
    for w in (.30, .42):
        c[f"caret{w:.2f}"] = ("caret", [[(-w / 2, .02), (0, -.2), (w / 2, .02)]], 2)
        c[f"vee{w:.2f}"] = ("vee", [[(-w / 2, -.2), (0, .02), (w / 2, -.2)]], 2)
    c["ex.24"] = ("ex", [[(-.12, .04), (.12, -.2)], [(-.12, -.2), (.12, .04)]], 2)
    c["wave.54"] = ("wave", [[(-.27 + .54 * k / 16, -.06 - .07 * math.sin(2 * math.pi * k / 16)) for k in range(17)]], 1)
    return c


def medial_candidates():
    """{name: (kind, lines in the slot's unit box, pen strokes)}; the box is .285 wide and .36 (.32 above a coda) high, letter heights."""
    ring = [(.5 + .5 * math.cos(t), .5 + .5 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 13)]
    cv = lambda f: [f(k / 12) for k in range(13)]
    c = {"bar": ("bar", [[(0, .5), (1, .5)]], 1), "stroke": ("stroke", [[(.5, 0), (.5, 1)]], 1),
         "rise": ("rise", [[(.1, 1), (.9, 0)]], 1), "rise-wide": ("rise", [[(0, 1), (1, 0)]], 1), "rise-steep": ("rise", [[(.25, 1), (.75, 0)]], 1),
         "rise-flat": ("rise", [[(0, .85), (1, .15)]], 1),
         "fall": ("fall", [[(.1, 0), (.9, 1)]], 1), "fall-wide": ("fall", [[(0, 0), (1, 1)]], 1), "fall-steep": ("fall", [[(.25, 0), (.75, 1)]], 1),
         "vee": ("vee", [[(0, 0), (.5, 1), (1, 0)]], 2), "caret": ("caret", [[(0, 1), (.5, 0), (1, 1)]], 2),
         "left": ("left", [[(.9, 0), (.1, .5), (.9, 1)]], 2), "right": ("right", [[(.1, 0), (.9, .5), (.1, 1)]], 2),
         "ring": ("ring", [ring], 1), "ring-small": ("ring", [[(.5 + .8 * (x - .5), .5 + .8 * (y - .5)) for x, y in ring]], 1),
         "dot": ("dot", [disc(.5, .5, .10)], 1), "plus": ("plus", [[(0, .5), (1, .5)], [(.5, 0), (.5, 1)]], 2),
         "ex": ("ex", [[(0, 0), (1, 1)], [(0, 1), (1, 0)]], 2), "bars": ("bars", [[(0, .15), (1, .15)], [(0, .85), (1, .85)]], 2),
         "ell": ("ell", [[(.1, 0), (.1, 1), (1, 1)]], 2), "gamma": ("gamma", [[(1, 0), (.1, 0), (.1, 1)]], 2),
         "jay": ("jay", [[(.9, 0), (.9, 1), (0, 1)]], 2), "seven": ("seven", [[(0, 0), (.9, 0), (.9, 1)]], 2),
         "seven-slant": ("seven", [[(0, 0), (1, 0), (.4, 1)]], 2), "tee": ("tee", [[(0, 0), (1, 0)], [(.5, 0), (.5, 1)]], 2),
         "tee-up": ("tee-up", [[(0, 1), (1, 1)], [(.5, 0), (.5, 1)]], 2),
         "cup": ("cup", [cv(lambda t: (.5 - .5 * math.cos(math.pi * t), .2 + .7 * math.sin(math.pi * t)))], 1),
         "arch": ("arch", [cv(lambda t: (.5 - .5 * math.cos(math.pi * t), .8 - .7 * math.sin(math.pi * t)))], 1),
         "bow-l": ("bow-l", [cv(lambda t: (.85 - .7 * math.sin(math.pi * t), t))], 1), "bow-r": ("bow-r", [cv(lambda t: (.15 + .7 * math.sin(math.pi * t), t))], 1),
         "wave": ("wave", [cv(lambda t: (t, .5 - .3 * math.sin(2 * math.pi * t)))], 1),
         "zig": ("zig", [[(0, 0), (1, 0), (0, 1), (1, 1)]], 3)}
    c = {k: (a, [[tuple(map(float, p)) for p in l] for l in ls], n) for k, (a, ls, n) in c.items()}
    if os.environ.get("MED_POOL") == "wide":
        c = wide_pool(c)
    if os.environ.get("MED_ONLY"):                    # a few signs only (finalists)
        c = {k: c[k] for k in os.environ["MED_ONLY"].split(",")}
    return c


def wide_pool(c):
    """The hand-drawn signs + every clean one- or two-stroke shape of the letter frame (quad_frame; three strokes only when very clean), named by
    its code. OWN[name] = {sound: share of the sign's pieces that its own onset has}; TAKEN = the onset shapes of other sounds."""
    os.environ["FRAME"] = "quads"
    import letter_beauty as LB
    import quad_frame as Q
    ids = lambda code: frozenset(Q.IDX[f + "]"] for f in code.rstrip("~").split("]") if f)
    on = {k: ids(v) for k, v in json.load(open(f"{HERE}/out/tejameskri_v3_qap_{os.environ.get('ONSETS', 'n50xyC1')}_c.json"))["assignment"].items()}
    c = dict(c, slashes=("slashes", [[(0., 1.), (.45, 0.)], [(.55, 1.), (1., 0.)]], 2), backslashes=("backslashes", [[(0., 0.), (.45, 1.)], [(.55, 0.), (1., 1.)]], 2),
             pair=("pair", [[(.15, 0.), (.15, 1.)], [(.85, 0.), (.85, 1.)]], 2))
    seen = set()
    norm = lambda ls: frozenset(frozenset((round(x, 2), round(y, 2)) for x, y in l) for l in ls)
    for k, (a, ls, n) in c.items():
        seen.add(norm(ls))
    for code in json.load(open(f"{HERE}/out/feature_code_quad_t12p.json"))["letters"] + json.load(open(f"{HERE}/out/feature_code_quad_t1.json"))["letters"]:
        i = ids(code)
        seg = LB._merge(i)
        w = LB.cost(i, .6)[0]
        name = code.rstrip("~")
        mine = i in [on[v] for v in "rlyw"]               # the sound's own letter in small is always a candidate
        if name in c or not mine and (len(seg) > 3 or w > (1.2 if len(seg) < 3 else float(os.environ.get("AWK3", .7)))):
            continue
        x0, y0 = min(min(a[0], b[0]) for a, b in seg), min(min(a[1], b[1]) for a, b in seg)
        x1, y1 = max(max(a[0], b[0]) for a, b in seg), max(max(a[1], b[1]) for a, b in seg)
        if x1 - x0 < .5 and y1 - y0 < .5:
            continue
        ls = [[tuple(map(float, a)), tuple(map(float, b))] for a, b in seg]
        ls = [[(x + (1 - x0 - x1) / 2, y) for x, y in l] for l in ls]          # centred: shifted copies are one shape
        if (key := norm([[(x, y - y0) for x, y in l] for l in ls])) in seen and not mine:
            continue
        seen.add(key)
        c[name] = (name, ls, len(seg))
        AWK[name] = w
        OWN[name] = {v: len(i & on[v]) / len(i) for v in "rlyw"}
        if any(i == o for v, o in on.items()):
            TAKEN[name] = {v for v, o in on.items() if i == o}
    return c


OWN, TAKEN, AWK = {}, {}, {}


def contexts(kind, dump):
    """[(weight, lines without the sign, place(candidate lines) -> lines)] from the scored geometry."""
    d = json.load(open(dump))
    out = []
    inside = lambda l, b: all(b[0] - .02 <= x <= b[0] + b[2] + .02 and b[1] - .02 <= y <= b[1] + b[3] + .02 for x, y in l)
    if kind == "medials":
        best = {}                                    # one block per onset x vowel x coda; the drawn medial is replaced
        for g in d["glyphs"]:
            if g["med_box"]:
                k = (g["onset"], tuple(m for m in g["marks"] if m[-1] != "-"))
                best.setdefault(k, [0, g])[0] += g["n"]
        for n, g in sorted(best.values(), key=lambda t: -t[0])[:int(os.environ.get("CONTEXTS", 40))]:
            b = g["med_box"]
            rest = [l for l in g["lines"] if not inside(l, b)]
            assert len(rest) < len(g["lines"])
            rest = [l for l in rest if not (len(l) > 2 and all(p == l[0] for p in l))]      # vowel dots: the same for every candidate; the Rust reader has none
            out.append((n, rest, lambda ls, b=b: [[(b[0] + x * b[2], b[1] + y * b[3]) for x, y in l] for l in ls]))
        return out
    use = Counter()
    for g in d["glyphs"]:
        if g["onset"]:
            use[g["onset"]] += g["n"]
    for o in d["onsets"]:
        out.append((use[o["onset"]], o["lines"], lambda ls, w=o["adv"]: [[(w / 2 + x, -LIFT + y) for x, y in l] for l in ls]))
    return out


def likeness(kind, how, dump):
    cand = (vowel_candidates if kind == "vowels" else medial_candidates)()
    names = ["none"] + list(cand)
    n = len(names)
    L = np.zeros((n, n))
    ctx = contexts(kind, dump)
    tot = sum(w for w, _, _ in ctx)
    if how == "reader":
        import human_reader as HR
    else:
        from PIL import Image, ImageDraw
        from scipy.ndimage import gaussian_filter
        from scipy.special import ndtr
    raw = []
    for wt, rest, place in ctx:
        blocks = [rest] + [rest + place(cand[k][1]) for k in names[1:]]
        W = max(x for b in blocks for l in b for x, _ in l) + .06
        for h in SIZES:
            if how == "reader":
                HR.Y_FRAC = 1 / (1 + 2 * Z)
                box = [[[(x / W, (y + Z) / (1 + 2 * Z)) for x, y in l] for l in b] for b in blocks]
                M = HR.confusion(box, [(W * h, (1 + 2 * Z) * h)] * n, W * h, (1 + 2 * Z) * h, noise=HR.HUMAN_NOISE * NOISE_M)
                M = (M + M.T) / 2
                s = np.sqrt(np.diag(M))
                L += wt / tot / len(SIZES) * M / np.outer(s, s)
                continue
            q, X = 8 * h, []
            nx, ny = 8 * (int(W * h) + 3), 8 * (int(1.9 * h) + 3)
            for dx, dy in ((0, 0), (4, 0), (0, 4), (4, 4)):
                row = []
                for b in blocks:
                    im = Image.new("L", (nx, ny), 0)
                    dr = ImageDraw.Draw(im)
                    f = lambda x, y: (x * q + 8 + dx, (y + .75) * q + 8 + dy)
                    for l in b:
                        if len(l) > 2 and all(p == l[0] for p in l):
                            r, (x, y) = (len(l) - 2) / 100 * q, f(*l[0])
                            dr.ellipse((x - r, y - r, x + r, y + r), fill=255)
                            continue
                        P, w = [f(*p) for p in l], PEN * q
                        dr.line(P, fill=255, width=round(w), joint="curve")
                        for x, y in P:
                            dr.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=255)
                    a = np.asarray(im, np.float32) / 255
                    row.append(gaussian_filter(a.reshape(ny // 8, 8, nx // 8, 8).mean((1, 3)), .6).ravel())
                X.append(np.stack(row))
            D = np.mean([np.linalg.norm(x[:, None] - x[None], axis=2) for x in X], 0)
            raw.append((wt / tot / len(SIZES), D))
    if how == "pixel":                                # noise so that the mean likeness of two signs is TARGET, the reader's (search prints both)
        off, T = ~np.eye(n, dtype=bool), float(os.environ.get("TARGET", .15))
        f = lambda s: sum(w * 2 * ndtr(-D / (2 * s)) for w, D in raw)
        lo, hi = .01, 20.
        for _ in range(40):
            s = (lo * hi) ** .5
            lo, hi = (s, hi) if f(s)[off].mean() < T else (lo, s)
        L = f(s)
    return names, L


def competition(kind):
    """Values and W[a, b], sum 1: half the word list's minimal pairs (each once), half how often the rest of a word leaves both open (slot_entropy.py)."""
    import blockgram as B
    vals = ["none", "i", "e", "o", "u", "zero"] if kind == "vowels" else ["none", "r", "l", "y", "w"]
    slot = {"-": "none", "a": "none"}
    parses, words = B.load_parses(), set()
    with open(os.path.join(B.ROOT, "word-list.csv"), encoding="utf8") as fh:
        for r in csv.DictReader(fh):
            words |= {w.strip("-") for w in r["Word"].lower().split() if B.WORD_RE.fullmatch(w.strip("-"))}
    frames = defaultdict(set)
    for w in words:
        els = [e if e[0] == "B" else ("B", e[1], "", "zero", "") for e in B.word_elements(w, parses)[0] if e[0] in "BH"]
        for k, e in enumerate(els):
            j = 3 if kind == "vowels" else 2
            v = {"": "none", "a": "none"}.get(e[j], e[j])
            frames[tuple(els[:k]), e[:j] + e[j + 1:], tuple(els[k + 1:])].add(v)
    mp = Counter(p for f in frames.values() for p in itertools.combinations(sorted(f, key=vals.index), 2))
    cop = {tuple(sorted((slot.get(x, x) for x in p.split("/")), key=vals.index)): v
           for p, v in json.load(open(f"{HERE}/out/slot_entropy.json"))["slots"]["V" if kind == "vowels" else "M"]["coplausible_pairs"]}
    W = np.zeros((len(vals), len(vals)))
    for i, j in itertools.combinations(range(len(vals)), 2):
        p = (vals[i], vals[j])
        W[i, j] = .5 * mp[p] / sum(mp.values()) + .5 * cop.get(p, 0.) / sum(cop.values())
    print("minimal pairs in the word list:", {"/".join(p): v for p, v in mp.most_common()})
    print("weights:", {f"{vals[i]}/{vals[j]}": round(float(W[i, j]), 3) for i, j in itertools.combinations(range(len(vals)), 2)})
    return vals, W


def ink(ls):
    """Ink area, letter heights squared (medials: their box is applied by the caller)."""
    return sum(math.pi * ((len(l) - 2) / 100) ** 2 if len(l) > 2 and all(p == l[0] for p in l) else PEN * sum(map(math.dist, l, l[1:])) + math.pi * PEN ** 2 / 4 for l in ls)


def search(kind, files):
    cand = (vowel_candidates if kind == "vowels" else medial_candidates)()
    zs = [np.load(f, allow_pickle=True) for f in files]
    names = list(zs[0]["names"])
    assert names == ["none"] + list(cand)
    Ls = [z["L"] for z in zs]
    off = ~np.eye(len(names), dtype=bool)
    print("mean likeness of two signs, per measure:", [round(float(l[off].mean()), 3) for l in Ls])
    L = np.mean(Ls, 0)
    vals, W = competition(kind)
    kinds = ["none"] + [cand[k][0] for k in names[1:]]
    box = (1, 1) if kind == "vowels" else (.285, .36)
    area = np.array([0.] + [ink([[(x * box[0], y * box[1]) for x, y in l] for l in cand[k][1]]) for k in names[1:]])
    strokes = np.array([0] + [cand[k][2] for k in names[1:]])
    idx = lambda f: [i for i in range(1, len(names)) if f(kinds[i], names[i])]
    ROUND = ("cup", "arch", "ring", "wave")
    if kind == "vowels":
        now = {"i": "dot0.14", "o": "dots0.09/0.15", "u": "tick0.47x0.22", "e": "cup0.62x0.29", "zero": "dash0.47"}
        keep = {"i": "dot", "o": "dots", "u": "tick", "e": "cup", "zero": "dash"}
        wide = lambda n: max(x + ((len(l) - 2) / 100 if len(l) > 2 and all(p == l[0] for p in l) else PEN / 2) for l in cand[n][1] for x, _ in l) * 2
        ok = lambda k, n: wide(n) <= float(os.environ.get("MAX_W", .60)) and k not in ("ex", "caret", "ring") \
            and not (k == "dots" and float(n.split("/")[1]) > .155)       # wider pairs merge with the neighbour's into a row of four (oko)
        runs = {"same kinds": [idx(lambda k, n, v=v: ok(k, n) and k == keep[v]) for v in vals[1:]],
                "same kinds, i and o either way": [idx(lambda k, n, v=v: ok(k, n) and (k == keep[v] or v in "io" and k in ("dot", "dots"))) for v in vals[1:]],
                "present kinds, dealt out anew (e cup)": [idx(lambda k, n, v=v: ok(k, n) and (k == keep[v] if v in ("e", "zero") else k in ("dot", "dots", "tick"))) for v in vals[1:]],
                "any kinds, e round": [idx(lambda k, n, v=v: ok(k, n) and (k in ROUND) == (v == "e")) for v in vals[1:]]}
        res = {}
    else:
        now = {"r": "bar", "l": "rise", "y": "vee", "w": "ring"}
        taken = {"stroke", "bar", "dot", "cup", "arch", "tee-up", "ex", "plus", "caret", "ring", "gamma", "seven", "jay", "zig"}
        own = {"w": {"jay"}, "y": {"zig"}}
        if os.environ.get("MED_POOL") == "wide":       # with the vowel signs of 2026-12-28: u = two bars, the tick (tee-up) is free again
            taken = taken - {"tee-up"} | {"bars"}
            now = {"r": "tee", "l": "rise-wide", "y": "vee", "w": "ring"}
        pool = lambda v, extra=frozenset(): idx(lambda k, n: k not in taken - own.get(v, set()) - extra and not TAKEN.get(n, {v}) - {v})
        runs = {"pool rule": [pool(v) for v in vals[1:]], "pool rule, single strokes": [[i for i in pool(v) if strokes[i] == 1 or v == "w" and kinds[i] == "jay"] for v in vals[1:]],
                "pool rule but bar and ring allowed (as now)": [pool(v, {"bar", "ring"}) for v in vals[1:]]}
        res = {"r": ("rise", "ex"), "l": ("fall", "left"), "y": ("zig", "right"), "w": ("jay", "seven")}      # strokes shared with the onset (tie-breaker)
    freq = {"i": .2, "e": .23, "o": .15, "u": .11, "zero": .02} if kind == "vowels" else {"r": .47, "l": .22, "y": .18, "w": .13}
    lam, look, rw = float(os.environ.get("STROKE_P", .004)), float(os.environ.get("INK_P", .02)), float(os.environ.get("RES_P", .004))

    unlike = lambda v, k: 1 - OWN[names[k]][v] + 2 * AWK[names[k]] if names[k] in OWN else float(kinds[k] not in res.get(v, (kinds[k],)))

    def terms(a):
        a = [0] + list(a)
        mis = sum(W[i, j] * L[a[i], a[j]] for i, j in itertools.combinations(range(len(a)), 2))
        s = sum(freq[v] * strokes[k] for v, k in zip(vals[1:], a[1:]))
        ar = area[[k for v, k in zip(vals[1:], a[1:]) if v != "zero"]]
        r = sum(unlike(v, k) for v, k in zip(vals[1:], a[1:]))
        return mis, s, float(ar.std() / ar.mean()), r

    def show(tag, a):
        m, s, k, r = terms(a)
        prs = sorted(((W[i, j] * L[([0] + list(a))[i], ([0] + list(a))[j]], L[([0] + list(a))[i], ([0] + list(a))[j]], f"{vals[i]}/{vals[j]}")
                      for i, j in itertools.combinations(range(len(vals)), 2)), reverse=True)[:3]
        print(f"  {tag:3s} cost {m + lam * s + look * k + rw * r:.4f} = confusion {m:.4f}, strokes {s:.2f}, ink spread {k:.2f}, unlike onset / awkward {r:.1f} | "
              + " ".join(f"{v}={names[i]}" for v, i in zip(vals[1:], a)) + " | worst " + ", ".join(f"{p} {l:.2f}" for _, l, p in prs)
              + " | per measure " + " ".join(f"{sum(W[i, j] * l[([0] + list(a))[i], ([0] + list(a))[j]] for i, j in itertools.combinations(range(len(vals)), 2)):.4f}" for l in Ls))

    show("now", [names.index(now[v]) for v in vals[1:]])
    for lab, C in runs.items():
        print(lab, [len(c) for c in C])
        beam = [(0., ())]                             # exact: partial costs only grow, so depth first with a bound on the best TOP costs
        import heapq
        TOP, heap = 400, []

        def rec(d, a, c):
            if len(heap) == TOP and c >= -heap[0][0]:
                return
            if d == len(C):
                m, s, k, r = terms(a)
                t = m + lam * s + look * k + rw * r
                (heapq.heappush if len(heap) < TOP else heapq.heappushpop)(heap, (-t, a))
                return
            opts = []
            for k in C[d]:
                if any(kinds[k] == kinds[x] for x in a):
                    continue
                e = W[0, d + 1] * L[0, k] + sum(W[i + 1, d + 1] * L[x, k] for i, x in enumerate(a)) + lam * freq[vals[d + 1]] * strokes[k] \
                    + rw * unlike(vals[d + 1], k)
                opts.append((c + e, k))
            for e, k in sorted(opts):
                rec(d + 1, a + (k,), e)

        if kind == "medials":
            # exact and vectorised: only none/x, r/l, r/w and y/w compete, so for every (r, w) the best l and y follow independently
            assert W[2, 3] == W[2, 4] == W[1, 3] == 0
            one = [np.array([W[0, d + 1] * L[0, k] + lam * freq[vals[d + 1]] * strokes[k] + rw * unlike(vals[d + 1], k) for k in C[d]]) for d in range(4)]
            pair = lambda x, y: W[x + 1, y + 1] * L[np.ix_(C[x], C[y])]
            ql, qy = one[1][None] + pair(0, 1), one[2][:, None] + pair(2, 3)              # [r, l], [y, w]
            bl, by = np.argsort(ql, 1)[:, :12], np.argsort(qy, 0)[:12]
            base = one[0][:, None] + one[3][None] + pair(0, 3) + ql.min(1)[:, None] + qy.min(0)[None]
            for f in np.argsort(base, axis=None)[:3000]:
                ir, iw = np.unravel_index(f, base.shape)
                for il, iy in itertools.product(bl[ir], by[:, iw]):
                    a = (C[0][ir], C[1][il], C[2][iy], C[3][iw])
                    if len({kinds[k] for k in a}) < 4:
                        continue
                    t = base[ir, iw] - ql[ir].min() - qy[:, iw].min() + ql[ir, il] + qy[iy, iw]
                    if len(heap) < 4000:
                        heapq.heappush(heap, (-t, a))
                    elif t < -heap[0][0]:
                        heapq.heapreplace(heap, (-t, a))
            def full(a):
                m, s_, k_, r_ = terms(a)
                return m + lam * s_ + look * k_ + rw * r_
            heap = [(-full(a), a) for _, a in heap]
        else:
            rec(0, (), 0.)
        seen = set()
        for t, a in sorted(heap, reverse=True):       # the best of every combination of kinds
            kk = tuple(kinds[i] for i in a)
            if lab.startswith("same") or all(sum(p != q for p, q in zip(kk[:4], x[:4])) >= (2 if kind == "medials" else 1) for x in seen):
                seen.add(kk)
                show(str(len(seen)) if not lab.startswith("same") else "", a)
                if len(seen) >= int(os.environ.get("SHOW", 8)) or (lab.startswith("same") and t < sorted(heap, reverse=True)[5][0]):
                    break


if sys.argv[1] == "like":
    kind, how, out, dump = sys.argv[2:6]
    out = os.path.abspath(out)
    names, L = likeness(kind, how, os.path.abspath(dump))
    np.savez(out, names=np.array(names), L=L)
    print(f"wrote {out}: {len(names)} signs, mean likeness {L[~np.eye(len(names), dtype=bool)].mean():.3f}")
else:
    search(sys.argv[2], [os.path.abspath(f) for f in sys.argv[3].split(",")])
