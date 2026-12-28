"""Typographic refinement of the print script (user, 2026-12-28: "move on to refining the script typographically"): optical corrections on the
scored skeletons of a saccade_info.py SHEET_DUMP; no letter changes its strokes. Four steps, each can be left out (STEPS=weight,shoot,marks,space):
  weight  horizontals a little thinner than uprights, diagonals between; strokes narrow where they meet at a sharp angle or cross
  shoot   round and pointed parts reach a little past the lines that flat parts stand on
  marks   a vowel sign moves part of the way from the middle of the box to the middle of the letter's top (it never tells vowels apart)
  space   the white between two blocks is evened out by area; the text keeps its length, so the density stays what was scored
Points become (x, y, pen), pen = share of the full stroke width; script_sheet.py draws them. Usage: typography.py dump.json out.json"""
import ast
import json
import math
import os
import sys

import numpy as np

PEN = .115                                         # letter heights, as in script_sheet.py
H_PEN, D_PEN = .9, .96                             # horizontals, diagonals
JOIN_PEN, JOIN_REACH, JOIN_ANGLE = .74, .3, 50     # width in a sharp joint, how far it reaches, degrees
CROSS_PEN = .88
SHOOT = .028                                       # letter heights past the line
MARK_PULL, MARK_MAX = .5, .07
EVEN, DEPTH, CLEAR, CLEAR_MARK = (float(v) for v in os.environ.get("SPACE", ".75,.3,.1,.15").split(","))  # share of the evening-out; how deep white counts; least white between letters / between vowel signs
STEPS = set(os.environ.get("STEPS", "weight,shoot,marks,space").split(","))


def is_dot(l):
    return len(l) > 2 and all(math.dist(p, l[0]) < 1e-6 for p in l)


def joined(ls):
    """Half strokes in one line become one stroke."""
    ls = [[tuple(p) for p in l] for l in ls]
    again = True
    while again:
        again = False
        for i, a in enumerate(ls):
            for j, b in enumerate(ls):
                if i < j and len(a) == len(b) == 2:
                    for p, q in ((a, b), (a, b[::-1]), (a[::-1], b), (a[::-1], b[::-1])):
                        u, v = np.subtract(p[1], p[0]), np.subtract(q[1], q[0])
                        if math.dist(p[1], q[0]) < 1e-6 and abs(u[0] * v[1] - u[1] * v[0]) < 1e-6 and u @ v > 0:
                            ls[i], again = [p[0], q[1]], True
                            del ls[j]
                            break
                if again:
                    break
            if again:
                break
    return ls


def on_line(p, a, b):
    L = math.dist(a, b)
    return L > 1e-9 and abs(math.dist(p, a) + math.dist(p, b) - L) < 1e-4


def crossing(a, b):
    (x1, y1), (x2, y2), (x3, y3), (x4, y4) = *a, *b
    det = (x2 - x1) * (y4 - y3) - (y2 - y1) * (x4 - x3)
    if abs(det) < 1e-9:
        return None
    s, t = ((x3 - x1) * (y4 - y3) - (y3 - y1) * (x4 - x3)) / det, ((x3 - x1) * (y2 - y1) - (y3 - y1) * (x2 - x1)) / det
    return (x1 + s * (x2 - x1), y1 + s * (y2 - y1)) if -1e-6 <= s <= 1 + 1e-6 and -1e-6 <= t <= 1 + 1e-6 else None


