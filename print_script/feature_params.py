"""Parameterized stroke features of the print-script bitstream (user, 2026-12-08: "make sure that the features are
well parameterized"). One definition for feature_code.py, code_assign.py, block_code.py, coda_code.py and
headline_render.py.

A feature is a straight stroke given by discrete parameters (they are the bits):
  axis   v (stem), h (bar), p (diagonal /), n (diagonal \\)
  pos    0, .5, 1: the stem's x or the bar's y on the frame (diagonals run corner to corner: pos None)
  span   the part of the line it covers, (0, 1) = full; with FRAME=half the halves (0, .5) and (.5, 1) are separate
         features (a full stroke = both halves), so half bars and stems that start halfway are letters of the frame
Names: full strokes keep one letter (L C R stems, T M B bars, P N diagonals); halves add the half: L' (top half),
L, (bottom), T' (left half of the top bar ... first half along the stroke), T, (second half). Codes are strings of
names; parse() splits them (one-letter names, optionally followed by ' or ,).

Corners (user, 2026-12-08: "have the ability to vary between curved and sharp corners as extra bits"): where two
side strokes meet at a frame corner, the corner is sharp (bit off) or curved (bit on: a quarter arc of radius
CORNER_R, default .5, so all four curved = the circle; a diagonal ending there stops on the arc). Names follow the
numpad: 7 top-left, 9 top-right, 3 bottom-right, 1 bottom-left. A corner bit is only valid with both of its sides
(valid()); CORNERS=0 turns them off. The round variant below is then no longer free: circles are the square with
four curved corners.

Variants are continuous parameters, never bits (a variant may not separate a minimal pair); each is checked against
the reader (feature_code.py: its likeness to the plain drawing must stay at or above the 1-bit level):
  trim    free stroke ends shortened by this share of the stroke (ends that touch another stroke stay)
  inset   stems and bars at the box edges pulled inwards by this share of the box
  slant   horizontal shear (x += slant x (1 - y)), an oblique style
  round   a letter with all four sides (the square) drawn as a circle, diagonals clipped to it (user, 2026-12-08:
          "circles should be a way of realizing a square"); 0 or 1
Symmetries of the square act on the parameters (pos -> 1 - pos, v <-> h, p <-> n, span reversed when the stroke's
direction flips): every symmetry is a permutation of the features (SYM), derived from the geometry, not listed.
"""
import math
import os

FRAME = os.environ.get("FRAME", "full")             # full | half | node | quad | quads
QUAD_FRAMES = ("quad", "quads")                      # quadrant frames (2026-12-10): node strokes + one rounding bit @, quad_frame.py
NODE_FRAMES = ("node",) + QUAD_FRAMES
# fine positions (user, 2026-12-08: fine features "allow for letters to have more features to be distinct in things
# like varying stroke position"): stems and bars may also stand on the quarter lines (l r stems at x .25 / .75, t b
# bars at y .25 / .75). A quarter step is a fine feature, 1/2 bit (FINE_STEP); a full position step stays 1 bit.
# Letters are never told apart by fine features alone (all pairs >= 1 bit, code_assign COARSE_MIN), and "there should
# not be distinctions like two bars close together": parallel strokes of a letter stand >= GAP apart (valid()); no
# stroke-weight distinctions exist at all. FINE_POS=0: the L C R / T M B frame only.
FINE_POS = os.environ.get("FINE_POS", "0") == "1"   # off by default (user: "avoid unneeded complexity")
FINE_STEP = float(os.environ.get("FINE_STEP", .5))
ASPECT = .75                                         # letter width / height (crowding of stems is measured at it)
POS = (0., .25, .5, .75, 1.) if FINE_POS else (0., .5, 1.)
FULL_NAMES = {("v", 0.): "L", ("v", .5): "C", ("v", 1.): "R", ("h", 0.): "T", ("h", .5): "M", ("h", 1.): "B",
              ("p", None): "P", ("n", None): "N"}
if FINE_POS:
    FULL_NAMES.update({("v", .25): "l", ("v", .75): "r", ("h", .25): "t", ("h", .75): "b"})
