"""How awkward a quadrant-frame letter looks (user, 2026-12-28: "I would desire more aesthetically pleasing letters"): a cost from the
strokes, 0 = clean. Terms (our choice, to be judged by the user on the sheets):
  cross    crossings: .35 for one at the letter's centre (+, x), 1 for any other
  sliver   strokes meeting or crossing under 45 degrees: 1 - angle / 45, summed (the closed-up corners that clog at small sizes)
  slopes   more than two stroke directions: 1 per extra one (stem, bar, a diagonal and its mirror image count as three families)
  asym     1 - the best overlap with its own mirror image (left-right or up-down) or half turn, by stroke length
  lean     distance of the ink's centre from the letter's centre, x 2 (letter widths / heights)
  pens     pen strokes beyond two: .5 each
cost(ids, w) -> (total, terms). ids = pieces of quad_frame, w = drawn width (letter heights)."""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("FRAME", "quads")
import quad_frame as Q                         # noqa: E402

WEIGHT = {"cross": 1., "sliver": 1., "slopes": .6, "asym": .8, "lean": .6, "pens": 1.}


def _merge(ids):
    """Straight strokes: collinear touching pieces joined."""
    seg = [tuple(map(tuple, (Q.PIECES[i]["pts"][0], Q.PIECES[i]["pts"][-1]))) for i in ids]
    done = False
    while not done:
        done = True
        for a in range(len(seg)):
            for b in range(a + 1, len(seg)):
                (p, q), (r, s) = seg[a], seg[b]
                for x, y, z in ((p, q, s) if q == r else (p, q, r) if q == s else (q, p, s) if p == r else (q, p, r) if p == s else (0, 0, 0),):
                    if x and abs((y[0] - x[0]) * (z[1] - y[1]) - (y[1] - x[1]) * (z[0] - y[0])) < 1e-9 \
                            and (y[0] - x[0]) * (z[0] - y[0]) + (y[1] - x[1]) * (z[1] - y[1]) > 0:
                        seg = [t for k, t in enumerate(seg) if k not in (a, b)] + [(x, z)]
                        done = False
                        break
                if not done:
                    break
            if not done:
                break
    return seg


def cost(ids, w=.75):
    seg = _merge(ids)
    P = [((a[0] * w, a[1]), (b[0] * w, b[1])) for a, b in seg]
    ln = [math.dist(a, b) for a, b in P]
    ang = [math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180 for a, b in P]
    t = dict.fromkeys(WEIGHT, 0.)
    for i in range(len(P)):
        for j in range(i + 1, len(P)):
            (a, b), (c, d) = P[i], P[j]
            r, s = (b[0] - a[0], b[1] - a[1]), (d[0] - c[0], d[1] - c[1])
            den = r[0] * s[1] - r[1] * s[0]
            if abs(den) < 1e-9:
                continue
            u = ((c[0] - a[0]) * s[1] - (c[1] - a[1]) * s[0]) / den
            v = ((c[0] - a[0]) * r[1] - (c[1] - a[1]) * r[0]) / den
            if not (-1e-6 <= u <= 1 + 1e-6 and -1e-6 <= v <= 1 + 1e-6):
                continue
            g = abs(ang[i] - ang[j])
            t["sliver"] += max(0., 1 - min(g, 180 - g) / 45)
            if 1e-6 < u < 1 - 1e-6 and 1e-6 < v < 1 - 1e-6:
                x, y = a[0] + u * r[0], a[1] + u * r[1]
                t["cross"] += .35 if abs(x - w / 2) < 1e-6 and abs(y - .5) < 1e-6 else 1.
    fam = {("v" if abs(a - 90) < 1 else "h" if min(a, 180 - a) < 1 else ("d", round(min(a, 180 - a)))) for a in ang}
    dirs = {round(a) % 180 for a in ang}
    t["slopes"] = max(0, len(fam) - 2) + .5 * max(0, len(dirs) - 3)
    key = lambda p, q: tuple(sorted((tuple(round(x, 4) for x in p), tuple(round(x, 4) for x in q))))
    pcs = {key(Q.PIECES[i]["pts"][0], Q.PIECES[i]["pts"][-1]): math.dist((Q.PIECES[i]["pts"][0][0] * w, Q.PIECES[i]["pts"][0][1]),
           (Q.PIECES[i]["pts"][-1][0] * w, Q.PIECES[i]["pts"][-1][1])) for i in ids}
    tot = sum(pcs.values())
    best = 0.
    for f in (lambda x, y: (1 - x, y), lambda x, y: (x, 1 - y), lambda x, y: (1 - x, 1 - y)):
        best = max(best, sum(v for (p, q), v in pcs.items() if key(f(*p), f(*q)) in pcs) / tot)
    t["asym"] = 1 - best
    cx = sum(l * (a[0] + b[0]) / 2 for l, (a, b) in zip(ln, P)) / sum(ln) / w - .5
    cy = sum(l * (a[1] + b[1]) / 2 for l, (a, b) in zip(ln, P)) / sum(ln) - .5
    t["lean"] = 2 * math.hypot(cx, cy)
    t["pens"] = .5 * max(0, Q.pen_strokes(list(ids)) - 2)
    return sum(WEIGHT[k] * v for k, v in t.items()), t


def of_code(code, wide=.75, narrow=.45):
    return cost([Q.IDX[f + "]"] for f in code.rstrip("~").split("]") if f], narrow if code.endswith("~") else wide)
