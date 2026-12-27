"""Quadrant frames of the print script (FRAME=quad: 20 node strokes + a rounding bit; FRAME=quads: 28 strokes with the
8 steep ones + the bit). Python reference of the geometry in design_space.html (geom.js), written to give the same
valid letters, rounding verdicts and drawings (compare_quad_page.py). feature_params.py calls this module when FRAME is
quad or quads; nothing here imports feature_params. Decisions: docs/print_script/DECISIONS.md, "Quadrant frame (2026-12-10)".

Strokes join two of the nine grid nodes a b c / d e f / g h i (y down) with no node between them. A letter is a set of
strokes; the bit @ rounds every outer corner of the letter at once. Validity: pairs of strokes obey the gap and angle
rules (feature_params.valid, measured at width ASPECT) upright and turned 180 degrees, the two ways lines are written.
Rounding: an outer corner (a vertex whose strokes fit in a wedge < 180) rounds when the wedge is > 90 degrees, or exactly 90
with both bounding strokes non-axis-aligned; frame corner points a c g i never round. Each non-axis bounding stroke becomes a
quarter ellipse through its end points with an axis-parallel tangent at the corner, smooth with the other bounding stroke;
refused where no such tangent exists, where one stroke is asked for two arcs, where tangents then meet below MIN_ANGLE
or an arc comes closer than GAP to a stroke it did not touch."""
import math

ASPECT, GAP, MIN_ANGLE = .75, .3, math.radians(30)
NK = "abcdefghi"
NODE = {"a": (0., 0.), "b": (.5, 0.), "c": (1., 0.), "d": (0., .5), "e": (.5, .5), "f": (1., .5),
        "g": (0., 1.), "h": (.5, 1.), "i": (1., 1.)}
sgn = lambda x: (x > 0) - (x < 0)

PIECES = []                                     # dict(name, u, v, pts, axis, cls, sm, vm); feature_params NODE order
for i in range(9):
    for j in range(i + 1, 9):
        u, v = NK[i], NK[j]
        (x0, y0), (x1, y1) = NODE[u], NODE[v]
        if any(w not in (u, v) and abs((x1 - x0) * (NODE[w][1] - y0) - (y1 - y0) * (NODE[w][0] - x0)) < 1e-9
               and min(x0, x1) - 1e-9 <= NODE[w][0] <= max(x0, x1) + 1e-9
               and min(y0, y1) - 1e-9 <= NODE[w][1] <= max(y0, y1) + 1e-9 for w in NK):
            continue
        dx, dy = x1 - x0, y1 - y0
        axis = "v" if dx == 0 else "h" if dy == 0 else (("p" if dx * dy < 0 else "n") if abs(dx) == abs(dy) else "q")
        cls = "half" if axis in "vh" else "steep" if axis == "q" else "cdiag" if "e" in (u, v) else "sdiag"
        sm = 0
        for x, y in (NODE[u], NODE[v]):
            sm |= (x == 0) * 1 | (x == 1) * 2 | (y == 0) * 4 | (y == 1) * 8
        PIECES.append({"name": f"[{u}{v}]", "u": u, "v": v, "pts": (NODE[u], NODE[v]), "axis": axis, "cls": cls,
                       "sm": sm, "vm": (1 << i) | (1 << j)})
NP = len(PIECES)
assert NP == 28
IDX = {p["name"]: i for i, p in enumerate(PIECES)}
STEEP = [i for i, p in enumerate(PIECES) if p["cls"] == "steep"]
PTS = [lambda x, y: (x, y), lambda x, y: (1 - y, x), lambda x, y: (1 - x, 1 - y), lambda x, y: (y, 1 - x),
       lambda x, y: (1 - x, y), lambda x, y: (y, x), lambda x, y: (x, 1 - y), lambda x, y: (1 - y, 1 - x)]
