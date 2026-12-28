"""Typographic refinement of the print script (user, 2026-12-28: "move on to refining the script typographically"): optical corrections on the
scored skeletons of a saccade_info.py SHEET_DUMP; no letter changes its strokes. Four steps, each can be left out (STEPS=weight,shoot,marks,space):
  weight  horizontals a little thinner than uprights, diagonals between; strokes narrow where they meet at a sharp angle or cross
  shoot   round and pointed parts reach a little past the lines that flat parts stand on
  marks   a vowel sign moves part of the way from the middle of the box to the middle of the letter's top (it never tells vowels apart)
  space   the white between two blocks is evened out by area; the text keeps its length, so the density stays what was scored
Points become (x, y, pen), pen = share of the full stroke width; script_sheet.py draws them. ENDS=round | flat (the standard: ends cut level
with the line, corners sharp) | soft (flat, every corner a little rounded) |
serif (Latin: thick and thin strokes, feet on free ends) | song (Hanzi Song / Mincho: thin bars with a triangle at the right, heavy uprights
with a slanted start, tapering slants); vowel signs and punctuation stay plain (user, 2026-12-06: serifs never imitate marks). Usage: typography.py dump.json out.json"""
import ast
import copy
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

PEN = .115                                         # letter heights, as in script_sheet.py
H_PEN, D_PEN = .9, .96                             # horizontals, diagonals
JOIN_PEN, JOIN_REACH, JOIN_ANGLE = .74, .3, 50     # width in a sharp joint, how far it reaches, degrees
CROSS_PEN = .88
SHOOT = .028                                       # letter heights past the line
MARK_PULL, MARK_MAX = .5, .07
EVEN, DEPTH, CLEAR, CLEAR_MARK = (float(v) for v in os.environ.get("SPACE", ".75,.3,.1,.15").split(","))  # share of the evening-out; how deep white counts; least white between letters / between vowel signs
# pen of an upright, a bar, a falling slant (\\) and a rising one (/), each at its upper and lower end; free ends are cut at the edge of a stem / bar
PLAIN = {"v": 1., "h": H_PEN, "fall": (D_PEN, D_PEN), "rise": (D_PEN, D_PEN), "deco": None}
STYLE = {"serif": {"v": 1.12, "h": .62, "fall": (1.06, 1.06), "rise": (.7, .7), "deco": "serif"},
         "song": {"v": 1.15, "h": .55, "fall": (.55, 1.2), "rise": (1.05, .45), "deco": "song"}}
SOFT = .022                                        # soft: blur before the ink is cut at half grey, letter heights
ENDS = os.environ.get("ENDS", "flat")             # flat = the standard, song = the book style (user, 2026-12-28)
# weights by size, as shares of the pen (larger type a thinner pen, small type a sturdier one; Song needs more than flat for the same colour);
# headings and emphasis stand in the other style
STYLE_W = {"flat": (.96, 1.06, 1.3), "song": (.88, .95, 1.1)}      # by body style: title, heading, emphasis
_W = STYLE_W.get(ENDS, (.88, .95, 1.2))
KIND_W = {"title": float(os.environ.get("TITLE_W", _W[0])), "heading": float(os.environ.get("HEAD_W", _W[1]))}
SMALL_W = float(os.environ.get("SMALL_W", 1.1))
OTHER = os.environ.get("HEAD", {"flat": "song", "song": "flat"}.get(ENDS, ENDS))
EMPH = set(os.environ.get("EMPH", "").split(",")) - {""}       # words to emphasise in a sample (no slanted italic: the letters differ by their slants)
WEIGHT = [1.]
STEPS = set(os.environ.get("STEPS", "weight,shoot,marks,space").split(","))


def pens(sign=False):
    """The pen table in force: finish and weight."""
    S = PLAIN if sign else STYLE.get(ENDS, PLAIN)
    k = WEIGHT[0]
    return {q: v if q == "deco" else tuple(k * w for w in v) if isinstance(v, tuple) else k * v for q, v in S.items()}