def weighted(ls):
    """Strokes with a pen per point."""
    ls, out = joined(ls), []
    full = "weight" in STEPS
    straight = [l for l in ls if len(l) == 2]
    for l in ls:
        if is_dot(l) or not full:
            out.append([(x, y, 1.) for x, y in l])
            continue
        if len(l) > 2:                             # curves: the pen follows the direction
            seg = [np.subtract(b, a) for a, b in zip(l, l[1:])]
            d = [seg[max(0, k - 1)] + seg[min(len(seg) - 1, k)] for k in range(len(l))]
            if math.dist(l[0], l[-1]) < 1e-4:
                d[0] = d[-1] = seg[0] + seg[-1]
            out.append([(x, y, H_PEN + (1 - H_PEN) * abs(v[1]) / max(1e-9, math.hypot(*v))) for (x, y), v in zip(l, d)])
            continue
        a, b = l
        u = np.subtract(b, a)
        L = math.hypot(*u)
        base = H_PEN if abs(u[1]) < .02 * L else 1. if abs(u[0]) < .02 * L else D_PEN
        n = max(2, int(L / .04))
        pts = [(a[0] + u[0] * k / n, a[1] + u[1] * k / n) for k in range(n + 1)]
        w = np.full(n + 1, base)
        for m in straight:
            if m is l or (c := crossing(l, m)) is None:
                continue
            v = np.subtract(m[1], m[0])
            ends = [min(math.dist(c, q[0]), math.dist(c, q[1])) < 1e-3 for q in (l, m)]
            if all(ends):                          # corner: the angle between the two strokes as they leave it
                p, q = (np.subtract(max(z, key=lambda e: math.dist(e, c)), c) for z in (l, m))
                ang = math.degrees(math.acos(np.clip(p @ q / (math.hypot(*p) * math.hypot(*q)), -1, 1)))
                low = JOIN_PEN + (1 - JOIN_PEN) * min(1., max(0., (ang - 25) / (JOIN_ANGLE - 25))) if ang < JOIN_ANGLE else 1.
            else:
                ang = math.degrees(math.acos(min(1., abs(u @ v) / (L * math.hypot(*v)))))
                low = CROSS_PEN if ang < 75 and (ends[0] or not ends[1] and base == D_PEN) else 1.      # the stem or bar it meets keeps its width
            r = np.array([math.dist(c, q) for q in pts])
            w = np.minimum(w, base * (low + (1 - low) * np.minimum(1., r / JOIN_REACH)))
        out.append([(x, y, float(k)) for (x, y), k in zip(pts, w)])
    return out


def shoot(ls, top, foot):
    """Pointed and round parts at the lines y = top / foot go past them; strokes along the line, corners with one and stems stay."""
    flat = lambda y0, x: any(not is_dot(l) and any(abs(p[1] - y0) < 1e-3 and abs(q[1] - y0) < 1e-3 and min(p[0], q[0]) - 1e-3 <= x <= max(p[0], q[0]) + 1e-3 for p, q in zip(l, l[1:]))
                              for l in ls if len(l) < 60 and not curved(l))
    out = []
    for l in ls:
        if is_dot(l) or "shoot" not in STEPS:
            out.append(l)
            continue
        y = [p[1] for p in l]
        lo, hi = min(y), max(y)
        up = SHOOT if abs(lo - top) < 1e-3 else 0.
        dn = SHOOT if abs(hi - foot) < 1e-3 else 0.
        if curved(l):
            k = lambda v: v - up * (1 - (v - lo) / (hi - lo)) + dn * (v - lo) / (hi - lo) if hi > lo else v
        else:
            pt = lambda y0: next(p for p in l if abs(p[1] - y0) < 1e-3)
            # only where strokes meet in a point (an apex); a free end keeps its place
            apex = lambda y0: sum(any(math.dist(p[:2], pt(y0)[:2]) < 1e-3 for p in (m[0], m[-1])) for m in ls if not is_dot(m)) > 1 and not flat(y0, pt(y0)[0]) \
                and not any(abs(m[0][0] - m[-1][0]) < 1e-3 and any(math.dist(p[:2], pt(y0)[:2]) < 1e-3 for p in (m[0], m[-1])) for m in ls)
            up, dn = up if up and apex(top) else 0., dn if dn and apex(foot) else 0.
            k = lambda v: v - up * (1 - (v - lo) / (hi - lo)) + dn * (v - lo) / (hi - lo) if hi > lo else v
        out.append([(p[0], k(p[1]), p[2]) for p in l])
    return out