_key = lambda a, b: frozenset((round(a[0], 4), round(a[1], 4)) for a in (a, b))
_BYENDS = {_key(*p["pts"]): i for i, p in enumerate(PIECES)}
SYMP = [[_BYENDS[_key(fn(*p["pts"][0]), fn(*p["pts"][1]))] for p in PIECES] for fn in PTS]
ORI_QUAD = (0, 2)                               # upright and turned 180 degrees


def pair_check(P, Q, gap=GAP, min_angle=MIN_ANGLE, aspect=ASPECT):
    """None when two strokes (pts in unit coordinates) are fine together, else ('gap'|'angle', value)."""
    d = lambda p: ((p[1][0] - p[0][0]) * aspect, p[1][1] - p[0][1])
    (ax, ay), (bx, by) = d(P), d(Q)
    cross, la, lb = ax * by - ay * bx, math.hypot(ax, ay), math.hypot(bx, by)
    pa, pb = [(x * aspect, y) for x, y in P], [(x * aspect, y) for x, y in Q]
    if abs(cross) < 1e-9 * la * lb:
        ux, uy = ax / la, ay / la
        t = sorted((q[0] - pa[0][0]) * ux + (q[1] - pa[0][1]) * uy for q in pb)
        if min(la, t[1]) - max(0., t[0]) > 1e-9:
            dd = abs((pb[0][0] - pa[0][0]) * uy - (pb[0][1] - pa[0][1]) * ux)
            if dd < gap - 1e-9:
                return ("gap", dd)
        return None
    shared = [q for q in pa if any(math.dist(q, r) < 1e-9 for r in pb)]
    if shared:
        q = shared[0]
        va = next(r for r in pa if math.dist(r, q) > 1e-9)
        vb = next(r for r in pb if math.dist(r, q) > 1e-9)
        ang = abs(math.atan2((va[0] - q[0]) * (vb[1] - q[1]) - (va[1] - q[1]) * (vb[0] - q[0]),
                             (va[0] - q[0]) * (vb[0] - q[0]) + (va[1] - q[1]) * (vb[1] - q[1])))
        if ang < min_angle - 1e-9:
            return ("angle", math.degrees(ang))
    return None


_PAIR = {}


def pair_ok(i, j):
    k = (i, j) if i < j else (j, i)
    r = _PAIR.get(k)
    if r is None:
        r = _PAIR[k] = pair_check(PIECES[k[0]]["pts"], PIECES[k[1]]["pts"]) is None
    return r


def mapped(ids, s):
    return [SYMP[s][i] for i in ids]


def valid_sharp(ids, orientations=ORI_QUAD):
    """Sharp letter (stroke indices) valid in every listed orientation."""
    for s in orientations:
        l = mapped(ids, s)
        for a in range(len(l)):
            for b in range(a + 1, len(l)):
                if not pair_ok(l[a], l[b]):
                    return False
    return True


def fills(ids):
    s = 0
    for i in ids:
        s |= PIECES[i]["sm"]
    return s == 15


def connected_grid(ids):
    """One piece, strokes joined through shared grid points."""
    ids = list(ids)
    if not ids:
        return False
    vm, seen, ch = PIECES[ids[0]]["vm"], {ids[0]}, True
    while ch:
        ch = False
        for i in ids:
            if i not in seen and PIECES[i]["vm"] & vm:
                seen.add(i)
                vm |= PIECES[i]["vm"]
                ch = True
    return len(seen) == len(ids)


def seg_dist(a, b, c, d):
    def ps(p, q, r):
        l2 = (r[0] - q[0]) ** 2 + (r[1] - q[1]) ** 2
        t = 0. if l2 == 0 else max(0., min(1., ((p[0] - q[0]) * (r[0] - q[0]) + (p[1] - q[1]) * (r[1] - q[1])) / l2))
        return math.hypot(p[0] - q[0] - t * (r[0] - q[0]), p[1] - q[1] - t * (r[1] - q[1]))

    def o(p, q, r):
        v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return 0 if abs(v) < 1e-12 else (1 if v > 0 else -1)
    if o(a, b, c) * o(a, b, d) < 0 and o(c, d, a) * o(c, d, b) < 0:
        return 0.
    return min(ps(a, c, d), ps(b, c, d), ps(c, a, b), ps(d, a, b))