SPANS = [(0., .5), (.5, 1.)] if FRAME == "half" else [(0., 1.)]
HALF_MARK = {(0., .5): "'", (.5, 1.): ","}
VARIANT_DEFAULT = {"trim": 0., "inset": 0., "slant": 0., "round": 0.}
VARIANT_TEST = {"trim": .15, "inset": .1, "slant": .2, "round": 1.}
if os.environ.get("CORNERS", "1") == "1":
    del VARIANT_TEST["round"]                       # curved corners are bits now, so round is not a free variant     # magnitudes checked against the reader


def _line(axis, pos):
    """Endpoints of the whole line on the unit frame (y down), in its stroke direction."""
    if axis == "v":
        return (pos, 0.), (pos, 1.)
    if axis == "h":
        return (0., pos), (1., pos)
    if axis == "p":
        return (0., 1.), (1., 0.)
    return (0., 0.), (1., 1.)


FEATURES = {}                                        # name -> dict(axis, pos, span, pts)
for (axis, pos), nm in FULL_NAMES.items():
    a, b = _line(axis, pos)
    for s0, s1 in SPANS:
        p0 = (a[0] + (b[0] - a[0]) * s0, a[1] + (b[1] - a[1]) * s0)
        p1 = (a[0] + (b[0] - a[0]) * s1, a[1] + (b[1] - a[1]) * s1)
        name = nm if (s0, s1) == (0., 1.) else nm + HALF_MARK[(s0, s1)]
        FEATURES[name] = {"axis": axis, "pos": pos, "span": (s0, s1), "pts": [p0, p1]}
# FRAME=node (user, 2026-12-08: "the grid should also be able to replicate the Tejameskri letters"): the spirit's 3 x 3
# node frame, nodes a b c / d e f / g h i (top row first). A letter feature is a straight stroke between two nodes
# with no node inside it: half stems and bars ([ab] = the left half of the top bar), half diagonals through the
# centre ([ae]), short diagonals between edge midpoints ([bd]) and long ones from an edge midpoint to a far corner
# ([dc], v2 r / y). Names are the node pair in brackets. The full-frame strokes stay defined (medial and coda slots
# use them) but are not letter features here; LETTER_NAMES lists those.
NODE = {"a": (0., 0.), "b": (.5, 0.), "c": (1., 0.), "d": (0., .5), "e": (.5, .5), "f": (1., .5),
        "g": (0., 1.), "h": (.5, 1.), "i": (1., 1.)}
LETTER_NAMES = [f for f in FEATURES]
if FRAME in NODE_FRAMES:
    LETTER_NAMES = []
    _nn = list(NODE)
    for i_, u in enumerate(_nn):
        for v in _nn[i_ + 1:]:
            (x0, y0), (x1, y1) = NODE[u], NODE[v]
            if any(w not in (u, v) and abs((x1 - x0) * (NODE[w][1] - y0) - (y1 - y0) * (NODE[w][0] - x0)) < 1e-9
                   and min(x0, x1) - 1e-9 <= NODE[w][0] <= max(x0, x1) + 1e-9
                   and min(y0, y1) - 1e-9 <= NODE[w][1] <= max(y0, y1) + 1e-9 for w in _nn):
                continue                                         # passes through another node: not primitive
            dx, dy = x1 - x0, y1 - y0
            if FRAME == "quad" and dx and dy and abs(dx) != abs(dy):
                continue                                         # FRAME=quad: no steep strokes (quads has the 8)
            axis = ("v" if dx == 0 else "h" if dy == 0 else ("p" if dx * dy < 0 else "n") if abs(dx) == abs(dy)
                    else "q")
            pos = x0 if axis == "v" else y0 if axis == "h" else None
            span = (min(y0, y1), max(y0, y1)) if axis == "v" else (min(x0, x1), max(x0, x1)) if axis == "h" else None
            nm = f"[{u}{v}]"
            FEATURES[nm] = {"axis": axis, "pos": pos, "span": span, "pts": [NODE[u], NODE[v]]}
            LETTER_NAMES.append(nm)
    if FINE_POS:
        LETTER_NAMES += [f for f in "lrtb" if f in FEATURES]