def curved(l):
    return len(l) > 4 and not on_line(l[len(l) // 2][:2], l[0][:2], l[-1][:2])


def points(ls):
    o = []
    for l in ls:
        if is_dot(l):
            o += [(l[0][0], l[0][1], (len(l) - 2) / 100)]
            continue
        for a, b in zip(l, l[1:]):
            n = max(1, int(math.dist(a[:2], b[:2]) / .03))
            o += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n, PEN / 2 * (a[2] + (b[2] - a[2]) * k / n)) for k in range(n + 1)]
    return np.array(o)


ROWS = np.linspace(0, 1, 41)


def edges(P):
    """Ink edge left and right at 41 heights of the letter zone (no ink: +-inf)."""
    L, R = np.full(41, np.inf), np.full(41, -np.inf)
    for k, y in enumerate(ROWS):
        dy = np.abs(P[:, 1] - y)
        m = dy < P[:, 2]
        if m.any():
            dx = np.sqrt(P[m, 2] ** 2 - dy[m] ** 2)
            L[k], R[k] = (P[m, 0] - dx).min(), (P[m, 0] + dx).max()
    return L, R


class Shape:
    def __init__(self, glyph, n_on):
        own = glyph["lines"]
        on = weighted(own[:n_on]) if n_on else []
        rest = own[n_on:]
        above = [l for l in rest if n_on and max(p[1] for p in l) < 0 and min(p[0] for p in l) < glyph["on_adv"] - .02]
        side = [l for l in rest if l not in above]
        self.on = shoot(on, 0., 1.)
        s = []
        if side:                                   # a medial, a coda, or one above the other: each stands on its own lines
            w = weighted(side)
            tops = sorted({round(min(p[1] for p in l), 3) for l in w})
            s = shoot(w, tops[0], round(max(p[1] for l in w for p in l), 3)) if len(tops) else w
        m = weighted(above) if above else []
        self.shift = 0.
        if m and "marks" in STEPS:
            P = points(self.on)
            P = P[P[:, 1] < .3]
            c = (P[:, 0].min() + P[:, 0].max()) / 2 * .5 + P[:, 0].mean() * .5
            self.shift = float(np.clip(MARK_PULL * (c - glyph["on_adv"] / 2), -MARK_MAX, MARK_MAX))
            m = [[(x + self.shift, y, k) for x, y, k in l] for l in m]
        self.lines, self.adv = self.on + m + s, glyph["adv"]
        self.P = points(self.lines)
        L, R = edges(self.P)
        self.left = np.minimum(L, L.min() + DEPTH).mean()              # mean white before the ink, from the box edge x = 0
        self.right = (self.adv - np.maximum(R, R.max() - DEPTH)).mean()


def white(a, b, gap):
    """Least ink to ink distance of b standing gap after a: (letters, vowel signs)."""
    P, Q = a.P[a.P[:, 0] > a.adv - .5], b.P[b.P[:, 0] < .5]
    if not len(P) or not len(Q):
        return 9., 9.
    D = np.hypot(P[:, None, 0] - a.adv - gap - Q[None, :, 0], P[:, None, 1] - Q[None, :, 1]) - P[:, None, 2] - Q[None, :, 2]
    up = (P[:, None, 1] < -.12) & (Q[None, :, 1] < -.12)
    return float(np.where(up, 9., D).min()), float(np.where(up, D, 9.).min())