def is_dot(l):
    return len(l) > 2 and all(math.dist(p, l[0]) < 1e-6 for p in l)


def joined(ls):
    """Half strokes in one line become one stroke; a bent line of a few points (medial y) becomes its strokes."""
    ls = [[tuple(p) for p in s] for l in ls for s in ([l] if len(l) == 2 or len(l) > 4 or is_dot(l) else [list(q) for q in zip(l, l[1:])])]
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


def weighted(ls, S=PLAIN):
    """Strokes with a pen per point (S = PLAIN or a STYLE)."""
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
            out.append([(x, y, S["h"] + (S["v"] - S["h"]) * abs(v[1]) / max(1e-9, math.hypot(*v))) for (x, y), v in zip(l, d)])
            continue
        a, b = l
        u = np.subtract(b, a)
        L = math.hypot(*u)
        kind = "h" if abs(u[1]) < .02 * L else "v" if abs(u[0]) < .02 * L else "fall" if u[0] * u[1] > 0 else "rise"
        n = max(2, int(L / .04))
        pts = [(a[0] + u[0] * k / n, a[1] + u[1] * k / n) for k in range(n + 1)]
        w = np.full(n + 1, S[kind]) if kind in "hv" else np.interp([p[1] for p in pts], sorted((a[1], b[1])), S[kind])
        base = w.copy()
        for m in straight:
            if m is l or (c := crossing(l, m)) is None:
                continue
            v = np.subtract(m[1], m[0])
            ends = [min(math.dist(c, q[0]), math.dist(c, q[1])) < 1e-3 for q in (l, m)]
            if all(ends):                          # corner: the angle between the two strokes as they leave it
                p, q = (np.subtract(max(z, key=lambda e: math.dist(e, c)), c) for z in (l, m))
                ang = math.degrees(math.acos(np.clip(p @ q / (math.hypot(*p) * math.hypot(*q)), -1, 1)))
                low = JOIN_PEN + (1 - JOIN_PEN) * min(1., max(0., (ang - 25) / (JOIN_ANGLE - 25))) if ang < JOIN_ANGLE and kind != "v" else 1.      # an upright keeps its straight edges
                low = 1 - (1 - low) * min(1., L / .8)         # short strokes of the small signs: less, or the tip gets a nub
            else:
                ang = math.degrees(math.acos(min(1., abs(u @ v) / (L * math.hypot(*v)))))
                low = CROSS_PEN if ang < 75 and (ends[0] or not ends[1] and kind in ("fall", "rise")) else 1.      # the stem or bar it meets keeps its width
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


def clip(poly, axis, side, at):
    """Convex polygon cut at x or y = at; side +1 keeps the smaller values."""
    o = []
    for p, q in zip(poly, poly[1:] + poly[:1]):
        a, b = side * (at - p[axis]), side * (at - q[axis])
        if a >= 0:
            o.append(p)
        if a * b < 0:
            t = a / (a - b)
            o.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return o


def clip_line(poly, p, n):
    """Convex polygon cut at the line through p; keeps the side the normal n points away from."""
    side = lambda q: -((q[0] - p[0]) * n[0] + (q[1] - p[1]) * n[1])
    o = []
    for a, b in zip(poly, poly[1:] + poly[:1]):
        s, t = side(a), side(b)
        if s >= 0:
            o.append(a)
        if s * t < 0:
            k = s / (s - t)
            o.append((a[0] + k * (b[0] - a[0]), a[1] + k * (b[1] - a[1])))
    return o


