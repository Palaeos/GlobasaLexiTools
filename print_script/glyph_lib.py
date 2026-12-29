# Glyph geometry, rendering and the V1-like observer for the Globasa print script (no side effects
# beyond loading torch and shorthand_geometry): PARAMS, the 3x3 node grid and stroke primitives, the
# candidate shape pool, writing time, polylines and segments, SDF rendering, the Gabor bank and pooled
# features, perimetric complexity, loop/blob tests. glyph_pool.py builds the cached tables from it;
import itertools
import json
import math
import os
import sys

import numpy as np
import scipy.ndimage
import torch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blockgram as B
sys.path.insert(0, B.ROOT)
os.chdir(B.ROOT)                   # shorthand_geometry reads its JSON by relative path
import shorthand_geometry as SG
import topo

CACHE = os.path.join(B.ROOT, "print_script", "cache")
PARAMS = {
    "px": 48, "pen": 0.07, "soft": 0.012, "max_strokes": 2,      # at most 2 segments (user)
    # a glyph must span its whole slot in at least one direction: no corner fragments that differ
    # only by position, no filled blobs (small closed triangles) that game perimetric complexity
    "min_extent": 1.0,
    # dots (at any of the 9 nodes) and small marks (1-2 strokes not spanning the slot) are fair game for
    # vowels and reduced consonants (user), not for onsets (problem.py bans them there)
    "small_max_strokes": 2,
    "sweeps": (90, -90, 180, -180), "max_curved_in_3": 1, "arc_steps": 8,
    # strokes of Katakana, Hiragana and Hangul (user): sweeps, hooks, ticks (prim_points)
    "kana_hangul_strokes": True, "sweep_bulge": .3, "hook_len": .22, "tick_len": .28,
    # each consonant at most two pen strokes (user); applied to every candidate glyph
    "max_pen_strokes": 2,
    "pool_max": 5500,         # memory: tables grow with the square (membudget.py checks)
    # slot boxes in block units (x0, y0, x1, y1), y down
    "boxes": {"onset": (0.06, 0.06, 0.44, 0.68), "medial": (0.06, 0.78, 0.44, 0.94),
              "vowel": (0.56, 0.06, 0.94, 0.44), "final": (0.56, 0.56, 0.94, 0.94),
              "half": (0.06, 0.06, 0.44, 0.94)},
    "cycles_per_block": (3, 5, 8), "orientations": 8, "pool_stride": 4,
    "corner_ms": 40, "lift_ms": 200,
    # a loop must keep an open counter in its slot: hole area >= (min_counter_pens x pen)^2
    "min_counter_pens": 1.5,
}
# A layout chosen by layout_search.py (PRINT_SCRIPT_LAYOUT=<layout json>): each slot's box takes that
# layout's zone SIZE (less the gutter), centred in the em canvas as in the layout search's tables; the
# real positions are used by render_sample.py. The layout is part of PARAMS, so its tables are cached
# separately. Without the variable the hand-made boxes above are used.
if os.environ.get("PRINT_SCRIPT_LAYOUT"):
    with open(os.environ["PRINT_SCRIPT_LAYOUT"], encoding="utf8") as _fh:
        _layout = json.load(_fh)
    for _part, (_x0, _y0, _x1, _y1) in _layout["zones"].items():
        _w, _h = _x1 - _x0 - _layout["gutter"], _y1 - _y0 - _layout["gutter"]
        PARAMS["boxes"][_part] = (.5 - _w / 2, .5 - _h / 2, .5 + _w / 2, .5 + _h / 2)
    PARAMS["layout"] = _layout
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
torch.set_grad_enabled(False)

NODES = [(x, y) for y in (0, .5, 1) for x in (0, .5, 1)]


def arc_points(a, b, sweep, steps):
    """Points along the stroke from node a to node b; sweep 0 = straight, else a circular arc
    turning |sweep| degrees, bulging to one side (sign)."""
    (ax, ay), (bx, by) = NODES[a], NODES[b]
    if sweep == 0:
        return [(ax, ay), (bx, by)]
    chord = math.hypot(bx - ax, by - ay)
    half = math.radians(abs(sweep) / 2)
    r = chord / (2 * math.sin(half))
    ux, uy = (bx - ax) / chord, (by - ay) / chord
    h = r * math.cos(half) * (1 if sweep > 0 else -1)
    cx, cy = (ax + bx) / 2 - uy * h, (ay + by) / 2 + ux * h
    a0, a1 = math.atan2(ay - cy, ax - cx), math.atan2(by - cy, bx - cx)
    d = (a1 - a0) % (2 * math.pi)
    if sweep < 0:
        d -= 2 * math.pi
    if abs(abs(d) - math.radians(abs(sweep))) > 1e-6:
        d = d - 2 * math.pi if d > 0 else d + 2 * math.pi
    return [(cx + r * math.cos(a0 + d * i / steps), cy + r * math.sin(a0 + d * i / steps))
            for i in range(steps + 1)]


