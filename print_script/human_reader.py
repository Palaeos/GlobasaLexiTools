# The human letter-identification reader (moved out of grammar_preview.py, 2026-12-07, so other optimisers can
# use it without running the preview): located features (Fiset et al. 2008; Wiley et al. 2016) on a pixel grid,
# compared upright, turned, quarter-turned and mirrored, calibrated on Latin lowercase to 1% error.
# Use: import human_reader as HR; HR.struct_desc(lines, w, h), HR.struct_conf(S_, lines, w, h).
import math
import os
import sys

import numpy as np
import scipy.stats
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pixel_lib as PL

CW, CH = 9, 12                 # consonant cell in screen pixels (about 16 px/em), as in grammar_preview.py

# ---------------- the human letter-identification reader ----------------
# Letter similarity as humans identify letters (user: remove readers whose letter perception differs from
# humans'). Pelli et al. (2006): people do not template-match (ideal observers do); they detect a handful of
# features and decide from those. The features measured to matter (Fiset et al. 2008, Bubbles; the "ten
# features" of Wiley et al. 2016): lines by orientation (horizontal, vertical, two slants), curves by the side
# they open to (left, right, up, down), terminations (free line ends: the most important) and intersections
# (where strokes meet, cross, or turn sharply). Each feature is located on a 3 x 3 grid of positions (top /
# middle / bottom x left / centre / right; Gaussian, sigma .25, so position is tolerant). Terminations and
# intersections are weighted up (Fiset: terminations first). Turns and mirrors are applied to the strokes.
# Identification error: union bound under independent feature noise, calibrated so Latin lowercase (DejaVu
# Sans skeletons) has 1% error.
FEATURE_W = {"lines": 1., "curves": 1., "terminations": 1.5, "intersections": 1.2}
if os.environ.get("FEAT_INTER"):         # check (2026-12-28): weight of corners / junctions, which count in full however small; noise is recalibrated
    FEATURE_W["intersections"] = float(os.environ["FEAT_INTER"])
CURVE_TURN = math.radians(4)             # turning per .05 step above which a stretch counts as curved (radius < ~.7)


def _resample_line(l, step=.05):
    p = np.array(l, dtype=float)
    if len(p) == 1:
        return p
    seg = np.linalg.norm(np.diff(p, axis=0), axis=1)
    sc = np.concatenate([[0], np.cumsum(seg)])
    if sc[-1] < 1e-9:
        return p[:1]
    u = np.linspace(0, sc[-1], max(2, int(sc[-1] / step) + 1))
    p = np.stack([np.interp(u, sc, p[:, 0]), np.interp(u, sc, p[:, 1])], 1)
    if len(p) > 4:                                                        # light smoothing (skeleton polygons)
        p[1:-1] = (p[:-2] + 2 * p[1:-1] + p[2:]) / 4
    return p


# the reader sees letters as rendered (user: squashed letters are not distinct): features are located in
# SCREEN PIXELS of the letter's zone, on a fixed grid of GRID_PX cells with GRID_SIGMA px position tolerance,
# lengths count in pixels; a letter squashed into a flat zone has its features in one or two rows
GRID_PX, GRID_SIGMA = 4., 2.


GRID_PITCH = GRID_SIGMA / 2               # sampling pitch: the 2 px tolerance sampled at Nyquist