def flat_ends(ls, S=PLAIN, size=1.):
    """The strokes as filled convex pieces (points with pen -1): free ends cut upright or level, corners mitred and cut at the line."""
    dots, ls = [l for l in ls if is_dot(l)], [l for l in ls if not is_dot(l)]
    ys = [p[1] for l in ls for p in l] or [0.]
    CUT_X, CUT_Y = PEN / 2 * S["v"], PEN / 2 * S["h"]
    pieces = []
    ends = [(l, k) for l in ls if math.dist(l[0][:2], l[-1][:2]) > 1e-4 for k in (0, -1)]
    V = lambda l, k: l[k][:2]
    away = lambda z, e: np.subtract(z[1][:2] if e == 0 else z[-2][:2], z[e][:2]) / math.dist(z[1][:2] if e == 0 else z[-2][:2], z[e][:2])

    def outside(v):
        """Cuts at a corner: the sides to which no stroke leaves."""
        leave = [away(z, e) for z, e in ends if math.dist(V(z, e), v) < 1e-3]
        return [(axis, s, v[axis] + s * cut) for axis, cut in ((0, CUT_X), (1, CUT_Y)) for s in (1, -1) if all(s * w[axis] < .02 for w in leave)]
    for l in ls:
        cuts, edges_, P = [], [], [tuple(p) for p in l]
        closed, bent = math.dist(l[0][:2], l[-1][:2]) < 1e-4, curved(l)
        for k in (0, -1):
            v = V(l, k)
            q = l[1] if k == 0 else l[-2]
            u = np.subtract(v, q[:2]) / math.dist(v, q[:2])
            inside = any(m is not l and any(on_line(v, a[:2], b[:2]) for a, b in zip(m, m[1:])) for m in ls)
            if closed or bent or inside:           # rings, the cup's ends (cut across) and strokes that end in another one
                if not closed and not bent and sum(math.dist(V(z, e), v) < 1e-3 for z, e in ends) > 1:
                    cuts += outside(v)
                    a = away(l, k)
                    for m, j in ends:              # not past the outer edge of the stroke it meets (an upright under a thin slant)
                        if m is not l and math.dist(V(m, j), v) < 1e-3:
                            b = away(m, j)
                            nb = np.array([-b[1], b[0]])
                            if abs(nb @ a) > .1:
                                nb = nb * -np.sign(nb @ a)
                                edges_.append((v + nb * m[j][2] * PEN / 2, nb))
                continue
            e = tuple(v + u * 3 * PEN) + (l[k][2],)
            P = [e] + P if k == 0 else P + [e]
            if S["deco"]:
                pieces += decorate(S["deco"], v, u, l[k][2] * PEN / 2, CUT_X, CUT_Y, min(ys), max(ys), size)
            if abs(u[1]) >= .95 * abs(u[0]):
                cuts.append((1, 1 if u[1] > 0 else -1, v[1] + math.copysign(CUT_Y, u[1])))
            else:
                cuts.append((0, 1 if u[0] > 0 else -1, v[0] + math.copysign(CUT_X, u[0])))
                if abs(u[1]) > .05 and min(abs(v[1] - min(ys)), abs(v[1] - max(ys))) < .03:
                    cuts.append((1, 1 if u[1] > 0 else -1, v[1] + math.copysign(CUT_Y, u[1])))
        for a, b in zip(P, P[1:]):
            L = math.dist(a[:2], b[:2])
            if L < 1e-9:
                continue
            n, r, s = ((a[1] - b[1]) / L, (b[0] - a[0]) / L), a[2] * PEN / 2, b[2] * PEN / 2
            q = [(a[0] + n[0] * r, a[1] + n[1] * r), (b[0] + n[0] * s, b[1] + n[1] * s), (b[0] - n[0] * s, b[1] - n[1] * s), (a[0] - n[0] * r, a[1] - n[1] * r)]
            for c in cuts:
                q = clip(q, *c) if q else q
            for c in edges_:
                q = clip_line(q, *c) if q else q
            pieces.append(q)
        if bent:
            for x, y, w in (P if closed else P[1:-1]):
                pieces.append([(x + w * PEN / 2 * math.cos(t), y + w * PEN / 2 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 16, endpoint=False)])
    for i, (l, k) in enumerate(ends):              # mitres
        for m, j in ends[:i]:
            v = V(l, k)
            if m is l or math.dist(v, V(m, j)) > 1e-3:
                continue
            a, b, ra, rb = away(l, k), away(m, j), l[k][2] * PEN / 2, m[j][2] * PEN / 2
            det = a[0] * b[1] - a[1] * b[0]
            if abs(det) < .1:
                continue
            na, nb = np.array([-a[1], a[0]]), np.array([-b[1], b[0]])
            na, nb = na * -np.sign(na @ b), nb * -np.sign(nb @ a)
            pa, pb = v + na * ra, v + nb * rb
            t = ((pb - pa)[0] * b[1] - (pb - pa)[1] * b[0]) / det
            q = [tuple(v + (a + b) * .012), tuple(pa), tuple(pa + t * a), tuple(pb)]
            leave = [away(z, e) for z, e in ends if math.dist(V(z, e), v) < 1e-3]
            for c in outside(v):
                q = clip(q, *c) if q else q
            pieces.append(q)
            if S["deco"] == "song" and max(-w[0] for w in leave) > .95 and max(w[1] for w in leave) > .3 and v[1] < min(ys) + .1:      # shoulder: a bar turning down (f, v)
                pieces.append([(v[0] - .13 * size, v[1] - CUT_Y), (v[0] + .01, v[1] - CUT_Y - .075 * size), (v[0] + CUT_X, v[1] - CUT_Y), (v[0] + CUT_X, v[1] + .04 * size)])
    return dots + [[(float(x), float(y), -1.) for x, y in q] for q in pieces if len(q) > 2]