def prim_points(prim, steps):
    """Points along a primitive (a, b, kind): kind 0 straight, +-90/+-180 circular arcs (arc_points),
    "sA+-"/"sB+-" sweeps (quadratic curve bulging near the start / the end, like the strokes of
    ノ ㇏ し つ), "hk+-" a straight line ending in a short flick (亅 ㇁), "tk0".."tk7" a short tick from
    node a in direction 45 x digit degrees (、 the top of ㅎ the dots of ツ; b == a, off-grid end)."""
    a, b, kind = prim
    if not isinstance(kind, str):
        return arc_points(a, b, kind, steps)
    (ax, ay), (bx, by) = NODES[a], NODES[b]
    if kind.startswith("tk"):
        ang = math.radians(45 * int(kind[2:]))
        return [(ax, ay), (ax + PARAMS["tick_len"] * math.cos(ang), ay + PARAMS["tick_len"] * math.sin(ang))]
    chord = math.hypot(bx - ax, by - ay)
    ux, uy = (bx - ax) / chord, (by - ay) / chord
    side = 1 if kind[-1] == "+" else -1
    if kind.startswith("hk"):                # flick: back and to one side, 135 degrees from the line
        ang = math.atan2(uy, ux) + side * math.radians(135)
        return [(ax, ay), (bx, by), (bx + PARAMS["hook_len"] * math.cos(ang), by + PARAMS["hook_len"] * math.sin(ang))]
    t0 = .25 if kind[1] == "A" else .75      # sweep: the bulge sits near the start (A) or the end (B)
    off = PARAMS["sweep_bulge"] * chord * side
    cx, cy = ax + t0 * (bx - ax) - uy * off, ay + t0 * (by - ay) + ux * off
    return [((1 - t) ** 2 * ax + 2 * (1 - t) * t * cx + t * t * bx,
             (1 - t) ** 2 * ay + 2 * (1 - t) * t * cy + t * t * by) for t in (i / steps for i in range(steps + 1))]


def off_grid_end(prim):
    """True when the primitive ends off the node grid (ticks, hook flicks): a free stroke end."""
    return isinstance(prim[2], str) and prim[2][:2] in ("tk", "hk")


def _in_box(pts):
    return all(-1e-6 <= x <= 1 + 1e-6 and -1e-6 <= y <= 1 + 1e-6 for x, y in pts)


def primitives():
    out = []
    for a, b in itertools.combinations(range(9), 2):
        dx, dy = abs(NODES[a][0] - NODES[b][0]), abs(NODES[a][1] - NODES[b][1])
        neighbours = max(dx, dy) == .5
        if neighbours:
            out.append((a, b, 0))
        if neighbours or (dx, dy) in ((1, 0), (0, 1)):
            for sw in PARAMS["sweeps"]:
                if _in_box(arc_points(a, b, sw, PARAMS["arc_steps"])):
                    out.append((a, b, sw))
        if PARAMS["kana_hangul_strokes"]:
            chord = math.hypot(dx, dy)
            if .7 < chord < 1.5:                                         # sweeps: diagonal and longer
                for kind in ("sA+", "sA-", "sB+", "sB-"):                # one direction: b->a repeats them
                    p = (a, b, kind)
                    if _in_box(prim_points(p, PARAMS["arc_steps"])):
                        out.append(p)
            if (dx, dy) in ((1, 0), (0, 1)):                             # hooks on two-step lines
                for p in ((a, b, "hk+"), (a, b, "hk-"), (b, a, "hk+"), (b, a, "hk-")):
                    if _in_box(prim_points(p, PARAMS["arc_steps"])):
                        out.append(p)
    if PARAMS["kana_hangul_strokes"]:
        for a in range(9):                                               # ticks from every node
            for d in range(8):
                p = (a, a, f"tk{d}")
                if _in_box(prim_points(p, PARAMS["arc_steps"])):
                    out.append(p)
    return out


PRIMS = primitives()
POLY = [prim_points(p, PARAMS["arc_steps"]) for p in PRIMS]