# FRAME=quad / quads (user, 2026-12-10, DECISIONS.md "Quadrant frame"): the 20 (quad) or 28 (quads) node strokes plus ONE
# rounding feature "@" that rounds every outer corner of the letter at once (no corner bits: CORNER_OF stays empty, so
# code_assign must switch its circle-for-square rule on explicitly). Every symmetry maps "@" to itself. The geometry
# (validity upright and turned 180 degrees, which corners round, the arcs) lives in quad_frame.py.
if FRAME in QUAD_FRAMES:
    import quad_frame as QF
    FEATURES["@"] = {"axis": "r", "pos": None, "span": None, "pts": [(.5, .5), (.5, .5)]}
    LETTER_NAMES.append("@")
CORNERS = os.environ.get("CORNERS", "1") == "1" and FRAME not in QUAD_FRAMES
CORNER_R = float(os.environ.get("CORNER_R", .5))
_SIDES = [f for f in LETTER_NAMES if FEATURES[f]["axis"] in "vh" and FEATURES[f]["pos"] in (0., 1.)]
CORNER_OF = {}                                       # corner name -> (point, its two side features)
if CORNERS:
    for nm, p in (("7", (0., 0.)), ("9", (1., 0.)), ("3", (1., 1.)), ("1", (0., 1.))):
        sides = tuple(f for f in _SIDES if p in [tuple(q) for q in FEATURES[f]["pts"]])
        assert len(sides) == 2, (nm, sides)
        CORNER_OF[nm] = (p, sides)
        FEATURES[nm] = {"axis": "k", "pos": None, "span": None, "pts": [p, p]}
        LETTER_NAMES.append(nm)
# inner corners (user, 2026-12-08: "inner corners should be curvable"): where a bar or stem ends on the middle of a
# side (a T-junction: 4 left, 6 right, 8 top, 2 bottom, numpad), each of its two corners may be curved: the branch
# leaves the side in a quarter arc of radius INNER_R tangent to the side (the shoulder of Latin h / n); the side
# stays whole. ' = the corner towards the top / left, , = towards the bottom / right. Valid with both strokes, an
# empty arc square, and the side intact there (not eaten by a curved outer corner). Right angles only (no blobs in
# acute angles); none at crossings. INNER_CORNERS=0 turns them off. Class "inner": bits calibrated by the reader.
INNER_R = float(os.environ.get("INNER_R", .25))
INNER = {}                                           # name -> (point, stem, branch, branch dir, corner dir)
if CORNERS and FRAME == "full" and os.environ.get("INNER_CORNERS", "1") == "1":
    for dig, p, stem, branch, b in (("4", (0., .5), "L", "M", (1., 0.)), ("6", (1., .5), "R", "M", (-1., 0.)),
                                    ("8", (.5, 0.), "T", "C", (0., 1.)), ("2", (.5, 1.), "B", "C", (0., -1.))):
        sv = (0., -1.) if b[1] == 0. else (-1., 0.)                  # towards the top / left first
        for mark, s_ in (("'", sv), (",", (-sv[0], -sv[1]))):
            nm = dig + mark
            INNER[nm] = (p, stem, branch, b, s_)
            CORNER_OF[nm] = (p, (stem, branch))
            FEATURES[nm] = {"axis": "k", "pos": None, "span": None,      # pts: the arc's centre side, for symmetries
                            "pts": [p, (p[0] + (b[0] + s_[0]) * INNER_R, p[1] + (b[1] + s_[1]) * INNER_R)]}
            LETTER_NAMES.append(nm)
NAMES = list(FEATURES)
CLASS_OF = {f: ("round" if d["axis"] == "r" else "corner" if d["axis"] == "k" else "diagonal" if d["axis"] in "pn" else "long" if d["axis"] == "q" else
                "side" if d["pos"] in (0., 1.) else "centre" if d["pos"] == .5 else "quarter")
            for f, d in FEATURES.items()}
CLASS_OF.update({f: "inner" for f in INNER})
# ink: a curved corner swaps two straight legs of length r for a quarter arc (inner: one leg, the side stays)
INK = {f: (CORNER_R * (math.pi / 2 - 2) if d["axis"] == "k" else math.dist(*d["pts"])) for f, d in FEATURES.items()}
INK.update({f: INNER_R * (math.pi / 2 - 1) for f in INNER})


def _overlap(a, b):
    return min(a[1], b[1]) - max(a[0], b[0]) > 1e-9


def _dir(f):
    (x0, y0), (x1, y1) = FEATURES[f]["pts"]
    return (x1 - x0) * ASPECT, y1 - y0


