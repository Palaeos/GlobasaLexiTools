"""How natural a letter looks, measured the same way on real scripts and on code letters (user, 2026-12-08: "how
could the letters feel more natural?" -> "do 1+2+4"):
  1 pen strokes   the fewest pen movements that draw the skeleton (Euler: per connected piece max(1, odd nodes / 2))
  2 junctions     ends, L corners (turn >= L_TURN within +-TURN_WIN_REL x height: curves are not corners), T (3 branches) and X (>= 4) of the skeleton; real scripts have
                  many L and T, few X (Changizi, Zhang, Ye & Shimojo 2006, Am. Nat. 167: E117-139)
  4 ink           skeleton length / letter height (even texture: letters near the reference ink)
Every glyph is rasterized at RASTER_H px with stroke STROKE_REL x height, thinned (Zhang-Suen 1984, vectorized),
traced into a pixel graph, spurs shorter than SPUR_REL x height pruned; then counted. The reference: base letters of
REF_SCRIPTS (Noto / DejaVu fonts, OFL / free), each script weighted equally.

measure_lines(lines, w) -> dict for one drawing (unit frame, x over width w in letter heights);
reference() -> {"scripts": {...}, "mean": {...}, "sd": {...}} (cached in out/naturalness_ref.json);
costs(meas, ref) -> (pen, junction, ink) unary costs: pen strokes above the reference mean, the junction counts'
Poisson -log likelihood under the reference rates, the squared z of ink.
Run directly: writes the reference and prints it with the stats of the adopted letter sets.
"""
import json
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
RASTER_H = 64
STROKE_REL = float(os.environ.get("NAT_STROKE", .12))
SPUR_REL = float(os.environ.get("NAT_SPUR", .12))
L_TURN = math.radians(float(os.environ.get("NAT_L_TURN", 60)))
MERGE_X_REL = .45                     # acute crossings: T pairs closer than this may be one X (see graph_stats)
TURN_WIN_REL = .08                    # turning measured between points +-8% of the height along the skeleton
DP_EPS_REL = .04
KINDS = ("ends", "L", "T", "X")
NOTO = "/usr/share/fonts/truetype/noto/"
REF_SCRIPTS = {                      # name: (font, code points)
    "Latin": (NOTO + "NotoSans-Regular.ttf", range(0x61, 0x7B)),
    "Greek": (NOTO + "NotoSans-Regular.ttf", [c for c in range(0x3B1, 0x3CA) if c != 0x3C2]),
    "Cyrillic": (NOTO + "NotoSans-Regular.ttf", range(0x430, 0x450)),
    "Armenian": (NOTO + "NotoSansArmenian-Regular.ttf", range(0x561, 0x587)),
    "Georgian": (NOTO + "NotoSansGeorgian-Regular.ttf", range(0x10D0, 0x10F1)),
    "Hebrew": (NOTO + "NotoSansHebrew-Regular.ttf", range(0x5D0, 0x5EB)),
    "Devanagari": (NOTO + "NotoSansDevanagari-Regular.ttf", range(0x915, 0x93A)),
    "Ethiopic": (NOTO + "NotoSansEthiopic-Regular.ttf", range(0x1200, 0x1358, 8)),
    "Cherokee": (NOTO + "NotoSansCherokee-Regular.ttf", range(0x13A0, 0x13F5)),
    "Canadian syllabics": (NOTO + "NotoSansCanadianAboriginal-Regular.ttf", range(0x1401, 0x1550, 4)),
    "Tifinagh": (NOTO + "NotoSansTifinagh-Regular.ttf", range(0x2D30, 0x2D68)),
    "Runic": (NOTO + "NotoSansRunic-Regular.ttf", range(0x16A0, 0x16EB)),
    "Glagolitic": (NOTO + "NotoSansGlagolitic-Regular.ttf", range(0x2C30, 0x2C5F)),
    "Thai": (NOTO + "NotoSansThai-Regular.ttf", range(0xE01, 0xE2F)),
    "Hangul jamo": ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", range(0x3131, 0x3164)),
}