def decorate(deco, v, u, r, cx, cy, top, foot, size):
    """Pieces added to a free end at v; u = direction out of the stroke, r = half its width there."""
    x, y, s = v[0], v[1], size
    if deco == "serif":
        if abs(u[1]) >= .95 * abs(u[0]):           # a foot: thin slab along the line and a bracket into the stroke
            o, e = math.copysign(1, u[1]), .062 * s
            x += u[0] / abs(u[1]) * cy             # where the stroke crosses the cut
            g = r / abs(u[1])
            ye, yi, yb = y + o * cy, y + o * (cy - .042), y + o * (cy - .042 - .055 * s)
            back = lambda t: -u[0] / abs(u[1]) * t
            return [[(x - g - e, ye), (x + g + e, ye), (x + g + e, yi), (x - g - e, yi)],
                    [(x - g - e, yi), (x + g + e, yi), (x + g + back(.1 * s), yb), (x - g + back(.1 * s), yb)]]
        o = math.copysign(1, u[0])                 # a beak on a bar's end, away from the line it stands on
        xe, h = x + o * cx, .062 * s
        up, dn = (0. if abs(y - top) < .03 else h), (0. if abs(y - foot) < .03 else h)
        if abs(u[1]) > .05:
            return []
        return [[(xe, y - cy - up), (xe, y + cy + dn), (xe - o * .035, y + cy + dn), (xe - o * .1 * s, y + cy), (xe - o * .1 * s, y - cy), (xe - o * .035, y - cy - up)]]
    if abs(u[1]) < .05 and u[0] > 0:               # song: the triangle at the right end of a bar
        return [[(x + cx - .17 * s, y - cy), (x + cx - .045 * s, y - cy - .085 * s), (x + cx, y + cy)]]
    if abs(u[0]) < .05 and u[1] < 0:               # slanted start of an upright, a small lip to the left
        return [[(x - r - .045 * s, y - cy - .012 * s), (x + r, y - cy + .03 * s), (x + r, y + .1 * s), (x - r, y + .1 * s)]]
    return []


def finished(ls, sign=False, size=1., bare=False):
    """The strokes in the chosen finish; sign = vowel signs and punctuation, which stay plain; bare = no feet (medials: l with feet looks like z)."""
    if ENDS == "round":
        return ls
    return flat_ends([[(*p[:2], p[2] if len(p) > 2 else 1.) for p in l] for l in ls], pens(sign=True) if sign else dict(pens(), **({"deco": None} if bare else {})), size)