def _quad_ids(feats):
    return [QF.IDX[f] for f in feats if f != "@"]


def _quad_valid(feats, gap, min_angle, aspect=None):
    """Quadrant frames: the strokes are valid upright and turned 180 degrees; the bit @ needs a qualifying corner and an
    allowed rounding (quad_frame.valid). gap / min_angle / aspect other than the defaults skip the cached pair table."""
    ids = _quad_ids(feats)
    rounded = "@" in feats
    if (gap, min_angle, aspect) != (GAP, MIN_ANGLE, None):
        for s in QF.ORI_QUAD:
            l = QF.mapped(ids, s)
            for a in range(len(l)):
                for b in range(a + 1, len(l)):
                    if QF.pair_check(QF.PIECES[l[a]]["pts"], QF.PIECES[l[b]]["pts"], gap, min_angle, aspect or QF.ASPECT):
                        return False
        return not rounded or QF.rounding_verdict(ids)["ok"]
    return QF.valid(ids, rounded)


def arc_indicators(feats):
    """12-vector (quad frame, ARC_NAMES order): which arcs the rounding bit draws in this letter. The fit uses these, one
    indicator per possible arc; the design rules count the one bit @."""
    have = set(QF.arc_ids(_quad_ids(feats))) if "@" in feats else set()
    return [1. if a in have else 0. for a in QF.ARCS_QUAD]


def round_corners(feats):
    """Vertices (node letters) of a quadrant-frame letter where the rounding bit would round a corner."""
    return QF.round_corners(_quad_ids(feats))


def valid(feats, gap=None, min_angle=None):
    """A writable letter: every corner bit has both of its sides and nothing but them (and a 45-degree diagonal ending
    in the corner) inside its arc's square; parallel strokes stand >= gap apart where they run side by side (no
    distinctions like two bars close together); strokes meeting at an end meet at >= MIN_ANGLE (no slivers).
    Measured at the letter's width ASPECT."""
    gap = GAP if gap is None else gap
    min_angle = MIN_ANGLE if min_angle is None else min_angle
    if FRAME in QUAD_FRAMES:
        return _quad_valid(feats, gap, min_angle)
    fs = set(feats)
    strokes = [f for f in fs if f not in CORNER_OF]
    for c in fs:
        if c in INNER:
            p, stem, branch, b, s_ = INNER[c]
            if not {stem, branch} <= fs:
                return False
            e = (p[0] + s_[0] * INNER_R, p[1] + s_[1] * INNER_R)           # where the arc leaves the side
            for o in fs:
                if o in CORNER_OF and o not in INNER and stem in CORNER_OF[o][1] and \
                        math.dist(CORNER_OF[o][0], e) < CORNER_R - 1e-9:
                    return False                                           # that part of the side is an arc
            for f in strokes:
                if f in (stem, branch):
                    continue
                a_, b_ = FEATURES[f]["pts"]
                for k in range(21):
                    x = a_[0] + (b_[0] - a_[0]) * k / 20 - p[0]
                    y = a_[1] + (b_[1] - a_[1]) * k / 20 - p[1]
                    u, v = x * b[0] + y * b[1], x * s_[0] + y * s_[1]
                    if 1e-9 < u < INNER_R - 1e-9 and 1e-9 < v < INNER_R - 1e-9:
                        return False
            continue
        if c in CORNER_OF:
            p, sides = CORNER_OF[c]
            if not set(sides) <= fs:
                return False
            sx, sy = (1. if p[0] == 0. else -1.), (1. if p[1] == 0. else -1.)
            for f in strokes:
                if f in sides:
                    continue
                a_, b_ = FEATURES[f]["pts"]
                if p in (tuple(a_), tuple(b_)) and FEATURES[f]["axis"] in "pn":
                    continue                                   # clipped onto the arc
                for k in range(1, 20):
                    x = a_[0] + (b_[0] - a_[0]) * k / 20
                    y = a_[1] + (b_[1] - a_[1]) * k / 20
                    u, v = (x - p[0]) * sx, (y - p[1]) * sy
                    if 1e-9 < u < CORNER_R - 1e-9 and 1e-9 < v < CORNER_R - 1e-9:
                        return False
    for i in range(len(strokes)):
        for j in range(i + 1, len(strokes)):
            f, g = strokes[i], strokes[j]
            (ax, ay), (bx, by) = _dir(f), _dir(g)
            cross = ax * by - ay * bx
            la, lb = math.hypot(ax, ay), math.hypot(bx, by)
            pa = [(x * ASPECT, y) for x, y in FEATURES[f]["pts"]]
            pb = [(x * ASPECT, y) for x, y in FEATURES[g]["pts"]]
            if abs(cross) < 1e-9 * la * lb:                    # parallel: side by side closer than gap?
                ux, uy = ax / la, ay / la
                t = sorted(((q[0] - pa[0][0]) * ux + (q[1] - pa[0][1]) * uy) for q in pb)
                if min(la, t[1]) - max(0., t[0]) > 1e-9:
                    d = abs((pb[0][0] - pa[0][0]) * uy - (pb[0][1] - pa[0][1]) * ux)
                    if d < gap - 1e-9:
                        return False
                continue
            shared = [q for q in pa if any(math.dist(q, r) < 1e-9 for r in pb)]
            if shared:
                q = shared[0]
                va = [r for r in pa if math.dist(r, q) > 1e-9][0]
                vb = [r for r in pb if math.dist(r, q) > 1e-9][0]
                ang = abs(math.atan2((va[0] - q[0]) * (vb[1] - q[1]) - (va[1] - q[1]) * (vb[0] - q[0]),
                                     (va[0] - q[0]) * (vb[0] - q[0]) + (va[1] - q[1]) * (vb[1] - q[1])))
                if ang < min_angle - 1e-9:
                    return False
    return True