def fill_small_holes(img, max_area):
    """Fill enclosed background pockets smaller than max_area px (overlapping caps and joints leave them; thinned,
    they become tiny loops). Real counters (o, a box) are far larger."""
    from scipy import ndimage
    lab, n = ndimage.label(~img)
    if n == 0:
        return img
    border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])))
    sizes = ndimage.sum(np.ones_like(lab), lab, range(1, n + 1))
    small = [i + 1 for i, a in enumerate(sizes) if a < max_area and (i + 1) not in border]
    return img | np.isin(lab, small) if small else img


def thin(img):
    """Zhang-Suen thinning, both sub-iterations vectorized over the image (small holes filled first)."""
    img = fill_small_holes(img, (1.5 * STROKE_REL * RASTER_H) ** 2)
    g = np.pad(img.astype(np.uint8), 1)
    while True:
        changed = False
        for step in (0, 1):
            p2, p3, p4 = g[:-2, 1:-1], g[:-2, 2:], g[1:-1, 2:]
            p5, p6, p7 = g[2:, 2:], g[2:, 1:-1], g[2:, :-2]
            p8, p9 = g[1:-1, :-2], g[:-2, :-2]
            nb = [p2, p3, p4, p5, p6, p7, p8, p9]
            b = sum(x.astype(int) for x in nb)
            a = sum(((nb[i] == 0) & (nb[(i + 1) % 8] == 1)).astype(int) for i in range(8))
            if step == 0:
                c1, c2 = p2 * p4 * p6, p4 * p6 * p8
            else:
                c1, c2 = p2 * p4 * p8, p2 * p6 * p8
            rm = (g[1:-1, 1:-1] == 1) & (b >= 2) & (b <= 6) & (a == 1) & (c1 == 0) & (c2 == 0)
            if rm.any():
                g[1:-1, 1:-1][rm] = 0
                changed = True
        if not changed:
            return g[1:-1, 1:-1].astype(bool)


NB8 = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def _adj(sk):
    pts = list(zip(*np.nonzero(sk)))
    S = set(pts)
    adj = {p: set() for p in pts}
    for (y, x) in pts:
        for dy, dx in NB8:
            q = (y + dy, x + dx)
            if q in S and not (dy and dx and ((y + dy, x) in S or (y, x + dx) in S)):
                adj[(y, x)].add(q)
    return adj


def _dp(pts, eps):
    if len(pts) < 3:
        return pts
    (y0, x0), (y1, x1) = pts[0], pts[-1]
    L = max(1e-9, math.hypot(x1 - x0, y1 - y0))
    d = [abs((x1 - x0) * (y0 - y) - (x0 - x) * (y1 - y0)) / L for y, x in pts[1:-1]]
    k = int(np.argmax(d)) + 1
    if d[k - 1] <= eps:
        return [pts[0], pts[-1]]
    return _dp(pts[:k + 1], eps)[:-1] + _dp(pts[k:], eps)