def paint(img, lines, X, Y, h, soft=False):
    """Draw on a grey picture: letter height h, (X, Y) = left end of the letter's top line, all in pixels."""
    if not lines:
        return
    k = max(1, math.ceil(150 / h)) if soft else 1 if h > 60 else 2
    x0, x1 = min(p[0] for l in lines for p in l) - .25, max(p[0] for l in lines for p in l) + .25
    y0, y1 = min(p[1] for l in lines for p in l) - .25, max(p[1] for l in lines for p in l) + .25
    L, T_ = math.floor(X + x0 * h), math.floor(Y + y0 * h)
    w, t = math.ceil(X + x1 * h) - L, math.ceil(Y + y1 * h) - T_
    tile = Image.new("L", (w * k, t * k), 0)
    dr, q = ImageDraw.Draw(tile), lambda p: ((X + p[0] * h - L) * k, (Y + p[1] * h - T_) * k)
    disc = lambda c, r: dr.ellipse((c[0] - r, c[1] - r, c[0] + r, c[1] + r), fill=255)
    for l in lines:
        if is_dot([p[:2] for p in l]):
            disc(q(l[0]), (len(l) - 2) / 100 * h * k)
        elif len(l[0]) > 2 and l[0][2] < 0:
            dr.polygon([q(p) for p in l], fill=255)
        else:
            for a, b in zip(l, l[1:]):
                n = max(1, int(math.dist(a[:2], b[:2]) * h * k / 2))
                for i in range(n + 1):
                    f = i / n
                    pen = [p[2] if len(p) > 2 else 1. for p in (a, b)]
                    disc(q((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)), PEN / 2 * (pen[0] + (pen[1] - pen[0]) * f) * h * k)
    if soft:
        tile = tile.filter(ImageFilter.GaussianBlur(SOFT * h * k)).point(lambda v: 255 if v > 127 else 0)
    if k > 1:
        tile = tile.resize((w, t), Image.BOX)
    img.paste(0, (L, T_), tile)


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
        S = pens()
        on = weighted(own[:n_on], S) if n_on else []
        rest = own[n_on:]
        above = [l for l in rest if n_on and max(p[1] for p in l) < 0 and min(p[0] for p in l) < glyph["on_adv"] - .02]
        side = [l for l in rest if l not in above]
        self.on = shoot(on, 0., 1.)
        s = []
        if side:                                   # a medial, a coda, or one above the other: each stands on its own lines
            w = weighted(side, S)
            tops = sorted({round(min(p[1] for p in l), 3) for l in w})
            s = shoot(w, tops[0], round(max(p[1] for l in w for p in l), 3)) if len(tops) else w
        m = weighted(above, pens(sign=True)) if above else []
        self.shift = 0.
        if m and "marks" in STEPS:
            P = points(self.on)
            P = P[P[:, 1] < .3]
            c = (P[:, 0].min() + P[:, 0].max()) / 2 * .5 + P[:, 0].mean() * .5
            self.shift = float(np.clip(MARK_PULL * (c - glyph["on_adv"] / 2), -MARK_MAX, MARK_MAX))
            m = [[(x + self.shift, y, k) for x, y, k in l] for l in m]
        self.lines, self.adv = self.on + m + s, glyph["adv"]
        self.P = points(self.lines)
        self.out = finished(self.on) + finished(m, sign=True) + finished([l for l in s if min(p[1] for p in l) < .3], bare=True) + finished([l for l in s if min(p[1] for p in l) >= .3], size=.72)
        if S["deco"]:                              # the feet count in the spacing
            self.P = np.vstack([self.P] + [[(x, y, .001)] for l in self.out if len(l[0]) > 2 and l[0][2] < 0 for x, y, _ in l])
        L, R = edges(self.P)
        self.near = np.unique(self.P.round(2), axis=0)                 # for the clearances: points .01 letter heights apart are enough
        self.left = np.minimum(L, L.min() + DEPTH).mean()              # mean white before the ink, from the box edge x = 0
        self.right = (self.adv - np.maximum(R, R.max() - DEPTH)).mean()


