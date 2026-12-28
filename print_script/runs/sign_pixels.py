"""Vowel signs as pixels: distance of each candidate e sign from the other vowel signs at small sizes (pen .115 letter heights, anti-aliased,
blurred like the eye's optics, averaged over sub-pixel positions). A check independent of human_reader's corner features (2026-12-28)."""
import os, sys
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter
os.environ.update(HS_ROW_W=".62", V_DOT_R=".14", V_DOT2_R=".09"); sys.path.insert(0, ".")
import headline_signs as HS
S, W = 24, .75
def img(sign, h, dx, dy):
    k = h * S / 8                       # draw at S/8 x oversampling of 8 sub-pixels
    n = 8 * int(np.ceil(h * 1.2)) 
    im = Image.new("L", (n, n), 0); d = ImageDraw.Draw(im); q = 8 * h
    f = lambda x, y: (x * W * q + .15 * q + dx * 8, (y + .75) * q + dy * 8)
    for l in HS.sign_lines(sign, None, W) if sign else []:
        if len(l) > 2 and all(p == l[0] for p in l):
            r = (len(l) - 2) / 100 * q; x, y = f(*l[0]); d.ellipse((x - r, y - r, x + r, y + r), fill=255)
        else:
            P = [f(*p) for p in l]; w = .115 * q; d.line(P, fill=255, width=round(w), joint="curve")
            for x, y in P: d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=255)
    a = np.asarray(im, float) / 255
    return gaussian_filter(a.reshape(n // 8, 8, n // 8, 8).mean((1, 3)), .6)
OTH = {"a": None, "none": "dash", "i": "dot-C", "o": "dot-LR", "u": "tick-C"}
for h in (9, 11, 13):
    for e in ("tick-LR", "cup", "cupflat", "cupbig", "ring"):
        D = {k: np.mean([np.linalg.norm(img(e, h, x, y) - img(o, h, x, y)) for x in (0, .33, .67) for y in (0, .33, .67)]) for k, o in OTH.items()}
        print(f"{h}px e={e:8s} nearest {min(D, key=D.get)} {min(D.values()):.2f}  mean {np.mean(list(D.values())):.2f} ", {k: round(v, 2) for k, v in D.items()})
