"""Before / after picture of typography.py, and whether two blocks become more alike as drawn at 9 and 11 px (correlation of their grey
pixels, best of +-1/3 px shifts). usage: typo_compare.py before.json after.json picture.png"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

A, B = (json.load(open(os.path.abspath(p))) for p in sys.argv[1:3])
F = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
PEN, K = .115, 4


def ink(dr, lines, x, y, h):
    """Strokes with pen per point (1 if none), all in pixels of dr."""
    for l in lines:
        if len(l) > 2 and all(math.dist(p[:2], l[0][:2]) < 1e-6 for p in l):
            r = (len(l) - 2) / 100 * h
            dr.ellipse((x + l[0][0] * h - r, y + l[0][1] * h - r, x + l[0][0] * h + r, y + l[0][1] * h + r), fill=0)
            continue
        q = [(x + p[0] * h, y + p[1] * h, PEN * h / 2 * (p[2] if len(p) > 2 else 1)) for p in l]
        for (a, b, r), (c, e, s) in zip(q, q[1:]):
            n = max(1, int(math.dist((a, b), (c, e)) / max(1, h * .008)))
            for k in range(n + 1):
                u, v, w = a + (c - a) * k / n, b + (e - b) * k / n, r + (s - r) * k / n
                dr.ellipse((u - w, v - w, u + w, v + w), fill=0)


def small(lines, h, dx=0.):
    im = Image.new("L", (int(2 * h) * 12, int(2.4 * h) * 12), 255)
    ink(ImageDraw.Draw(im), lines, (.3 * h + dx) * 12, .8 * h * 12, h * 12)
    return 1 - np.asarray(im.resize((int(2 * h), int(2.4 * h)), Image.BOX), float).ravel() / 255


for h in (9, 11):
    res = []
    for d in (A, B):
        pic = lambda ls: [small(ls, h, s) for s in (-1 / 3, 0, 1 / 3)]
        out = {}
        groups = {"letters": [(o["onset"], o["lines"]) for o in d["onsets"]]}
        G = {(g["onset"], tuple(g["marks"])): g["lines"] for g in d["glyphs"]}
        for c in "td":
            groups["vowels on " + c] = [(c + m, G[c, (m,) if m else ()]) for m in ("", "i", "e", "o", "u", "zero") if (c, (m,) if m else ()) in G]
        for name, it in groups.items():
            P = [np.array(pic(l)) for _, l in it]
            for i in range(len(it)):
                for j in range(i):
                    out[name, it[j][0], it[i][0]] = max(float(np.corrcoef(P[i][1], q)[0, 1]) for q in P[j])
        res.append(out)
    for g in sorted({k[0] for k in res[0]}):
        a, b = ({k: v for k, v in r.items() if k[0] == g} for r in res)
        top = lambda r: ", ".join(f"{k[1]}/{k[2]} {v:.2f}" for k, v in sorted(r.items(), key=lambda q: -q[1])[:3])
        up = max(a, key=lambda k: b[k] - a[k])
        print(f"{h} px {g}: mean likeness {np.mean(list(a.values())):.3f} -> {np.mean(list(b.values())):.3f}; most alike {top(a)} -> {top(b)}; biggest rise {up[1]}/{up[2]} {b[up] - a[up]:+.3f}")

W, H = 1500, 1180
im = Image.new("L", (W * K, H * K), 255)
dr = ImageDraw.Draw(im)
say = lambda x, y, t, s=17: dr.text((x * K, y * K), t, font=ImageFont.truetype(F, s * K), fill=80)
y = 20
for lab, d in (("Before", A), ("After", B)):
    say(20, y, lab)
    x = 24
    on = {o["onset"]: o for o in d["onsets"]}
    for c in "∅mltncdsgxry":
        ink(dr, on[c]["lines"], x * K, (y + 50) * K, 110 * K)
        x += on[c]["adv"] * 110 + 44
    y += 195
want = ("rubahe", "belo", "wadi", "dutaluji", "vole", "alogi", "jowey", "oko", "hosu", "safe")
for lab, d in (("Before", A), ("After", B)):
    say(20, y, lab)
    x, yy = 24, y + 66
    T = {t["word"]: t for b in d["blocks"] for t in b["tokens"] if t["glyphs"]}
    for w in want:
        if w not in T:
            continue
        L = sum(g["adv"] + d["gap"] for g in T[w]["glyphs"]) * 62
        if x + L > W - 10:
            x, yy = 24, yy + 150
        say(x, yy + 84, w, 13)
        for g in T[w]["glyphs"]:
            ink(dr, g["lines"], x * K, yy * K, 62 * K)
            x += (g["adv"] + d["gap"]) * 62
        x += 40
    y = yy + 130
im.crop((0, 0, W * K, min(H, y) * K)).resize((W, min(H, y)), Image.LANCZOS).save(os.path.abspath(sys.argv[3]))