def white(a, b, gap):
    """Least ink to ink distance of b standing gap after a: (letters, vowel signs)."""
    P, Q = a.near[a.near[:, 0] > a.adv - .5], b.near[b.near[:, 0] < .5]
    if not len(P) or not len(Q):
        return 9., 9.
    D = np.hypot(P[:, None, 0] - a.adv - gap - Q[None, :, 0], P[:, None, 1] - Q[None, :, 1]) - P[:, None, 2] - Q[None, :, 2]
    up = (P[:, None, 1] < -.12) & (Q[None, :, 1] < -.12)
    return float(np.where(up, 9., D).min()), float(np.where(up, D, 9.).min())


def refine(d, quiet=False):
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
            mean = 0. if not pairs else np.mean([max(kern[id(a), id(b)], least(a, b, g0)) for a, b, g0 in pairs])
            lo, hi = (T, hi) if pairs and mean < old.mean() else (lo, T)
    new = []
    for t, w in zip(toks, words):
        for k, (g, a) in enumerate(zip(t, w)):
            g["lines"] = a.out
            if k + 1 < len(w):
                b, g0 = w[k + 1], g["adv"] - a.adv + d["gap"]
                gap = max(kern[id(a), id(b)], least(a, b, g0)) if kern else g0
                g["adv"] = a.adv + gap - d["gap"]
                new.append(gap)
    if quiet:                                      # headings, emphasis, small copy: only their words
        return d
    for g in d["glyphs"]:
        g["lines"] = shape(g["onset"], g["marks"]).out
    for o in d["onsets"]:
        o["lines"] = shape(o["onset"], ()).out
    d["ends"] = ENDS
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


def typeset(d):
    """The whole dump: body, each kind of heading and emphasised words in their finish and weight, and a sturdier copy of the body for small sizes."""
    own = ENDS

    def part(ends, weight, pick, quiet=True):
        """Copy of the dump refined in one finish and weight; only the words picked."""
        global ENDS
        ENDS, WEIGHT[0] = ends, weight
        _FLOOR.clear()
        c = dict(d, blocks=copy.deepcopy(d["blocks"])) if quiet else copy.deepcopy(d)      # the quiet passes only read the glyph table
        for b in c["blocks"]:
            for t in b["tokens"]:
                if not pick(b, t):
                    t["glyphs"], t["reading"] = [], []
        refine(c, quiet)
        ENDS, WEIGHT[0] = own, 1.
        return c

    head = lambda b: b["kind"] in KIND_W
    out = part(own, 1., lambda b, t: not head(b) and t["word"] not in EMPH, quiet=False)
    small = part(own, SMALL_W, lambda b, t: True)
    more = [part(OTHER, w, lambda b, t, k=k: b["kind"] == k) for k, w in KIND_W.items()]
    if EMPH:
        more.append(part(OTHER, float(os.environ.get("EMPH_W", _W[2])), lambda b, t: not head(b) and t["word"] in EMPH))
    for i, b in enumerate(out["blocks"]):
        for j, t in enumerate(b["tokens"]):
            for m in more:
                if m["blocks"][i]["tokens"][j]["glyphs"]:
                    t["glyphs"] = m["blocks"][i]["tokens"][j]["glyphs"]
            t["reading"] = small["blocks"][i]["tokens"][j].get("reading", [])      # drawn small under a Latin name
    out["small_blocks"] = small["blocks"]
    return out


if __name__ == "__main__":
    src, dst = (os.path.abspath(p) for p in sys.argv[1:3])
    open(dst, "w").write(json.dumps(typeset(json.load(open(src)))))      # dumps: the C encoder, 10x faster than dump