def refine(d):
    d_gap[0] = d["gap"]
    on = {o["onset"]: o for o in d["onsets"]}
    base = {(g["onset"], tuple(g["marks"])): g for g in d["glyphs"]}
    shapes = {}

    def shape(o, marks):
        k = (o, tuple(marks))
        if k not in shapes:
            g = base.get(k) or dict(on[o], marks=[])
            shapes[k] = Shape(dict(g, on_adv=on[o]["adv"] if o else 0.), len(on[o]["lines"]) if o else 0)
        return shapes[k]

    toks = [t[f] for b in d["blocks"] for t in b["tokens"] for f in ("glyphs", "reading") if t.get(f)]
    keys = lambda g: (None, (ast.literal_eval(g["key"]),)) if g["kind"] == "coda" else ast.literal_eval(g["key"])
    words = [[shape(*keys(g)) for g in t] for t in toks]
    pairs = [(a, b, g["adv"] - a.adv + d["gap"]) for t, w in zip(toks, words) for g, a, b in zip(t, w, w[1:])]
    old = np.array([p[2] for p in pairs])
    kern = {}
    if "space" in STEPS:
        area = np.array([a.right + b.left for a, b, _ in pairs])
        lo, hi = 0., 2.
        for _ in range(30):                        # the target area at which the text keeps its length
            T, kern = (lo + hi) / 2, {}
            for (a, b, g0), s in zip(pairs, area):
                if (id(a), id(b)) not in kern:
                    kern[id(a), id(b)] = (1 - EVEN) * g0 + EVEN * (T - s)
            mean = np.mean([max(kern[id(a), id(b)], least(a, b, g0)) for a, b, g0 in pairs])
            lo, hi = (T, hi) if mean < old.mean() else (lo, T)
    new = []
    for t, w in zip(toks, words):
        for k, (g, a) in enumerate(zip(t, w)):
            g["lines"] = a.lines
            if k + 1 < len(w):
                b, g0 = w[k + 1], g["adv"] - a.adv + d["gap"]
                gap = max(kern[id(a), id(b)], least(a, b, g0)) if kern else g0
                g["adv"] = a.adv + gap - d["gap"]
                new.append(gap)
    for g in d["glyphs"]:
        g["lines"] = shape(g["onset"], g["marks"]).lines
    for o in d["onsets"]:
        o["lines"] = shape(o["onset"], ()).lines
    if pairs:
        v = lambda gs: [a.right + b.left + x for (a, b, _), x in zip(pairs, gs)]
        w0, w1 = [white(a, b, x) for (a, b, _), x in zip(pairs, old)], [white(a, b, x) for (a, b, _), x in zip(pairs, new)]
        print(f"{len(pairs)} neighbours: mean gap {old.mean():.3f} -> {np.mean(new):.3f}; white area per pair {np.mean(v(old)):.3f} +- {np.std(v(old)):.3f} -> "
              f"{np.mean(v(new)):.3f} +- {np.std(v(new)):.3f}; least white between letters {min(x for x, _ in w0):.3f} -> {min(x for x, _ in w1):.3f}, "
              f"between vowel signs {min(x for _, x in w0):.3f} -> {min(x for _, x in w1):.3f} letter heights")
    print("vowel sign shifts:", ", ".join(f"{o} {shape(o, m).shift:+.3f}" for o in on for m in [next((tuple(g["marks"]) for g in d["glyphs"] if g["onset"] == o and len(g["marks"]) == 1 and g["marks"][0] in "ieou"), None)]
                                          if m and abs(shape(o, m).shift) > .01))
    return d


def least(a, b, g0):
    """Two parallel stems keep the extra space they were scored with (STEM_KERN); points and slants may come closer."""
    return max(floor(a, b), g0 if g0 > d_gap[0] + .01 else -9.)


d_gap = [0.]
_FLOOR = {}


def floor(a, b):
    """Smallest gap that keeps CLEAR between the letters and CLEAR_MARK between the vowel signs."""
    k = (id(a), id(b))
    if k not in _FLOOR:
        lo, hi = -.4, .6
        for _ in range(9):
            m = (lo + hi) / 2
            l, s = white(a, b, m)
            lo, hi = (lo, m) if l >= CLEAR and s >= CLEAR_MARK else (m, hi)
        _FLOOR[k] = hi
    return _FLOOR[k]


if __name__ == "__main__":
    src, dst = (os.path.abspath(p) for p in sys.argv[1:3])
    json.dump(refine(json.load(open(src))), open(dst, "w"))