RING = [(.5 + .5 * math.cos(t), .5 + .5 * math.sin(t)) for t in [k * math.pi / 12 for k in range(25)]]
_K = .5 - .5 / math.sqrt(2)


def parse(code):
    """'LCT' -> ['L', 'C', 'T']; "L'T," -> ["L'", 'T,']."""
    out, br = [], None
    for ch in code:
        if ch == "~" and br is None:                     # width marker (narrow drawing), not a feature
            continue
        if br is not None:
            br += ch
            if ch == "]":
                out.append(br)
                br = None
        elif ch == "[":
            br = ch
        elif ch in "',":
            out[-1] += ch
        else:
            out.append(ch)
    return out


def join(feats):
    order = {f: i for i, f in enumerate(NAMES)}
    return "".join(sorted(feats, key=order.get))


# symmetries of the square as point maps; each permutes the features (matched by their endpoint sets)
PTS = [lambda x, y: (x, y), lambda x, y: (1 - y, x), lambda x, y: (1 - x, 1 - y), lambda x, y: (y, 1 - x),
       lambda x, y: (1 - x, y), lambda x, y: (y, x), lambda x, y: (x, 1 - y), lambda x, y: (1 - y, 1 - x)]
SYM_NAMES = ["identity", "turn 90", "turn 180", "turn 270", "mirror", "mirror + 90", "flip", "mirror + 270"]
_ends = lambda a, b: frozenset((round(p[0], 4), round(p[1], 4)) for p in (a, b))
_BY_ENDS = {_ends(*d["pts"]): f for f, d in FEATURES.items()}
SYM = [{f: _BY_ENDS[_ends(fn(*d["pts"][0]), fn(*d["pts"][1]))] for f, d in FEATURES.items()} for fn in PTS]
for _p in SYM:
    assert sorted(_p.values()) == sorted(NAMES), "a symmetry is not a permutation of the features"


def is_square(feats):
    """All four sides present (full mode: L R T B; half mode: both halves of each)."""
    if FRAME in QUAD_FRAMES:
        return False                                  # no square-as-circle variant: the bit does the rounding
    fs = set(feats)
    full = [f for f in NAMES if CLASS_OF[f] == "side" and not f.startswith("[") and FEATURES[f]["span"] == (0., 1.)]
    node = [f for f in NAMES if CLASS_OF[f] == "side" and f.startswith("[")]
    return bool(full) and set(full) <= fs or bool(node) and set(node) <= fs