def connected_geom(ids, eps=.03):
    """Strokes touch within eps anywhere (feature_params.connected, on the drawn segments; counts crossings off the grid)."""
    segs = [PIECES[i]["pts"] for i in ids]
    if not segs:
        return False
    seen, st = {0}, [0]
    while st:
        u = st.pop()
        for w in range(len(segs)):
            if w not in seen and seg_dist(*segs[u], *segs[w]) < eps:
                seen.add(w)
                st.append(w)
    return len(seen) == len(segs)


diag = lambda i: PIECES[i]["cls"] != "half"


def vertex_analysis(ids):
    per = {}
    for i in ids:
        p = PIECES[i]
        for v, w in ((p["u"], p["v"]), (p["v"], p["u"])):
            d = (NODE[w][0] - NODE[v][0], NODE[w][1] - NODE[v][1])
            per.setdefault(v, []).append((math.degrees(math.atan2(d[1], d[0])), i))
    out = []
    for v in sorted(per):
        L = sorted(per[v], key=lambda t: t[0])
        n = len(L)
        if n < 2:
            continue
        gi, G = 0, -1.
        for k in range(n):
            g = L[k + 1][0] - L[k][0] if k < n - 1 else L[0][0] + 360 - L[k][0]
            if g > G + 1e-9:
                G, gi = g, k
        wedge = 360 - G
        A, B = L[gi][1], L[(gi + 1) % n][1]
        rec = {"v": v, "n": n, "wedge": wedge, "bound": (A, B), "strokes": [t[1] for t in L], "qual": False}
        if wedge >= 180 - 1e-9:
            rec["kind"] = "through"
        else:
            rec["kind"] = "corner"
            both = diag(A) and diag(B)
            if wedge < 90 - 1e-9 or v in "acgi":
                pass
            elif abs(wedge - 90) < 1e-9:
                rec["qual"] = both
            else:
                rec["qual"] = True
        out.append(rec)
    return out


def has_corner(ids):
    return any(r["qual"] for r in vertex_analysis(ids))


def round_corners(ids):
    """Vertices of the letter that qualify for the rounding bit (outer corners)."""
    return [r["v"] for r in vertex_analysis(ids) if r["qual"]]


def _leave(v, w, ax):
    return (sgn(NODE[w][0] - NODE[v][0]), 0) if ax == "H" else (0, sgn(NODE[w][1] - NODE[v][1]))


def solve_rounding(ids):
    """{'ok', 'kind', 'reason', 'arcs': {i: (v, ax)}}; ax = tangent axis at vertex v."""
    va = vertex_analysis(ids)
    qual = [r for r in va if r["qual"]]
    res = {"ok": False, "kind": "", "reason": "", "arcs": {}}
    if not qual:
        res["kind"], res["reason"] = "none", "no corner qualifies"
        return res
    req = {}
    for r in qual:
        A, B = r["bound"]
        v = r["v"]
        far = lambda i: PIECES[i]["v"] if PIECES[i]["u"] == v else PIECES[i]["u"]
        ia, ib = diag(A), diag(B)
        opts = lambda i: [(ax, _leave(v, far(i), ax)) for ax in "HV"]
        dir_of = lambda i: tuple(sgn(c) for c in (NODE[far(i)][0] - NODE[v][0], NODE[far(i)][1] - NODE[v][1]))
        pick = None
        if ia and ib:
            for oa in opts(A):
                for ob in opts(B):
                    if oa[1] == (-ob[1][0], -ob[1][1]):
                        pick = (oa[0], ob[0])
        else:
            X, P = (A, B) if ia else (B, A)
            p = dir_of(P)
            o = next((o for o in opts(X) if o[1] == (-p[0], -p[1])), None)
            if o:
                pick = (o[0], None) if ia else (None, o[0])
        if not pick:
            res["kind"], res["reason"] = "smooth", f"no axis-parallel tangent at {v}"
            return res
        for i, ax in ((A, pick[0]), (B, pick[1])):
            if ax:
                req.setdefault(i, []).append((v, ax))
    for i, L in req.items():
        if len(L) > 1 and L[0][1] == L[1][1]:
            res["kind"], res["reason"] = "conflict", f"{PIECES[i]['name']} is asked for two different arcs"
            return res
        res["arcs"][i] = L[0]
    res["ok"] = True
    return res