def graph_stats(sk, h_px):
    """Counts of a thinned glyph: nodes = junction clusters and ends, edges = pixel paths between them."""
    adj = _adj(sk)
    if not adj:
        return {"ends": 0, "L": 0, "T": 0, "X": 0, "pen": 0, "ink": 0.}
    # junction pixels (degree >= 3) adjacent to each other form one node
    node_of, nid = {}, 0
    for p in adj:
        if len(adj[p]) >= 3 and p not in node_of:
            st = [p]
            node_of[p] = nid
            while st:
                u = st.pop()
                for v in adj[u]:
                    if len(adj[v]) >= 3 and v not in node_of:
                        node_of[v] = nid
                        st.append(v)
            nid += 1
    for p in adj:
        if len(adj[p]) <= 1:
            node_of[p] = nid
            nid += 1
    # edges: walk from every node pixel along degree-2 pixels
    edges, used = [], set()
    for s in list(node_of):
        for q in adj[s]:
            if q in node_of and node_of[q] == node_of[s]:
                continue
            if (s, q) in used:
                continue
            path, prev, cur = [s], s, q
            used |= {(s, q), (q, s)}
            while cur not in node_of:
                path.append(cur)
                nxt = [r for r in adj[cur] if r != prev and (cur, r) not in used]
                if not nxt:
                    break
                used |= {(cur, nxt[0]), (nxt[0], cur)}
                prev, cur = cur, nxt[0]
            path.append(cur)
            if cur in node_of:
                edges.append([node_of[s], node_of[cur], path])
    # pure loops (no node at all on a component): one closed edge each
    seen = set(node_of) | {p for e in edges for p in e[2]}
    for p in adj:
        if p not in seen:
            st, comp = [p], {p}
            while st:
                u = st.pop()
                for v in adj[u]:
                    if v not in comp:
                        comp.add(v)
                        st.append(v)
            seen |= comp
            node_of[p] = nid
            path, prev, cur = [p], None, p                  # walk the cycle in order
            while True:
                nxt = [r for r in adj[cur] if r != prev]
                if not nxt or nxt[0] == p or (prev is not None and len(nxt) > 1 and p in nxt):
                    break
                prev, cur = cur, nxt[0]
                if cur in path:
                    break
                path.append(cur)
            path.append(p)
            path = path + path[1:2]                          # wrap once so the turn at the start is seen
            edges.append([nid, nid, path, "loop"])
            nid += 1
    # contract short edges between junctions (a thinned X becomes two T nodes a few pixels apart)
    spur = SPUR_REL * h_px
    jn = lambda e: [e[0], e[1]]
    rep = list(range(nid))

    def rfind(x):
        while rep[x] != x:
            rep[x] = rep[rep[x]]
            x = rep[x]
        return x
    deg0 = np.zeros(nid, int)
    for e in edges:
        deg0[e[0]] += 1
        deg0[e[1]] += 1
    # an acute crossing thins into two T nodes up to ~.4 h apart: merge them when the strokes pass straight through
    # (each outer branch at one node continues an outer branch at the other); two real T's side by side (the foot of
    # a sha) fail that: their stems point the same way
    win = max(3, int(round(TURN_WIN_REL * h_px)))

    def out_dir(e, at_start):
        p = e[2] if at_start else e[2][::-1]
        q = p[min(win, len(p) - 1)]
        v = (q[0] - p[0][0], q[1] - p[0][1])
        n = math.hypot(*v) or 1.
        return v[0] / n, v[1] / n
    inc = {}
    for k, e in enumerate(edges):
        if e[0] != e[1]:
            inc.setdefault(e[0], []).append((k, True))
            inc.setdefault(e[1], []).append((k, False))
    opp = lambda u, v: u[0] * v[0] + u[1] * v[1] < -math.cos(math.radians(30))
    for k, e in enumerate(edges):
        a, b = e[0], e[1]
        if a == b or deg0[a] != 3 or deg0[b] != 3:
            continue
        if len(e[2]) < spur:
            rep[rfind(a)] = rfind(b)
            continue
        if len(e[2]) >= MERGE_X_REL * h_px:
            continue
        da = [out_dir(edges[j], st) for j, st in inc.get(a, []) if j != k]
        db = [out_dir(edges[j], st) for j, st in inc.get(b, []) if j != k]
        if len(da) == 2 and len(db) == 2 and ((opp(da[0], db[0]) and opp(da[1], db[1])) or
                                              (opp(da[0], db[1]) and opp(da[1], db[0]))):
            rep[rfind(a)] = rfind(b)
    edges = [[rfind(e[0]), rfind(e[1])] + e[2:] for e in edges]
    edges = [e for e in edges if not (e[0] == e[1] and len(e[2]) < spur)]
    # prune spurs: an edge to an end node shorter than SPUR_REL x height (thinning artefacts at blobs and joints)
    for _ in range(2):
        deg = np.zeros(nid, int)
        for e in edges:
            deg[e[0]] += 1
            deg[e[1]] += 1
        keep = []
        for e in edges:
            a, b, path = e[0], e[1], e[2]
            end_a, end_b = deg[a] == 1, deg[b] == 1
            if (end_a != end_b) and len(path) < spur and (deg[b] >= 3 or deg[a] >= 3):
                continue
            keep.append(e)
        edges = keep
    deg = np.zeros(nid, int)
    for e in edges:
        deg[e[0]] += 1
        deg[e[1]] += 1
    # merge degree-2 nodes left by pruning: their two edges are one stroke (counted for L below via the path)
    ends = int((deg == 1).sum())
    T = int((deg == 3).sum())
    X = int((deg >= 4).sum())
    # L: sharp turns along edges (Douglas-Peucker at DP_EPS_REL x height), and at degree-2 nodes left by pruning
    Lc = 0
    eps = DP_EPS_REL * h_px
    by_node = {}
    win = max(3, int(round(TURN_WIN_REL * h_px)))
    for e in edges:
        path = e[2]
        loop = len(e) > 3
        core = path[:-2] if loop else path                   # loops: path is closed + wrapped by one pixel
        n_ = len(core)
        ext = (core[-win:] + core + core[:win]) if loop and n_ > 2 * win else core
        off = win if ext is not core else 0
        run = False
        for i in range(off, off + n_):
            if i - win < 0 or i + win >= len(ext):
                continue
            (y0, x0), (y1, x1), (y2, x2) = ext[i - win], ext[i], ext[i + win]
            a1, a2 = math.atan2(y1 - y0, x1 - x0), math.atan2(y2 - y1, x2 - x1)
            t = abs((a2 - a1 + math.pi) % (2 * math.pi) - math.pi)
            if t >= L_TURN and not run:
                Lc += 1
            run = t >= L_TURN
        if loop and run and ext is not core:                  # a run across the seam was counted twice
            (y0, x0), (y1, x1), (y2, x2) = ext[off - win], ext[off], ext[off + win]
            a1, a2 = math.atan2(y1 - y0, x1 - x0), math.atan2(y2 - y1, x2 - x1)
            if abs((a2 - a1 + math.pi) % (2 * math.pi) - math.pi) >= L_TURN:
                Lc -= 1
        v = _dp(path, eps)
        if len(v) >= 2:
            by_node.setdefault(e[0], []).append((v[0], v[1]))
            by_node.setdefault(e[1], []).append((v[-1], v[-2]))
    for n_, lst in by_node.items():
        if deg[n_] == 2 and len(lst) == 2:
            (p0, q0), (p1, q1) = lst
            a1 = math.atan2(q0[0] - p0[0], q0[1] - p0[1])
            a2 = math.atan2(q1[0] - p1[0], q1[1] - p1[1])
            t = abs((a2 - a1 + math.pi) % (2 * math.pi) - math.pi)   # angle between the two legs
            if t <= math.pi - L_TURN:
                Lc += 1
    # pen strokes: per connected component max(1, odd nodes / 2)
    parent = list(range(nid))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for e in edges:
        parent[find(e[0])] = find(e[1])
    comps = {}
    used_nodes = {e[0] for e in edges} | {e[1] for e in edges}
    for n_ in used_nodes:
        comps.setdefault(find(n_), []).append(n_)
    pen = int(sum(max(1, sum(deg[n_] % 2 for n_ in ns) // 2) for ns in comps.values()))
    ink = sum(len(e[2]) for e in edges) / h_px
    return {"ends": ends, "L": Lc, "T": T, "X": X, "pen": pen, "ink": round(ink, 4)}


def measure_lines(lines, w):
    """Stats of one drawing: polylines on the unit frame (y down), drawn w letter heights wide."""
    H = RASTER_H
    pad = int(STROKE_REL * H) + 3
    W = int(round(w * H))
    im = Image.new("L", (W + 2 * pad, H + 2 * pad), 0)
    dr = ImageDraw.Draw(im)
    sw = max(2, int(round(STROKE_REL * H)))
    for l in lines:
        pts = [(pad + x * W, pad + y * H) for x, y in l]
        if len(pts) == 1:
            pts = pts * 2
        dr.line(pts, fill=255, width=sw, joint="curve")
        for p in (pts[0], pts[-1]):
            dr.ellipse([p[0] - sw / 2, p[1] - sw / 2, p[0] + sw / 2, p[1] + sw / 2], fill=255)
    return graph_stats(thin(np.asarray(im) > 127), H)


def measure_char(font, ch):
    im = Image.new("L", (3 * RASTER_H, 3 * RASTER_H), 0)
    ImageDraw.Draw(im).text((RASTER_H // 2, RASTER_H // 2), ch, fill=255, font=font)
    a = np.asarray(im) > 127
    ys, xs = np.nonzero(a)
    if len(ys) == 0:
        return None
    a = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    return graph_stats(thin(np.pad(a, 2)), max(8, a.shape[0]))


def reference():
    path = os.path.join(OUT, "naturalness_ref.json")
    key = {"stroke": STROKE_REL, "spur": SPUR_REL, "l_turn": round(math.degrees(L_TURN), 1), "raster": RASTER_H,
           "scripts": sorted(REF_SCRIPTS), "win": TURN_WIN_REL, "merge_x": MERGE_X_REL}
    if os.path.exists(path):
        r = json.load(open(path, encoding="utf8"))
        if r.get("key") == key:
            return r
    scripts = {}
    for name, (fp, cps) in REF_SCRIPTS.items():
        if not os.path.exists(fp):
            print(f"  (fallback: font missing, {name} skipped) {fp}", flush=True)
            continue
        # font size: the script's letters about RASTER_H tall (cap / x-height differences stay: real letters vary)
        font = ImageFont.truetype(fp, int(RASTER_H * 1.4))
        notdef = measure_char(font, chr(0x0378))
        rows = []
        for cp in cps:
            m = measure_char(font, chr(cp))
            if m is None or m == notdef:
                continue
            rows.append(m)
        if len(rows) < 8:
            print(f"  (fallback: only {len(rows)} glyphs, {name} skipped)", flush=True)
            continue
        scripts[name] = {"n": len(rows), **{k: float(np.mean([r[k] for r in rows])) for k in KINDS + ("pen", "ink")},
                         "ink_sd": float(np.std([r["ink"] for r in rows]))}
    mean = {k: float(np.mean([s[k] for s in scripts.values()])) for k in KINDS + ("pen", "ink")}
    sd = {"ink": float(np.mean([s["ink_sd"] for s in scripts.values()]))}
    r = {"key": key, "scripts": scripts, "mean": mean, "sd": sd}
    json.dump(r, open(path, "w", encoding="utf8"), indent=1, ensure_ascii=False)
    return r


def costs(m, ref):
    """(pen, junction, ink) costs of one drawing's stats: pen strokes above the reference mean; Poisson -log
    likelihood of its junction counts under the reference rates; squared z of its ink."""
    mu = ref["mean"]
    pen = max(0., m["pen"] - mu["pen"])
    junc = sum(mu[k] - m[k] * math.log(max(mu[k], 1e-3)) + math.lgamma(m[k] + 1) for k in KINDS)
    ink = ((m["ink"] - mu["ink"]) / ref["sd"]["ink"]) ** 2
    return pen, junc, ink


if __name__ == "__main__":
    ref = reference()
    print("reference (per letter; scripts weighted equally):")
    for name, s in ref["scripts"].items():
        print(f"  {name:20} n {s['n']:3}  " + "  ".join(f"{k} {s[k]:.2f}" for k in KINDS + ("pen", "ink")))
    print("  " + "MEAN".ljust(26) + "  ".join(f"{k} {ref['mean'][k]:.2f}" for k in KINDS + ("pen", "ink"))
          + f"  ink sd {ref['sd']['ink']:.2f}")
    import feature_params as FP
    for tag in ("_v5", "_nw1e-2", "_in1e-2"):
        p = next((q for q in (os.path.join(OUT, f"{n}{tag}.json") for n in ("print_letters", "tejameskri_v3_qap")) if os.path.exists(q)), "")
        if not os.path.exists(p):
            continue
        q = json.load(open(p, encoding="utf8"))
        if "lines" not in q:
            continue
        W = q.get("widths", {})
        ms = [measure_lines(ls, FP.ASPECT * W.get(c, 1.)) for c, ls in q["lines"].items()]
        print(f"  set {tag:18}" + "  ".join(f"{k} {np.mean([m[k] for m in ms]):.2f}" for k in KINDS + ("pen", "ink")))
