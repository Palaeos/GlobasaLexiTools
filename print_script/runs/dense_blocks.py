"""Blocks with a medial, or a medial and a coda (nyor, syon, swal): white space between their parts, and how often the reader takes one for
another block at 9 and 11 px (human_reader, turned lines included). The saccade score cannot see them (1.1% of all blocks have both).
usage: dense_blocks.py picture.png dump.json [dump2.json ...]   (saccade_info.py SHEET_DUMP); clear space in letter heights, ink to ink"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import human_reader as HR          # noqa: E402

PEN, Z = .115, .7
VOW = ("i", "e", "o", "u", "zero")
png, dumps = os.path.abspath(sys.argv[1]), [os.path.abspath(p) for p in sys.argv[2:]]


def pts(lines):
    """Points every .02 letter heights along the strokes, with the ink radius around them (solid dots: n equal points)."""
    o = []
    for l in lines:
        if len(l) > 2 and all(math.dist(p, l[0]) < 1e-6 for p in l):
            o.append((*l[0], (len(l) - 2) / 100))
            continue
        for a, b in zip(l, l[1:]):
            n = max(1, int(math.dist(a, b) / .02))
            o += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n, PEN / 2) for k in range(n + 1)]
    return np.array(o)


def clear(a, b):
    p, q = pts(a), pts(b)
    return float((np.hypot(p[:, None, 0] - q[None, :, 0], p[:, None, 1] - q[None, :, 1]) - p[:, None, 2] - q[None, :, 2]).min())


def parts(g, on):
    n = len(on["lines"])
    rest = g["lines"][n:]
    col = [l for l in rest if min(x for x, _ in l) > on["adv"] - .03]
    coda = [l for l in col if min(y for _, y in l) >= .3 and any(m[:2] == "c:" for m in g["marks"])]
    return {"onset": g["lines"][:n], "medial": [l for l in col if l not in coda], "coda": coda, "vowel": [l for l in rest if l not in col]}


name = lambda g: g["onset"].replace("∅", "") + next((m[0] for m in g["marks"] if m[-1] == "-"), "") + next((m for m in g["marks"] if m in VOW), "a").replace("zero", "-") \
    + next((m[2:] for m in g["marks"] if m[:2] == "c:"), "") if g["onset"] else "-" + g["marks"][0]
SHOW, F = [], ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 26)
for path in dumps:
    d = json.load(open(path))
    on = {o["onset"]: o for o in d["onsets"]}
    G = d["glyphs"]
    dense = [i for i, g in enumerate(G) if g["onset"] and any(m[:2] == "c:" for m in g["marks"])]
    single = [i for i, g in enumerate(G) if g["onset"] and any(m[-1] == "-" for m in g["marks"]) and i not in set(dense)]
    print(f"== {os.path.basename(path)}: mean width of a medial + coda block {np.average([G[i]['adv'] for i in dense], weights=[G[i]['n'] for i in dense]):.2f} letter heights")
    for lab, ids in (("medial + coda", dense), ("medial only", single)):
        rows = []
        for i in ids:
            p = parts(G[i], on[G[i]["onset"]])
            rows.append({f"{a}/{b}": clear(p[a], p[b]) for a, b in (("onset", "coda"), ("onset", "medial"), ("medial", "coda"), ("vowel", "medial")) if p[a] and p[b]})
        n = np.array([G[i]["n"] for i in ids])
        print(f"  {lab}, {len(ids)} types, {n.sum()} times: " + "; ".join(
            f"{k} mean {np.average([r[k] for r in rows if k in r], weights=[m for r, m in zip(rows, n) if k in r]):.3f}, least "
            + "%.3f (%s)" % min((r[k], name(G[i])) for r, i in zip(rows, ids) if k in r) for k in ("onset/coda", "onset/medial", "medial/coda", "vowel/medial") if any(k in r for r in rows)))
    W = max(g["adv"] for g in G)
    box = [[[(x / W, (y + Z) / (1 + 2 * Z)) for x, y in l] for l in g["lines"]] for g in G]
    HR.Y_FRAC = 1 / (1 + 2 * Z)
    for h in (9, 11):
        M = HR.confusion(box, [(W * h, (1 + 2 * Z) * h)] * len(box), W * h, (1 + 2 * Z) * h)
        for lab, ids in (("medial + coda", dense), ("medial only", single)):
            n = np.array([G[i]["n"] for i in ids])
            off = np.array([np.where(np.arange(len(G)) == i, 0, M[i]) for i in ids])
            w = np.argsort(-off.max(1))[:4]
            print(f"  {h}px {lab}: worst rival, mean {np.average(off.max(1), weights=n):.4f} (by use), {off.max(1).mean():.4f} (by type); "
                  + ", ".join(f"{name(G[ids[k]])}>{name(G[off[k].argmax()])} {off[k].max():.3f}" for k in w))
    SHOW.append((os.path.basename(path)[:-5], [(name(G[i]), G[i]) for i in sorted(dense, key=lambda i: -G[i]["n"])[:20]]))


im = Image.new("L", (24 + 20 * 118, len(SHOW) * 330), 255)
dr = ImageDraw.Draw(im)
for r, (lab, it) in enumerate(SHOW):
    dr.text((20, r * 330 + 6), lab, font=F, fill=90)
    for k, (nm, g) in enumerate(it):
        for h, Y in ((74, r * 330 + 110), (18, r * 330 + 270)):
            X = 30 + k * 118 + (0 if h == 74 else 24)
            for l in g["lines"]:
                if len(l) > 2 and all(math.dist(p, l[0]) < 1e-6 for p in l):
                    r_ = (len(l) - 2) / 100 * h
                    dr.ellipse((X + l[0][0] * h - r_, Y + l[0][1] * h - r_, X + l[0][0] * h + r_, Y + l[0][1] * h + r_), fill=0)
                    continue
                P = [(X + x * h, Y + y * h) for x, y in l]
                w = PEN * h
                dr.line(P, fill=0, width=max(1, round(w)), joint="curve")
                for x, y in P:
                    dr.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=0)
        dr.text((40 + k * 118, r * 330 + 200), nm, font=F, fill=60)
im.save(png)