def _touches(p, segs, own):
    for k, (a, b) in enumerate(segs):
        if k == own:
            continue
        (x, y), (x0, y0), (x1, y1) = p, a, b
        if abs((x1 - x0) * (y - y0) - (y1 - y0) * (x - x0)) < 1e-6 and \
                min(x0, x1) - 1e-6 <= x <= max(x0, x1) + 1e-6 and min(y0, y1) - 1e-6 <= y <= max(y0, y1) + 1e-6:
            return True
    return False


def _round_corners(feats, lines):
    """Curved corners: the two sides meeting at a corner give up CORNER_R at that end to a quarter arc; a diagonal
    ending in the corner stops on the arc's midpoint."""
    for c in feats:
        if c in INNER:                                 # the branch starts INNER_R from the side; the side stays
            p, _, _, b, s_ = INNER[c]
            r = INNER_R
            q0 = (p[0] + b[0] * r, p[1] + b[1] * r)
            new = []
            for l in lines:
                if len(l) == 2 and p in (l[0], l[-1]) and abs((l[1][0] - l[0][0]) * b[1] - (l[1][1] - l[0][1]) * b[0]) < 1e-9:
                    far = l[1] if l[0] == p else l[0]
                    new.append([q0, far] if l[0] == p else [far, q0])
                else:
                    new.append(l)
            ctr = (p[0] + (b[0] + s_[0]) * r, p[1] + (b[1] + s_[1]) * r)
            t0, t1 = math.atan2(-b[1], -b[0]), math.atan2(-s_[1], -s_[0])  # from the side's point to the branch's
            dt = (t0 - t1 + math.pi) % (2 * math.pi) - math.pi
            new.append([(ctr[0] + r * math.cos(t1 + dt * k / 8), ctr[1] + r * math.sin(t1 + dt * k / 8))
                        for k in range(9)])
            lines = new
            continue
        if c not in CORNER_OF:
            continue
        p, _ = CORNER_OF[c]
        dx, dy = (1. if p[0] == 0. else -1.), (1. if p[1] == 0. else -1.)      # inward
        r = CORNER_R
        ctr = (p[0] + dx * r, p[1] + dy * r)
        new = []
        for l in lines:
            a, b = l[0], l[-1]
            if len(l) == 2 and a != b and p in (a, b):
                q = b if a == p else a
                horiz = abs(a[1] - b[1]) < 1e-9
                vert = abs(a[0] - b[0]) < 1e-9
                if horiz or vert:
                    e = (p[0] + dx * r, p[1]) if horiz else (p[0], p[1] + dy * r)
                    if math.dist(e, q) > 1e-6:
                        new.append([e, q] if a == p else [q, e])
                    continue
                m = (p[0] + dx * r * (1 - 1 / math.sqrt(2)), p[1] + dy * r * (1 - 1 / math.sqrt(2)))
                new.append([m, q] if a == p else [q, m])
                continue
            new.append(l)
        t0 = math.atan2(-dy, 0.)                       # from the vertical side's end to the horizontal side's end
        t1 = math.atan2(0., -dx)
        dt = (t1 - t0 + math.pi) % (2 * math.pi) - math.pi
        new.append([(ctr[0] + r * math.cos(t0 + dt * k / 8), ctr[1] + r * math.sin(t0 + dt * k / 8)) for k in range(9)])
        lines = new
    return lines


def realize(code, var=None):
    """Polylines (unit frame, y down) of a code (string or list of names) under variant parameters."""
    v = dict(VARIANT_DEFAULT, **(var or {}))
    feats = parse(code) if isinstance(code, str) else list(code)
    lines = []
    if FRAME in QUAD_FRAMES:                          # drawing = strokes, arcs where the bit rounds a corner
        lines = [[tuple(p) for p in l] for l in QF.realize(_quad_ids(feats), "@" in feats)]
    elif v["round"] >= .5 and is_square(feats):
        lines.append(list(RING))
        for f in feats:
            if CLASS_OF[f] in ("side", "corner"):
                continue
            a, b = FEATURES[f]["pts"]
            if FEATURES[f]["axis"] in "pn":                          # clip the diagonal to the circle
                a = (_K + (1 - 2 * _K) * a[0], _K + (1 - 2 * _K) * a[1])
                b = (_K + (1 - 2 * _K) * b[0], _K + (1 - 2 * _K) * b[1])
            lines.append([a, b])
    if FRAME not in QUAD_FRAMES and not (v["round"] >= .5 and is_square(feats)):
        feats_s = [f for f in feats if f not in CORNER_OF]
        segs = [tuple(FEATURES[f]["pts"]) for f in feats_s]
        for k, (a, b) in enumerate(segs):
            if v["trim"]:
                dx, dy = b[0] - a[0], b[1] - a[1]
                if not _touches(a, segs, k):
                    a = (a[0] + dx * v["trim"], a[1] + dy * v["trim"])
                if not _touches(b, segs, k):
                    b = (b[0] - dx * v["trim"], b[1] - dy * v["trim"])
            lines.append([a, b])
        lines = _round_corners(feats, lines)
    if v["inset"]:
        q = lambda t: v["inset"] + (1 - 2 * v["inset"]) * t
        lines = [[(q(x), q(y)) for x, y in l] for l in lines]
    if v["slant"]:
        lines = [[(x * (1 - v["slant"]) + v["slant"] * (1 - y), y) for x, y in l] for l in lines]
    return lines