def arc_geom(i, r):
    v, ax = r
    p = PIECES[i]
    w = p["v"] if p["u"] == v else p["u"]
    (vx, vy), (wx, wy) = NODE[v], NODE[w]
    cx, cy = (vx, wy) if ax == "H" else (wx, vy)
    rx, ry = abs(wx - vx), abs(wy - vy)
    th = lambda x, y: math.atan2((y - cy) / ry, (x - cx) / rx)
    t0, t1 = th(vx, vy), th(wx, wy)
    dt = ((t1 - t0 + math.pi) % (2 * math.pi) + 2 * math.pi) % (2 * math.pi) - math.pi
    return {"cx": cx, "cy": cy, "rx": rx, "ry": ry, "t0": t0, "dt": dt}


def arc_poly(a, n=8):
    return [(a["cx"] + a["rx"] * math.cos(a["t0"] + a["dt"] * k / n), a["cy"] + a["ry"] * math.sin(a["t0"] + a["dt"] * k / n))
            for k in range(n + 1)]


def _end_tangents(i, solved):
    p, r = PIECES[i], solved["arcs"].get(i)
    out = {}
    for v, w in ((p["u"], p["v"]), (p["v"], p["u"])):
        if r:
            ax = r[1] if r[0] == v else ("V" if r[1] == "H" else "H")
            out[v] = _leave(v, w, ax)
        else:
            d = (NODE[w][0] - NODE[v][0], NODE[w][1] - NODE[v][1])
            l = math.hypot(*d)
            out[v] = (d[0] / l, d[1] / l)
    return out


def _min_dist_poly(A, B):
    return min(seg_dist(A[i], A[i + 1], B[j], B[j + 1]) for i in range(len(A) - 1) for j in range(len(B) - 1))


_asp = lambda P: [(x * ASPECT, y) for x, y in P]


def _check_rounding(ids, solved):
    tans = {i: _end_tangents(i, solved) for i in ids}
    arcs = list(solved["arcs"])
    by_v = {}
    for i in ids:
        for v in (PIECES[i]["u"], PIECES[i]["v"]):
            by_v.setdefault(v, []).append(i)
    for v, L in by_v.items():
        for a in range(len(L)):
            for b in range(a + 1, len(L)):
                if L[a] not in arcs and L[b] not in arcs:
                    continue
                ta, tb = tans[L[a]][v], tans[L[b]][v]
                ax, ay, bx, by = ta[0] * ASPECT, ta[1], tb[0] * ASPECT, tb[1]
                if abs(math.atan2(ax * by - ay * bx, ax * bx + ay * by)) < MIN_ANGLE - 1e-9:
                    return ("angle", f"tangents at {v} meet below the minimum angle")
    poly = lambda i: arc_poly(arc_geom(i, solved["arcs"][i]), 24) if i in solved["arcs"] else list(PIECES[i]["pts"])
    for i in arcs:
        for j in ids:
            if j == i or PIECES[i]["vm"] & PIECES[j]["vm"] or (j in arcs and j < i):
                continue
            d1 = _min_dist_poly(_asp(poly(i)), _asp(poly(j)))
            if d1 < 1e-6:
                continue
            d0 = _min_dist_poly(_asp(PIECES[i]["pts"]), _asp(PIECES[j]["pts"]))
            if d1 < min(GAP, GAP if d0 < 1e-6 else d0) - 1e-9:
                return ("gap", f"after rounding {PIECES[i]['name']} comes within {d1:.2f} of {PIECES[j]['name']}")
    return None