def _grid(gw, gh):
    """Nodes every GRID_PITCH px. The tolerance is GRID_SIGMA screen px (the reader's acuity); sampling it only every
    GRID_PX px aliased: the node count jumped with the size, so error went up and down as letters shrank, for Latin too
    (2026-12-07, minimum-legible-size ladder). Descriptors are scaled by GRID_PITCH / GRID_PX, so distances keep the
    units of the old 4 px grid (a sum became an integral). Anchored on the canvas centre at exactly GRID_PITCH and
    reaching 3 GRID_SIGMA past every edge (2026-12-08): nodes only inside the box cut the blobs of ink near its edge
    (marks 1.5 px from a block's edge lost weight that a taller blank zone gave back, +10% info), and nodes
    stretched to fill the box shifted against the letter as the box grew (aliasing)."""
    kx = int((gw / 2 + 3 * GRID_SIGMA) // GRID_PITCH)
    ky = int((gh / 2 + 3 * GRID_SIGMA) // GRID_PITCH)
    xs = gw / 2 + GRID_PITCH * np.arange(-kx, kx + 1)
    ys = gh / 2 + GRID_PITCH * np.arange(-ky, ky + 1)
    return np.array([(x, y) for y in ys for x in xs])


def _splat(points, grid, weights=None):
    if not len(points):
        return np.zeros(len(grid))
    P = np.array(points)
    k = np.exp(-((P[:, None] - grid[None]) ** 2).sum(-1) / (2 * GRID_SIGMA ** 2))
    return (k * (np.ones(len(P)) if weights is None else np.array(weights))[:, None]).sum(0)


# ---- solid blobs (user 2026-12-09: a filled dot is ONE blob, not a set of ring strokes). A blob is written in a glyph's
# line list as a line of n >= 3 IDENTICAL points (x, y): its radius in letter heights is (n - 2) / 100 (survives every
# point transform, mirror and turn). The reader treats it as an isotropic, energy-only response: no curves, no
# terminations, no intersections, but equal weight in all four line-orientation channels at its centre (the
# orientation-averaged response of a centre-surround / DoG "blob" detector: Marr & Hildreth 1980; blob detection in
# early vision, Lindeberg 1998; V1 cells for dots/spots, Hubel & Wiesel; radiating-ink "energy" channels as in the
# Gabor-energy models of letter perception, Watson & Ahumada 2005). CALIBRATION: the weight per orientation channel is
# BLOB_NORM x (ink area / area of a pen-width dot), BLOB_NORM = 1.5 / 2 so that a blob of the pen dot's own area has the
# descriptor norm of the old pen-width dot (a 1-point line = a termination, weight 1.5; 4 equal channels have norm
# 2 x weight). The pen-width dot itself is untouched by this code path. Linear in area (no saturation).
BLOB_PW = 1.                    # pen width, px
BLOB_NORM = .75


def is_blob(l):
    return len(l) >= 3 and all(tuple(q) == tuple(l[0]) for q in l)


def blob_radius(l):
    return (len(l) - 2) / 100.


def split_blobs(lines):
    """(plain lines, [(x, y, R letter heights)])."""
    plain, blobs = [], []
    for l in lines:
        if is_blob(l):
            blobs.append((float(l[0][0]), float(l[0][1]), blob_radius(l)))
        else:
            plain.append(l)
    return plain, blobs


def blob_vec(blobs, w, h, gw=None, gh=None):
    """The descriptor contribution of blobs (see above): equal weight in the 4 line-orientation channels (length d = 10 x nodes)."""
    grid = _grid(gw or w, gh or h)
    out = np.zeros(10 * len(grid), np.float32)
    if not blobs:
        return out
    yf = Y_FRAC
    scale = np.array([w, h * yf], dtype=float)
    pts = [np.array([x, y / yf]) * scale for x, y, _ in blobs]
    wts = [BLOB_NORM * math.pi * (r * h * yf) ** 2 / (math.pi * (BLOB_PW / 2) ** 2) for _, _, r in blobs]
    one = FEATURE_W["lines"] * _splat(pts, grid, wts) * (GRID_PITCH / GRID_PX)
    for b_ in range(4):
        out[b_ * len(grid):(b_ + 1) * len(grid)] = one
    return out


def struct_desc(lines, w=CW, h=CH, gw=None, gh=None):
    """Ten located features of a letter (see above) on the pixel grid of a w x h px zone (gw x gh: a common
    canvas for letters of different widths). Blob lines (see above) add their isotropic energy."""
    lines, blobs = split_blobs(lines)
    bv = blob_vec(blobs, w, h, gw, gh) if blobs else 0.
    return _struct_desc(lines, w, h, gw, gh) + bv


def _struct_desc(lines, w=CW, h=CH, gw=None, gh=None):
    grid = _grid(gw or w, gh or h)
    if Y_FRAC != 1.:                                   # y in letter heights (see Y_FRAC)
        h = h * Y_FRAC
        lines = [[(x, y / Y_FRAC) for x, y in l] for l in lines]
    scale = np.array([w, h], dtype=float)
    L_ = [_resample_line(l) for l in lines if len(l)]
    ends, inter = [], []
    line_pts = [[] for _ in range(4)]
    line_w = [[] for _ in range(4)]
    curve_pts = [[] for _ in range(4)]
    curve_w = [[] for _ in range(4)]
    for i, p in enumerate(L_):
        others = np.concatenate([q for j, q in enumerate(L_) if j != i]) if len(L_) > 1 else np.zeros((0, 2))
        if len(p) == 1:                                                   # a dot: a termination
            ends.append(p[0])
            continue
        for k_end, idx in ((0, slice(4, None)), (-1, slice(None, -4))):
            e = p[k_end]
            near = np.concatenate([others, p[idx]]) if len(p) > 8 else others
            dmin = np.sqrt(((near - e) ** 2).sum(1)).min() if len(near) else 9
            (ends if dmin > .08 else inter).append(e)
        if len(L_) > 1:
            d = np.sqrt(((p[:, None] - others[None]) ** 2).sum(-1))
            inter += [p[a_] for a_, _ in zip(*np.nonzero(d < .04))]
        v = np.diff(p, axis=0)
        ln = np.linalg.norm(v * scale, axis=1)                            # segment lengths in pixels
        th = np.arctan2(v[:, 1], v[:, 0])
        turn = np.zeros(len(th))
        if len(th) > 1:
            t = (np.diff(th) + np.pi) % (2 * np.pi) - np.pi
            turn[1:] += t / 2
            turn[:-1] += t / 2
        for k in range(1, len(th) - 2):                                   # sharp turns are intersections (L)
            t2 = abs((th[k + 1] - th[k - 1] + np.pi) % (2 * np.pi) - np.pi)
            if t2 > math.radians(50):
                inter.append(p[k + 1])
        mid = (p[1:] + p[:-1]) / 2
        for k in range(len(th)):
            if abs(turn[k]) < CURVE_TURN:                                 # a line: orientation, axial
                b_ = int(round(((th[k] % np.pi) / (np.pi / 4)))) % 4
                line_pts[b_].append(mid[k])
                line_w[b_].append(ln[k])
            else:                                                         # a curve: the side it opens to
                n = th[k] + np.sign(turn[k]) * np.pi / 2
                b_ = int(round((n % (2 * np.pi)) / (np.pi / 2))) % 4
                curve_pts[b_].append(mid[k])
                curve_w[b_].append(ln[k])

    def merge(pts):
        out = []
        for q in pts:
            if all(np.hypot(*(q - r)) > .12 for r in out):
                out.append(q)
        return out
    px = lambda pts: [np.asarray(q) * scale for q in pts]
    parts = []
    for b_ in range(4):
        parts.append(FEATURE_W["lines"] * _splat(px(line_pts[b_]), grid, [l_ / 4 for l_ in line_w[b_]]))
    for b_ in range(4):
        parts.append(FEATURE_W["curves"] * _splat(px(curve_pts[b_]), grid, [l_ / 4 for l_ in curve_w[b_]]))
    parts += [FEATURE_W["terminations"] * _splat(px(merge(ends)), grid),
              FEATURE_W["intersections"] * _splat(px(merge(inter)), grid)]
    return (np.concatenate(parts) * (GRID_PITCH / GRID_PX)).astype(np.float32)


def line_transforms(lines):
    """(lines, weight) as the reader compares them: as is, turned 180 deg (twice: both reading directions of
    boustrophedon), quarter turns, mirrors at MIRROR_W (unit box)."""
    f = lambda fn: [[fn(x, y) for x, y in l] for l in lines]
    yf = Y_FRAC                       # quarter turns on the letter box (centred), not the canvas (see Y_FRAC)
    return [(lines, 1.), (f(lambda x, y: (1 - x, 1 - y)), 2.), (f(lambda x, y: (.5 - (y - .5) / yf, .5 + (x - .5) * yf)), 1.),
            (f(lambda x, y: (.5 + (y - .5) / yf, .5 + (.5 - x) * yf)), 1.), (f(lambda x, y: (1 - x, y)), MIRROR_W),
            (f(lambda x, y: (x, 1 - y)), MIRROR_W)]


def _fast():
    """globasa_fast (Rust reader) or None; fast_ext prints "(fallback: ...)" once when it is not built."""
    if os.path.dirname(os.path.dirname(os.path.abspath(__file__))) not in sys.path:
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from fast_ext import fast
    return fast if fast is not None and hasattr(fast, "reader_conf") else None


# letter height / glyph box height (2026-12-08): a block canvas holds mark zones above / below the letter; the
# reader's thresholds are in box units, so blank zones shrank them (a taller canvas scored +5 bits per fixation).
# Callers drawing blocks set Y_FRAC = 1 / (canvas rows); 1 = the box is the letter (Latin, all calibrations)
Y_FRAC = 1.


def _params():
    p = [FEATURE_W["lines"], FEATURE_W["curves"], FEATURE_W["terminations"], FEATURE_W["intersections"],
         float(CURVE_TURN), GRID_SIGMA, GRID_PITCH, GRID_PX]
    return p + [float(Y_FRAC)] if Y_FRAC != 1. else p


def _tuples(lines):
    """Lines for the Rust reader: blobs are left out (added in Python, see blob_vec; callers use desc_with_blobs)."""
    return [[(float(x), float(y)) for x, y in l] for l in lines if not is_blob(l)]


def desc_with_blobs(fast, lines, w, h, gw, gh, params):
    """One descriptor via the Rust reader plus the blob energy (Python)."""
    plain, blobs = split_blobs(lines)
    d = np.asarray(fast.reader_desc(_tuples(plain), float(w), float(h), float(gw), float(gh), params), np.float32)
    return d + blob_vec(blobs, w, h, gw, gh) if blobs else d


def confusion(ls_list, sizes, gw, gh, cx=None, noise=None, force_python=False):
    """(n, n) reader confusion, NOT symmetrised: M[i, j] = sum over transforms t of weight_t x
    Phi(-|S_i - desc(t(glyph j))| / (2 noise sqrt((cx_i + cx_j) / 2))), each glyph in its own w x h zone of a
    common gw x gh canvas. cx: complexity per glyph (1 = Latin lowercase; Pelli et al. 2006), default all 1.
    Rust (globasa_fast.reader_conf) when built, else this Python (the reference)."""
    noise = noise or HUMAN_NOISE
    n = len(ls_list)
    cx = np.ones(n) if cx is None else np.asarray(cx, float)
    tw = [wgt for _, wgt in line_transforms([[(0., 0.), (1., 1.)]])]
    fast = None if force_python or any(is_blob(l) for ls in ls_list for l in ls) else _fast()   # blobs: Python reader
    if fast is not None and len(tw) == 6:
        m = fast.reader_conf([_tuples(l) for l in ls_list], [(float(w_), float(h_)) for w_, h_ in sizes],
                             float(gw), float(gh), [float(c) for c in cx], [float(t) for t in tw], float(noise),
                             _params())
        return np.asarray(m).reshape(n, n)
    S = np.stack([struct_desc(l, w_, h_, gw, gh) for l, (w_, h_) in zip(ls_list, sizes)])
    M = np.zeros((n, n))
    for j, (ls, (w_, h_)) in enumerate(zip(ls_list, sizes)):
        nz = noise * np.sqrt((cx + cx[j]) / 2)
        for t, wgt in line_transforms(ls):
            if wgt:
                M[:, j] += wgt * scipy.stats.norm.cdf(-np.sqrt(((S - struct_desc(t, w_, h_, gw, gh)) ** 2).sum(1))
                                                      / (2 * nz))
    return M


def check_fast(n=40, seed=0):
    """Rust reader vs this Python on random glyphs (lines, dots, curves) and the essence letters: max abs diff."""
    rng = np.random.default_rng(seed)
    gl = []
    for _ in range(n):
        g = []
        for _ in range(rng.integers(1, 4)):
            k = rng.integers(1, 6)
            g.append([tuple(map(float, p)) for p in rng.random((k, 2)).round(2)])
        gl.append(g)
    th = np.linspace(0, 2 * np.pi, 25)
    gl.append([[(float(.5 + .5 * np.cos(t)), float(.5 + .5 * np.sin(t))) for t in th]])        # a ring (curves)
    sizes = [(float(rng.integers(3, 12)), float(rng.integers(5, 16))) for _ in gl]
    gw, gh = max(s[0] for s in sizes), max(s[1] for s in sizes)
    cx = rng.random(len(gl)) + .5
    out = {}
    for ct in (CURVE_TURN, math.inf):
        global_ct = globals()["CURVE_TURN"]
        globals()["CURVE_TURN"] = ct
        try:
            a = confusion(gl, sizes, gw, gh, cx)
            b = confusion(gl, sizes, gw, gh, cx, force_python=True)
            d = np.array([np.abs(_fast().reader_desc(_tuples(g), s[0], s[1], gw, gh, _params())
                                 - struct_desc(g, s[0], s[1], gw, gh)).max() for g, s in zip(gl, sizes)])
        finally:
            globals()["CURVE_TURN"] = global_ct
        out[f"curve_turn={ct:.3f}"] = {"conf_max_abs": float(np.abs(a - b).max()), "conf_max": float(b.max()),
                                       "desc_max_abs": float(d.max())}
    return out


def struct_conf(S_, lines, w=CW, h=CH, noise=None):
    """(n,) confusion of letters with descriptors S_ (n, d) with one letter given by its strokes, all in a
    w x h px zone."""
    noise = noise or HUMAN_NOISE
    out = np.zeros(len(S_))
    for t, wgt in line_transforms(lines):
        out += wgt * scipy.stats.norm.cdf(-np.sqrt(((S_ - struct_desc(t, w, h)) ** 2).sum(1)) / (2 * noise))
    return out


def latin_skeleton_lines(px=64, screen=16):
    """Latin lowercase skeletons (DejaVu Sans) and each letter's size in screen px at `screen` px/em."""
    fpath = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    f = ImageFont.truetype(fpath, px)
    asc, desc = f.getmetrics()
    out = []
    for ch in "abcdefghijklmnopqrstuvwxyz":
        wd = max(8, int(math.ceil(f.getlength(ch))))
        im = Image.new("L", (wd, asc + desc), 0)
        ImageDraw.Draw(im).text((0, 0), ch, fill=255, font=f)
        out.append((PL.skeleton_lines(PL.zhang_suen(np.asarray(im) > 127)), wd * screen / px, (asc + desc) * screen / px))
    return out


MIRROR_W = float(os.environ.get("PREVIEW_MIRROR_W", .5))
_lat_sk = latin_skeleton_lines()
_gw, _gh = max(w_ for _, w_, _ in _lat_sk), max(h_ for _, _, h_ in _lat_sk)
_Sl = np.stack([struct_desc(l, w_, h_, _gw, _gh) for l, w_, h_ in _lat_sk])
_Dl = np.sqrt(((_Sl[:, None] - _Sl[None]) ** 2).sum(-1))
np.fill_diagonal(_Dl, np.inf)
_lo, _hi = 1e-4, 1e4
for _ in range(60):
    _mid = math.sqrt(_lo * _hi)
    _err = np.mean(np.minimum(1, scipy.stats.norm.cdf(-_Dl / (2 * _mid)).sum(1)))
    _lo, _hi = (_mid, _hi) if _err < .01 else (_lo, _mid)
HUMAN_NOISE = _lo
print(f"human feature reader calibrated on Latin lowercase (1% error): noise {HUMAN_NOISE:.4f}", flush=True)


def distinct_lines(la, lb, w=CW, h=CH):
    """Human-reader confusion of two letters given by their strokes, in a w x h px zone."""
    return float(struct_conf(struct_desc(la, w, h)[None], lb, w, h)[0])