def shapes():
    """Blank, a dot at each node, connected primitive sets of 1..max_strokes spanning the box in one
    direction, then small ones (1..small_max_strokes strokes, not spanning it)."""
    out = [()] + [("dot", v) for v in range(9)]
    small = []
    for k in range(1, PARAMS["max_strokes"] + 1):
        for combo in itertools.combinations(range(len(PRIMS)), k):
            if k == 3 and (sum(PRIMS[e][2] != 0 for e in combo) > PARAMS["max_curved_in_3"]
                           or any(isinstance(PRIMS[e][2], str) for e in combo)):
                continue                     # sweeps, hooks and ticks only in 1-2 stroke shapes
            nodes = [{PRIMS[e][0], PRIMS[e][1]} for e in combo]
            reached, frontier = {0}, [0]
            while frontier:
                i = frontier.pop()
                for j in range(k):
                    if j not in reached and nodes[j] & nodes[i]:
                        reached.add(j)
                        frontier.append(j)
            if len(reached) < k or pen_strokes(combo) > PARAMS["max_pen_strokes"]:
                continue
            pts = [q for e in combo for q in POLY[e]]
            xs, ys = [q[0] for q in pts], [q[1] for q in pts]
            if max(max(xs) - min(xs), max(ys) - min(ys)) >= PARAMS["min_extent"] - 1e-6:
                out.append(combo)
            elif k <= PARAMS["small_max_strokes"]:
                small.append(combo)
    # cap the pool (pairwise tables grow with its square): keep the blank, the dots, every shape of
    # straight lines and arcs (the earlier pool) and every single new stroke (so the whole vocabulary
    # stays available); fill the rest with the least-ink combinations that use sweeps, hooks or ticks
    def ink(combo):
        return sum(math.dist(p, q) for e in combo for p, q in zip(POLY[e], POLY[e][1:]))
    every = out + small
    def new(c):
        return c and c[0] != "dot" and any(isinstance(PRIMS[e][2], str) for e in c)
    keep = [c for c in every if not new(c) or len(c) == 1]
    extra = sorted((c for c in every if new(c) and len(c) > 1), key=ink)
    return keep + extra[:max(0, PARAMS["pool_max"] - len(keep))]


def is_dot(shape):
    return bool(shape) and shape[0] == "dot"


def is_small(shape):
    """Dots and marks that do not span the slot (only vowels and reduced consonants may use them)."""
    if not shape:
        return False
    if is_dot(shape):
        return True
    pts = [q for e in shape for q in POLY[e]]
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    return max(max(xs) - min(xs), max(ys) - min(ys)) < PARAMS["min_extent"] - 1e-6


def pen_lifts_and_time(shape):
    if not shape:
        return 0, 0.
    if is_dot(shape):
        return 0, 60.                   # a tap (fallback: dots are not in the Cao & Zhai line model)
    strokes = pen_strokes(shape)
    t = 0.
    for e in shape:
        a, b, kind = PRIMS[e]
        pts = POLY[e]
        (ax, ay), (bx, by) = pts[0], pts[-1] if not off_grid_end(PRIMS[e]) or kind[:2] == "tk" else pts[1]
        d = math.degrees(math.atan2(-(by - ay), bx - ax)) % 360     # counterclockwise from east, y up
        chord = math.hypot(bx - ax, by - ay)
        if isinstance(kind, str) and kind[0] == "s":                 # sweep: timed as a 60-degree arc
            sweep = 60 if kind[-1] == "+" else -60                   # (fallback: no sweep in the model)
        elif isinstance(kind, str):
            sweep = 0
        else:
            sweep = kind
        t += SG.stroke_time((d, chord, -sweep))                      # y down here: sense flips
        if isinstance(kind, str) and kind[:2] == "hk":               # the flick: a short line + corner
            t += SG.stroke_time((d, PARAMS["hook_len"], 0)) + PARAMS["corner_ms"]
    t += PARAMS["corner_ms"] * (len(shape) - strokes) + PARAMS["lift_ms"] * (strokes - 1)
    return strokes - 1, t