def connected(feats, eps=.03):
    """One connected piece (strokes touch within eps, measured on the drawn segments)."""
    import numpy as np
    feats = list(feats)
    if FRAME in QUAD_FRAMES:                          # strokes joined through shared grid points (as the page and the counts)
        return QF.connected_grid(_quad_ids(feats))
    samp = {}
    for f in feats:
        a, b = FEATURES[f]["pts"]
        n = max(2, int(math.dist(a, b) / .02))
        samp[f] = np.array([(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)])
    seen, st = {feats[0]}, [feats[0]]
    while st:
        u = st.pop()
        for w in feats:
            if w not in seen and np.sqrt(((samp[u][:, None] - samp[w][None]) ** 2).sum(-1)).min() < eps:
                seen.add(w)
                st.append(w)
    return len(seen) == len(feats)


# position moves (user: "a 1 bit position step"): a stroke translated onto another single stroke across its own
# axis; a full step (.5 of the frame) is 1 bit, a quarter step (FINE_POS) FINE_STEP bits. MOVE_BITS[(f, g)] = bits
MOVES, MOVE_BITS = {}, {}
_BY_PTS = {frozenset((round(x, 4), round(y, 4)) for x, y in d["pts"]): f for f, d in FEATURES.items()
           if d["axis"] not in ("k", "r")}
for f, d in FEATURES.items():
    if d["axis"] in ("k", "r"):
        continue
    for step, cost in ((.5, 1.), (.25, FINE_STEP)) if FINE_POS else ((.5, 1.),):
        for vx, vy in ((step, 0.), (-step, 0.), (0., step), (0., -step)):
            if (d["axis"] == "v" and vy) or (d["axis"] == "h" and vx):
                continue                                         # along its own line: not a position step
            key = frozenset((round(x + vx, 4), round(y + vy, 4)) for x, y in d["pts"])
            g = _BY_PTS.get(key)
            if g and g != f and ((f in LETTER_NAMES) == (g in LETTER_NAMES)):
                MOVES.setdefault(f, []).append(g)
                MOVE_BITS[(f, g)] = cost


# ---- crowding (user, 2026-12-08: "the coda and medial letters are too crowded"): a code drawn in a w x h box
# (letter heights) is crowded when strokes that do not touch come closer than a minimum gap, or when its ink per
# area exceeds the onset letters'. Both are measured on the drawing (variants and round included).
def _seg_dist(a, b, c, d):
    def pt_seg(p, q, r):
        qx, qy, rx, ry = q[0], q[1], r[0], r[1]
        L2 = (rx - qx) ** 2 + (ry - qy) ** 2
        t = 0. if L2 == 0 else max(0., min(1., ((p[0] - qx) * (rx - qx) + (p[1] - qy) * (ry - qy)) / L2))
        return math.hypot(p[0] - qx - t * (rx - qx), p[1] - qy - t * (ry - qy))

    def orient(p, q, r):
        v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return 0 if abs(v) < 1e-12 else (1 if v > 0 else -1)
    if orient(a, b, c) * orient(a, b, d) < 0 and orient(c, d, a) * orient(c, d, b) < 0:
        return 0.
    return min(pt_seg(a, c, d), pt_seg(b, c, d), pt_seg(c, a, b), pt_seg(d, a, b))