def _verdict1(ids):
    s = solve_rounding(ids)
    if not s["ok"]:
        return {"ok": False, "kind": s["kind"], "reason": s["reason"], "solved": s}
    c = _check_rounding(ids, s)
    return {"ok": True, "solved": s} if c is None else {"ok": False, "kind": c[0], "reason": c[1], "solved": s}


def rounding_verdict(ids):
    """Rounding allowed for a sharp, valid letter: the corners solve and the arcs pass the checks upright and turned 180."""
    v = _verdict1(ids)
    if not v["ok"]:
        return v
    for o in ORI_QUAD:
        if o:
            w = _verdict1(mapped(ids, o))
            if not w["ok"]:
                return {"ok": False, "kind": w["kind"], "reason": w["reason"] + " (turned 180)", "solved": v["solved"]}
    return v


def valid(ids, rounded):
    """A writable letter of the quadrant frames: sharp-valid, and with the bit, a corner qualifies and rounding is allowed."""
    return valid_sharp(ids) and (not rounded or rounding_verdict(ids)["ok"])


def realize(ids, rounded, n=8):
    """Polylines (unit frame, y down), one per stroke, arcs sampled n times."""
    s = rounding_verdict(ids)["solved"] if rounded else None
    out = []
    for i in sorted(ids):
        if s and s["ok"] and i in s["arcs"]:
            out.append(arc_poly(arc_geom(i, s["arcs"][i]), n))
        else:
            out.append([tuple(p) for p in PIECES[i]["pts"]])
    return out


def pen_strokes(ids, rounded=False):
    """Pen strokes: collinear pieces at a vertex join; with the bit, a rounded corner joins its two bounding strokes."""
    ids = list(ids)
    par = {i: i for i in ids}

    def find(x):
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    uni = lambda a, b: par.__setitem__(find(a), find(b))
    for r in vertex_analysis(ids):
        if r["kind"] == "through":
            L = r["strokes"]
            dv = lambda i: (lambda p, w: (NODE[w][0] - NODE[r["v"]][0], NODE[w][1] - NODE[r["v"]][1]))(
                PIECES[i], PIECES[i]["v"] if PIECES[i]["u"] == r["v"] else PIECES[i]["u"])
            for a in range(len(L)):
                for b in range(a + 1, len(L)):
                    x, y = dv(L[a]), dv(L[b])
                    if abs(x[0] * y[1] - x[1] * y[0]) < 1e-9 and x[0] * y[0] + x[1] * y[1] < 0:
                        uni(L[a], L[b])
        if rounded and r["qual"]:
            uni(*r["bound"])
    return len({find(i) for i in ids})


# the 12 arcs a rounded 20-stroke letter can contain (stroke, centre of its quarter ellipse), found in 15,103 sampled rounded
# letters of the Quadrant frame (every arc of every solved letter): the 4 short diagonals one each, the 4 centre diagonals two each.
# The distance fit (bit_fit) takes one indicator per arc; the design rules still count ONE rounding bit per letter.
ARCS_QUAD = [("[ae]", (0.0, 0.5)), ("[ae]", (0.5, 0.0)), ("[bd]", (0.5, 0.5)), ("[bf]", (0.5, 0.5)), ("[ce]", (0.5, 0.0)),
             ("[ce]", (1.0, 0.5)), ("[dh]", (0.5, 0.5)), ("[eg]", (0.0, 0.5)), ("[eg]", (0.5, 1.0)), ("[ei]", (0.5, 1.0)),
             ("[ei]", (1.0, 0.5)), ("[fh]", (0.5, 0.5))]


def arc_ids(ids):
    """Arcs of a rounded letter as (stroke name, (cx, cy)) pairs; empty when the bit is off or not allowed."""
    v = rounding_verdict(ids)
    if not v["ok"]:
        return []
    out = []
    for i, r in v["solved"]["arcs"].items():
        g = arc_geom(i, r)
        out.append((PIECES[i]["name"], (round(g["cx"], 2), round(g["cy"], 2))))
    return sorted(out)