def pen_strokes(shape):
    """Pen strokes of a connected shape: odd-degree vertices / 2 (at least 1); a tick's tip and a
    hook's flick are free stroke ends."""
    if not shape or is_dot(shape):
        return 1 if shape else 0
    degree = [0] * 9
    free = 0
    for e in shape:
        a, b, kind = PRIMS[e]
        if isinstance(kind, str) and kind[:2] == "tk":
            degree[a] += 1
            free += 1
        else:
            degree[a] += 1
            degree[b] += 1
            if isinstance(kind, str) and kind[:2] == "hk":
                degree[b] += 1                                       # the line goes on into the flick
                free += 1
    return max(1, (sum(v % 2 for v in degree) + free) // 2)


def polylines(shape):
    """Unit-box polylines of a shape (render_sample.py draws these)."""
    if is_dot(shape):
        return [[tuple(NODES[shape[1]])]]
    return [POLY[e] for e in shape]


def segments_from_lines(lines, box, rotate):
    """Segments (x0, y0, x1, y1) in block units of unit-box polylines placed in a slot box, optionally
    turned 180 degrees in the box; a one-point line is a dot (zero-length segment)."""
    x0, y0, x1, y1 = box
    def place(p):
        x, y = (1 - p[0], 1 - p[1]) if rotate else p
        return x0 + x * (x1 - x0), y0 + y * (y1 - y0)
    out = []
    for line in lines:
        pts = [place(p) for p in line]
        out += [pts[0] + pts[0]] if len(pts) == 1 else [p + q for p, q in zip(pts, pts[1:])]
    return out


def segments(shape, box, rotate):
    """Segments of a pool shape in a slot box (see segments_from_lines)."""
    return segments_from_lines(polylines(shape), box, rotate)


def render(seg_lists, batch=256):
    """(G, px, px) float32 ink images from per-glyph segment lists (blank = no segments)."""
    px = PARAMS["px"]
    S = max(1, max(len(s) for s in seg_lists))
    c = (torch.arange(px, dtype=torch.float32) + .5) / px
    P = torch.stack(torch.meshgrid(c, c, indexing="xy"), -1).reshape(-1, 2)         # (N, 2) x, y
    out = []
    for i in range(0, len(seg_lists), batch):
        chunk = seg_lists[i:i + batch]
        segs = torch.full((len(chunk), S, 4), float("nan"))
        for j, s in enumerate(chunk):
            if s:
                segs[j, :len(s)] = torch.tensor(s)
        A, Bp = segs[..., None, :2], segs[..., None, 2:]                            # (b, S, 1, 2)
        AB = Bp - A
        t = (((P - A) * AB).sum(-1) / (AB * AB).sum(-1).clamp_min(1e-9)).clamp(0, 1)
        dist = torch.nan_to_num((P - (A + t[..., None] * AB)).norm(dim=-1), nan=9.).amin(1)
        out.append(torch.sigmoid((PARAMS["pen"] / 2 - dist) / PARAMS["soft"]).reshape(-1, px, px))
        del segs, A, Bp, AB, t, dist
    return torch.cat(out)


def loop_count(shape):
    g = topo.graph(list(shape), PRIMS)
    return 0 if g is None else len(g[1]) - g[0] + 1


def blobs(imgs, loops):
    """True where a shape with a loop shows no open counter at this slot's size (a lens of ink)."""
    min_area = (PARAMS["min_counter_pens"] * PARAMS["pen"] * PARAMS["px"]) ** 2
    out = []
    for img, lp in zip(imgs.numpy(), loops):
        if lp == 0:
            out.append(False)
            continue
        lab, n = scipy.ndimage.label(img < .5)
        edge = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])))
        holes = [np.sum(lab == i) for i in range(1, n + 1) if i not in edge]
        out.append(bool(not holes or max(holes) < min_area))
    return out


def gabor_bank():
    px = PARAMS["px"]
    n = 2 * px                                          # zero-padded FFT size
    f = torch.fft.fftfreq(n) * n / px                   # cycles per block
    fy, fx = torch.meshgrid(f, f, indexing="ij")
    bank = []
    for cyc in PARAMS["cycles_per_block"]:
        sigma_f = cyc * .35                             # about one-octave bandwidth
        for k in range(PARAMS["orientations"]):
            th = math.pi * k / PARAMS["orientations"]
            u0, v0 = cyc * math.cos(th), cyc * math.sin(th)
            # one-sided Gaussian in frequency = complex (even + odd phase) Gabor in space
            bank.append(torch.exp(-((fx - u0) ** 2 + (fy - v0) ** 2) / (2 * sigma_f ** 2)))
    return torch.stack(bank).to(DEVICE)                 # (F, n, n)


def features(imgs, bank, batch=256):
    """(G, dims) float32: pooled complex Gabor responses, each frequency band scaled to unit RMS."""
    px, n, st = PARAMS["px"], 2 * PARAMS["px"], PARAMS["pool_stride"]
    out = []
    for i in range(0, len(imgs), batch):
        x = torch.fft.fft2(imgs[i:i + batch].to(DEVICE), s=(n, n))                   # (b, n, n)
        r = torch.fft.ifft2(x[:, None] * bank[None])[..., :px, :px]                  # (b, F, px, px)
        r = torch.view_as_real(r).permute(0, 1, 4, 2, 3).reshape(len(x), -1, px, px)
        out.append(torch.nn.functional.avg_pool2d(r, st).reshape(len(x), -1).cpu())
        del x, r
    return torch.cat(out)


def complexity(imgs):
    """Perimetric complexity: perimeter^2 / ink area (Pelli et al. 2006), from the soft render."""
    gy = imgs[:, 1:, :-1] - imgs[:, :-1, :-1]
    gx = imgs[:, :-1, 1:] - imgs[:, :-1, :-1]
    perim = (gx ** 2 + gy ** 2).sqrt().sum((1, 2))
    ink = imgs.sum((1, 2))
    return torch.where(ink > 0, perim ** 2 / ink.clamp_min(1e-9), torch.zeros_like(ink))