def crowding(code, w, h, var=None):
    """(min gap between strokes that do not touch, ink length per area) of a code drawn in a w x h box. Strokes that
    meet (distance ~0) are joined, not crowded; a polyline's own segments are not compared."""
    lines = [[(x * w, y * h) for x, y in l] for l in realize(code, var)]
    segs = [(k, a, b) for k, l in enumerate(lines) for a, b in zip(l, l[1:])]
    ink = sum(math.dist(a, b) for _, a, b in segs)
    gap = math.inf
    for i in range(len(segs)):
        for j in range(i + 1, len(segs)):
            if segs[i][0] == segs[j][0]:
                continue
            d = _seg_dist(segs[i][1], segs[i][2], segs[j][1], segs[j][2])
            if d > 1e-6:
                gap = min(gap, d)
    return gap, ink / (w * h)


def crowd_limits(letter_codes, aspect=.75):
    """Limits from the onset letters themselves: ink density <= their median x CROWD_DENS (env, default 1), smallest
    gap >= their smallest gap x CROWD_GAP (env, default .8)."""
    import numpy as np
    m = [crowding(c, aspect, 1.) for c in letter_codes]
    dens = float(np.median([d for _, d in m])) * float(os.environ.get("CROWD_DENS", 1.))
    gap = min(g for g, _ in m) * float(os.environ.get("CROWD_GAP", .8))
    return gap, dens


# ---- implicit crowding (user, 2026-12-08: "the bitstream should account for crowding implicitly"): every slot has
# its own frame whose resolution follows from its size. A stem position exists only if the stems are at least GAP
# apart (positions per axis = floor(extent / GAP) + 1, at most 3: L C R / T M B; one position = the centre line); a
# diagonal exists only if it meets stems and bars at >= MIN_ANGLE (in a narrow slot it would lie along the stems).
# A crowded form cannot be written, and the slot's bits are its capacity. GAP defaults to .8 of the smallest gap of
# the letter frame (.375 letter heights between L and C at width .75): .3.
GAP = float(os.environ.get("SLOT_GAP", .3))
MIN_ANGLE = math.radians(float(os.environ.get("MIN_ANGLE", 30)))


# slots of a block (letter, medial, coda) stand GAP apart too (user, 2026-12-08: crowding between medials and complex
# letters: at .2 / .12 a letter's right-hand strokes crowded the medial's and the coda's left-hand ones)
SLOT_SEP = float(os.environ.get("SLOT_SEP", GAP))


def slot_names(w, h, gap=GAP, min_angle=MIN_ANGLE):
    """Feature names a w x h slot (letter heights) can hold without crowding."""
    def axis(n, names):
        k = min(3, int(n / gap + 1e-9) + 1)
        return {3: names, 2: [names[0], names[2]], 1: [names[1]]}[k]
    ok = set(axis(w, ["L", "C", "R"]) + axis(h, ["T", "M", "B"]))
    if min(math.atan2(w, h), math.atan2(h, w)) >= min_angle - 1e-9:
        ok |= {"P", "N"}
    return [f for f in NAMES if f[0] in ok]


# narrow letters (user, 2026-12-08: "could common onsets also be narrower"): a code whose features all fit the frame
# of a NARROW_W-wide slot (implicit crowding: two stem positions >= GAP apart, no diagonal below MIN_ANGLE) may be
# drawn narrow; the drawing is marked by a trailing "~" on the code. Width is a drawing choice, never a bit: a code
# and its narrow drawing are 0 bits apart (so never both letters); the reader judges the narrow drawing at its width.
NARROW = os.environ.get("NARROW", "1") == "1"
NARROW_W = float(os.environ.get("NARROW_W", .45))


def narrow_ok(code):
    feats = parse(code) if isinstance(code, str) else list(code)
    if FRAME in QUAD_FRAMES:                          # all strokes keep the gap and the angle at the narrow width
        return NARROW and _quad_valid([f for f in feats if f != "@"], GAP, MIN_ANGLE, NARROW_W)
    frame = set(slot_names(NARROW_W, 1.))
    return NARROW and all(f in frame or f in CORNER_OF for f in feats)


def width_of(code):
    """Drawn width (letter heights) of a code: NARROW_W when marked "~", else ASPECT."""
    return NARROW_W if isinstance(code, str) and code.endswith("~") else ASPECT
